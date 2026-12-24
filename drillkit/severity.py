"""Severity criteria as data, applied by a pure function.

The criteria file lists observable facts (each with a closed set of values)
and, per severity level, rules that are conjunctions over those facts. Levels
are checked from most to least severe and the first level with a matching
rule wins; when nothing matches, the configured default applies.

Facts may be unknown. The classifier then evaluates every possible completion
of the unknown facts. If all completions agree, the severity is decided
anyway; if they disagree, the result names the candidate levels and exactly
which unknown facts would settle it. The tool proposes; a human declares.
"""

from __future__ import annotations

from itertools import product

from .common import SEVERITIES, InputError

UNKNOWN_WORDS = {"", "unknown", "?", "n/a"}


def validate_criteria(criteria) -> None:
    if not isinstance(criteria, dict) or not isinstance(criteria.get("facts"), dict):
        raise InputError("severity criteria need a 'facts' object")
    if not isinstance(criteria.get("levels"), list) or not criteria["levels"]:
        raise InputError("severity criteria need a non-empty 'levels' list")
    facts = criteria["facts"]
    for name, spec in facts.items():
        if not isinstance(spec, dict) or not spec.get("values") or not spec.get("question"):
            raise InputError(f"fact '{name}' needs a 'question' and a list of 'values'")
    for level in criteria["levels"]:
        rules = level.get("rules", []) if isinstance(level, dict) else None
        if not isinstance(rules, list) or not all(isinstance(rule, dict) for rule in rules):
            raise InputError("every level must be an object whose 'rules', if present, is a list of objects")
    levels = [level.get("level") for level in criteria["levels"]]
    if any(level not in SEVERITIES for level in levels) or levels != sorted(set(levels)):
        raise InputError("levels must be unique, ordered from P1 downwards, and within P1-P4")
    if criteria.get("default") not in levels:
        raise InputError("'default' must name one of the listed levels")
    seen = set()
    for level in criteria["levels"]:
        for rule in level.get("rules", []):
            rule_id = rule.get("id")
            if not rule_id or rule_id in seen or not rule.get("description"):
                raise InputError(f"every rule needs a unique 'id' and a 'description' (level {level['level']})")
            seen.add(rule_id)
            if not isinstance(rule.get("when"), dict) or not rule["when"]:
                raise InputError(f"rule '{rule_id}' needs a non-empty 'when'")
            for fact, allowed in rule["when"].items():
                if fact not in facts:
                    raise InputError(f"rule '{rule_id}' uses unknown fact '{fact}'")
                for value in _as_list(allowed):
                    if value not in facts[fact]["values"]:
                        raise InputError(f"rule '{rule_id}': {value!r} is not a value of '{fact}'")


def _as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def normalize_facts(criteria, facts) -> dict:
    """Return every fact in the criteria, with None for the unknown ones."""
    if facts is None:
        facts = {}
    if not isinstance(facts, dict):
        raise InputError("'facts' must be an object")
    extra = sorted(set(facts) - set(criteria["facts"]))
    if extra:
        raise InputError(f"facts not defined in the criteria: {', '.join(extra)}")
    result = {}
    for name, spec in criteria["facts"].items():
        value = facts.get(name)
        if value is None or (isinstance(value, str) and value.strip().lower() in UNKNOWN_WORDS):
            result[name] = None
        elif value in spec["values"] and type(value) is type(spec["values"][spec["values"].index(value)]):
            result[name] = value
        else:
            allowed = ", ".join(show(v) for v in spec["values"])
            raise InputError(f"fact '{name}' is {value!r}; allowed values: {allowed}, or null when unknown")
    return result


def _rule_status(rule, facts):
    """'matched', 'failed', or 'undetermined' with the facts it still needs."""
    needs = []
    for fact, allowed in rule["when"].items():
        value = facts.get(fact)
        if value is None:
            needs.append(fact)
        elif value not in _as_list(allowed):
            return "failed", []
    return ("undetermined", needs) if needs else ("matched", [])


def _decide(criteria, facts) -> str:
    for level in criteria["levels"]:
        for rule in level.get("rules", []):
            if _rule_status(rule, facts)[0] == "matched":
                return level["level"]
    return criteria["default"]


