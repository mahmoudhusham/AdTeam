"""Private "Sketch" images: a small few-step diffusion model on this computer's CPU.

User-approved deviation from §0/§7 (BUILD_LOG Decisions, P6): early ideas never leave the
machine. Off by default, a one-time ~1.1 GB download, and every image is stamped
"SKETCH - NOT FINAL". The local LLM is unloaded first so both don't fight over RAM.
"""

from __future__ import annotations

import hashlib
import threading
from pathlib import Path

from PIL import Image

from adteam.config import Settings
from adteam.video.frames import stamp_sketch
from adteam.video.guard import check_prompt
from adteam.video.models import SKETCH

STEPS = 4
SIZE = (512, 768)  # portrait; cropped to fill for square / landscape
STYLE = ("advertising photo, clean composition, soft natural light, high detail, "
         "no text, no logos, no watermark")

_lock = threading.Lock()
_pipe = None


def available(settings: Settings) -> bool:
    from adteam.video.models import sketch_runtime_ok

    return settings.video.sketches and SKETCH.installed(settings) and sketch_runtime_ok()


def prompt_for(scene: dict, visual_system: str) -> str:
    return f"{scene.get('visual', '')}. {visual_system}. {STYLE}".strip(". ")


def _pipeline(settings: Settings):
    global _pipe
    if _pipe is None:
        import openvino_genai as ov_genai

        _pipe = ov_genai.Text2ImagePipeline(str(SKETCH.path(settings)), "CPU")
    return _pipe


def generate(settings: Settings, prompt: str, out: Path, allowed: set[str] | None = None,
             seed: int = 7) -> Path:
    """Render one sketch to ``out`` (stamped; cached by prompt) and return the unstamped copy.

    Raises GuardrailError on real people before the model is touched."""
    check_prompt(prompt, allowed)
    key = hashlib.sha1(f"{prompt}|{seed}|{STEPS}".encode()).hexdigest()[:10]
    out = out.with_name(f"{out.stem}_{key}.png")
    raw = out.parent / "_raw" / out.name  # unstamped copy for the video, which stamps every frame
    if out.exists() and raw.exists():
        return raw
    from adteam.system import unload_ollama

    unload_ollama(settings)
    with _lock:
        t = _pipeline(settings).generate(prompt, width=SIZE[0], height=SIZE[1],
                                         num_inference_steps=STEPS, rng_seed=seed)
    img = Image.fromarray(t.data[0])
    raw.parent.mkdir(parents=True, exist_ok=True)
    img.save(raw)
    stamp_sketch(img).save(out)  # the file people may download is always marked
    return raw


def unload() -> None:
    global _pipe
    with _lock:
        _pipe = None
