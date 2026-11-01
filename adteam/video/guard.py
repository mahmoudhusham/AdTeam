"""§8 guardrail for anything we turn into a picture, clip or voice: no real people."""

from __future__ import annotations

import re

from adteam.compliance.rules import KNOWN_PEOPLE, PERSON_HINTS

NEGATION = re.compile(r"\b(no|not|never|non|without)\b", re.I)


class GuardrailError(ValueError):
    """A prompt asks for a real, identifiable person. Never generated, locally or in the cloud."""

    def __init__(self, names: list[str]):
        self.names = names
        super().__init__(
            "This picture would show a real person (" + ", ".join(names) + "). AdTeam never makes "
            "images, video or voices of real people. Change the scene to a generic person.")


def check_prompt(prompt: str, allowed: set[str] | None = None) -> None:
    """Storyboards are already scrubbed (rules.scrub_storyboard); this is the last gate."""
    low = prompt.lower()
    names = [n for n in KNOWN_PEOPLE if n in low and n not in (allowed or set())]
    for m in PERSON_HINTS.finditer(prompt):  # "no real or famous person" is fine
        if not NEGATION.search(prompt[max(0, m.start() - 25):m.start()]):
            names.append(m.group(0))
    if names:
        raise GuardrailError(sorted(set(names)))
