"""Validated structured output with retries (§3).

Validate with Pydantic. On failure, retry with the validation error in the
prompt (up to 2 times), then fail loudly: save the raw output and raise an
error with a plain-language message for the GUI.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, TypeVar, get_args, get_origin

from pydantic import BaseModel, ValidationError

from adteam.llm.base import LLM, TokenCallback

T = TypeVar("T", bound=BaseModel)
MAX_RETRIES = 2


class AgentOutputError(RuntimeError):
    """An agent could not produce valid output. ``plain`` is safe to show in the GUI."""

    def __init__(self, agent: str, plain: str, raw_path: Path | None, detail: str):
        super().__init__(f"{agent}: {detail}")
        self.agent = agent
        self.plain = plain
        self.raw_path = raw_path


def extract_json(text: str) -> Any:
    """Parse the first JSON object in ``text`` (tolerates code fences and chatter)."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    if start < 0:
        raise ValueError("No JSON object found in the reply.")
    depth = 0
    in_str = esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start : i + 1])
    raise ValueError("The JSON object in the reply is incomplete (it was probably cut off).")


def schema_hint(schema: type[BaseModel]) -> str:
    """A compact, human-readable outline of the schema. Cheaper than the JSON schema."""
    return _model_outline(schema, indent=0)


def _model_outline(model: type[BaseModel], indent: int) -> str:
    pad = "  " * indent
    lines = ["{"]
    for name, f in model.model_fields.items():
        lines.append(f"{pad}  {json.dumps(name)}: {_type_outline(f.annotation, indent + 1)},"
                     + (f"  // {f.description}" if f.description else ""))
    lines.append(pad + "}")
    return "\n".join(lines)


def _type_outline(tp: Any, indent: int) -> str:
    origin = get_origin(tp)
    args = get_args(tp)
    if isinstance(tp, type) and issubclass(tp, BaseModel):
        return _model_outline(tp, indent)
    if origin is list:
        return "[" + _type_outline(args[0], indent) + ", ...]"
    if origin is not None and str(origin).endswith("Literal"):
        return " | ".join(json.dumps(a) for a in args)
    if args and type(None) in args:
        inner = [a for a in args if a is not type(None)]
        return _type_outline(inner[0], indent) + " | null"
    return {str: "string", int: "integer", float: "number", bool: "boolean"}.get(tp, "any")


def structured_call[T: BaseModel](
    llm: LLM,
    schema: type[T],
    *,
    system: str,
    user: str,
    agent: str,
    context: dict | None = None,
    on_token: TokenCallback | None = None,
    raw_dir: Path | None = None,
) -> T:
    prompt = (
        f"{user}\n\nReply with ONLY one JSON object, no other text, in this shape:\n"
        f"{schema_hint(schema)}"
    )
    json_schema = schema.model_json_schema()
    last_err = ""
    raw = ""
    for attempt in range(MAX_RETRIES + 1):
        raw = llm.generate(
            system=system,
            user=prompt,
            json_schema=json_schema,
            schema_name=schema.__name__,
            context={**(context or {}), "attempt": attempt},
            on_token=on_token,
        )
        try:
            return schema.model_validate(extract_json(raw))
        except (ValueError, ValidationError) as e:
            last_err = str(e)
            if attempt < MAX_RETRIES:
                llm.usage.retries += 1
                prompt = (
                    f"{user}\n\nYour previous reply was not valid. Problem:\n{last_err[:1500]}\n\n"
                    f"Reply again with ONLY one corrected JSON object in this shape:\n"
                    f"{schema_hint(schema)}"
                )
    raw_path = None
    if raw_dir is not None:
        raw_dir.mkdir(parents=True, exist_ok=True)
        raw_path = raw_dir / f"{agent}_{schema.__name__}_{int(time.time())}.txt"
        raw_path.write_text(f"ERROR:\n{last_err}\n\nRAW OUTPUT:\n{raw}", encoding="utf-8")
    raise AgentOutputError(
        agent,
        plain=(
            f"The {agent.replace('_', ' ').title()} couldn't produce a usable answer after "
            f"{MAX_RETRIES + 1} tries. Try again, or switch to the Quality preset or a "
            f"stronger AI model in Settings."
        ),
        raw_path=raw_path,
        detail=last_err,
    )
