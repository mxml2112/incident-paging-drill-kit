"""Render a small document model as plain text or Markdown.

Every command builds a list of blocks once and both formats are derived from
it, so the text and Markdown outputs cannot disagree. Block kinds:

    ("h1", text)  ("h2", text)  ("p", text)  ("pre", text)
    ("kv", [(key, value), ...])
    ("list", [text, ...])
    ("table", [header, ...], [[cell, ...], ...])
    ("findings", [Finding, ...])
"""

from __future__ import annotations


def _cell(value) -> str:
    return "" if value is None else str(value)


def to_text(doc) -> str:
    out: list[str] = []
    for block in doc:
        kind = block[0]
        if kind in ("h1", "h2"):
            out += [block[1], ("=" if kind == "h1" else "-") * len(block[1]), ""]
        elif kind == "p":
            out += [block[1], ""]
        elif kind == "pre":
            out += ["    " + line for line in block[1].splitlines()] + [""]
        elif kind == "kv":
            width = max(len(key) for key, _ in block[1]) + 1
            out += [f"{key + ':':<{width}} {_cell(value)}" for key, value in block[1]] + [""]
        elif kind == "list":
            out += [f"- {item}" for item in block[1]] + [""]
        elif kind == "table":
            headers = [_cell(h) for h in block[1]]
            rows = [[_cell(c) for c in row] for row in block[2]]
            widths = [max(len(r[i]) for r in [headers] + rows) for i in range(len(headers))]
            for row in [headers, ["-" * w for w in widths]] + rows:
                out.append("  ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip())
            out.append("")
        elif kind == "findings":
            for finding in block[1]:
                where = f" ({finding.field})" if finding.field else ""
                out.append(f"[{finding.level.upper()}] {finding.code}{where}")
                out.append(f"    {finding.message}")
                if finding.hint:
                    out.append(f"    Fix: {finding.hint}")
                out.append("")
        else:  # pragma: no cover - programming error
            raise ValueError(f"unknown block kind {kind!r}")
    return "\n".join(out).rstrip() + "\n"


def _md(value) -> str:
    return _cell(value).replace("|", "\\|")


def to_markdown(doc) -> str:
    out: list[str] = []
    for block in doc:
        kind = block[0]
        if kind == "h1":
            out += [f"# {block[1]}", ""]
        elif kind == "h2":
            out += [f"## {block[1]}", ""]
        elif kind == "p":
            out += [block[1], ""]
        elif kind == "pre":
            out += ["```text", block[1], "```", ""]
        elif kind == "kv":
            out += [f"- **{key}:** {_cell(value)}" for key, value in block[1]] + [""]
        elif kind == "list":
            out += [f"- {item}" for item in block[1]] + [""]
        elif kind == "table":
            out.append("| " + " | ".join(_md(h) for h in block[1]) + " |")
            out.append("|" + "|".join(" --- " for _ in block[1]) + "|")
            out += ["| " + " | ".join(_md(c) for c in row) + " |" for row in block[2]]
            out.append("")
        elif kind == "findings":
            for finding in block[1]:
                where = f" ({finding.field})" if finding.field else ""
                out.append(f"- **{finding.level.upper()}** `{finding.code}`{where}: {finding.message}")
                if finding.hint:
                    out.append(f"  - Fix: {finding.hint}")
            out.append("")
        else:  # pragma: no cover - programming error
            raise ValueError(f"unknown block kind {kind!r}")
    return "\n".join(out).rstrip() + "\n"
