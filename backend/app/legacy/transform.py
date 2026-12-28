"""Loss-aware legacy conversion. Never execute legacy HTML or infer a completed review."""

import re
from datetime import datetime, timezone

from .source import dump

TYPES = {"New": "new", "Modified": "modified", "Remove": "removed"}
MARKER = re.compile(r"\[Old\]|\[New\]")
SPLIT = re.compile(r"\[Old\] ?(.*?) ?<br\s*/?>\s*\[New\] ?(.*)", re.S)
SPAN = re.compile(r"""<span class=(["'])(?:blue|red|green|gree)\1>(.*?)</span>""", re.S)
TAG = re.compile(r"</?[A-Za-z][^<>]*>")


def split_modified(text):
    match = SPLIT.fullmatch(text)
    if not match or len(MARKER.findall(text)) != 2:
        return None
    sides = []
    for part in match.groups():
        plain = SPAN.sub(r"\2", part)
        if TAG.search(plain) or not plain.strip():
            return None
        sides.append(plain)
    return tuple(sides)


def timestamp(value, zone, issues):
    if value is None:
        return None
    try:
        instant = datetime.fromisoformat(value)
        if instant.tzinfo is None:
            if zone is None:
                issues.append("unknown_timezone")
                return None
            instant = instant.replace(tzinfo=zone)
            if instant.utcoffset() != instant.replace(fold=1).utcoffset():
                raise ValueError()
        return instant.astimezone(timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError, OverflowError):
        issues.append("invalid_timestamp")
        return None


def deadline(value, issues):
    try:
        instant = datetime.fromisoformat(value)
        if instant.time().isoformat() != "00:00:00":
            issues.append("deadline_precision")
        return instant.date()
    except (TypeError, ValueError):
        issues.append("invalid_deadline")
        return None


def label(value):
    return value.strip() if isinstance(value, str) else ""


def has_second(row):
    return any(label(row[k]) for k in ("sc_editor", "sc_qa_editor", "sc_owner")) or bool(
        row["sc_done"] or row["sc_qa"]
    )


def problem(row):
    if row["rule_type"] not in TYPES:
        return "unknown_change"
    if not label(row["name"]) or len(row["name"].encode()) > 65535:
        return "invalid_name"
    if not isinstance(row["description"], str):
        return "invalid_description"
    for key in ("done", "sc_done", "qa", "sc_qa", "review"):
        if type(row[key]) is not int or not 0 <= row[key] <= (4 if key.endswith("done") else 1):
            return "invalid_" + key
    for key in (
        "owner",
        "editor",
        "qa_editor",
        "sc_owner",
        "sc_editor",
        "sc_qa_editor",
        "reviewer",
        "note",
    ):
        value = row[key]
        if value is not None and (
            not isinstance(value, str) or (key != "note" and len(value.encode()) > 65535)
        ):
            return "invalid_" + key
    return None


def evidence(run_id, table, row, issues, target=None):
    data = dict(
        run_id=run_id,
        source_table=table,
        source_id=row["id"],
        raw_record=dump(row),
        disposition="mapped" if target is not None else "isolated",
        issues=dump(sorted(set(issues))) if issues else None,
    )
    data[("change" if table == "rule" else table) + "_id"] = target
    return data


def convert_rule(row, revision, tool, second_allowed, change, work, position, aliases, batches):
    issues = []

    def person(key):
        name = label(row[key])
        if not name:
            return None
        if name == "AUTO":
            issues.append("auto_" + key)
            return None
        ids = aliases.get(name, [])
        if len(ids) != 1:
            issues.append(("ambiguous_" if ids else "unresolved_") + key)
            return None
        return ids[0]

    description = row["description"]
    kind = TYPES[row["rule_type"]]
    unsplit = None
    if kind == "modified":
        parts = split_modified(description)
        if parts:
            sides = zip(("old", "new"), parts)
        else:
            unsplit = description
            issues.append("unsplit_modified")
            sides = []
    else:
        sides = [("old" if kind == "removed" else "new", description)]
    for side, body in sides:
        batches["change_sides"].append(
            dict(change_id=change, side_code=side, rule_name=row["name"], body=body)
        )
    batches["rule_changes"].append(
        dict(
            id=change,
            revision_id=revision,
            source_key=f"legacy:{row['id']}".encode(),
            source_location=f"rule/{row['id']}",
            sort_order=position,
            display_name=row["name"],
            item_kind="unknown",
            change_type=kind,
            unsplit_text=unsplit,
        )
    )
    if row["note"] is not None:
        batches["annotations"].append(
            dict(change_id=change, target_key="change", annotation_kind="note", body=row["note"])
        )
    if not row["review"] and label(row["reviewer"]):
        issues.append("unsigned_reviewer")
    if row["review"] and row["done"] != 1:
        issues.append("review_non_coding")
    batches["tool_work"].append(
        dict(
            id=work,
            revision_id=revision,
            change_id=change,
            tool_id=tool,
            second_state="unknown" if second_allowed else "none",
            reviewed=row["review"],
            reviewed_by=person("reviewer") if row["review"] else None,
        )
    )
    for number, prefix in ((1, ""), (2, "sc_")):
        if number == 2 and not has_second(row):
            continue
        qa = row[prefix + "qa"]
        status = row[prefix + "done"]
        if qa and status != 1:
            issues.append(prefix + "qa_non_coding")
        if not qa and label(row[prefix + "qa_editor"]):
            issues.append(prefix + "unsigned_qa_editor")
        if number == 2 and not status and label(row["sc_editor"]):
            issues.append("second_editor_without_status")
        batches["owner_work"].append(
            dict(
                work_id=work,
                owner_no=number,
                owner_id=person(prefix + "owner"),
                owner_label=row[prefix + "owner"],
                editor_id=person(prefix + "editor"),
                status_code=status,
                qa_checked=qa,
                qa_by=person(prefix + "qa_editor") if qa else None,
            )
        )
    return issues
