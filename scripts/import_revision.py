"""Import a DRM revision via the same HTTP service as the UI."""

import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def main():
    cli = argparse.ArgumentParser(description="上傳檔案並直接建立 DRM 版本")
    cli.add_argument("file", type=Path)
    cli.add_argument("--base", required=True, help="含部署前綴的服務網址")
    cli.add_argument("--node", required=True)
    project = cli.add_mutually_exclusive_group(required=True)
    project.add_argument("--new", help="新 Project 名稱")
    project.add_argument("--project-id", help="既有 Project ID")
    cli.add_argument("--due", action="append", required=True, help="EDA 工具名稱=YYYY-MM-DD")
    cli.add_argument("--commit", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--accept-excerpt", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    base = args.base.rstrip("/") + "/api/v1/"

    try:
        with urlopen(base + "nodes", timeout=60) as response:
            nodes = json.load(response)["nodes"]
        node = next((n for n in nodes if n["name"] == args.node and n["enabled"]), None)
        if node is None:
            cli.error("查無此 Node 或已停用")
        deadlines = dict(item.rsplit("=", 1) for item in args.due)
        if set(deadlines) != {t["name"] for t in node["tools"]} or len(deadlines) != len(args.due):
            cli.error("到期日須逐一指定 " + ", ".join(t["name"] for t in node["tools"]))
        target = {
            "node_id": node["id"],
            "node_version": node["version"],
            "deadlines": {t["id"]: deadlines[t["name"]] for t in node["tools"]},
        }
        if args.new is not None:
            target["project_name"] = args.new
        else:
            target["project_id"] = args.project_id
        params = urlencode({"filename": args.file.name, "target": json.dumps(target)})
        with args.file.open("rb") as stream:
            headers = {
                "Content-Type": "application/octet-stream",
                "Content-Length": str(args.file.stat().st_size),
            }
            request = Request(base + "imports?" + params, data=stream, headers=headers)
            with urlopen(request, timeout=None) as response:
                print(json.dumps(json.load(response), ensure_ascii=False))
    except HTTPError as exc:
        try:
            message = json.load(exc)["error"]["message"]
        except (KeyError, ValueError, TypeError):
            message = "匯入失敗"
        cli.error(f"HTTP {exc.code} {message}")
    except (OSError, ValueError, KeyError):
        cli.error("請確認檔案、服務網址與日期參數")


if __name__ == "__main__":
    main()
