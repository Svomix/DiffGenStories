import math
import torch
import torch.nn.functional as F

STOP_WORDS = {"a", "an", "the", "of", "in", "on", "at", "with", "and", "to", "for", "by", "from"}


class AttentionStore:
    """Хранилище усредненных карт внимания (Cross-Attention maps)."""

    def __init__(self):
        self.record = False
        self.attn_maps = []

    def clear(self):
        self.attn_maps = []

    def append(self, attn_probs):
        self.attn_maps.append(attn_probs)

    def get_average_map(self):
        if not self.attn_maps:
            return None
        return torch.stack(self.attn_maps, dim=0).mean(dim=0)


class LMDCrossAttnProcessor:
    """Процессор Cross-Attention для U-Net SDXL.
    Перехватывает слои внимания с пространственным разрешением 32x32 (1024 токена)
    и записывает вероятности внимания в режиме record=True.
    """

    def __init__(self, attn_store: AttentionStore):
        self.attn_store = attn_store

    def __call__(
        self,
        attn,
        hidden_states,
        encoder_hidden_states=None,
        attention_mask=None,
        temb=None,
        *args,
        **kwargs,
    ):
        residual = hidden_states
        if attn.spatial_norm is not None:
            hidden_states = attn.spatial_norm(hidden_states, temb)

        input_ndim = hidden_states.ndim
        if input_ndim == 4:
            batch_size, channel, height, width = hidden_states.shape
            hidden_states = hidden_states.view(batch_size, channel, height * width).transpose(1, 2)

        batch_size, sequence_length, _ = (
            hidden_states.shape if encoder_hidden_states is None else encoder_hidden_states.shape
        )

        if attention_mask is not None:
            attention_mask = attn.prepare_attention_mask(attention_mask, sequence_length, batch_size)
            attention_mask = attention_mask.view(batch_size, attn.heads, -1, attention_mask.shape[-1])

        if attn.group_norm is not None:
            hidden_states = attn.group_norm(hidden_states.transpose(1, 2)).transpose(1, 2)

        query = attn.to_q(hidden_states)

        is_cross = encoder_hidden_states is not None
        if encoder_hidden_states is None:
            encoder_hidden_states = hidden_states
        elif attn.norm_cross:
            encoder_hidden_states = attn.norm_encoder_hidden_states(encoder_hidden_states)

        key = attn.to_k(encoder_hidden_states)
        value = attn.to_v(encoder_hidden_states)

        inner_dim = key.shape[-1]
        head_dim = inner_dim // attn.heads

        query = query.view(batch_size, -1, attn.heads, head_dim).transpose(1, 2)
        key = key.view(batch_size, -1, attn.heads, head_dim).transpose(1, 2)
        value = value.view(batch_size, -1, attn.heads, head_dim).transpose(1, 2)

        if is_cross and self.attn_store.record and query.shape[2] == 1024:
            scale = getattr(attn, "scale", 1.0 / math.sqrt(head_dim))
            attn_scores = torch.matmul(query.float(), key.float().transpose(-1, -2)) * scale
            if attention_mask is not None:
                attn_scores = attn_scores + attention_mask.float()
            attn_probs = torch.softmax(attn_scores, dim=-1)
            self.attn_store.append(attn_probs.mean(dim=1))
            hidden_states = torch.matmul(attn_probs.to(value.dtype), value)
        else:
            hidden_states = F.scaled_dot_product_attention(
                query, key, value, attn_mask=attention_mask, dropout_p=0.0, is_causal=False
            )

        hidden_states = (
            hidden_states.transpose(1, 2)
            .reshape(batch_size, -1, attn.heads * head_dim)
            .to(query.dtype)
        )
        hidden_states = attn.to_out[0](hidden_states)
        hidden_states = attn.to_out[1](hidden_states)

        if input_ndim == 4:
            hidden_states = hidden_states.transpose(-1, -2).reshape(batch_size, channel, height, width)
        if attn.residual_connection:
            hidden_states = hidden_states + residual
        return hidden_states / attn.rescale_output_factor


def find_token_indices(tokenizer, full_prompt: str, target_phrase: str, start_after_text: str = ""):
    full_ids = tokenizer(full_prompt, padding="max_length", max_length=77, truncation=True).input_ids
    sub_ids = [
        tid
        for tid in tokenizer(target_phrase, add_special_tokens=False).input_ids
        if tid not in (tokenizer.bos_token_id, tokenizer.eos_token_id)
    ]

    start_idx = 1
    if start_after_text:
        start_idx = min(72, 1 + len(tokenizer(start_after_text, add_special_tokens=False).input_ids))

    if sub_ids:
        for i in range(start_idx, max(start_idx, 77 - len(sub_ids))):
            if full_ids[i : i + len(sub_ids)] == sub_ids:
                content = [
                    i + k
                    for k, tid in enumerate(sub_ids)
                    if tokenizer.decode([tid]).strip().lower() not in STOP_WORDS
                ]
                return content if content else list(range(i, i + len(sub_ids)))

    words = [w.strip(".,!?;:\"'") for w in target_phrase.split()]
    content_words = [w for w in words if w.lower() not in STOP_WORDS] or words
    matched = []
    for w in content_words:
        for tid in tokenizer(w, add_special_tokens=False).input_ids:
            for i in range(start_idx, 76):
                if full_ids[i] == tid and i not in matched:
                    matched.append(i)
                    break
    if matched:
        return sorted(matched)
    eos_pos = full_ids.index(tokenizer.eos_token_id) if tokenizer.eos_token_id in full_ids else 76
    return list(range(max(1, min(eos_pos - 1, start_idx)), max(2, eos_pos)))


def box_512_to_binary_mask(box_xywh, grid_size: int = 32, device: str = "cuda"):
    x, y, w, h = box_xywh
    x0 = max(0, min(grid_size - 1, int(math.floor(x / 512.0 * grid_size))))
    y0 = max(0, min(grid_size - 1, int(math.floor(y / 512.0 * grid_size))))
    x1 = max(x0 + 1, min(grid_size, int(math.ceil((x + w) / 512.0 * grid_size))))
    y1 = max(y0 + 1, min(grid_size, int(math.ceil((y + h) / 512.0 * grid_size))))
    mask = torch.zeros((grid_size, grid_size), dtype=torch.float32, device=device)
    mask[y0:y1, x0:x1] = 1.0
    return mask


def compute_box_energy(attn_1024_77, token_indices, box_mask_32, omega: float = 4.0, topk_ratio: float = 0.20):
    """Вычисляет функцию потерь/энергии бокса (Eq. 2-3 из статьи LMD).
    Максимизирует внимание к токенам внутри бокса и минимизирует вне его.
    """
    b_i = box_mask_32
    bg_i = 1.0 - b_i
    k_in = max(1, int(round(topk_ratio * b_i.sum().item())))
    k_out = max(1, int(round(topk_ratio * bg_i.sum().item())))
    A_2d = attn_1024_77.view(32, 32, -1)
    total_e = torch.zeros((), dtype=torch.float32, device=attn_1024_77.device)
    for v in token_indices:
        A_v = A_2d[:, :, v]
        top_in = torch.topk((A_v * b_i).reshape(-1), k_in).values.mean()
        top_out = torch.topk((A_v * bg_i).reshape(-1), k_out).values.mean()
        total_e = total_e + (-top_in + omega * top_out)
    return total_e
