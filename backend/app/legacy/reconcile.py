"""Compare the source and the candidate by ID, not just by totals."""

import hashlib
import json
from collections import Counter, defaultdict
from itertools import zip_longest

from sqlalchemy import func, literal, select, text

from app.database import models as m
from app.database.files import read_file
from app.database.schema import CandidateError

from .source import dump
from .structure import TABLES
from .transform import TYPES, has_second, label, split_modified

PARENT_QUERIES = {
    "node": "SELECT l.*, n.code FROM legacy_rows l LEFT JOIN nodes n ON l.node_id=n.id",
    "project": """SELECT l.*, p.node_id AS parent_id, p.name FROM legacy_rows l
                  LEFT JOIN projects p ON l.project_id=p.id""",
    "revision": """SELECT l.*, r.project_id AS parent_id, r.source_kind FROM legacy_rows l
                   LEFT JOIN revisions r ON l.revision_id=r.id""",
}

RULE_JOIN = """SELECT l.source_id, l.raw_record, l.disposition, l.issues,
 c.display_name, c.change_type, c.unsplit_text, parent.source_id AS parent_id,
 w.reviewed, w.reviewed_by, a.status_code AS done, a.qa_checked AS qa,
 b.status_code AS sc_done, b.qa_checked AS sc_qa, a.owner_label AS owner, b.owner_label AS sc_owner,
 n.body AS note, o.rule_name AS old_name, o.body AS old_body,
 s.rule_name AS new_name, s.body AS new_body
FROM legacy_rows l
LEFT JOIN rule_changes c ON l.change_id=c.id
LEFT JOIN legacy_rows parent ON parent.run_id=l.run_id AND parent.revision_id=c.revision_id
LEFT JOIN tool_work w ON w.change_id=c.id
LEFT JOIN owner_work a ON a.work_id=w.id AND a.owner_no=1
LEFT JOIN owner_work b ON b.work_id=w.id AND b.owner_no=2
LEFT JOIN change_sides o ON o.change_id=c.id AND o.side_code='old'
LEFT JOIN change_sides s ON s.change_id=c.id AND s.side_code='new'
LEFT JOIN annotations n ON n.change_id=c.id AND n.target_key='change'
WHERE l.run_id=:run AND l.source_table='rule' ORDER BY l.source_id"""


def fingerprint(conn):
    """Detect edits between attempts, including mutations outside the migration service."""
    digest = hashlib.sha256()
    for table in m.Base.metadata.sorted_tables:
        # A first preview can add derived seek points after the migration is accepted.
        if table in (m.MigrationRun.__table__, m.RevisionFileSpan.__table__):
            continue
        if table is m.RevisionFileChunk.__table__ and not conn.scalar(
            select(m.RevisionFileChunk.file_id).limit(1)
        ):
            # Preserve fingerprints of pre-chunk snapshots.
            continue
        digest.update(table.name.encode())
        query = select(table)
        if table is m.Annotation.__table__:
            # Keep the pre-rev_0004 tuple layout for accepted and resumable Legacy runs.
            a = table.c
            query = select(a.change_id, a.target_key, literal("note"), a.body, a.version)
        query = query.order_by(*table.primary_key.columns).execution_options(
            yield_per=1
            if table in (m.RevisionFileChunk.__table__, m.RevisionFile.__table__)
            else 500
        )
        with conn.execute(query) as rows:
            for row in rows:
                digest.update(repr(tuple(row)).encode())
                digest.update(b"\n")
    return digest.hexdigest()


def verify_parent(table, row, record, mapped_ids, aliases):
    if table == "node":
        code = label(row["name"])
        valid = record["code"] == aliases.get(code, code)
    elif table == "project":
        valid = record["parent_id"] == mapped_ids["node"].get(row["node"]) and record[
            "name"
        ] == label(row["name"])
    else:
        valid = (
            record["parent_id"] == mapped_ids["project"].get(row["project"])
            and record["source_kind"] == "legacy"
        )
    if not valid:
        raise CandidateError(f"{table} 名稱或所屬層級不符，來源 ID {row['id']}。")
    mapped_ids[table][row["id"]] = record[table + "_id"]


def verify_rule(row, record):
    second = has_second(row)
    description = row["description"]
    old, new, unsplit = None, None, None
    if row["rule_type"] == "Modified":
        parts = split_modified(description)
        if parts:
            old, new = parts
        else:
            unsplit = description
    elif row["rule_type"] == "New":
        new = description
    else:
        old = description
    if (
        record["display_name"] != row["name"]
        or record["change_type"] != TYPES[row["rule_type"]]
        or record["parent_id"] != row["revision"]
        or record["done"] != row["done"]
        or record["qa"] != row["qa"]
        or record["reviewed"] != row["review"]
        or record["owner"] != row["owner"]
        or record["note"] != row["note"]
        or record["sc_done"] != (row["sc_done"] if second else None)
        or record["sc_qa"] != (row["sc_qa"] if second else None)
        or (second and record["sc_owner"] != row["sc_owner"])
        or (not row["review"] and record["reviewed_by"] is not None)
        or record["unsplit_text"] != unsplit
        or record["old_name"] != (row["name"] if old is not None else None)
        or record["new_name"] != (row["name"] if new is not None else None)
        or record["old_body"] != old
        or record["new_body"] != new
    ):
        raise CandidateError(f"Rule 對帳失敗，來源 ID {row['id']}。")


