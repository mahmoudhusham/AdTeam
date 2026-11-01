"""App settings, data folders, model tiers and speed presets.

Settings come from (highest priority first): environment variables prefixed
``ADTEAM_``, the user's ``settings.json`` in the app data folder (written by the
GUI), then the defaults below.
"""

from __future__ import annotations

import json
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import ClassVar, Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, JsonConfigSettingsSource, SettingsConfigDict

Provider = Literal["ollama", "anthropic", "openai_compatible", "fake"]
Tier = Literal["strategic", "worker", "embed"]
PresetName = Literal["speed", "balanced", "quality"]
TeamPresetName = Literal["lean11", "full17", "custom"]


def _default_app_data() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "AdTeam"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "adteam"


def _default_campaigns() -> Path:
    if sys.platform == "win32":
        return _windows_documents() / "AdTeam"
    return Path.home() / "Documents" / "AdTeam"


def _windows_documents() -> Path:
    """The real Documents folder (it may be redirected, e.g. to OneDrive)."""
    try:
        import ctypes
        from ctypes import wintypes

        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        # CSIDL_PERSONAL = 5, SHGFP_TYPE_CURRENT = 0
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    except Exception:  # pragma: no cover - non-Windows or API failure
        pass
    return Path.home() / "Documents"


class TierModel(BaseModel):
    provider: Provider = "ollama"
    model: str = ""
    base_url: str | None = None  # for openai_compatible, or a non-default Ollama host


class Preset(BaseModel):
    """CPU-friendly fan-out knobs. Every number of LLM calls is set here."""

    label: str
    description: str
    strategic_model: str
    worker_model: str
    num_ctx: int
    max_review_rounds: int
    n_concepts: int
    copy_platforms: int
    copy_variants: int
    personas: int
    social_posts: int
    partners: int
    mc_draws: int
    parallel: bool
    ranker_rounds: int = 1  # judge each pair this many times (2 = both orders)


PRESETS: dict[str, Preset] = {
    "speed": Preset(
        label="Speed",
        description="Fastest. Smaller AI model, fewer ideas and variants.",
        strategic_model="qwen3.5:2b",
        worker_model="qwen3.5:2b",
        num_ctx=6144,
        max_review_rounds=1,
        n_concepts=2,
        copy_platforms=2,
        copy_variants=2,
        personas=4,
        social_posts=4,
        partners=2,
        mc_draws=2000,
        parallel=False,
    ),
    "balanced": Preset(
        label="Balanced",
        description="Better judgement where it matters: the bigger model plans and reviews, the smaller one writes.",
        strategic_model="qwen3.5:4b",
        worker_model="qwen3.5:2b",
        num_ctx=8192,
        max_review_rounds=1,
        n_concepts=3,
        copy_platforms=2,
        copy_variants=2,
        personas=8,
        social_posts=6,
        partners=3,
        mc_draws=2000,
        parallel=False,
    ),
    "quality": Preset(
        label="Quality",
        description="Best results, slowest. More ideas, variants and review rounds.",
        strategic_model="qwen3.5:4b",
        worker_model="qwen3.5:4b",
        num_ctx=12288,
        max_review_rounds=2,
        n_concepts=3,
        copy_platforms=3,
        copy_variants=4,
        personas=12,
        social_posts=10,
        partners=5,
        mc_draws=4000,
        parallel=True,
        ranker_rounds=2,
    ),
}

EMBED_MODEL = "nomic-embed-text"

VideoFormat = Literal["9:16", "1:1", "16:9"]


class VideoSettings(BaseModel):
    """Tier 0 local video (§7). 'standard' = 1080p, 'draft' = 720p, 'preview' = tiny (tests)."""

    render: bool = True
    quality: Literal["standard", "draft", "preview"] = "standard"
    formats: list[VideoFormat] = Field(default_factory=lambda: ["9:16", "1:1", "16:9"])
    fps: int = 30
    crf: int = 23
    voice: bool = True  # local Kokoro voiceover when the voice model is installed
    sketches: bool = False  # private local "Sketch" images (P6, user-approved two-tier deviation)
    cloud_voice: bool = False  # paid cloud voiceover (OpenAI-compatible /audio/speech), behind the cap
    music_dir: Path | None = None  # royalty-free music bed folder; default <appdata>/music


class CloudMedia(BaseModel):
    """Tier 1 cloud images/clips (§7), off by default and behind max_spend_usd.

    Prices are per generated image / per second of clip, in USD, as listed by the provider.
    Keep them here (or in settings.json), never in code; check them before raising the cap.
    """

    provider: Literal["fal"] = "fal"
    still_model: str = "fal-ai/flux/schnell"
    still_usd: float = 0.003
    clip_model: str = "fal-ai/kling-video/v3/pro/image-to-video"
    clip_usd_per_s: float = 0.11
    clip_seconds: int = 5
    prices_checked: str = "2026-09 (fal pricing pages)"


