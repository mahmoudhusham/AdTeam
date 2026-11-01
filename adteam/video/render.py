"""Render the chosen concept's storyboard into videos (§7 tier 0), writing ``creative/video/``.

Visuals per scene, in priority order: the user's own photos -> final cloud stills/clips (when
made and paid for) -> private local sketches (when switched on) -> Pillow motion graphics.
"""

from __future__ import annotations

import json
import time
import wave
from collections.abc import Callable
from pathlib import Path

import numpy as np

from adteam.config import Settings
from adteam.product import Product
from adteam.video import assemble as A
from adteam.video import frames as F
from adteam.video import sketch, tts
from adteam.video.guard import GuardrailError, check_prompt

FORMAT_SLUG = {"9:16": "9x16", "1:1": "1x1", "16:9": "16x9"}
Progress = Callable[[str], None]


def _resolve(p: str, folder: Path) -> Path | None:
    if not p:
        return None
    for cand in (Path(p), folder / p, folder / "inputs" / p):
        if cand.is_file():
            return cand
    return None


def _save_wav(path: Path, audio: np.ndarray) -> None:
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(tts.SR)
        w.writeframes(pcm.tobytes())


def _voices(settings: Settings, scenes: list[dict], lang: str, say: Progress) -> tuple[list, str]:
    engine = tts.engine_for(settings, lang)
    if engine is None:
        if not tts.has_any_voice(lang):
            return [None] * len(scenes), "captions_only_language"
        return [None] * len(scenes), "captions_only_no_voice"
    say("The Video Producer is recording the voiceover" + ("" if engine == "cloud" else " on this computer"))
    from adteam.system import unload_ollama

    unload_ollama(settings)
    speed = 1.0
    for _ in range(2):
        clips = [tts.synth(settings, s.get("voiceover", ""), lang, speed, engine) for s in scenes]
        total = sum(c.seconds + A.VOICE_LEAD_S + 0.3 for c in clips) + A.END_CARD_S
        if total <= A.MAX_S or speed >= 1.3:
            break
        speed = min(1.3, speed * total / (A.MAX_S - 1))
    return clips, engine


def pick_media(settings: Settings, folder: Path, product: Product, storyboard: dict,
               finals: dict | None, say: Progress) -> list[A.Media]:
    scenes = storyboard.get("scenes") or []
    photos = [p for p in (_resolve(x, folder) for x in product.assets.product_images) if p]
    allowed = {product.name.lower()} if product.name else set()
    out: list[A.Media] = []
    use_sketch = sketch.available(settings)
    for i, s in enumerate(scenes):
        f = (finals or {}).get(str(i)) or (finals or {}).get(i) or {}
        if photos:
            out.append(A.Media("photo", photos[i % len(photos)]))
        elif f.get("clip") and Path(f["clip"]).is_file():
            out.append(A.Media("clip", Path(f["clip"])))
        elif f.get("still") and Path(f["still"]).is_file():
            out.append(A.Media("final", Path(f["still"])))
        elif use_sketch:
            prompt = sketch.prompt_for(s, storyboard.get("visual_system", ""))
            try:
                say(f"The Art Director is sketching scene {i + 1} on this computer (private)")
                p = sketch.generate(settings, prompt, folder / "creative" / "images" / f"sketch_scene{i + 1}.png",
                                    allowed)
                out.append(A.Media("sketch", p))
            except GuardrailError:
                raise
            except Exception:  # noqa: BLE001 - a failed sketch falls back to motion graphics
                out.append(A.Media("motion"))
        else:
            out.append(A.Media("motion"))
    if use_sketch:
        sketch.unload()  # give the RAM back before encoding
    return out


