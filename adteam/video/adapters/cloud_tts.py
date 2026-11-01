"""Optional paid cloud voiceover (§7): an OpenAI-compatible ``/audio/speech`` endpoint.

Off by default. Used only when Settings -> Video "Cloud voice" is on (that switch shows the cost
first), an ``OPENAI_API_KEY`` is saved, and the spending cap has room. Sends only the voiceover
text. Every call re-checks the cap and is written to the spend ledger.
"""

from __future__ import annotations

import io
import os
import wave

import httpx
import numpy as np

from adteam.config import Settings
from adteam.video import spend

TYPICAL_AD_CHARS = 450  # a 15-30 s script, for the cost shown in Settings


def cost_usd(settings: Settings, chars: int) -> float:
    return chars * settings.cloud_prices.tts_usd_per_mchar / 1e6


def usable(settings: Settings) -> bool:
    return (settings.video.cloud_voice and bool(os.environ.get("OPENAI_API_KEY"))
            and spend.left(settings) >= cost_usd(settings, TYPICAL_AD_CHARS))


def synth(settings: Settings, text: str, speed: float = 1.0,
          client: httpx.Client | None = None) -> tuple[np.ndarray, int]:
    cp = settings.cloud_prices
    usd = cost_usd(settings, len(text))
    spend.check(settings, usd)
    own = client is None
    client = client or httpx.Client(timeout=120)
    try:
        r = client.post(f"{cp.tts_base_url.rstrip('/')}/audio/speech",
                        headers={"Authorization": f"Bearer {os.environ.get('OPENAI_API_KEY', '')}"},
                        json={"model": cp.tts_model, "voice": cp.tts_voice, "input": text,
                              "response_format": "wav", "speed": speed})
        r.raise_for_status()
    finally:
        if own:
            client.close()
    spend.record(settings, usd, f"cloud voice ({len(text)} characters)")
    with wave.open(io.BytesIO(r.content)) as w:
        sr, n, width = w.getframerate(), w.getnframes(), w.getsampwidth()
        pcm = np.frombuffer(w.readframes(n), dtype="<i2" if width == 2 else np.uint8)
        ch = w.getnchannels()
    audio = pcm.astype(np.float32) / (32768.0 if width == 2 else 128.0)
    if ch > 1:
        audio = audio.reshape(-1, ch).mean(axis=1)
    return audio, sr
