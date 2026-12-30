"""Autosave continuity across revisions and concurrent writes on an isolated database."""

import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from threading import Barrier
from time import perf_counter

import pytest

from ..resources import ROOT
from .uploads import params, upload


def test_two_revision_workflow(api):
    first = upload(api)
    base = "revisions/" + first["revision_id"]
    original = api.get(base + "/changes").json()["items"][0]
    owner = base + "/work/" + original["work"][0]["id"]
    assert api.patch(owner, json=dict(field="status", position=1, value=1, version=1)).is_success
    note = base + "/changes/" + original["id"] + "/note"
    assert api.patch(note, json=dict(body="First\n第一版", version=0)).is_success
    history = api.get(base + "/history").json()
    before = api.get(base + "/changes/" + original["id"]).json()
    file_id = api.get(base).json()["files"][0]["id"]
    file_path = base + "/files/" + file_id
    content = api.get(file_path).content
    assert content

    other = upload(
        api, params(first["project_id"]), (ROOT / "samples/DRM.Next.CPreport").read_bytes()
    )
    assert other["revision_id"] != first["revision_id"]
    path = "revisions/" + other["revision_id"]
    rows = api.get(path + "/changes").json()["items"]
    assert len(rows) == 3
    for row in rows:
        for work in row["work"]:
            next_state = "required" if row["change"] == "modified" else "none"
            result = api.patch(
                path + "/work/" + work["id"],
                json=dict(field="second", value=next_state, version=work["structure_version"]),
            )
            assert result.is_success
    rows = api.get(path + "/changes").json()["items"]
    work = [item for row in rows for item in row["work"]]
    assert len(work) == 6 and all(item["reviewed"] is False for item in work)
    assert sum(len(item["owners"]) for item in work) == 8
    assert api.get(base + "/history").json() == history
    assert api.get(base + "/changes/" + original["id"]).json() == before
    assert api.get(file_path).content == content


def test_one_hundred_editors(api, engine):
    if engine.dialect.name == "sqlite" or not os.getenv("DRM_TEST_CONCURRENCY"):
        pytest.skip("Set DRM_TEST_CONCURRENCY and REVISION_DB_TEST_CONFIG for a MariaDB load test")

    header = "## DRM1: A (MD5 : x)\n## DRM2: B (MD5 : y)\n[1-1]\n[1-2]\n"
    raw = header + "".join(f"[New]\nDemo.{i}    Example description\n" for i in range(21))
    rid = upload(api, raw=raw.encode())["revision_id"]
    base = "revisions/" + rid
    rows = api.get(base + "/changes").json()["items"]
    assert len(rows) == 21

    # 20 rules each have two owners, a review, and a note. Another 20 writers compete
    # for a single version of one owner on the final rule.
    barrier = Barrier(100, timeout=30)
    rounds = 3

    def editor(index):
        row = rows[min(index // 4, 20)]
        slot = index % 4 if index < 80 else 0
        if slot == 3:
            url = base + "/changes/" + row["id"] + "/note"
        else:
            url = base + "/work/" + row["work"][slot % 2]["id"]
        results = []
        for step in range(rounds):
            value = f"Editor {index} round {step}"
            if slot < 2:
                body = dict(field="owner", position=1, value=value, version=step + 1)
            elif slot == 2:
                value = step % 2 == 0
                body = dict(field="review", value=value, version=step + 1)
            else:
                body = dict(body=value, version=step)
            barrier.wait()
            start = perf_counter()
            response = api.patch(url, json=body)
            results.append((response, perf_counter() - start, value))
        return results

    with ThreadPoolExecutor(max_workers=100) as pool:
        runs = list(pool.map(editor, range(100)))
    calls = [call for run in runs for call in run]
    statuses = Counter(response.status_code for response, _, _ in calls)
    elapsed = sorted(seconds for _, seconds, _ in calls)
    print(
        f"Autosave requests={len(calls)} statuses={statuses} p95={elapsed[ceil(len(calls) * 0.95) - 1] * 1000:.0f}ms"
    )
    assert statuses == {200: 81 * rounds, 409: 19 * rounds}
    for step in range(rounds):
        shared = [run[step][0] for run in runs[80:]]
        (winner,) = (r.json() for r in shared if r.status_code == 200)
        assert winner["version"] == step + 2
        assert all(r.json()["error"]["current"] == winner for r in shared if r.status_code == 409)

    changes = api.get(base + "/history?limit=500").json()
    updates = [e for e in changes if e["action"] == "UPDATE"]
    assert Counter(e["new"] for e in updates) == Counter(
        value for r, _, value in calls if r.status_code == 200
    )
    for index, row in enumerate(rows):
        detail = api.get(base + "/changes/" + row["id"]).json()
        if index < 20:
            values = [work["owners"][0]["name"] for work in detail["work"]]
            values.extend([detail["work"][0]["reviewed"], detail["annotations"][0]["body"]])
            assert values == [runs[4 * index + slot][-1][2] for slot in range(4)]
        else:
            assert detail["work"][0]["owners"][0]["name"] == winner["value"]


def test_competing_annotation_creation_and_update(api, engine):
    if engine.dialect.name == "sqlite":
        pytest.skip("MariaDB row lock test")
    base = "revisions/" + upload(api)["revision_id"]
    row = api.get(base + "/changes").json()["items"][0]
    path = base + "/changes/" + row["id"]
    barrier = Barrier(2, timeout=10)

    def submit(body):
        barrier.wait()
        return api.patch(path + "/note", json=body)

    winners = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for version in range(3):
            bodies = [dict(version=version, body=f"{name} {version}") for name in ("x", "y")]
            results = sorted(pool.map(submit, bodies), key=lambda r: r.status_code)
            assert [r.status_code for r in results] == [200, 409]
            winner = results[0].json()
            assert winner["version"] == version + 1
            assert results[1].json()["error"]["current"] == winner
            winners.append(winner["value"])
    assert api.get(path).json()["annotations"][0]["body"] == winners[-1]
    history = api.get(base + "/history").json()
    assert [e["new"] for e in reversed(history) if e["field"] == "note"] == winners
