"""Assembly (§7 step 4-5): timeline, Ken Burns, transitions, burned-in captions, music ducking,
end card, H.264 export with MoviePy and the FFmpeg binary from imageio-ffmpeg.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from adteam.video import frames as F
from adteam.video.tts import SR

SIZES = {
    "standard": {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080)},
    "draft": {"9:16": (720, 1280), "1:1": (720, 720), "16:9": (1280, 720)},
    "preview": {"9:16": (180, 320), "1:1": (180, 180), "16:9": (320, 180)},
}
PACE = {"fast": 0.85, "medium": 1.0, "slow": 1.15}
TRANSITION_S = 0.4
VOICE_LEAD_S = 0.15
END_CARD_S = 2.5
MIN_S, MAX_S = 15.0, 30.0
OVERSCAN = 1.12


@dataclass
class Media:
    kind: str  # photo | final | clip | sketch | motion
    path: Path | None = None


@dataclass
class Cue:
    start: float
    end: float
    text: str


@dataclass
class SceneTiming:
    index: int
    start: float
    duration: float
    transition: str
    voice_s: float
    headline: str
    voiceover: str
    cues: list[Cue] = field(default_factory=list)

    @property
    def end(self) -> float:
        return self.start + self.duration


@dataclass
class Timeline:
    scenes: list[SceneTiming]
    end_card_start: float
    total: float


def _norm(s: str) -> str:
    return re.sub(r"\W+", " ", (s or "").lower()).strip()


def chunk_words(text: str, max_words: int = 5) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    n = max(1, round(len(words) / max_words + 0.49))
    size = -(-len(words) // n)
    return [" ".join(words[i:i + size]) for i in range(0, len(words), size)]


def build_timeline(scenes: list[dict], voice_s: list[float], edl: dict | None = None) -> Timeline:
    """Scene lengths follow the storyboard (paced by the EDL) but never cut the voice short;
    the whole ad lands in 15-30 s including the end card."""
    dec = {d.get("scene_index"): d for d in (edl or {}).get("decisions", [])}
    want = []
    for i, s in enumerate(scenes):
        d = dec.get(i, {})
        base = float(s.get("duration_s") or 3) * PACE.get(d.get("pace", "medium"), 1.0)
        want.append(max(base, voice_s[i] + VOICE_LEAD_S + 0.3, 1.5))
    body = sum(want)
    lo, hi = MIN_S - END_CARD_S, MAX_S - END_CARD_S
    floor = [v + VOICE_LEAD_S + 0.3 if v else 1.5 for v in voice_s]
    if body < lo:
        want = [w * lo / body for w in want]
    elif body > hi:  # squeeze the slack above each scene's voice, never the voice itself
        slack = [w - f for w, f in zip(want, floor, strict=True)]
        cut = min(body - hi, sum(slack))
        want = [w - (cut * sl / sum(slack) if sum(slack) else 0) for w, sl in zip(want, slack, strict=True)]
    out, t = [], 0.0
    for i, s in enumerate(scenes):
        d = dec.get(i, {})
        tr = "cut" if i == 0 else d.get("transition") or s.get("transition") or "cut"
        st = SceneTiming(i, t, want[i], tr, voice_s[i], s.get("on_screen_text", ""), s.get("voiceover", ""))
        chunks = chunk_words(st.voiceover)
        if chunks:
            span0 = t + (VOICE_LEAD_S if voice_s[i] else 0.0)
            span = voice_s[i] if voice_s[i] else want[i]
            weights = np.array([len(c) + 2 for c in chunks], float)
            edges = span0 + np.concatenate([[0], np.cumsum(weights) / weights.sum()]) * span
            st.cues = [Cue(float(a), float(b), c) for a, b, c in zip(edges[:-1], edges[1:], chunks, strict=True)]
        out.append(st)
        t += want[i]
    return Timeline(out, t, t + END_CARD_S)


def write_vtt(tl: Timeline, path: Path) -> None:
    def ts(x: float) -> str:
        h, rem = divmod(x, 3600)
        m, s = divmod(rem, 60)
        return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"

    lines = ["WEBVTT", ""]
    for st in tl.scenes:
        for c in st.cues:
            lines += [f"{ts(c.start)} --> {ts(c.end)}", c.text, ""]
    path.write_text("\n".join(lines), encoding="utf-8")


# --- audio -------------------------------------------------------------------------------


def mix_audio(tl: Timeline, voices: list[np.ndarray | None], music: np.ndarray | None) -> np.ndarray | None:
    n = int(tl.total * SR) + 1
    voice = np.zeros(n, np.float32)
    for st, v in zip(tl.scenes, voices, strict=True):
        if v is None or not len(v):
            continue
        a = int((st.start + VOICE_LEAD_S) * SR)
        voice[a:a + len(v)] += v[: max(0, n - a)]
    has_voice = bool(np.any(voice))
    if music is None and not has_voice:
        return None
    out = voice.copy()
    if music is not None and len(music):
        bed = np.resize(music, n).astype(np.float32)
        # duck: 0.30 alone, 0.10 under speech, with ~0.2 s ramps
        active = (np.abs(voice) > 1e-4).astype(np.float32)
        k = int(0.2 * SR)
        active = np.convolve(active, np.ones(k) / k, mode="same") > 0.01
        gain = np.where(active, 0.10, 0.30).astype(np.float32)
        gain = np.convolve(gain, np.ones(k) / k, mode="same").astype(np.float32)
        fade = np.ones(n, np.float32)
        f = min(n, SR)
        fade[-f:] = np.linspace(1, 0, f)
        out += bed * gain * fade
    peak = float(np.max(np.abs(out))) or 1.0
    return (out * min(1.0, 0.95 / peak)).astype(np.float32)


def load_music(folder: Path | None) -> np.ndarray | None:
    if not folder or not folder.is_dir():
        return None
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".mp3", ".wav", ".ogg", ".m4a"))
    if not files:
        return None
    from moviepy import AudioFileClip

    clip = AudioFileClip(str(files[0]), fps=SR)
    try:
        arr = clip.to_soundarray(fps=SR)
    finally:
        clip.close()
    return (arr.mean(axis=1) if arr.ndim == 2 else arr).astype(np.float32)


# --- frames ------------------------------------------------------------------------------


class Renderer:
    """Frame function for one output size."""

    def __init__(self, size, tl: Timeline, media: list[Media], colours, end: Image.Image, *,
                 captions: bool = True):
        self.W, self.H = size
        self.tl = tl
        self.media = media
        unit = min(size)
        vertical = self.H > self.W
        big = (int(self.W * OVERSCAN), int(self.H * OVERSCAN))
        self.bgs, self.clips = [], []
        for i, m in enumerate(media):
            if m.kind == "clip" and m.path:
                from moviepy import VideoFileClip

                self.clips.append(VideoFileClip(str(m.path), audio=False))
                self.bgs.append(None)
                continue
            self.clips.append(None)
            if m.path and m.kind in ("photo", "final", "sketch"):
                self.bgs.append(F.photo_background(m.path, big))
            else:
                self.bgs.append(F.motion_background(big, colours, i))
        self.heads = [F.text_block(st.headline, int(unit * (0.085 if vertical else 0.075)), int(self.W * 0.86),
                                   max_lines=3) for st in tl.scenes]
        self.head_y = int(self.H * (0.16 if vertical else 0.10))
        cap_size = int(unit * (0.05 if vertical else 0.048))
        self.caps = []
        for st in tl.scenes:
            dup = _norm(st.headline) == _norm(st.voiceover)
            self.caps.append([(c, None if dup or not captions else
                               F.text_block(c.text, cap_size, int(self.W * 0.9), box=(0, 0, 0, 185),
                                            pad=max(4, cap_size // 3), max_lines=2)) for c in st.cues])
        self.cap_y = int(self.H * (0.78 if vertical else 0.84))
        self.end = end
        lab = F.text_block(F.SKETCH_LABEL, max(10, unit // 30), self.W, box=(200, 30, 30, 220),
                           pad=max(3, unit // 110))
        self.sketch_lab = lab
        self._last: dict[int, Image.Image] = {}

    def close(self) -> None:
        for c in self.clips:
            if c is not None:
                c.close()

    def _background(self, i: int, u: float) -> Image.Image:
        clip = self.clips[i]
        if clip is not None:
            fr = clip.get_frame(min(u * clip.duration, max(0, clip.duration - 0.05)))
            return F.cover(Image.fromarray(fr), (self.W, self.H))
        bg = self.bgs[i]
        bw, bh = bg.size
        tr = self.tl.scenes[i].transition
        zoom = 1.0 + (0.10 if tr == "zoom" else 0.06) * (u if i % 2 == 0 else 1 - u)
        cw, ch = bw / zoom, bh / zoom  # Ken Burns: crop a little less/more each frame
        dx = (bw - cw) * (0.5 + 0.35 * (u - 0.5) * (1 if i % 3 == 1 else -1 if i % 3 == 2 else 0))
        dy = (bh - ch) * 0.5
        return bg.resize((self.W, self.H), Image.BILINEAR, box=(dx, dy, dx + cw, dy + ch))

    def scene_frame(self, i: int, t: float) -> Image.Image:
        st = self.tl.scenes[i]
        u = min(1.0, max(0.0, (t - st.start) / st.duration))
        img = self._background(i, u)
        head = self.heads[i]
        if head is not None:
            img.paste(head, ((self.W - head.width) // 2, self.head_y), head)
        for c, layer in self.caps[i]:
            if layer is not None and c.start <= t < c.end + 0.05:
                img.paste(layer, ((self.W - layer.width) // 2, self.cap_y), layer)
                break
        if self.media[i].kind == "sketch" and self.sketch_lab is not None:
            lab = self.sketch_lab
            img.paste(lab, (self.W - lab.width - self.W // 40, self.H // 60), lab)
        return img

    def _last_frame(self, i: int) -> Image.Image:
        if i not in self._last:
            self._last[i] = self.scene_frame(i, self.tl.scenes[i].end - 1e-3)
        return self._last[i]

    def frame(self, t: float) -> np.ndarray:
        tl = self.tl
        if t >= tl.end_card_start:
            a = (t - tl.end_card_start) / TRANSITION_S
            if a < 1 and tl.scenes:
                return np.asarray(Image.blend(self._last_frame(len(tl.scenes) - 1), self.end, a))
            return np.asarray(self.end)
        i = next((k for k, st in enumerate(tl.scenes) if st.start <= t < st.end), len(tl.scenes) - 1)
        st = tl.scenes[i]
        img = self.scene_frame(i, t)
        a = (t - st.start) / TRANSITION_S
        if i > 0 and a < 1 and st.transition != "cut":
            prev = self._last_frame(i - 1)
            if st.transition == "slide":
                off = int(self.W * (1 - a))
                canvas = prev.copy()
                canvas.paste(prev.crop((self.W - off, 0, self.W, self.H)) if off else prev, (0, 0))
                canvas.paste(img.crop((0, 0, self.W - off, self.H)), (off, 0))
                img = canvas
            else:  # fade, zoom
                img = Image.blend(prev, img, a)
        return np.asarray(img)


def export(path: Path, size, tl: Timeline, media: list[Media], colours, end: Image.Image,
           audio: np.ndarray | None, *, fps: int, crf: int, captions: bool = True) -> Path:
    from moviepy import AudioArrayClip, VideoClip

    r = Renderer(size, tl, media, colours, end, captions=captions)
    try:
        clip = VideoClip(frame_function=r.frame, duration=tl.total)
        if audio is not None:
            clip = clip.with_audio(AudioArrayClip(np.stack([audio, audio], axis=1), fps=SR))
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.stem + ".tmp.mp4")
        clip.write_videofile(str(tmp), fps=fps, codec="libx264", audio_codec="aac", audio=audio is not None,
                             preset="veryfast", ffmpeg_params=["-crf", str(crf), "-pix_fmt", "yuv420p",
                                                               "-movflags", "+faststart"],
                             threads=4, logger=None)
        tmp.replace(path)
        thumb_t = min(tl.total - 0.1, (tl.scenes[0].start + tl.scenes[0].duration * 0.6) if tl.scenes else 0)
        Image.fromarray(r.frame(thumb_t)).save(path.with_suffix(".jpg"), quality=88)
    finally:
        r.close()
    return path