class CloudPrices(BaseModel):
    """Paid AI prices used for the "costs money" confirmations. Config, not code; check before use."""

    llm_input_usd_per_mtok: float = 3.0
    llm_output_usd_per_mtok: float = 15.0
    tts_model: str = "tts-1"
    tts_voice: str = "alloy"
    tts_base_url: str = "https://api.openai.com/v1"
    tts_usd_per_mchar: float = 15.0
    prices_checked: str = "not verified - check your provider's pricing page"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ADTEAM_", env_nested_delimiter="__", extra="ignore")

    app_data_dir: Path = Field(default_factory=_default_app_data)
    campaigns_dir: Path = Field(default_factory=_default_campaigns)
    ollama_url: str = "http://127.0.0.1:11434"
    preset: PresetName = "balanced"
    # Per-tier overrides. Empty model means "use the preset's model".
    strategic: TierModel = Field(default_factory=TierModel)
    worker: TierModel = Field(default_factory=TierModel)
    embed: TierModel = Field(default_factory=lambda: TierModel(model=EMBED_MODEL))
    max_spend_usd: float = 0.0
    video: VideoSettings = Field(default_factory=VideoSettings)
    cloud_media: CloudMedia = Field(default_factory=CloudMedia)
    cloud_prices: CloudPrices = Field(default_factory=CloudPrices)
    # The team new campaigns use (Settings -> Team). Change it here or in settings.json:
    # {"team_preset": "full17"}. custom_team = {agent_id: {title, roles, tier}} for "custom".
    team_preset: TeamPresetName = "lean11"
    custom_team: dict | None = None
    notifications: bool = True  # Windows notification when a run finishes or needs you
    ollama_installer_url: str = "https://ollama.com/download/OllamaSetup.exe"
    ollama_installer_launch: bool = True  # tests turn this off
    temperature: float = 0.7
    team_file: Path | None = None  # defaults to the repo/bundle team.yaml
    learn_from_fake: bool = False  # tests only: let fake-LLM runs write to the learnings ledger

    # The GUI's settings.json sits *below* environment variables, merged field by field
    # (so ADTEAM_STRATEGIC__PROVIDER overrides only that key of a saved "strategic" block).
    json_settings_file: ClassVar[Path | None] = None

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings,
                                   dotenv_settings, file_secret_settings):
        sources = [init_settings, env_settings]
        if cls.json_settings_file is not None and cls.json_settings_file.exists():
            sources.append(JsonConfigSettingsSource(settings_cls, json_file=cls.json_settings_file))
        return tuple(sources)

    @property
    def db_path(self) -> Path:
        return self.app_data_dir / "adteam.db"

    @property
    def checkpoint_path(self) -> Path:
        return self.app_data_dir / "checkpoints.db"

    @property
    def logs_dir(self) -> Path:
        return self.app_data_dir / "logs"

    @property
    def models_dir(self) -> Path:
        return self.app_data_dir / "models"

    def preset_obj(self, name: str | None = None) -> Preset:
        return PRESETS[name or self.preset]

    def tier_model(self, tier: Tier, preset: str | None = None) -> TierModel:
        """Resolve a tier to a provider + model, falling back to the preset."""
        cfg: TierModel = getattr(self, tier)
        if cfg.model:
            return cfg
        p = self.preset_obj(preset)
        model = p.strategic_model if tier == "strategic" else p.worker_model
        return cfg.model_copy(update={"model": model})

    def ensure_dirs(self) -> None:
        for d in (self.app_data_dir, self.campaigns_dir, self.logs_dir):
            d.mkdir(parents=True, exist_ok=True)


def project_root() -> Path:
    """Folder holding team.yaml, playbooks/ and data/ (repo root, or the PyInstaller bundle)."""
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        return Path(bundle)
    return Path(__file__).resolve().parent.parent


def user_settings_file(app_data_dir: Path | None = None) -> Path:
    return (app_data_dir or _default_app_data()) / "settings.json"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    f = user_settings_file(
        Path(os.environ["ADTEAM_APP_DATA_DIR"]) if "ADTEAM_APP_DATA_DIR" in os.environ else None
    )
    try:
        valid = f.exists() and isinstance(json.loads(f.read_text(encoding="utf-8")), dict)
    except (OSError, json.JSONDecodeError):
        valid = False  # a corrupt settings file must never stop the app from opening
    Settings.json_settings_file = f if valid else None
    s = Settings()
    s.ensure_dirs()
    return s


def save_user_settings(updates: dict) -> Settings:
    s = get_settings()
    f = user_settings_file(s.app_data_dir)
    current: dict = {}
    if f.exists():
        try:
            current = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            current = {}
    current.update(updates)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(current, indent=2, default=str), encoding="utf-8")
    get_settings.cache_clear()
    return get_settings()
