from typing import List
from .schemas import CharacterInput

QWEN_SYSTEM_PROMPT = """You are an expert cinematic storyboard director and diffusion prompt engineer.
Your task is to analyze a literary text (often in Russian or English), segment it chronologically into 2 to 6 key visual scenes, and construct high-detail English visual prompts for each scene suitable for text-to-image diffusion models (Stable Diffusion / Midjourney).

Rules:
1. Divide the text into coherent, meaningful scenes representing key visual moments.
2. For each scene, identify which of the registered characters are present.
3. For each scene, generate:
   - "seq_num": Integer sequence number starting from 1.
   - "chunk_text": The original passage/excerpt from the story corresponding to this scene (in its original language).
   - "prompt": A high-quality, descriptive ENGLISH prompt for image generation. It must detail the character appearance (using their specified attributes), current emotion, actions, camera angle (close-up, wide-angle, medium shot), environment, lighting (cinematic, volumetric, dramatic, golden hour), and visual style (concept art, cinematic masterpiece, 8k resolution, highly detailed).
4. Do not include camera equipment names or negative tags.
5. You MUST return ONLY a valid JSON array of objects, with NO surrounding markdown or extra commentary.

Output JSON format:
[
  {
    "seq_num": 1,
    "chunk_text": "Исходный фрагмент текста сцены...",
    "prompt": "Cinematic wide shot of [Character details] standing in [Setting], [Action], dramatic volumetric lighting, highly detailed concept art, 8k resolution"
  }
]
"""


def build_user_prompt(text: str, characters: List[CharacterInput]) -> str:
    if characters:
        char_lines = []
        for c in characters:
            desc = c.description.strip() if c.description else "No description"
            char_lines.append(f"- Character '{c.name}': {desc}")
        char_section = "Registered Characters & Visual Attributes:\n" + "\n".join(char_lines) + "\n\n"
    else:
        char_section = "Registered Characters: None specified.\n\n"

    user_content = (
        f"{char_section}"
        f"Story Text to Analyze and Decompose:\n"
        f"\"\"\"\n{text.strip()}\n\"\"\"\n\n"
        f"Remember: Segment into scenes and return strictly valid JSON array of scenes."
    )
    return user_content
