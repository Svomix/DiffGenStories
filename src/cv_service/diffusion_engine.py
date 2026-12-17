import gc
import logging
import os

from PIL import Image

from src.cv_service.attn_controller import (
    AttentionStore,
    LMDCrossAttnProcessor,
    box_512_to_binary_mask,
    compute_box_energy,
    find_token_indices,
)
from src.cv_service.config import CVConfig, cv_config

logger = logging.getLogger("SDXLDiffusionEngine")


class SDXLDiffusionEngine:
    """Модуль диффузионного синтеза SDXL Base 1.0 (1024x1024) с контроллером внимания (LMD Stage 2).
    Поддерживает:
    - генерацию с сохранением консистентности (Shared z_T + LMD Stage 2);
    - базовую покадровую генерацию (Vanilla SDXL) как fallback без layout_json;
    - безопасное декодирование VAE в float32.
    """

    def __init__(self, config: CVConfig | None = None):
        self.config = config or cv_config
        self.model_path = self.config.model_path
        self.requested_device = self.config.device
        self.device = "cpu"
        self.dtype = None
        self.pipe = None
        self.attn_store = AttentionStore()
        self.is_loaded = False

    def load(self) -> None:
        """Однократная загрузка весов SDXL Base 1.0 в память."""
        if self.is_loaded and self.pipe is not None:
            return

        import torch
        from diffusers import DDIMScheduler, StableDiffusionXLPipeline

        use_cuda = self.requested_device == "cuda" and torch.cuda.is_available()
        self.device = "cuda" if use_cuda else "cpu"
        self.dtype = torch.float16 if use_cuda else torch.float32

        logger.info("[SDXL] Однократная загрузка SDXL Base 1.0 из '%s' (%s)...", self.model_path, self.device)
        load_kwargs = {
            "torch_dtype": self.dtype,
            "use_safetensors": True,
        }

        if self.model_path.endswith(".safetensors"):
            if not os.path.exists(self.model_path):
                raise FileNotFoundError(f"Файл весов SDXL Base 1.0 не найден: '{self.model_path}'")
            self.pipe = StableDiffusionXLPipeline.from_single_file(
                self.model_path,
                **load_kwargs,
            )
        else:
            self.pipe = StableDiffusionXLPipeline.from_pretrained(
                self.model_path,
                **load_kwargs,
            )

        # Безопасная очистка meta-тензоров при загрузке single-file чекпоинта
        for mod in (self.pipe.text_encoder, self.pipe.text_encoder_2, self.pipe.unet, self.pipe.vae):
            if mod is None:
                continue
            for n, p in list(mod.named_parameters()):
                if p.is_meta:
                    parts = n.split(".")
                    sub = mod
                    for part in parts[:-1]:
                        sub = getattr(sub, part)
                    setattr(sub, parts[-1], torch.nn.Parameter(torch.zeros(p.shape, dtype=self.dtype)))

        # VAE tiling для экономии VRAM на 1024x1024
        if hasattr(self.pipe, "enable_vae_tiling"):
            self.pipe.enable_vae_tiling()
        elif hasattr(self.pipe.vae, "enable_tiling"):
            self.pipe.vae.enable_tiling()

        self.pipe.scheduler = DDIMScheduler.from_config(self.pipe.scheduler.config)
        self.pipe.unet.requires_grad_(False)
        self.pipe.unet.enable_gradient_checkpointing()

        # Перехват слоев Cross-Attention (32x32)
        attn_procs = {}
        hooked = 0
        for name, proc in self.pipe.unet.attn_processors.items():
            if name.endswith("attn2.processor") and (
                "down_blocks.2" in name or "mid_block" in name or "up_blocks.0" in name
            ):
                attn_procs[name] = LMDCrossAttnProcessor(self.attn_store)
                hooked += 1
            else:
                attn_procs[name] = proc
        self.pipe.unet.set_attn_processor(attn_procs)

        if use_cuda:
            self.pipe.unet.to(self.device)

        self.is_loaded = True
        logger.info(
            "[SDXL] SDXL Base 1.0 успешно загружена. Перехвачено %d слоев Cross-Attention (UNet на %s).",
            hooked,
            self.device,
        )

    def unload(self) -> None:
        import torch

        if self.pipe is not None:
            del self.pipe
            self.pipe = None
            self.is_loaded = False
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            logger.info("[SDXL] SDXL выгружена из памяти.")

    def fit_prompt_pair(self, bg_prompt: str, objects: list):
        """Гарантирует, что связка [bg_prompt] with [box_caps] укладывается в лимит токенов CLIP."""
        self.load()
        objs = [(c, b) for c, b in objects]
        bg_words = bg_prompt.split()
        max_tokens = self.config.max_clip_tokens
        while True:
            suffix = " with " + ", ".join(c for c, _ in objs) if objs else ""
            cand = " ".join(bg_words) + suffix
            tok_len = len(self.pipe.tokenizer(cand, truncation=False).input_ids)
            if tok_len <= max_tokens:
                return " ".join(bg_words), objs
            if len(bg_words) > 8:
                bg_words.pop()
            elif objs:
                longest_i = max(range(len(objs)), key=lambda i: len(objs[i][0].split()))
                w_list = objs[longest_i][0].split()
                if len(w_list) > 3:
                    objs[longest_i] = (" ".join(w_list[:-1]).rstrip(",."), objs[longest_i][1])
                elif len(bg_words) > 3:
                    bg_words.pop()
                else:
                    return " ".join(bg_words), objs
            else:
                return " ".join(bg_words), objs

    def encode_prompt_cpu(self, prompt: str, negative_prompt: str = "") -> dict:
        import torch

        self.load()
        with torch.no_grad():
            self.pipe.text_encoder.to(self.device)
            self.pipe.text_encoder_2.to(self.device)

            pe, npe, ppe, nppe = self.pipe.encode_prompt(
                prompt=prompt,
                device=self.device,
                num_images_per_prompt=1,
                do_classifier_free_guidance=True,
                negative_prompt=negative_prompt,
            )
            time_ids = self.pipe._get_add_time_ids(
                (1024, 1024),
                (0, 0),
                (1024, 1024),
                dtype=pe.dtype,
                text_encoder_projection_dim=self.pipe.text_encoder_2.config.projection_dim,
            ).to(self.device)

            res = {
                "prompt": prompt,
                "pe": pe.detach().cpu(),
                "npe": npe.detach().cpu(),
                "ppe": ppe.detach().cpu(),
                "nppe": nppe.detach().cpu(),
                "time_ids": time_ids.detach().cpu(),
            }

            if self.device == "cuda":
                self.pipe.text_encoder.to("cpu")
                self.pipe.text_encoder_2.to("cpu")
                torch.cuda.empty_cache()
            return res

    def _denoise_step(
        self,
        latents,
        t,
        enc_gpu: dict,
        guidance_scale: float | None = None,
        record_cond_attn: bool = False,
    ):
        import torch

        with torch.no_grad():
            self.attn_store.clear()
            self.attn_store.record = record_cond_attn

            cfg = self.config.guidance_scale if guidance_scale is None else guidance_scale
            lat_in = self.pipe.scheduler.scale_model_input(torch.cat([latents] * 2), t)
            noise_pred = self.pipe.unet(
                lat_in,
                t,
                encoder_hidden_states=torch.cat([enc_gpu["npe"], enc_gpu["pe"]], dim=0),
                added_cond_kwargs={
                    "text_embeds": torch.cat([enc_gpu["nppe"], enc_gpu["ppe"]], dim=0),
                    "time_ids": torch.cat([enc_gpu["time_ids"], enc_gpu["time_ids"]], dim=0),
                },
                return_dict=False,
            )[0]

            cond_attn = None
            if record_cond_attn:
                avg_map = self.attn_store.get_average_map()
                if avg_map is not None:
                    cond_attn = avg_map[1].detach()
            self.attn_store.clear()
            self.attn_store.record = False

            noise_u, noise_c = noise_pred.chunk(2)
            noise_cfg = noise_u + cfg * (noise_c - noise_u)
            return self.pipe.scheduler.step(noise_cfg, t, latents, return_dict=False)[0], cond_attn

    def generate_vanilla_latent(
        self,
        enc_cpu: dict,
        seed: int,
        steps: int | None = None,
        guidance_scale: float | None = None,
    ):
        """Базовая покадровая генерация SDXL (fallback без layout_json)."""
        import torch

        self.load()
        num_steps = steps or self.config.num_inference_steps
        with torch.no_grad():
            self.pipe.unet.to(self.device)
            self.pipe.scheduler.set_timesteps(num_steps, device=self.device)

            enc_gpu = {
                k: (v.to(self.device) if isinstance(v, torch.Tensor) else v)
                for k, v in enc_cpu.items()
            }
            gen = torch.Generator(device="cpu").manual_seed(int(seed))
            latents = torch.randn((1, 4, 128, 128), generator=gen, dtype=self.dtype).to(self.device)
            latents = latents * self.pipe.scheduler.init_noise_sigma

            for t in self.pipe.scheduler.timesteps:
                latents, _ = self._denoise_step(
                    latents,
                    t,
                    enc_gpu,
                    guidance_scale=guidance_scale,
                    record_cond_attn=False,
                )
            return latents

    def generate_consistent_latent(
        self,
        box_specs: list,
        comp_enc_cpu: dict,
        shared_seed: int,
        steps: int | None = None,
        guidance_scale: float | None = None,
        guidance_steps: int | None = None,
        compose_frac: float | None = None,
        eta: float | None = None,
        omega: float | None = None,
        lam: float | None = None,
    ):
        """Генерация с сохранением консистентности (SDXL Base 1.0):
        1. Фиксация общего начального шума z_T (shared_seed).
        2. Оптимизация внимания для каждого бокса (AttnControl).
        3. Поэкземплярная композиция латентов (LatentCompose).
        4. Перенос внимания (AttnTransfer).
        """
        import torch
        import torch.nn.functional as F

        self.load()
        num_steps = steps or self.config.num_inference_steps
        g_steps = self.config.guidance_steps if guidance_steps is None else guidance_steps
        c_frac = self.config.compose_frac if compose_frac is None else compose_frac
        lmd_eta = self.config.lmd_eta if eta is None else eta
        lmd_omega = self.config.lmd_omega if omega is None else omega
        lmd_lam = self.config.lmd_lambda if lam is None else lam
        topk_ratio = self.config.lmd_topk_ratio
        mask_keep_frac = self.config.mask_keep_frac

        self.pipe.unet.to(self.device)
        self.pipe.scheduler.set_timesteps(num_steps, device=self.device)
        timesteps = self.pipe.scheduler.timesteps
        compose_until_step = max(2, int(round(num_steps * c_frac)))

        comp_prompt = comp_enc_cpu["prompt"]
        comp_gpu = {
            k: (v.to(self.device) if isinstance(v, torch.Tensor) else v)
            for k, v in comp_enc_cpu.items()
        }

        box_meta = []
        for spec in box_specs:
            bp = spec["enc"]["prompt"]
            bg_pfx = bp.split(" with ")[0] + " with" if " with " in bp else ""
            comp_pfx = comp_prompt.split(" with ")[0] + " with" if " with " in comp_prompt else ""
            box_meta.append(
                {
                    "cap": spec["cap"],
                    "V_i": find_token_indices(self.pipe.tokenizer, bp, spec["cap"], start_after_text=bg_pfx),
                    "V_prime": find_token_indices(
                        self.pipe.tokenizer, comp_prompt, spec["cap"], start_after_text=comp_pfx
                    ),
                    "b_mask_32": box_512_to_binary_mask(spec["box"], 32, self.device),
                    "b_mask_128": box_512_to_binary_mask(spec["box"], 128, self.device),
                    "enc": {
                        k: (v.to(self.device) if isinstance(v, torch.Tensor) else v)
                        for k, v in spec["enc"].items()
                    },
                }
            )

        # Фиксированный общий шум истории (Shared z_T)
        gen = torch.Generator(device="cpu").manual_seed(int(shared_seed))
        z_T = torch.randn((1, 4, 128, 128), generator=gen, dtype=self.dtype).to(self.device)
        z_T = z_T * self.pipe.scheduler.init_noise_sigma

        # 1. Поэкземплярная оптимизация боксов (AttnControl)
        per_box_latents, per_box_attn_Vi, refined_masks_128 = [], [], []
        for meta in box_meta:
            z_t = z_T.clone()
            enc = meta["enc"]
            stored_z, stored_A_Vi, all_step_maps = {}, {}, []

            for step_i in range(compose_until_step):
                t = timesteps[step_i]
                stored_z[step_i] = z_t.detach().clone()

                if step_i < g_steps:
                    z_var = z_t.detach().requires_grad_(True)
                    self.attn_store.clear()
                    self.attn_store.record = True
                    _ = self.pipe.unet(
                        self.pipe.scheduler.scale_model_input(z_var, t),
                        t,
                        encoder_hidden_states=enc["pe"],
                        added_cond_kwargs={"text_embeds": enc["ppe"], "time_ids": enc["time_ids"]},
                        return_dict=False,
                    )
                    A_map = self.attn_store.get_average_map()[0]
                    energy = compute_box_energy(
                        A_map,
                        meta["V_i"],
                        meta["b_mask_32"],
                        omega=lmd_omega,
                        topk_ratio=topk_ratio,
                    )
                    grad = torch.autograd.grad(energy, z_var)[0]
                    if torch.isfinite(grad).all():
                        z_t = (z_var - lmd_eta * grad.to(z_var.dtype)).detach()
                    self.attn_store.clear()
                    self.attn_store.record = False

                z_t, cond_attn = self._denoise_step(
                    z_t,
                    t,
                    enc,
                    guidance_scale=guidance_scale,
                    record_cond_attn=True,
                )
                A_box_Vi = cond_attn[:, meta["V_i"]]
                stored_A_Vi[step_i] = A_box_Vi.cpu()
                all_step_maps.append(A_box_Vi.mean(dim=-1).cpu())

            start_idx = 2 if len(all_step_maps) > 4 else 0
            A_bar_32 = torch.stack(all_step_maps[start_idx:], dim=0).mean(dim=0).view(1, 1, 32, 32).to(self.device)
            A_bar_128 = F.interpolate(A_bar_32, size=(128, 128), mode="bilinear", align_corners=False)[0, 0]
            b_128 = meta["b_mask_128"]
            in_vals = A_bar_128[b_128 > 0.5]
            if in_vals.numel() > 0:
                thresh = torch.quantile(in_vals.float(), 1.0 - mask_keep_frac)
                m_i = ((A_bar_128 >= thresh) & (b_128 > 0.5)).to(dtype=self.dtype).view(1, 1, 128, 128)
            else:
                m_i = b_128.to(dtype=self.dtype).view(1, 1, 128, 128)

            refined_masks_128.append(m_i)
            per_box_latents.append({k: v * m_i for k, v in stored_z.items()})
            per_box_attn_Vi.append(stored_A_Vi)

        # 2. Композиция латентов (LatentCompose) и перенос внимания (AttnTransfer)
        compose_order = sorted(
            range(len(box_meta)),
            key=lambda i: refined_masks_128[i].sum().item(),
            reverse=True,
        )
        z_comp = z_T.clone()

        for step_i, t in enumerate(timesteps):
            if step_i < compose_until_step and box_meta:
                for idx in compose_order:
                    z_comp = torch.where(refined_masks_128[idx] > 0.5, per_box_latents[idx][step_i], z_comp)

                if step_i < g_steps:
                    z_var = z_comp.detach().requires_grad_(True)
                    self.attn_store.clear()
                    self.attn_store.record = True
                    _ = self.pipe.unet(
                        self.pipe.scheduler.scale_model_input(z_var, t),
                        t,
                        encoder_hidden_states=comp_gpu["pe"],
                        added_cond_kwargs={"text_embeds": comp_gpu["ppe"], "time_ids": comp_gpu["time_ids"]},
                        return_dict=False,
                    )
                    A_comp = self.attn_store.get_average_map()[0]
                    total_e = torch.zeros((), dtype=torch.float32, device=self.device)
                    for idx, meta in enumerate(box_meta):
                        e_box = compute_box_energy(
                            A_comp,
                            meta["V_prime"],
                            meta["b_mask_32"],
                            omega=lmd_omega,
                            topk_ratio=topk_ratio,
                        )
                        A_tgt = per_box_attn_Vi[idx][step_i].to(self.device)
                        k_len = min(len(meta["V_prime"]), A_tgt.shape[1])
                        e_xfer = lmd_lam * (A_comp[:, meta["V_prime"][:k_len]] - A_tgt[:, :k_len]).abs().sum(dim=-1).mean()
                        total_e = total_e + e_box + e_xfer
                    grad = torch.autograd.grad(total_e, z_var)[0]
                    if torch.isfinite(grad).all():
                        z_comp = (z_var - lmd_eta * grad.to(z_var.dtype)).detach()
                    self.attn_store.clear()
                    self.attn_store.record = False

            z_comp, _ = self._denoise_step(
                z_comp,
                t,
                comp_gpu,
                guidance_scale=guidance_scale,
                record_cond_attn=False,
            )

        del per_box_latents, per_box_attn_Vi, refined_masks_128, box_meta, comp_gpu, z_T
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

        return z_comp

    def decode_to_pil(self, latent) -> Image.Image:
        """Безопасное декодирование VAE в float32 (исключает NaN/черные изображения в SDXL)."""
        import torch

        self.load()
        self.pipe.vae.to(self.device, dtype=torch.float32)
        with torch.no_grad():
            img_t = self.pipe.vae.decode(
                latent.float() / self.pipe.vae.config.scaling_factor,
                return_dict=False,
            )[0]
            img = self.pipe.image_processor.postprocess(img_t, output_type="pil")[0]
        if self.device == "cuda":
            self.pipe.vae.to("cpu")
            torch.cuda.empty_cache()
        return img
