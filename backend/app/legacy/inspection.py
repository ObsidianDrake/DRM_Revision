"""Read-only source inventory. Report IDs and counts without copying business content."""

from collections import Counter, defaultdict
from math import isclose

from app.database.schema import CandidateError

from .source import attachments, offline_copy, static_digest
from .structure import TABLES
from .transform import TYPES, has_second, label, problem, split_modified

CODES = {
    "rule_type": set(TYPES),
    "done": set(range(5)),
    "sc_done": set(range(5)),
    "qa": {0, 1},
    "sc_qa": {0, 1},
    "review": {0, 1},
}
PEOPLE = ("owner", "editor", "sc_owner", "sc_editor", "qa_editor", "sc_qa_editor", "reviewer")


def _rules(db):
    counters = defaultdict(Counter)
    by_revision = defaultdict(Counter)
    people = defaultdict(set)
    for row in db.execute("SELECT * FROM rule"):
        rev = by_revision[row["revision"]]
        rev["total"] += 1
        rev["done"] += int(type(row["done"]) is int and row["done"] > 0)
        for field, allowed in CODES.items():
            value = row[field]
            counters[field][str(value) if value in allowed else "invalid"] += 1
        for field in PEOPLE:
            if label(row[field]):
                people[field].add(row[field])
        reason = problem(row)
        if reason:
            counters["invalid_rules"][reason] += 1
            continue
        if has_second(row):
            counters["review_flags"]["second_evidence"] += 1
        if row["sc_qa"] and not row["sc_done"]:
            counters["review_flags"]["second_qa_without_status"] += 1
        if label(row["reviewer"]) and not row["review"]:
            counters["review_flags"]["unsigned_reviewer"] += 1
        if row["rule_type"] == "Modified" and not split_modified(row["description"]):
            counters["review_flags"]["unsplit_modified"] += 1
    return by_revision, dict(counters), {field: len(people[field]) for field in PEOPLE}


def _revisions(db, by_revision):
    status, empty = Counter(), Counter()
    totals, finished = [], []
    for row in db.execute("SELECT * FROM revision ORDER BY id"):
        rid = row["id"]
        counts = by_revision.get(rid, Counter())
        key = row["status"] if row["status"] in ("Done", "Activate") else "unknown"
        status[key] += 1
        if not counts["total"]:
            empty[key] += 1
        if row["total_rules"] != counts["total"]:
            totals.append(rid)
        if row["finish_rules"] != counts["done"]:
            finished.append(rid)
    return dict(status=status, empty=empty, total_mismatch=totals, finish_mismatch=finished)


def _project_progress(db):
    # Mirror the legacy trigger, including NULL when a project has no revisions.
    sql = """
    SELECT p.id, p.progress, sum(r.finish_rules) * 1.0 / max(1, sum(r.total_rules))
    FROM project p LEFT JOIN revision r ON r.project=p.id GROUP BY p.id ORDER BY p.id
    """
    mismatched = []
    for pid, stored, expected in db.execute(sql):
        if stored == expected:
            continue
        if isinstance(stored, (int, float)) and expected is not None and isclose(stored, expected):
            continue
        mismatched.append(pid)
    return mismatched


def _files(db, files):
    issues = []
    matched = 0
    for rid, name in db.execute("SELECT id, report FROM revision ORDER BY id"):
        candidate = files.get(name, {"issue": "invalid_file_name"})
        if "issue" in candidate:
            issues.append({"revision_id": rid, "reason": candidate["issue"]})
        else:
            matched += 1
    return {"matched": matched, "issues": issues}


def inspect_copy(path, reports_dir=None):
    with offline_copy(path) as (db, fingerprint, schema):
        result = dict(snapshot_digest=fingerprint.hex(), schema=schema, status="blocked")
        if schema["compatible"]:
            rows = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
            broken = {}
            for parent, child in zip(TABLES, TABLES[1:]):
                broken[child] = db.execute(
                    f"SELECT COUNT(*) FROM {child} c LEFT JOIN {parent} p "
                    f"ON c.{parent}=p.id WHERE p.id IS NULL"
                ).fetchone()[0]
            by_revision, distributions, people = _rules(db)
            revisions = _revisions(db, by_revision)
            duplicate_groups = db.execute(
                "SELECT COUNT(*) FROM (SELECT 1 FROM rule GROUP BY revision,name HAVING COUNT(*)>1)"
            ).fetchone()[0]
            progress = _project_progress(db)
            files = attachments(db, reports_dir, None)
            inventory = _files(db, files) if reports_dir is not None else None
            review = (
                not schema["matches_reference"]
                or any(broken.values())
                or duplicate_groups
                or progress
                or revisions["total_mismatch"]
                or revisions["finish_mismatch"]
                or revisions["status"]["unknown"]
                or distributions.get("invalid_rules")
                or any(k != "second_evidence" for k in distributions.get("review_flags", {}))
                or (inventory and inventory["issues"])
            )
            result.update(
                status="review" if review else "ok",
                rows=rows,
                missing_parents=broken,
                distributions=distributions,
                name_counts=people,
                revisions=revisions,
                project_progress_mismatch=progress,
                duplicate_name_groups=duplicate_groups,
                attachments=inventory,
            )
        if static_digest(path) != fingerprint:
            raise CandidateError("檢查時 SQLite 複本有變動，請重新取得一致的離線複本。")
        return result
