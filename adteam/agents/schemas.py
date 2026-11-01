"""Pydantic schemas for every agent output.

Kept deliberately compact: small local models produce valid JSON far more
reliably for short, flat schemas. Every output has a ``rationale`` paragraph
that the report shows.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Platform = Literal["meta", "tiktok", "youtube", "linkedin", "google_search", "x", "snapchat"]


class _Out(BaseModel):
    rationale: str = Field(description="One paragraph explaining the main choices.")


# --- Account Director -------------------------------------------------------


class KPI(BaseModel):
    name: str
    target: str
    why: str


class Brief(_Out):
    objective: str
    audience_summary: str
    key_message: str
    kpis: list[KPI] = Field(min_length=1, max_length=6)
    constraints: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(min_length=1)
    budget_notes: str
    timeline: str
    assumptions: list[str] = Field(
        default_factory=list, description="Anything filled in because the input was missing."
    )
    open_questions: list[str] = Field(default_factory=list)


# --- Planner (researcher + product_marketing) --------------------------------


class Segment(BaseModel):
    name: str
    description: str
    size_hint: str = Field(description="Rough size, e.g. 'large', 'niche', or a sourced number.")
    motivations: list[str] = Field(min_length=1, max_length=5)
    barriers: list[str] = Field(min_length=1, max_length=5)
    best_channels: list[str] = Field(min_length=1, max_length=4)


class Research(_Out):
    market_summary: str
    audience_insights: list[str] = Field(min_length=2, max_length=6)
    competitor_notes: list[str] = Field(default_factory=list, max_length=6)
    trends: list[str] = Field(default_factory=list, max_length=5)
    segments: list[Segment] = Field(min_length=1, max_length=4)
    sources_note: str = Field(
        description="Where this comes from. Say plainly if it is general knowledge, not web research."
    )


class ProofPoint(BaseModel):
    claim: str
    source: str = Field(description="Where it comes from in the product input, or '[NEEDS SOURCE]'.")


class Objection(BaseModel):
    objection: str
    response: str


class Messaging(_Out):
    positioning: str
    value_props: list[str] = Field(min_length=2, max_length=5)
    proof_points: list[ProofPoint] = Field(default_factory=list, max_length=6)
    objections: list[Objection] = Field(default_factory=list, max_length=5)
    tagline_options: list[str] = Field(min_length=1, max_length=5)


# --- Strategist ---------------------------------------------------------------


class FunnelStage(BaseModel):
    stage: Literal["awareness", "consideration", "conversion", "loyalty"]
    objective: str
    kpi: str


def _fraction(v):
    """Small models often write 70 or '70%' for 0.7. Accept both."""
    if isinstance(v, str):
        v = v.strip().rstrip("%").strip()
        v = float(v) if v else 0.0
    if isinstance(v, int | float) and 1 < v <= 100:
        return v / 100
    return v


class BudgetSlice(BaseModel):
    bucket: Literal["proven", "emerging", "experimental"]
    share: float = Field(ge=0, le=1, description="A fraction, e.g. 0.7 for 70%.")
    what: str

    _share = field_validator("share", mode="before")(_fraction)


class Strategy(_Out):
    insight: str = Field(description="One sharp, true human insight.")
    creative_platform: str = Field(description="The big idea in one line.")
    target_segment: str
    funnel: list[FunnelStage] = Field(min_length=1, max_length=4)
    kpi_tree: list[str] = Field(min_length=1, max_length=8)
    budget_logic: list[BudgetSlice] = Field(min_length=3, max_length=3)
    learnings_applied: list[str] = Field(default_factory=list)
    learnings_rejected: list[str] = Field(default_factory=list)


# --- Creative Director --------------------------------------------------------


class Concept(BaseModel):
    title: str
    idea: str
    key_visual: str
    sample_headline: str
    tone: str
    why_it_works: str


class Concepts(_Out):
    concepts: list[Concept] = Field(min_length=1, max_length=4)
    chosen_index: int = Field(ge=0, description="Index of the recommended concept.")
    choice_reason: str
    learnings_applied: list[str] = Field(default_factory=list)
    learnings_rejected: list[str] = Field(default_factory=list)


# --- Copywriter ---------------------------------------------------------------


class AdVariant(BaseModel):
    hook: str
    headline: str
    primary_text: str
    cta: str


class PlatformCopy(_Out):
    platform: Platform
    format: str = Field(description="e.g. 'feed image', 'vertical video', 'carousel'.")
    variants: list[AdVariant] = Field(min_length=1, max_length=6)
    video_script: str = Field(default="", description="Short script if the format is video.")
    hashtags: list[str] = Field(default_factory=list, max_length=8)


# --- Media Planner ------------------------------------------------------------


class MediaLine(BaseModel):
    platform: Platform
    placement: str
    objective: Literal["awareness", "consideration", "conversion", "launch"]
    budget_share: float = Field(ge=0, le=1, description="A fraction, e.g. 0.5 for 50%.")
    bucket: Literal["proven", "emerging", "experimental"]
    targeting: str
    frequency_cap_per_week: int = Field(ge=1, le=20)
    reason: str

    _share = field_validator("budget_share", mode="before")(_fraction)


class MediaPlan(_Out):
    lines: list[MediaLine] = Field(min_length=1, max_length=8)
    flighting: str
    test_matrix: list[str] = Field(default_factory=list, max_length=6)


# --- Analyst ------------------------------------------------------------------


class PlaybookEdit(BaseModel):
    role: str = Field(description="Role id whose playbook should change, e.g. 'copywriter'.")
    plain: str = Field(description="One plain sentence: 'The Copywriter will open fitness ads with a question'.")
    rule: str = Field(description="The rule to add, one short imperative line.")
    reason: str = ""


class Analysis(_Out):
    headline: str = Field(description="One-sentence summary of the likely result, with ranges.")
    what_works: list[str] = Field(min_length=1, max_length=5)
    risks: list[str] = Field(min_length=1, max_length=5)
    next_steps: list[str] = Field(min_length=1, max_length=5)
    hypotheses: list[str] = Field(
        default_factory=list, description="Lessons to test. Simulated results never validate."
    )
    playbook_proposals: list[PlaybookEdit] = Field(
        default_factory=list, max_length=2,
        description="Optional edits to a role playbook. Leave empty unless a lesson clearly calls for one.",
    )


# --- Critic -------------------------------------------------------------------


class RubricScore(BaseModel):
    criterion: Literal["insight_truth", "distinctiveness", "scroll_stopping", "brand_fit", "feasibility"]
    score: int = Field(ge=1, le=5)
    fix: str = Field(default="", description="A specific fix when the score is below 4.")


class Critique(_Out):
    """The Critic's review of the strategy."""

    scores: list[RubricScore] = Field(min_length=3, max_length=5)
    verdict: Literal["pass", "revise"]
    summary: str

    def passes(self) -> bool:
        s = [x.score for x in self.scores]
        return min(s) >= 3 and sum(s) / len(s) >= 3.5


