import json

from ..resources import DIFF

RAW = DIFF.read_bytes()


def params(project=None):
    target = {"node_id": 1, "deadlines": {"1": "2026-12-23", "2": "2026-12-25"}}
    target.update({"project_id": project} if project else {"project_name": " Test "})
    return {"target": json.dumps(target), "filename": "Example.CPreport"}


def upload(api, options=None, raw=RAW):
    response = api.post("imports", params=options or params(), content=raw)
    assert response.status_code == 200, response.text
    return response.json()
