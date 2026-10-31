"""The product input (§1). Stored as product.yaml; the GUI wizard writes the same shape."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field


class Money(BaseModel):
    amount: float = 0
    currency: str = "USD"


class Market(BaseModel):
    country: str = ""
    cities: list[str] = Field(default_factory=list)


class Flight(BaseModel):
    start: str = ""
    end: str = ""


class Assets(BaseModel):
    logo: str = ""
    product_images: list[str] = Field(default_factory=list)
    product_videos: list[str] = Field(default_factory=list)


Objective = Literal["awareness", "consideration", "conversion", "launch"]


class Product(BaseModel):
    name: str = ""
    one_liner: str = ""
    description: str = ""
    category: str = ""
    price: Money | None = None
    target_markets: list[Market] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=lambda: ["en"])
    objective: Objective = "launch"
    budget: Money = Field(default_factory=Money)
    flight: Flight = Field(default_factory=Flight)
    brand_voice: str = ""
    must_say: list[str] = Field(default_factory=list)
    must_not_say: list[str] = Field(default_factory=list)
    competitors: list[str] = Field(default_factory=list)
    landing_url: str = ""
    assets: Assets = Field(default_factory=Assets)
    constraints: list[str] = Field(default_factory=list)
    who_buys: str = ""  # optional free text from the wizard ("Who buys this?")
    regulated: bool = False

    def missing_fields(self) -> list[str]:
        """Fields the Account Director must ask about or assume."""
        missing = []
        for f in ("name", "one_liner", "description", "category", "brand_voice"):
            if not getattr(self, f).strip():
                missing.append(f)
        if not self.target_markets or not any(m.country for m in self.target_markets):
            missing.append("target_markets")
        if self.budget.amount <= 0:
            missing.append("budget")
        if not (self.flight.start and self.flight.end):
            missing.append("flight")
        return missing

    def digest(self) -> str:
        """A compact text summary for prompts."""
        markets = ", ".join(
            m.country + (f" ({', '.join(m.cities)})" if m.cities else "") for m in self.target_markets
        )
        parts = [
            f"Product: {self.name} - {self.one_liner}",
            f"Category: {self.category}",
            f"Description: {self.description}",
            f"Price: {self.price.amount} {self.price.currency}" if self.price else "Price: not given",
            f"Markets: {markets or 'not given'}; languages: {', '.join(self.languages)}",
            f"Objective: {self.objective}",
            f"Budget: {self.budget.amount:g} {self.budget.currency}; flight {self.flight.start} to {self.flight.end}",
            f"Brand voice: {self.brand_voice or 'not given'}",
        ]
        if self.who_buys:
            parts.append(f"Who buys it (owner's view): {self.who_buys}")
        if self.must_say:
            parts.append("Must say: " + "; ".join(self.must_say))
        if self.must_not_say:
            parts.append("Must NOT say: " + "; ".join(self.must_not_say))
        if self.competitors:
            parts.append("Competitors: " + ", ".join(self.competitors))
        if self.constraints:
            parts.append("Constraints: " + "; ".join(self.constraints))
        return "\n".join(parts)


def load_product(path: str | Path) -> Product:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return Product.model_validate(data)


def dump_product(product: Product, path: str | Path) -> None:
    Path(path).write_text(
        yaml.safe_dump(product.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
