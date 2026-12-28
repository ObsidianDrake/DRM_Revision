"""Write only to an isolated candidate. Each revision and its evidence are atomic."""

import re
from collections import defaultdict
from datetime import datetime
from uuid import uuid4

from sqlalchemy import func, insert, select

from app.database import models as m
from app.database.files import store_file
from app.database.schema import CandidateError

from .source import digest, dump
from .transform import convert_rule, deadline, evidence, has_second, label, problem, timestamp

RULE_TABLES = (
    "rule_changes",
    "change_sides",
    "tool_work",
    "owner_work",
    "annotations",
    "legacy_rows",
)


def add(conn, model, **data):
    return conn.execute(insert(model).values(**data)).inserted_primary_key[0]


def send(conn, name, rows):
    table = m.Base.metadata.tables[name]
    for i in range(0, len(rows), 200):
        conn.execute(table.insert(), rows[i : i + 200])


def event(conn, target, values, project=None, revision=None):
    add(
        conn,
        m.AuditEvent,
        operation_id=uuid4().bytes,
        event_no=1,
        happened_at=datetime.utcnow(),
        source_kind="migration",
        action_code="IMPORT",
        project_id=project,
        revision_id=revision,
        target_key=target,
        field_name="snapshot",
        new_value=dump(values),
        result_version=1,
    )


def seed(conn, eda_tools):
    tools = {
        tool.code: add(conn, m.Tool, code=tool.code, display_name=tool.name) for tool in eda_tools
    }
    policies = {
        code: add(
            conn,
            m.WorkflowPolicy,
            policy_code=code,
            policy_version=1,
            format_version=1,
            definition=dump({"mode": code}),
            created_at=datetime.utcnow(),
        )
        for code in ("legacy", "pending")
    }
    event(conn, "migration/settings", dict(tools=tools, policies=policies))


