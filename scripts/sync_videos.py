"""Download Demo List video attachments so the catalog can play them inline.

Usage: python3 scripts/sync_videos.py demo-source.ndjson
Videos go to media/<sha256>.mp4 and are registered in data/updates.json,
the same format server.py uses for uploads. Already-registered files are skipped.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server import atomic_write  # noqa: E402

BASE_TOKEN = "ZTbmb3NHxaKET5sqQamcRG09nNc"
TABLE_ID = "tblroGjlogbfG4ff"
COLUMNS = {"demo": "demo 视频", "codePolicy": "code policy demo视频"}


def download(record_id, token, folder):
    folder.mkdir()
    subprocess.run(["lark-cli", "base", "+record-download-attachment", "--as", "user",
                    "--base-token", BASE_TOKEN, "--table-id", TABLE_ID, "--record-id", record_id,
                    "--file-token", token, "--output", str(folder)],
                   check=True, stdout=subprocess.DEVNULL, cwd=ROOT)
    (path,) = folder.iterdir()
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ndjson", type=Path)
    rows = [json.loads(l) for l in parser.parse_args().ndjson.read_text().splitlines() if l.strip()]
    known = {d["id"] for d in json.loads((ROOT / "data/demos.json").read_text())["demos"]}
    dest = ROOT / "data/updates.json"
    updates = json.loads(dest.read_text())
    (ROOT / "media").mkdir(exist_ok=True)
    added = 0
    # lark-cli only writes under the cwd, /tmp or ~/files, so stage inside the repo.
    with tempfile.TemporaryDirectory(dir=ROOT / "media") as tmp:
        for row in rows:
            rid = row["record_id"]
            if rid not in known:
                continue
            for kind, col in COLUMNS.items():
                for att in row.get(col) or []:
                    ext = Path(att["name"]).suffix.lower()
                    videos = updates.setdefault(rid, {}).setdefault("videos", {}).setdefault(kind, [])
                    if ext not in (".mp4", ".webm") or any(v.get("token") == att["file_token"] for v in videos):
                        continue
                    part = download(rid, att["file_token"], Path(tmp) / att["file_token"])
                    data = part.read_bytes()
                    if not ((ext == ".mp4" and data[4:8] == b"ftyp") or (ext == ".webm" and data.startswith(bytes.fromhex("1a45dfa3")))):
                        print(f"跳过非视频文件 {rid} {att['name']}", file=sys.stderr)
                        continue
                    rel = "media/" + hashlib.sha256(data).hexdigest() + ext
                    if not (ROOT / rel).exists():
                        shutil.move(part, ROOT / rel)
                    videos.append({"name": att["name"], "path": rel, "token": att["file_token"]})
                    # Save after each file so an interrupted run keeps its progress.
                    atomic_write(dest, (json.dumps(updates, ensure_ascii=False, indent=2) + "\n").encode())
                    added += 1
                    print(f"已下载 {rid} {kind} {att['name']}")
    print(f"新增 {added} 个视频")


if __name__ == "__main__":
    main()
