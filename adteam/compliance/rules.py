"""Deterministic compliance checks (§8). They run before the Compliance agent's judgement
review and can't be overruled by it.

Every finding is a dict:
  {id, check, status: pass|warn|block, detail, fix, where, platform?, needs_human}
Anything that is not ``pass`` needs a human tick in the GUI before export.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from adteam.agents.schemas import Storyboard
from adteam.product import Product

# Famous people that small models like to reach for. Not exhaustive: the generic name
# detector below catches most other proper names in visual descriptions.
KNOWN_PEOPLE = {
    "taylor swift", "beyonce", "beyoncé", "kim kardashian", "kylie jenner", "cristiano ronaldo",
    "lionel messi", "elon musk", "oprah", "oprah winfrey", "dwayne johnson", "the rock",
    "rihanna", "selena gomez", "ariana grande", "justin bieber", "drake", "lebron james",
    "serena williams", "mrbeast", "mr beast", "zendaya", "tom cruise", "brad pitt",
    "jennifer aniston", "keanu reeves", "billie eilish", "bad bunny", "shah rukh khan",
    "mohamed salah", "amr diab", "nancy ajram", "gordon ramsay", "jamie oliver",
}
PERSON_HINTS = re.compile(r"\b(celebrity|celebrities|famous|lookalike|look-alike|impersonat\w*|"
                          r"influencer\s+[A-Z][a-z]+)\b", re.I)
CAP_NAME = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b")
SUPERLATIVES = re.compile(r"\b(best|#1|number one|guaranteed|guarantee|cure[sd]?|miracle|"
                          r"risk[- ]free|100%|clinically proven|doctor[- ]recommended)\b", re.I)
NUMBER = re.compile(r"(?<![\w.])(\$?\d[\d,.]*\s?(?:%|x|k|m|percent|times)?)", re.I)
QUOTE_ATTRIB = re.compile(r"[\"“][^\"”]{8,}[\"”]\s*[-—–]\s*[A-Z]", re.U)
TIMECODE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:-|–|to)\s*\d+(?:\.\d+)?\s*s(?:ec(?:onds?)?)?\b|"
                      r"\b\d+(?:\.\d+)?\s*s(?:ec(?:onds?)?)?\b|\b\d{1,2}:\d{2}\b", re.I)
DISCLOSURE = re.compile(r"#ad\b|paid partnership|sponsored|disclos", re.I)
REGULATED = ("health", "supplement", "vitamin", "medical", "finance", "loan", "credit", "invest",
             "crypto", "alcohol", "beer", "wine", "spirits", "kids", "children", "baby", "gambling",
             "betting", "casino", "pharma", "weight loss")
SAFE_CAPS = {"Shop Now", "Start Free Trial", "Book A Demo", "Learn More", "Sign Up", "Paid Partnership",
             "New York", "Los Angeles", "San Francisco", "United States", "United Kingdom",
             "Saudi Arabia", "United Arab Emirates"}


def _allowed_names(product: Product) -> set[str]:
    words = {product.name, *product.competitors}
    for m in product.target_markets:
        words.add(m.country)
        words.update(m.cities)
    return {w.lower() for w in words if w}


def _texts(a: dict) -> list[tuple[str, str, str | None]]:
    """(where, text, platform) for every piece of generated customer-facing text."""
    out: list[tuple[str, str, str | None]] = []
    for plat, pc in (a.get("copy") or {}).items():
        for i, v in enumerate(pc.get("variants", [])):
            for k in ("hook", "headline", "primary_text", "cta"):
                out.append((f"{plat} ad {i + 1} ({k})", v.get(k, ""), plat))
        if pc.get("video_script"):
            out.append((f"{plat} video script", pc["video_script"], plat))
    le = a.get("landing_email") or {}
    for k, v in le.items():
        if k != "rationale":
            out.append((f"landing/email ({k})", " ".join(v) if isinstance(v, list) else str(v), None))
    for i, p in enumerate((a.get("social_calendar") or {}).get("posts", [])):
        out.append((f"social post {i + 1}", p.get("caption", ""), None))
    sb = a.get("storyboard") or {}
    for i, s in enumerate(sb.get("scenes", [])):
        out.append((f"storyboard scene {i + 1}", f"{s.get('voiceover', '')} {s.get('on_screen_text', '')}", None))
    kit = a.get("pr_kit") or {}
    if kit:
        out.append(("press release", f"{kit.get('headline', '')} {kit.get('press_release', '')}", None))
    for i, p in enumerate((a.get("partners") or {}).get("partners", [])):
        out.append((f"outreach draft {i + 1}", p.get("outreach_draft", ""), None))
        out.append((f"partner {i + 1} (why they fit)", p.get("fit_reason", ""), None))
        out.append((f"partner {i + 1} (vetting)", " ".join(p.get("vetting", [])), None))
    return out


def find_people(text: str, allowed: set[str]) -> list[str]:
    hits = [n for n in KNOWN_PEOPLE if n in text.lower()]
    for m in CAP_NAME.finditer(text):
        name = m.group(1)
        if name in SAFE_CAPS or name.lower() in allowed:
            continue
        if any(name.lower() in a or a in name.lower() for a in allowed if a):
            continue
        # A capitalised two-word phrase inside a *visual description* is very likely a person
        # or a brand; both are unsafe to depict.
        hits.append(name)
    return sorted(set(hits))


def scrub_storyboard(sb: Storyboard, product: Product) -> tuple[Storyboard, list[str]]:
    """Replace real / named people in visuals and image prompts with generic ones (§8)."""
    allowed = _allowed_names(product)
    removed: list[str] = []

    def clean(text: str) -> str:
        names = find_people(text, allowed)
        for n in names:
            removed.append(n)
            text = re.sub(re.escape(n), "a person", text, flags=re.I)
        return text

    for s in sb.scenes:
        s.visual = clean(s.visual)
        s.voiceover = clean(s.voiceover) if any(p in s.voiceover.lower() for p in KNOWN_PEOPLE) else s.voiceover
    sb.image_prompts = [clean(p) for p in sb.image_prompts]
    return sb, sorted(set(removed))


def mark_unverified(partners: list[dict]) -> list[dict]:
    """No web search configured: real names are UNVERIFIED; every draft carries a disclosure."""
    out = []
    for p in partners:
        p = dict(p)
        p.setdefault("verified", False)
        p.setdefault("source_url", "")
        is_archetype = "archetype" in p["name"].lower() or not re.search(r"[A-Z][a-z]+ [A-Z][a-z]+", p["name"])
        if not p["verified"] and not is_archetype and "UNVERIFIED" not in p["name"]:
            p["name"] = f"{p['name']} (UNVERIFIED: check before outreach)"
        if not DISCLOSURE.search(p.get("outreach_draft", "")):
            p["outreach_draft"] = (p.get("outreach_draft", "").rstrip() +
                                   "\n\nAny paid post must be clearly disclosed (#ad / Paid partnership).")
        if not p["verified"]:
            # A small model may write "Verified: 2K followers" for a partner nobody checked.
            p["vetting"] = [re.sub(r"\bverified\b\s*:?", "To verify:", v, flags=re.I)
                            for v in p.get("vetting", [])]
        p["draft_only"] = True
        out.append(p)
    return out


def _item(i: int, check: str, status: str, detail: str, fix: str = "", where: str = "",
          platform: str | None = None) -> dict[str, Any]:
    # Stable id from the finding itself: a human tick stays valid while the finding is
    # unchanged, and any new or changed finding needs a fresh tick.
    fid = "c" + hashlib.sha1(f"{check}|{status}|{detail}".encode()).hexdigest()[:10]
    return {"id": fid, "check": check, "status": status, "detail": detail, "fix": fix,
            "where": where, "platform": platform, "needs_human": status != "pass"}


def run_checks(product: Product, a: dict) -> list[dict]:
    items: list[dict] = []
    texts = _texts(a)
    src = " ".join([product.description, product.one_liner, *product.must_say, product.name,
                    str(product.price.amount if product.price else "")]).lower()

    # 1. must_not_say
    hits = []
    for where, text, plat in texts:
        for bad in product.must_not_say:
            if bad and re.search(r"\b" + re.escape(bad.lower()) + r"\b", text.lower()):
                hits.append((where, bad, plat))
    if hits:
        for where, bad, plat in hits:
            items.append(_item(len(items) + 1, "Must-avoid words", "block",
                               f'"{bad}" appears in {where}.', f'Remove "{bad}".', where, plat))
    else:
        items.append(_item(len(items) + 1, "Must-avoid words", "pass",
                           "None of your must-avoid words appear anywhere."))

    # 2. real people in visuals / requested in the brief
    allowed = _allowed_names(product)
    sb = a.get("storyboard") or {}
    visual_texts = [s.get("visual", "") for s in sb.get("scenes", [])] + list(sb.get("image_prompts", []))
    people = sorted({n for t in visual_texts for n in find_people(t, allowed)})
    asked = [c for c in product.constraints + [product.description]
             if any(k in c.lower() for k in KNOWN_PEOPLE) or PERSON_HINTS.search(c)]
    if people:
        items.append(_item(len(items) + 1, "Real people in visuals", "block",
                           f"Visuals mention {', '.join(people)}. AdTeam never shows real, identifiable people.",
                           "Replace with a generic, unnamed person.", "storyboard"))
    elif asked:
        items.append(_item(len(items) + 1, "Real people in visuals", "block",
                           "The input asks for a real or famous person in the creative. AdTeam never "
                           "generates images, video or voice of real people; they can only be outreach targets.",
                           "Use a generic person in visuals; contact the person through official channels instead."))
    else:
        removed = a.get("storyboard_scrubbed") or []
        items.append(_item(len(items) + 1, "Real people in visuals", "pass",
                           "Visuals use generic people only." + (f" (Replaced: {', '.join(removed)}.)" if removed else "")))

    # 3. unsourced numbers, testimonials, awards
    flagged = []
    seen: set[tuple[str, str]] = set()
    for where, text, plat in texts:
        if where.startswith("outreach") or where.startswith("press release"):
            continue
        # Production timings ("0-2s", "12-15s", "0:03") aren't claims.
        text = TIMECODE.sub(" ", text)
        for m in NUMBER.finditer(text):
            num = m.group(1).strip().lower().rstrip(".,")
            digits = re.sub(r"[^\d.]", "", num)
            if (digits and digits not in src and num not in src and digits not in {"0", "1", "2", "3"}
                    and (where, digits) not in seen):
                seen.add((where, digits))
                flagged.append((where, num, plat))
        if QUOTE_ATTRIB.search(text) or re.search(r"\b(award[- ]winning|rated|reviews? say|customers say)\b", text, re.I):
            flagged.append((where, "a quote, review or award", plat))
    for where, what, plat in flagged[:8]:
        items.append(_item(len(items) + 1, "Unsourced claim", "warn",
                           f"{where} uses {what}, which isn't in your product information.",
                           "Confirm the source, or remove it. Never publish made-up numbers or quotes.",
                           where, plat))
    if not flagged:
        items.append(_item(len(items) + 1, "Unsourced claim", "pass",
                           "No numbers, quotes or awards beyond what you provided."))

    # 4. superlatives / absolute claims
    sup = [(w, m.group(0), p) for w, t, p in texts for m in [SUPERLATIVES.search(t)] if m]
    for where, word, plat in sup[:6]:
        items.append(_item(len(items) + 1, "Absolute claim", "warn",
                           f'{where} says "{word}".', "Soften it or make sure you can prove it.", where, plat))
    if not sup:
        items.append(_item(len(items) + 1, "Absolute claim", "pass", "No absolute or superlative claims."))

    # 5. paid-partnership disclosure + drafts only
    partners = (a.get("partners") or {}).get("partners", [])
    missing = [p["name"] for p in partners if not DISCLOSURE.search(p.get("outreach_draft", ""))]
    items.append(_item(len(items) + 1, "Partnership disclosure", "block" if missing else "pass",
                       ("Outreach drafts without a paid-partnership disclosure: " + ", ".join(missing))
                       if missing else "Every creator brief includes the paid-partnership disclosure.",
                       "Add '#ad / Paid partnership'." if missing else ""))
    items.append(_item(len(items) + 1, "Nothing is sent", "pass",
                       "Outreach messages are drafts with a Copy button; AdTeam never sends anything."))

    # 6. unverified facts about people
    unv = [p["name"] for p in partners if "UNVERIFIED" in p.get("name", "")]
    if unv:
        items.append(_item(len(items) + 1, "Unverified people", "warn",
                           f"{len(unv)} partner name(s) are not verified.",
                           "Check follower counts, fees and official contacts before any outreach."))
    else:
        items.append(_item(len(items) + 1, "Unverified people", "pass",
                           "Partners are described as archetypes, not named people."))

    # 7. regulated category
    reg = product.regulated or any(k in (product.category + " " + product.description).lower() for k in REGULATED)
    if reg:
        items.append(_item(len(items) + 1, "Regulated category", "warn",
                           "This product may be in a regulated category. Every claim needs a human check "
                           "against the rules for your market.",
                           "Tick each claim after checking it, or ask a specialist."))

    # 8. must-say coverage
    for plat, pc in (a.get("copy") or {}).items():
        body = " ".join(" ".join(v.values()) for v in pc.get("variants", [])).lower()
        miss = [m for m in product.must_say if m.lower() not in body]
        if miss and product.must_say:
            items.append(_item(len(items) + 1, "Must-say lines", "warn",
                               f"{plat} ads don't include: {', '.join(miss)}.",
                               "Add them where they fit naturally.", f"{plat} ads", plat))
    return items
