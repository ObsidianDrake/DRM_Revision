"""Build a synthetic, frozen legacy export. No live application triggers."""

import sqlite3
from contextlib import closing
from pathlib import Path

DDL = """
CREATE TABLE node(id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE project(id INTEGER PRIMARY KEY, name TEXT, node INTEGER, create_date DATETIME,
    due_date TEXT, progress REAL DEFAULT 0);
CREATE TABLE revision(id INTEGER PRIMARY KEY, project INTEGER, report TEXT, status TEXT,
    create_date DATETIME, due_date DATETIME, finish_rules INTEGER DEFAULT 0,
    total_rules INTEGER DEFAULT 0, update_time DATETIME);
CREATE TABLE rule(id INTEGER PRIMARY KEY, revision INTEGER, name TEXT, description TEXT,
    rule_type TEXT, owner TEXT, editor TEXT, done INTEGER DEFAULT 0, qa_editor TEXT,
    qa INTEGER DEFAULT 0, reviewer TEXT, review INTEGER DEFAULT 0, sc_qa_editor TEXT,
    sc_qa INTEGER DEFAULT 0, note TEXT, update_date DATETIME, sc_done INTEGER DEFAULT 0,
    sc_owner TEXT, sc_editor TEXT);
CREATE INDEX rule_revision ON rule(revision);
"""


def create_sample(path: Path, extra_rules: int = 0):
    if not 0 <= extra_rules <= 1000000:
        raise ValueError("Invalid sample size")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb"):
        pass
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(DDL)
        db.executemany(
            "INSERT INTO node VALUES (?,?)", [(1, "Alpha"), (2, "Gamma"), (3, "Beta"), (4, "Delta")]
        )
        db.executemany(
            "INSERT INTO project VALUES (?,?,?,'2026-12-01 08:30:00',NULL,0)",
            [(1, "Project A", 1), (2, "Project A", 2), (3, "Project B", 3), (4, "Project C", 4)],
        )
        db.executemany(
            """INSERT INTO revision VALUES (?,?,?,?,'2026-12-01 10:00:00',
            '2026-12-08',?,?,NULL)""",
            [
                (1, 1, "V1_vs_V2.CPreport", "Done", 1, 1),
                (2, 1, "V2_vs_V3.CPreport", "Activate", 4, 5),
                (3, 2, "V1_vs_V1.CPreport", "Done", 0, 0),
                (4, 2, "V1_vs_V1.CPreport", "Activate", 0, 0),
                (5, 3, "V1_vs_V2.CPreport", "Activate", 0, 1),
                (6, 4, "V0_vs_V1.CPreport", "Done", 1, 2),
            ],
        )
        db.executemany(
            """INSERT INTO rule
            (id,revision,name,description,rule_type,done,sc_done) VALUES (?,?,?,?,?,?,?)""",
            [
                (1, 1, "Rule A", "Length >= 5.9", "New", 1, 2),
                (
                    2,
                    2,
                    "Rule A",
                    '[Old] Length < <span class="blue">5.9</span> <br>[New] Length < <span class="gree">0.04</span>',
                    "Modified",
                    1,
                    0,
                ),
                (3, 2, "Rule A", "Missing markup < X", "Modified", 2, 3),
                (4, 2, "Rule B", "Ring", "Remove", 3, 4),
                (5, 2, "[Implicit Rule C]", "Layer", "New", 4, 1),
                (6, 2, "Rule D", "待處理", "New", 0, 0),
                (7, 5, "Rule E", "X" * 39609, "New", 0, 0),
                (8, 6, "Rule F", "A < B", "New", 1, 0),
                (9, 999, "Orphan", "No parent", "New", 0, 0),
            ],
        )
        db.executescript("""
        UPDATE rule SET owner='sample-a', editor='sample-b', sc_owner='sample-b',
            sc_editor='sample-c', qa=1, qa_editor='sample-a', review=1,
            reviewer='sample-c', note='中文' || char(10) || 'second line' WHERE id=1;
        UPDATE rule SET reviewer='not-signed',sc_qa=1,sc_qa_editor='sample-b' WHERE id=2;
        UPDATE rule SET editor='AUTO', note='' WHERE id=5;
        """)
        for offset in range(0, extra_rules, 14677):
            n = min(14677, extra_rules - offset)
            rid = 7 + offset // 14677
            db.execute(
                "INSERT INTO revision (id,project,report,status,total_rules,due_date) VALUES (?,4,?,'Activate',?,'2026-12-08')",
                (rid, f"Scale{rid}_vs_Scale{rid + 1}.CPreport", n),
            )
            db.executemany(
                "INSERT INTO rule (revision,name,description,rule_type) VALUES (?,?,?,'New')",
                ((rid, f"SCALE.{i}", "A < B " * 16) for i in range(n)),
            )
