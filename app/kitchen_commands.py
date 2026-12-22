"""Kitchen presentation shared with the Mini App. Handlers still authorize writes."""

from __future__ import annotations

import json
from pathlib import Path

_catalog = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
ACTIONS = _catalog["actions"]
LIMITS = _catalog["limits"]
CATEGORIES = _catalog["categories"]
COMMAND_NAMES = frozenset(name for name, spec in ACTIONS.items() if "kind" not in spec)


def available_actions(*, role: str | None, hosted: bool, capabilities: set[str]) -> list[str]:
    """Project the current membership and installed services onto the Kitchen menu."""
    audiences = {"any"}
    if role is None:
        if hosted:
            audiences.add("newcomer")
    else:
        audiences.add("active")
        if hosted:
            audiences.add("hosted")
            if role in {"member", "owner"}:
                audiences.add(role)
    return [
        name
        for name, spec in ACTIONS.items()
        if spec.get("audience", "active") in audiences
        and ("requires" not in spec or spec["requires"] in capabilities)
    ]
