"""Immutable input, resumable revision transactions and read-only verification on replay."""

import json
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, insert, select, update

from app.core.config import Config
from app.database import models as m
from app.database.schema import CandidateError, exclusive, validate

from .reconcile import fingerprint, reconcile
from .source import attachments, digest, dump, snapshot, static_digest
from .writer import Writer, seed

MAPPING_VERSION = 2


def start(conn, snapshot_id, plan, tools, require_accepted):
    plan_id = digest(plan)
    previous = conn.execute(select(m.MigrationRun.__table__)).mappings().one_or_none()
    if require_accepted and (not previous or previous["run_state"] != "accepted"):
        raise CandidateError("候選庫尚無完成的遷移批次。唯讀對帳不會建立或續跑遷移。")
    if previous:
        if previous["snapshot_digest"] != snapshot_id or previous["plan_digest"] != plan_id:
            raise CandidateError("來源複本或遷移規則已改變，請改用另一個獨立空庫。")
        manifest = json.loads(previous["manifest"])
        if not manifest.get("target_digest") or fingerprint(conn) != manifest["target_digest"]:
            raise CandidateError("目標內容變動或上次中斷未留下有效檢查點，請保留現場並使用新空庫。")
        return previous["id"], previous["run_state"] == "accepted", manifest
    for table in m.Base.metadata.sorted_tables:
        if (
            table.name not in ("principals", "principal_aliases")
            and conn.scalar(select(table).limit(1)) is not None
        ):
            raise CandidateError("目標已有資料，請使用獨立的空白候選庫。")
    manifest = {"plan": plan}
    run = conn.execute(
        insert(m.MigrationRun).values(
            snapshot_digest=snapshot_id,
            plan_digest=plan_id,
            manifest=dump(manifest),
            run_state="loading",
            started_at=datetime.utcnow(),
        )
    ).inserted_primary_key[0]
    seed(conn, tools)
    return run, False, manifest


def finish(conn, run, state, manifest):
    manifest["target_digest"] = fingerprint(conn)
    conn.execute(
        update(m.MigrationRun)
        .where(m.MigrationRun.id == run)
        .values(run_state=state, manifest=dump(manifest), finished_at=datetime.utcnow())
    )
    conn.commit()


def run_migration(
    engine, path, *, config: Config, source_zone=None, reports_dir=None, require_accepted=False
):
    if not config.legacy_tool_code:
        raise CandidateError("請先設定 legacy_tool_code，指定舊資料對應的 EDA 工具。")
    size_limit = config.upload_limit_bytes
    zone = ZoneInfo(source_zone) if source_zone else None
    started = datetime.utcnow()
    with snapshot(path) as (source, snapshot_id), exclusive(engine) as conn:
        validate(conn)
        aliases = defaultdict(list)
        for name, principal in conn.execute(
            select(m.PrincipalAlias.alias_text, m.PrincipalAlias.principal_id)
            .where(m.PrincipalAlias.source_scope == "legacy")
            .order_by(m.PrincipalAlias.principal_id)
        ):
            aliases[name].append(principal)
        files = attachments(source, reports_dir, size_limit)
        plan = dict(
            mapping_version=MAPPING_VERSION,
            tools_digest=digest([tool.model_dump() for tool in config.eda_tools]).hex(),
            legacy_tool_code=config.legacy_tool_code,
            node_aliases_digest=digest(config.legacy_node_aliases).hex(),
            scope="all",
            source_zone=source_zone,
            aliases_digest=digest(aliases).hex(),
            attachments=files,
            include_files=reports_dir is not None,
        )
        run, verify_only, manifest = start(
            conn, snapshot_id, plan, config.eda_tools, require_accepted
        )
        before = conn.scalar(select(func.count()).select_from(m.LegacyRow))
        if not verify_only:
            conn.execute(
                update(m.MigrationRun)
                .where(m.MigrationRun.id == run)
                .values(run_state="loading", finished_at=None)
            )
        conn.commit()
        try:
            if not verify_only:
                Writer(conn, source, run, zone, files, reports_dir, aliases, config).write()
                conn.execute(
                    update(m.MigrationRun)
                    .where(m.MigrationRun.id == run)
                    .values(run_state="checking")
                )
                conn.commit()
            report = reconcile(conn, source, run, files, config.legacy_node_aliases)
            if static_digest(path) != snapshot_id or files != attachments(
                source, reports_dir, size_limit
            ):
                raise CandidateError("來源在遷移期間變動，請重新取得靜態複本。")
            if not verify_only:
                finish(conn, run, "accepted", manifest)
        except Exception:
            conn.rollback()
            if not verify_only:
                finish(conn, run, "failed", manifest)
            raise
        report.update(
            run_id=run,
            started_utc=started.isoformat(),
            finished_utc=datetime.utcnow().isoformat(),
            snapshot_digest=snapshot_id.hex(),
            plan_digest=digest(plan).hex(),
            verify_only=verify_only,
            skipped=before,
            added=report["target_counts"]["legacy_rows"] - before,
            mapping_version=MAPPING_VERSION,
            source_zone=source_zone,
        )
        return report