class ConceptNote(BaseModel):
    concept_index: int = Field(ge=0)
    strengths: str
    concerns: str
    score: int = Field(ge=1, le=5, description="Overall 1-5.")


class ConceptCritique(_Out):
    notes: list[ConceptNote] = Field(min_length=1, max_length=4)


# --- Copywriter extras / Social -------------------------------------------------


class LandingEmail(_Out):
    landing_headline: str
    landing_subhead: str
    landing_bullets: list[str] = Field(min_length=2, max_length=4)
    landing_cta: str
    email_subject: str
    email_preview: str
    email_body: str


class SocialPost(BaseModel):
    day: int = Field(ge=1, description="Day of the flight, 1 = first day.")
    platform: Platform
    format: str
    idea: str
    caption: str


class SocialCalendar(_Out):
    posts: list[SocialPost] = Field(min_length=2, max_length=14)


# --- Art Director / Video producer ----------------------------------------------


class Scene(BaseModel):
    voiceover: str = Field(description="What the narrator says in this scene.")
    on_screen_text: str
    visual: str = Field(description="What we see. Generic people only, never a real person.")
    duration_s: float = Field(ge=1, le=10)
    transition: Literal["cut", "fade", "slide", "zoom"] = "cut"


class Storyboard(_Out):
    platform: Platform
    title: str
    visual_system: str = Field(description="Colours, type, photo style in one or two sentences.")
    scenes: list[Scene] = Field(min_length=3, max_length=8)
    end_card: str = Field(description="Logo end card text with the CTA.")
    image_prompts: list[str] = Field(default_factory=list, max_length=4,
                                     description="Prompts for still images. No real people.")