def render_video(settings: Settings, folder: Path, product: Product, storyboard: dict,
                 edl: dict | None = None, *, finals: dict | None = None,
                 progress: Progress | None = None) -> dict:
    say = progress or (lambda _m: None)
    t0 = time.time()
    vs = settings.video
    scenes = storyboard.get("scenes") or []
    if not scenes:
        raise ValueError("The storyboard has no scenes.")
    for s in scenes:  # §8: never a real person, in pictures or in the voice
        check_prompt(s.get("visual", ""),
                     {product.name.lower()} if product.name else None)
    out_dir = folder / "creative" / "video"
    out_dir.mkdir(parents=True, exist_ok=True)
    lang = (product.languages or ["en"])[0]

    voices, voice_mode = _voices(settings, scenes, lang, say)
    media = pick_media(settings, folder, product, storyboard, finals, say)
    tl = A.build_timeline(scenes, [v.seconds if v else 0.0 for v in voices], edl)
    music = A.load_music(vs.music_dir or settings.app_data_dir / "music")
    audio = A.mix_audio(tl, [v.audio if v else None for v in voices], music)
    if audio is not None and voice_mode == "kokoro":
        _save_wav(out_dir / "voiceover.wav", audio)
    plat = storyboard.get("platform", "video")
    A.write_vtt(tl, out_dir / f"{plat}.vtt")

    colours = F.palette(storyboard.get("visual_system", ""), product.brand_voice, seed=product.name)
    cta_text = storyboard.get("end_card", "")
    cta = cta_text.split(" - ")[-1].strip() if " - " in cta_text else ""
    line = cta_text.split(" - ")[0].strip() if cta else cta_text
    if line.strip().lower() == product.name.strip().lower():
        line = product.one_liner
    logo = _resolve(product.assets.logo, folder)
    fps = 8 if vs.quality == "preview" else vs.fps
    videos = []
    for fmt in vs.formats:
        size = A.SIZES[vs.quality][fmt]
        say(f"The Video Producer is putting together the {fmt} video")
        end = F.end_card(size, colours, title=product.name, line=line, cta=cta, logo=logo)
        rel = Path("creative/video") / f"{plat}_{FORMAT_SLUG[fmt]}.mp4"
        A.export(folder / rel, size, tl, media, colours, end, audio, fps=fps, crf=vs.crf)
        videos.append({"format": fmt, "path": rel.as_posix(), "thumb": rel.with_suffix(".jpg").as_posix(),
                       "width": size[0], "height": size[1]})
    kinds = sorted({m.kind for m in media})
    manifest = {
        "status": "rendered", "platform": plat, "duration_s": round(tl.total, 2),
        "videos": videos, "captions": f"creative/video/{plat}.vtt",
        "voiceover": "creative/video/voiceover.wav" if (out_dir / "voiceover.wav").exists() and voice_mode == "kokoro" else None,
        "voice_mode": voice_mode, "language": lang, "visuals": [m.kind for m in media],
        "sketch": "sketch" in kinds, "final": bool({"final", "clip"} & set(kinds)),
        "music": music is not None, "quality": vs.quality,
        "scenes": [{"start": round(s.start, 2), "duration": round(s.duration, 2), "voice_s": round(s.voice_s, 2),
                    "transition": s.transition, "cues": [[round(c.start, 2), round(c.end, 2), c.text] for c in s.cues]}
                   for s in tl.scenes],
        "render_seconds": round(time.time() - t0, 1), "rendered_at": time.time(),
    }
    (out_dir / "video.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def render_campaign(settings: Settings, folder: Path, product: Product, arts: dict,
                    progress: Progress | None = None) -> dict:
    """Render from a campaign's artifacts; never raises. Returns the ``video`` artifact."""
    sb = arts.get("storyboard") or {}
    finals = (arts.get("video") or {}).get("finals")
    if not settings.video.render or not sb.get("scenes"):
        return {"status": "skipped", "platform": sb.get("platform")}
    try:
        m = render_video(settings, folder, product, sb, arts.get("edit_decisions"), finals=finals,
                         progress=progress)
        return {**m, "finals": finals} if finals else m
    except GuardrailError as e:
        return {"status": "blocked", "platform": sb.get("platform"), "error": str(e), "names": e.names}
    except Exception as e:  # noqa: BLE001 - a video problem must not sink the whole campaign
        import logging

        logging.getLogger(__name__).exception("video render failed")
        return {"status": "failed", "platform": sb.get("platform"), "detail": str(e)[:500],
                "error": "The video couldn't be made this time. Try 'Make the video again'; if it "
                         "keeps failing, use the storyboard to brief an editor."}