def reconcile(conn, source, run, files, node_aliases):
    counts = {}
    issues = Counter()
    isolated = []
    people = defaultdict(set)
    stats = defaultdict(lambda: defaultdict(Counter))
    revisions = defaultdict(Counter)
    mapped_ids = defaultdict(dict)
    for name in TABLES:
        totals = {"source": 0, "excluded": 0, "mapped": 0, "isolated": 0}
        incoming = source.execute(f"SELECT * FROM {name} ORDER BY id")
        sql = (
            RULE_JOIN
            if name == "rule"
            else PARENT_QUERIES[name]
            + " WHERE l.run_id=:run AND l.source_table=:name ORDER BY l.source_id"
        )
        with conn.execute(
            text(sql).execution_options(yield_per=500), {"run": run, "name": name}
        ) as result:
            for old, target in zip_longest(incoming, result.mappings()):
                if (
                    old is None
                    or target is None
                    or old["id"] != target["source_id"]
                    or dump(dict(old)) != target["raw_record"]
                ):
                    raise CandidateError(f"{name} 來源 ID 或原始欄位對帳失敗。")
                disposition = target["disposition"]
                totals["source"] += 1
                totals[disposition] += 1
                problems = json.loads(target["issues"] or "[]")
                issues.update(problems)
                if disposition == "isolated":
                    isolated.append({"table": name, "id": old["id"], "issues": problems})
                if name == "revision":
                    stats["revision_status"][disposition][str(old["status"])] += 1
                if name != "rule":
                    if disposition == "mapped":
                        verify_parent(name, old, target, mapped_ids, node_aliases)
                    continue
                for key in ("owner", "sc_owner", "editor", "qa_editor", "sc_qa_editor", "reviewer"):
                    if label(old[key]):
                        people[key].add(old[key])
                for key in ("rule_type", "done", "sc_done", "qa", "sc_qa", "review"):
                    stats[key][disposition][str(old[key])] += 1
                rev = revisions[old["revision"]]
                rev[disposition] += 1
                rev["done"] += int(type(old["done"]) is int and old["done"] > 0)
                if disposition == "mapped":
                    verify_rule(old, target)
                    rev["second"] += int(target["sc_done"] is not None)
        counts[name] = totals

    details = []
    expected_files = {}
    for row in source.execute("SELECT * FROM revision ORDER BY id"):
        rev = revisions[row["id"]]
        rid = mapped_ids["revision"].get(row["id"])
        if rid is not None and "sha256" in files.get(row["report"], {}):
            expected_files[rid] = row["report"]
        details.append(
            dict(
                source_id=row["id"],
                target_id=rid,
                mapped=rev["mapped"],
                isolated=rev["isolated"],
                actual=rev["mapped"] + rev["isolated"],
                stored=row["total_rules"],
                done=rev["done"],
                stored_done=row["finish_rules"],
                second=rev["second"],
            )
        )
    target_counts = {
        t.name: conn.scalar(select(func.count()).select_from(t))
        for t in m.Base.metadata.sorted_tables
    }
    mapped = counts["rule"]["mapped"]
    if (
        target_counts["nodes"] != len(set(mapped_ids["node"].values()))
        or target_counts["rule_changes"] != mapped
        or target_counts["tool_work"] != mapped
        or target_counts["owner_work"] != mapped + sum(r["second"] for r in details)
        or target_counts["projects"] != counts["project"]["mapped"]
        or target_counts["revisions"] != counts["revision"]["mapped"]
        or target_counts["revision_tools"] != target_counts["revisions"]
    ):
        raise CandidateError("目標專案、版本、工具或 Owner 筆數不符。")
    verified = 0
    for file_id in conn.scalars(select(m.RevisionFile.id)).all():
        file = conn.execute(
            select(m.RevisionFile.__table__).where(m.RevisionFile.id == file_id)
        ).one()
        digest = hashlib.sha256()
        size = 0
        for block in read_file(conn, file):
            digest.update(block)
            size += len(block)
        if (
            expected_files.pop(file.revision_id, None) != file.file_name
            or size != file.byte_size
            or file.sha256 != digest.digest()
            or file.sha256.hex() != files[file.file_name]["sha256"]
        ):
            raise CandidateError("附件內容對帳失敗。")
        verified += 1
    if expected_files:
        raise CandidateError("候選庫缺少應匯入的附件。")
    return dict(
        counts=counts,
        target_counts=target_counts,
        distributions=stats,
        names={k: len(v) for k, v in people.items()},
        revisions=details,
        issues=issues,
        isolated=isolated,
        attachments_verified=verified,
        duplicate_name_groups=source.execute("""SELECT COUNT(*) FROM
             (SELECT 1 FROM rule GROUP BY revision,name HAVING COUNT(*)>1)""").fetchone()[0],
    )
