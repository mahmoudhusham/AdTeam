"""Voiceover (§7 step 2), one clip per scene so timings are exact.

Engines, in order: Kokoro-82M (kokoro-onnx) -> Piper (VITS ONNX voices, run here with
onnxruntime; used for languages Kokoro has no voice for, e.g. Arabic, or if Kokoro fails) ->
the optional paid cloud voice (``adapters/cloud_tts.py``, off by default, behind the spending
cap). Both local engines phonemize with espeak-ng from the ``espeakng-loader`` wheel, so no
system install is needed on Windows. With no engine for the language, the video has captions
only and says so.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass

import numpy as np

from adteam.config import Settings
from adteam.video.models import PIPER, VOICE

SR = 24000
# language code -> (Kokoro voice, espeak language)
VOICES = {
    "en": ("af_heart", "en-us"), "en-us": ("af_heart", "en-us"), "en-gb": ("bf_emma", "en-gb"),
    "es": ("ef_dora", "es"), "fr": ("ff_siwis", "fr-fr"), "it": ("if_sara", "it"),
    "pt": ("pf_dora", "pt-br"), "hi": ("hf_alpha", "hi"),
}

_lock = threading.Lock()
_engine = None
_piper: dict[str, tuple] = {}


@dataclass
class Voiceover:
    audio: np.ndarray  # float32 mono at SR
    seconds: float


def voice_for(lang: str) -> tuple[str, str] | None:
    lang = (lang or "en").lower()
    return VOICES.get(lang) or VOICES.get(lang.split("-")[0])


def _base(lang: str) -> str:
    return (lang or "en").lower().split("-")[0]


def piper_ready(settings: Settings, lang: str) -> bool:
    p = PIPER.get(_base(lang))
    return p is not None and p.installed(settings)


def engine_for(settings: Settings, lang: str) -> str | None:
    """'kokoro', 'piper', 'cloud' or None (captions only)."""
    if not settings.video.voice:
        return None
    if VOICE.installed(settings) and voice_for(lang) is not None:
        return "kokoro"
    if piper_ready(settings, lang):
        return "piper"
    from adteam.video.adapters import cloud_tts

    if cloud_tts.usable(settings):
        return "cloud"
    return None


def has_any_voice(lang: str) -> bool:
    """Is there some local voice for this language (installed or not)?"""
    return voice_for(lang) is not None or _base(lang) in PIPER


def available(settings: Settings, lang: str) -> bool:
    return engine_for(settings, lang) is not None


def _kokoro(settings: Settings):
    global _engine
    with _lock:
        if _engine is None:
            from kokoro_onnx import Kokoro

            d = VOICE.path(settings)
            _engine = Kokoro(str(d / "kokoro-v1.0.int8.onnx"), str(d / "voices-v1.0.bin"))
        return _engine


def _resample(samples, sr: int) -> np.ndarray:
    samples = np.asarray(samples, np.float32).reshape(-1)
    if sr != SR:
        idx = np.linspace(0, len(samples) - 1, int(len(samples) * SR / sr))
        samples = np.interp(idx, np.arange(len(samples)), samples).astype(np.float32)
    return samples


def synth(settings: Settings, text: str, lang: str, speed: float = 1.0,
          engine: str | None = None) -> Voiceover:
    text = text.strip()
    if not text:
        return Voiceover(np.zeros(0, np.float32), 0.0)
    engine = engine or engine_for(settings, lang) or "kokoro"
    if engine == "kokoro":
        try:
            voice, elang = voice_for(lang) or VOICES["en"]
            samples, sr = _kokoro(settings).create(text, voice=voice, speed=speed, lang=elang)
        except Exception:
            if not piper_ready(settings, lang):
                raise
            engine = "piper"  # §7: fall back to Piper
    if engine == "piper":
        samples, sr = _piper_synth(settings, text, lang, speed)
    elif engine == "cloud":
        from adteam.video.adapters import cloud_tts

        samples, sr = cloud_tts.synth(settings, text, speed)
    samples = _resample(samples, sr)
    return Voiceover(samples, len(samples) / SR)


# --- Piper -------------------------------------------------------------------------------


def _piper_voice(settings: Settings, lang: str) -> tuple:
    import onnxruntime as ort

    pack = PIPER[_base(lang)]
    with _lock:
        if pack.key not in _piper:
            d = pack.path(settings)
            cfg = json.loads((d / pack.files[1][0]).read_text(encoding="utf-8"))
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 2
            sess = ort.InferenceSession(str(d / pack.files[0][0]), opts,
                                        providers=["CPUExecutionProvider"])
            _piper[pack.key] = (sess, cfg)
        return _piper[pack.key]


def piper_ids(phonemes: str, id_map: dict[str, list[int]]) -> list[int]:
    """Piper's phoneme -> id rule: BOS, PAD, then each phoneme followed by PAD, then EOS."""
    pad = list(id_map.get("_", [0]))
    ids = list(id_map.get("^", [1])) + pad
    for ph in phonemes:
        if ph in id_map:
            ids += list(id_map[ph]) + pad
    return ids + list(id_map.get("$", [2]))


def _phonemize(text: str, espeak_voice: str) -> str:
    import espeakng_loader
    import phonemizer
    from kokoro_onnx.tokenizer import _espeak_lock
    from phonemizer.backend.espeak.wrapper import EspeakWrapper

    with _espeak_lock:  # espeak-ng is process-global; Kokoro uses the same lock
        EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
        EspeakWrapper.set_library(espeakng_loader.get_library_path())
        return phonemizer.phonemize(text, language=espeak_voice, backend="espeak",
                                    preserve_punctuation=True, with_stress=True,
                                    language_switch="remove-flags", njobs=1).strip()


def _piper_synth(settings: Settings, text: str, lang: str, speed: float) -> tuple[np.ndarray, int]:
    sess, cfg = _piper_voice(settings, lang)
    inf = cfg.get("inference") or {}
    ids = piper_ids(_phonemize(text, (cfg.get("espeak") or {}).get("voice", "en-us")),
                    cfg["phoneme_id_map"])
    feeds = {
        "input": np.array([ids], dtype=np.int64),
        "input_lengths": np.array([len(ids)], dtype=np.int64),
        "scales": np.array([inf.get("noise_scale", 0.667), inf.get("length_scale", 1.0) / speed,
                            inf.get("noise_w", 0.8)], dtype=np.float32),
    }
    if int(cfg.get("num_speakers", 1)) > 1:
        feeds["sid"] = np.array([0], dtype=np.int64)
    audio = sess.run(None, feeds)[0]
    return np.asarray(audio, np.float32).reshape(-1), int(cfg["audio"]["sample_rate"])


def unload() -> None:
    global _engine
    with _lock:
        _engine = None
        _piper.clear()
