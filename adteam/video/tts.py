"""Voiceover (§7 step 2): Kokoro-82M via kokoro-onnx, one clip per scene so timings are exact.

kokoro-onnx phonemizes with espeak-ng from the ``espeakng-loader`` wheel, so no system
install is needed on Windows. Languages Kokoro has no voice for (e.g. Arabic) get no
voiceover: the video is rendered with captions only and says so.
TODO(P7): Piper fallback voice and the optional cloud TTS adapter.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np

from adteam.config import Settings
from adteam.video.models import VOICE

SR = 24000
# language code -> (Kokoro voice, espeak language)
VOICES = {
    "en": ("af_heart", "en-us"), "en-us": ("af_heart", "en-us"), "en-gb": ("bf_emma", "en-gb"),
    "es": ("ef_dora", "es"), "fr": ("ff_siwis", "fr-fr"), "it": ("if_sara", "it"),
    "pt": ("pf_dora", "pt-br"), "hi": ("hf_alpha", "hi"),
}

_lock = threading.Lock()
_engine = None


@dataclass
class Voiceover:
    audio: np.ndarray  # float32 mono at SR
    seconds: float


def voice_for(lang: str) -> tuple[str, str] | None:
    lang = (lang or "en").lower()
    return VOICES.get(lang) or VOICES.get(lang.split("-")[0])


def available(settings: Settings, lang: str) -> bool:
    return settings.video.voice and VOICE.installed(settings) and voice_for(lang) is not None


def _kokoro(settings: Settings):
    global _engine
    with _lock:
        if _engine is None:
            from kokoro_onnx import Kokoro

            d = VOICE.path(settings)
            _engine = Kokoro(str(d / "kokoro-v1.0.int8.onnx"), str(d / "voices-v1.0.bin"))
        return _engine


def synth(settings: Settings, text: str, lang: str, speed: float = 1.0) -> Voiceover:
    voice, elang = voice_for(lang) or VOICES["en"]
    text = text.strip()
    if not text:
        return Voiceover(np.zeros(0, np.float32), 0.0)
    samples, sr = _kokoro(settings).create(text, voice=voice, speed=speed, lang=elang)
    samples = np.asarray(samples, np.float32)
    if sr != SR:  # Kokoro is 24 kHz; resample defensively if that ever changes
        idx = np.linspace(0, len(samples) - 1, int(len(samples) * SR / sr))
        samples = np.interp(idx, np.arange(len(samples)), samples).astype(np.float32)
    return Voiceover(samples, len(samples) / SR)


def unload() -> None:
    global _engine
    with _lock:
        _engine = None