def classify(criteria, facts) -> dict:
    """Propose a severity from the known facts. Pure: same input, same output."""
    validate_criteria(criteria)
    known = normalize_facts(criteria, facts)
    # Only facts that some rule reads can change the outcome. Leaving the others
    # out keeps the search to the facts the criteria actually use: every unknown
    # fact multiplies the number of completions.
    read_by_rules = {fact for level in criteria["levels"] for rule in level.get("rules", []) for fact in rule["when"]}
    unknown = [name for name, value in known.items() if value is None and name in read_by_rules]

    # Evaluate every completion of those unknown facts.
    outcomes = {}
    for combo in product(*(criteria["facts"][name]["values"] for name in unknown)):
        outcomes[combo] = _decide(criteria, {**known, **dict(zip(unknown, combo))})
    candidates = sorted(set(outcomes.values()))

    # An unknown fact matters if changing it alone can change the outcome.
    relevant = []
    for index, name in enumerate(unknown):
        groups = {}
        for combo, level in outcomes.items():
            groups.setdefault(combo[:index] + combo[index + 1:], set()).add(level)
        if any(len(levels) > 1 for levels in groups.values()):
            relevant.append(name)

    matched, pending = [], []
    for level in criteria["levels"]:
        if level["level"] not in candidates:
            continue
        for rule in level.get("rules", []):
            status, needs = _rule_status(rule, known)
            entry = {"id": rule["id"], "level": level["level"], "description": rule["description"]}
            if status == "matched":
                matched.append(entry)
            elif status == "undetermined" and set(needs) & set(relevant):
                pending.append({**entry, "needs": needs})

    decided = len(candidates) == 1
    if decided:
        if matched:
            message = f"{candidates[0]} proposed: {matched[0]['description']}"
        else:
            message = f"{candidates[0]} proposed: no criterion of a higher level matches."
    else:
        message = (
            f"Cannot decide between {_join(candidates)} until "
            f"{_join([repr(n) for n in relevant])} {'is' if len(relevant) == 1 else 'are'} known."
        )
    return {
        "decided": decided,
        "proposed": candidates[0] if decided else None,
        "candidates": candidates,
        "handle_as": candidates[0],
        "message": message,
        "matched": matched,
        "pending": pending,
        "unknown_facts": [{"fact": n, "question": criteria["facts"][n]["question"]} for n in relevant],
        "facts": known,
    }


def _join(items) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def show(value) -> str:
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return "unknown" if value is None else str(value)


def document(result, incident_id="") -> list:
    """Blocks for the text and Markdown renderers."""
    title = "Severity classification" + (f": {incident_id}" if incident_id else "")
    doc = [("h1", title)]
    if result["decided"]:
        doc.append(("kv", [("Proposed severity", result["proposed"]), ("Why", result["message"])]))
    else:
        doc.append(("kv", [
            ("Proposed severity", "undecided"),
            ("Why", result["message"]),
            ("Until then", f"handle as {result['handle_as']}, the most severe candidate"),
        ]))
        doc.append(("h2", "Facts still unknown"))
        doc.append(("list", [f"{u['fact']}: {u['question']}" for u in result["unknown_facts"]]))
        doc.append(("h2", "Criteria waiting on those facts"))
        doc.append(("list", [
            f"{p['id']} ({p['level']}): {p['description']} Needs: {', '.join(p['needs'])}."
            for p in result["pending"]
        ]))
    if result["matched"]:
        doc.append(("h2", "Criteria matched"))
        doc.append(("list", [f"{m['id']} ({m['level']}): {m['description']}" for m in result["matched"]]))
    doc.append(("h2", "Facts used"))
    doc.append(("table", ["Fact", "Value"], [[k, show(v)] for k, v in result["facts"].items()]))
    doc.append(("p", "This is a proposal. A human declares the severity."))
    return doc


def criteria_markdown(criteria, source="examples/severity.json") -> str:
    """The human-readable criteria document, generated so it cannot drift."""
    validate_criteria(criteria)
    out = [
        "# Severity criteria",
        "",
        f"<!-- Generated from {source}. Do not edit by hand. Regenerate with:",
        f"     python -m drillkit criteria-doc {source} --output runbook/SEVERITY_CRITERIA.md -->",
        "",
        "Severity is decided from observable facts, not from how loud the request is.",
        "Levels are checked from P1 downwards; the first level with a matching criterion",
        f"is the proposal. If nothing matches, the incident is {criteria['default']}.",
        "",
        "| Level | Name | Response |",
        "| --- | --- | --- |",
    ]
    for level in criteria["levels"]:
        out.append(f"| {level['level']} | {level.get('name', '')} | {level.get('response', '')} |")
    for level in criteria["levels"]:
        out += ["", f"## {level['level']} - {level.get('name', '')}", ""]
        rules = level.get("rules", [])
        if not rules:
            out.append("No criteria of its own: everything that matches no higher level.")
        for rule in rules:
            conditions = "; ".join(
                f"{fact} = {' or '.join(show(v) for v in _as_list(allowed))}"
                for fact, allowed in rule["when"].items()
            )
            out.append(f"- **{rule['id']}**: {rule['description']}  ")
            out.append(f"  `{conditions}`")
    out += [
        "",
        "## Facts",
        "",
        "| Fact | Question to answer | Values |",
        "| --- | --- | --- |",
    ]
    for name, spec in criteria["facts"].items():
        values = ", ".join(show(v) for v in spec["values"])
        out.append(f"| {name} | {spec['question']} | {values} |")
    out += [
        "",
        "## When a fact is unknown",
        "",
        "Do not guess. The classifier reports the candidate levels and the facts that",
        "would settle it, for example: \"cannot decide between P1 and P2 until",
        "'workaround' is known\". Until the fact is known, handle the incident as the",
        "most severe candidate and ask the open question first.",
        "",
        "The tool proposes a severity. A human declares it.",
    ]
    return "\n".join(out) + "\n"
