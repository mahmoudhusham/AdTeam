"""Tier 2 (future, §7): a local ComfyUI server for machines with a GPU."""

from __future__ import annotations

from pathlib import Path


class ComfyUIAdapter:
    def __init__(self, base_url: str = "http://127.0.0.1:8188"):
        self.base_url = base_url

    def still(self, prompt: str, out: Path) -> Path:
        raise NotImplementedError("TODO(future): ComfyUI workflow for stills on a local GPU")

    def clip(self, image: Path, prompt: str, seconds: int, out: Path) -> Path:
        raise NotImplementedError("TODO(future): ComfyUI image-to-video on a local GPU")
