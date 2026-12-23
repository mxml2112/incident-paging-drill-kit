"""Status update templates, filled from the incident record.

Rendering is strict on purpose. An update with a hole in it, or with a guess
at the cause while the incident is still open, does more harm than a late
update. So the renderer refuses, and says why, when:

* the template uses a placeholder the record does not fill;
* the stage is not 'resolved' and a speculation field (root cause, preventive
  actions) is present in the record or used by the template;
* the 'resolved' template is requested for an incident that is not resolved.

Working theories belong in the record's 'hypothesis' field, which no
template is allowed to use.
"""

from __future__ import annotations

import re
from pathlib import Path

from .common import InputError, fmt_time, parse_time

TEMPLATE_DIR = Path(__file__).parent / "templates"
STAGES = ("initial", "ongoing", "resolved")
AUDIENCES = ("customer", "internal")
SPECULATION_FIELDS = ("root_cause", "preventive_actions")
NEVER_RENDERED = ("hypothesis",)
PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


class RenderRefused(Exception):
    """The update must not be sent as it stands. 'reasons' says why."""

    def __init__(self, reasons):
        super().__init__("; ".join(reasons))
        self.reasons = list(reasons)


def load_template(stage: str, audience: str) -> str:
    if stage not in STAGES or audience not in AUDIENCES:
        raise InputError(f"stage must be one of {', '.join(STAGES)} and audience one of {', '.join(AUDIENCES)}")
    return (TEMPLATE_DIR / f"{audience}_{stage}.md").read_text(encoding="utf-8")


def context(record) -> dict:
    """Placeholder values: the record's non-empty scalar fields plus derived ones."""
    values = {}
    for key, value in record.items():
        if isinstance(value, bool) or value is None or isinstance(value, (dict, list)):
            continue
        text = str(value).strip()
        if text:
            values[key] = text
    for key in list(values):
        if key.endswith("_at"):
            try:
                values[f"{key}_text"] = fmt_time(parse_time(values[key]))
            except ValueError:
                pass  # left undefined, so a template that needs it is refused
    if "declared_severity" in values:
        values["severity"] = values["declared_severity"]
    return values


def render(record, stage: str, audience: str = "customer", template: str | None = None) -> str:
    """Fill the template for a stage, or raise RenderRefused with every reason."""
    if not isinstance(record, dict):
        raise InputError("incident record must be a JSON object")
    if template is None:
        template = load_template(stage, audience)
    elif stage not in STAGES:
        raise InputError(f"stage must be one of {', '.join(STAGES)}")
    values = context(record)
    used = list(dict.fromkeys(PLACEHOLDER.findall(template)))
    resolved = values.get("status", "").lower() == "resolved"
    reasons = []

    if stage == "resolved":
        if not resolved:
            reasons.append(
                f"the 'resolved' update was requested but the record status is '{values.get('status', 'not set')}'"
            )
    else:
        for field in SPECULATION_FIELDS:
            if field in used:
                reasons.append(f"the template uses '{field}', which may only appear in a 'resolved' update")
            if field in values and not resolved:
                reasons.append(
                    f"the record carries '{field}' while the incident is not resolved; "
                    "a cause stated before resolution is speculation. Move it to 'hypothesis' or resolve the incident"
                )
    for field in NEVER_RENDERED:
        if field in used:
            reasons.append(f"the template uses '{field}', which is never sent to anyone")
    unknown = [name for name in used if name not in values and name not in NEVER_RENDERED]
    if unknown:
        reasons.append("the record has no value for: " + ", ".join(unknown))
    if reasons:
        raise RenderRefused(reasons)
    return PLACEHOLDER.sub(lambda match: values[match.group(1)], template).rstrip() + "\n"
