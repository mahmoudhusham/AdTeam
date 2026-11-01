"""Optional local media models: the Kokoro voice and the private Sketch image model.

Both are one-time downloads into ``<appdata>/models``. Nothing here is needed for a run:
without the voice the video has captions only; without the sketch model scenes use
motion-graphic frames.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx

from adteam.config import Settings

KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
SKETCH_URL = "https://huggingface.co/OpenVINO/LCM_Dreamshaper_v7-int8-ov/resolve/main/"


@dataclass(frozen=True)
class ModelPack:
    key: str
    folder: str
    base_url: str
    files: tuple[tuple[str, int], ...]  # (relative path, size in bytes; 0 = small/unknown)
    licence: str
    what: str

    @property
    def size(self) -> int:
        return sum(s for _, s in self.files)

    def path(self, settings: Settings) -> Path:
        return settings.models_dir / self.folder

    def installed(self, settings: Settings) -> bool:
        d = self.path(settings)
        return all((d / f).is_file() and (not s or (d / f).stat().st_size == s) for f, s in self.files)


VOICE = ModelPack(
    "voice", "kokoro", KOKORO_URL,
    (("kokoro-v1.0.int8.onnx", 92361271), ("voices-v1.0.bin", 28214398)),
    "Apache-2.0", "Local voiceover (Kokoro-82M)",
)

_SK = ["model_index.json", "scheduler/scheduler_config.json", "feature_extractor/preprocessor_config.json",
       "text_encoder/config.json", "text_encoder/openvino_model.xml", "tokenizer/merges.txt",
       "tokenizer/openvino_detokenizer.bin", "tokenizer/openvino_detokenizer.xml",
       "tokenizer/openvino_tokenizer.bin", "tokenizer/openvino_tokenizer.xml",
       "tokenizer/special_tokens_map.json", "tokenizer/tokenizer_config.json", "tokenizer/vocab.json",
       "unet/config.json", "unet/openvino_model.xml", "vae_decoder/config.json",
       "vae_decoder/openvino_model.xml", "vae_encoder/config.json", "vae_encoder/openvino_model.xml"]
SKETCH = ModelPack(
    "sketch", "sketch/lcm-dreamshaper-v7-int8", SKETCH_URL,
    tuple((f, 0) for f in _SK) + (
        ("text_encoder/openvino_model.bin", 123822579), ("unet/openvino_model.bin", 861891688),
        ("vae_decoder/openvino_model.bin", 49647853), ("vae_encoder/openvino_model.bin", 34282956)),
    "CreativeML OpenRAIL-M (Dreamshaper v7, LCM, OpenVINO int8)",
    "Private sketch images (LCM Dreamshaper v7, runs on this computer)",
)
PIPER_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
# Piper fallback voices (§7): languages Kokoro has no voice for, plus English if Kokoro fails.
# language -> (voice path in the piper-voices repo, .onnx size in bytes). Licences vary per
# voice: each voice's MODEL_CARD in that repo has its own.
PIPER_VOICES: dict[str, tuple[str, int]] = {
    "ar": ("ar/ar_JO/kareem/low/ar_JO-kareem-low", 63201294),
    "de": ("de/de_DE/eva_k/x_low/de_DE-eva_k-x_low", 20628813),
    "ru": ("ru/ru_RU/irina/medium/ru_RU-irina-medium", 63201294),
    "tr": ("tr/tr_TR/dfki/medium/tr_TR-dfki-medium", 63201294),
    "pl": ("pl/pl_PL/gosia/medium/pl_PL-gosia-medium", 63201294),
    "uk": ("uk/uk_UA/lada/x_low/uk_UA-lada-x_low", 20628813),
    "zh": ("zh/zh_CN/huayan/x_low/zh_CN-huayan-x_low", 20628813),
    "fa": ("fa/fa_IR/amir/medium/fa_IR-amir-medium", 63531379),
    "sv": ("sv/sv_SE/nst/medium/sv_SE-nst-medium", 63104526),
    "vi": ("vi/vi_VN/vais1000/medium/vi_VN-vais1000-medium", 63201294),
    "en": ("en/en_US/lessac/low/en_US-lessac-low", 63201294),
}


def _piper_pack(lang: str, rel: str, size: int) -> ModelPack:
    folder, name = rel.rsplit("/", 1)
    return ModelPack(f"piper-{lang}", f"piper/{name}", f"{PIPER_URL}{folder}/",
                     ((f"{name}.onnx", size), (f"{name}.onnx.json", 0)),
                     "See the voice's MODEL_CARD (rhasspy/piper-voices)",
                     f"Fallback voice ({lang}, Piper)")


PIPER = {lang: _piper_pack(lang, rel, size) for lang, (rel, size) in PIPER_VOICES.items()}
PACKS = {p.key: p for p in (VOICE, SKETCH, *PIPER.values())}


def status(settings: Settings) -> dict:
    def one(p: ModelPack) -> dict:
        return {"installed": p.installed(settings), "size_mb": round(p.size / 1e6),
                "licence": p.licence, "what": p.what}

    out: dict = {p.key: one(p) for p in (VOICE, SKETCH)}
    out["sketch"]["runtime"] = sketch_runtime_ok()
    out["piper"] = {lang: {**one(p), "key": p.key} for lang, p in PIPER.items()}
    return out


def sketch_runtime_ok() -> bool:
    try:
        import openvino_genai  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


def download(settings: Settings, key: str, client: httpx.Client | None = None) -> Iterator[dict]:
    """Download a pack file by file, resuming ``.part`` files. Yields progress dicts."""
    pack = PACKS[key]
    root = pack.path(settings)
    total = pack.size or 1
    done = 0
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(60, read=300))
    try:
        for rel, size in pack.files:
            dest = root / rel
            if dest.is_file() and (not size or dest.stat().st_size == size):
                done += size
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            part = dest.with_name(dest.name + ".part")
            have = part.stat().st_size if part.exists() else 0
            headers = {"Range": f"bytes={have}-"} if have else {}
            with client.stream("GET", pack.base_url + rel, headers=headers) as r:
                if r.status_code == 200:
                    have = 0  # server ignored the range: start over
                elif r.status_code != 206:
                    r.raise_for_status()
                with part.open("ab" if have else "wb") as fh:
                    got = have
                    for chunk in r.iter_bytes(1 << 20):
                        fh.write(chunk)
                        got += len(chunk)
                        yield {"status": "downloading", "file": rel,
                               "completed": done + got, "total": total}
            if size and part.stat().st_size != size:
                raise OSError(f"{rel}: size mismatch")
            part.replace(dest)
            done += size
        yield {"status": "success", "completed": total, "total": total, "done": True}
    finally:
        if own:
            client.close()