class Writer:
    def __init__(self, conn, source, run, zone, files, directory, aliases, config):
        self.conn = conn
        self.source = source
        self.run = run
        self.zone = zone
        self.files = files
        self.directory = directory
        self.aliases = aliases
        self.node_aliases = config.legacy_node_aliases
        self.tool_id, self.tool_name = conn.execute(
            select(m.Tool.id, m.Tool.display_name).where(m.Tool.code == config.legacy_tool_code)
        ).one()
        self.policies = dict(
            conn.execute(select(m.WorkflowPolicy.policy_code, m.WorkflowPolicy.id)).all()
        )
        self.nodes = dict(conn.execute(select(m.Node.code, m.Node.id)).all())
        self.names = set(conn.execute(select(m.Project.node_id, m.Project.name)).all())
        self.mapping = {}
        for key, fk in (
            ("node", m.LegacyRow.node_id),
            ("project", m.LegacyRow.project_id),
            ("revision", m.LegacyRow.revision_id),
        ):
            rows = conn.execute(
                select(m.LegacyRow.source_id, fk).where(
                    m.LegacyRow.run_id == run, m.LegacyRow.source_table == key
                )
            )
            self.mapping[key] = dict(rows.all())
        self.orphans = set(
            conn.scalars(
                select(m.LegacyRow.source_id).where(
                    m.LegacyRow.source_table == "rule", m.LegacyRow.disposition == "isolated"
                )
            )
        )
        self.next_change = (conn.scalar(select(func.max(m.RuleChange.id))) or 0) + 1
        self.next_work = (conn.scalar(select(func.max(m.ToolWork.id))) or 0) + 1
        conn.commit()

    def node(self, row, issues):
        code = label(row["name"])
        if not code or len(code) > 128:
            issues.append("invalid_node")
            return None
        code = self.node_aliases.get(code, code)
        aliases = [alias for alias, canonical in self.node_aliases.items() if canonical == code]
        if code in self.nodes:
            if aliases:
                issues.append("node_alias")
                return self.nodes[code]
            issues.append("duplicate_node")
            return None
        node = add(self.conn, m.Node, code=code, sort_order=len(self.nodes) + 1)
        self.nodes[code] = node
        for alias in aliases:
            add(self.conn, m.NodeAlias, alias_code=alias, node_id=node)
        add(
            self.conn,
            m.NodeTool,
            node_id=node,
            tool_id=self.tool_id,
            policy_id=self.policies["pending"],
            allow_second=0,
            sort_order=1,
        )
        event(self.conn, f"node/{node}", {"source_id": row["id"], "run": self.run})
        return node

    def project(self, row, issues):
        node = self.mapping["node"].get(row["node"])
        name = label(row["name"])
        if node is None:
            issues.append("missing_node")
        elif not name or len(name) > 160:
            issues.append("invalid_project")
        elif (node, name) in self.names:
            issues.append("duplicate_project")
        else:
            project = add(
                self.conn,
                m.Project,
                node_id=node,
                name=name,
                created_at=timestamp(row["create_date"], self.zone, issues),
            )
            self.names.add((node, name))
            event(
                self.conn, f"project/{project}", {"source_id": row["id"], "run": self.run}, project
            )
            return project
        return None

    def attach(self, revision, name, issues):
        if self.directory is None:
            return
        info = self.files.get(name, {"issue": "invalid_file_name"})
        if "issue" in info:
            issues.append(info["issue"])
            return
        path = self.directory / name
        if path.is_symlink() or path.stat().st_size != info["size"]:
            raise CandidateError("附件在遷移期間變動。")
        try:
            with path.open("rb") as stream:
                store_file(
                    self.conn, revision, name, stream, info["size"], bytes.fromhex(info["sha256"])
                )
        except ValueError:
            raise CandidateError("附件在遷移期間變動。") from None

    def revision(self, row, issues):
        project = self.mapping["project"].get(row["project"])
        rules = [
            dict(r)
            for r in self.source.execute(
                "SELECT * FROM rule WHERE revision=? ORDER BY id", (row["id"],)
            )
        ]
        if project is None:
            issues.append("missing_project")
            send(
                self.conn,
                "legacy_rows",
                [evidence(self.run, "rule", r, ["isolated_revision"]) for r in rules],
            )
            return None
        problems = [problem(r) for r in rules]
        if row["total_rules"] != len(rules):
            issues.append("total_mismatch")
        if row["finish_rules"] != sum(type(r["done"]) is int and r["done"] > 0 for r in rules):
            issues.append("finish_mismatch")
        if row["status"] not in ("Done", "Activate"):
            issues.append("unknown_legacy_status")
        name = row["report"]
        before = after = None
        if (
            isinstance(name, str)
            and name.count("_vs_") == 1
            and re.fullmatch(r".+_vs_.+\.CPreport", name)
        ):
            before, after = name[: -len(".CPreport")].split("_vs_")
        else:
            issues.append("unknown_labels")
        state = "changes" if rules else "empty"
        if any(problems) or "total_mismatch" in issues:
            state = "incomplete"
        revision = add(
            self.conn,
            m.Revision,
            project_id=project,
            source_kind="legacy",
            import_key=f"legacy:{self.run}:{row['id']}".encode(),
            request_digest=digest(row),
            from_label=before,
            to_label=after,
            source_manifest=dump(
                dict(
                    format_version=1,
                    report=name,
                    source_id=row["id"],
                    run_id=self.run,
                    source_count=len(rules),
                )
            ),
            content_state=state,
            imported_at=timestamp(row["create_date"], self.zone, issues),
            recorded_at=datetime.utcnow(),
        )
        self.attach(revision, name, issues)
        tool = self.tool_id
        second = any(has_second(rule) for rule, error in zip(rules, problems) if not error)
        add(
            self.conn,
            m.RevisionTool,
            revision_id=revision,
            tool_id=tool,
            tool_label=self.tool_name,
            allow_second=int(second),
            sort_order=1,
            policy_id=self.policies["legacy"],
            due_on=deadline(row["due_date"], issues),
        )

        batches = defaultdict(list)
        for i, (rule, error) in enumerate(zip(rules, problems), 1):
            target = None
            if error:
                warnings = [error]
            else:
                target = self.next_change
                warnings = convert_rule(
                    rule, revision, tool, second, target, self.next_work, i, self.aliases, batches
                )
                self.next_change += 1
                self.next_work += 1
            batches["legacy_rows"].append(evidence(self.run, "rule", rule, warnings, target))
            if len(batches["legacy_rows"]) >= 200:
                self.flush(batches)
        self.flush(batches)
        event(
            self.conn,
            f"revision/{revision}",
            {
                "source_id": row["id"],
                "run": self.run,
                "rules": len(rules),
                "isolated": sum(bool(p) for p in problems),
            },
            project,
            revision,
        )
        return revision

    def flush(self, batches):
        for name in RULE_TABLES:
            send(self.conn, name, batches[name])
        batches.clear()

    def write(self):
        for name, method in (
            ("node", self.node),
            ("project", self.project),
            ("revision", self.revision),
        ):
            for row in self.source.execute(f"SELECT * FROM {name} ORDER BY id"):
                if row["id"] in self.mapping[name]:
                    continue
                with self.conn.begin():
                    issues = []
                    target = method(dict(row), issues)
                    add(
                        self.conn,
                        m.LegacyRow,
                        **evidence(self.run, name, dict(row), issues, target),
                    )
                self.mapping[name][row["id"]] = target
        cursor = self.source.execute("""SELECT r.* FROM rule r LEFT JOIN revision v
                                     ON r.revision=v.id WHERE v.id IS NULL ORDER BY r.id""")
        while rows := cursor.fetchmany(200):
            with self.conn.begin():
                send(
                    self.conn,
                    "legacy_rows",
                    [
                        evidence(self.run, "rule", dict(r), ["missing_revision"])
                        for r in rows
                        if r["id"] not in self.orphans
                    ],
                )
        with self.conn.begin():
            heads = set(self.conn.scalars(select(m.ProjectHead.project_id)))
            candidates = self.conn.execute(
                select(
                    m.Revision.project_id,
                    func.min(m.Revision.id),
                    func.min(m.Revision.content_state),
                )
                .group_by(m.Revision.project_id)
                .having(func.count() == 1)
            ).all()
            for project, rev, state in candidates:
                if project not in heads and state == "changes":
                    add(self.conn, m.ProjectHead, project_id=project, revision_id=rev)
                    event(self.conn, f"head/{project}", {"revision_id": rev}, project, rev)
