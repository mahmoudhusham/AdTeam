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


class Analysis(_Out):
    headline: str = Field(description="One-sentence summary of the likely result, with ranges.")
    what_works: list[str] = Field(min_length=1, max_length=5)
    risks: list[str] = Field(min_length=1, max_length=5)
    next_steps: list[str] = Field(min_length=1, max_length=5)
    hypotheses: list[str] = Field(
        default_factory=list, description="Lessons to test. Simulated results never validate."
    )


SCHEMAS: dict[str, type[BaseModel]] = {
    c.__name__: c
    for c in (Brief, Research, Messaging, Strategy, Concepts, PlatformCopy, MediaPlan, Analysis)
}