class EditDecision(BaseModel):
    scene_index: int = Field(ge=0)
    pace: Literal["slow", "medium", "fast"]
    transition: Literal["cut", "fade", "slide", "zoom"]
    note: str


class EditDecisionList(_Out):
    """full17 only: the Video Producer's edit plan for the renderer (P6)."""

    music_cue: str
    decisions: list[EditDecision] = Field(min_length=1, max_length=8)


# --- Marketing ops (full17 LLM variant) ------------------------------------------


class TrackingSpec(_Out):
    campaign_name: str = Field(description="Short lowercase name with dashes, e.g. 'glowbrew-launch-2026'.")
    utm_source_by_platform: dict[str, str] = Field(default_factory=dict)
    utm_medium: str = "paid_social"
    naming_rule: str = Field(description="How ads and ad sets are named.")


# --- Partnerships & PR -----------------------------------------------------------


class Partner(BaseModel):
    name: str = Field(description="An archetype like 'Mid-tier home-coffee creator, 100K-500K, US'. "
                                   "Only a real name if it is verified; otherwise an archetype.")
    kind: Literal["creator", "celebrity", "brand", "agency", "media"]
    tier: Literal["nano", "micro", "mid", "macro", "mega", "n/a"]
    audience: str
    fit_reason: str
    fee_range: str = Field(description="e.g. '500-1,500 USD per post (estimate)'.")
    vetting: list[str] = Field(min_length=2, max_length=5)
    outreach_draft: str = Field(description="A short outreach message draft. It is never sent.")


class Partners(_Out):
    partners: list[Partner] = Field(min_length=1, max_length=6)


class PRKit(_Out):
    story_angle: str
    headline: str
    press_release: str = Field(description="A short press release, 150-250 words.")
    media_targets: list[str] = Field(min_length=1, max_length=6, description="Types of outlets.")
    talking_points: list[str] = Field(min_length=2, max_length=5)


# --- CD asset review --------------------------------------------------------------


class AssetNote(BaseModel):
    asset: str = Field(description="e.g. 'meta variant 1', 'tiktok storyboard'.")
    approved: bool
    note: str


class AssetReview(_Out):
    notes: list[AssetNote] = Field(min_length=1, max_length=12)
    revise_platforms: list[str] = Field(default_factory=list,
                                        description="Platforms whose copy must be rewritten.")


# --- Compliance (LLM judgement on top of the code checks) --------------------------


class ComplianceFlag(BaseModel):
    where: str
    issue: str
    severity: Literal["block", "warn"]
    fix: str


class ComplianceReview(_Out):
    flags: list[ComplianceFlag] = Field(default_factory=list, max_length=10)
    brand_voice_ok: bool
    summary: str


SCHEMAS: dict[str, type[BaseModel]] = {
    c.__name__: c
    for c in (
        Brief, Research, Messaging, Strategy, Concepts, PlatformCopy, MediaPlan, Analysis,
        Critique, ConceptCritique, LandingEmail, SocialCalendar, Storyboard, EditDecisionList,
        TrackingSpec, Partners, PRKit, AssetReview, ComplianceReview,
    )
}  # fmt: skip
