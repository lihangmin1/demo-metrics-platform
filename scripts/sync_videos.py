"""Register videos from a local directory arranged as <task id>/<category>/<filename>."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server import OPTS, VIDEO_KIND, atomic_write  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if not args.directory.is_dir():
        parser.error("请选择本地视频目录")
    tasks = json.loads((ROOT / "data/demos.json").read_text())["demos"]
    tasks += json.loads((ROOT / "data/custom-demos.json").read_text())
    dest = ROOT / "data/updates.json"
    updates = json.loads(dest.read_text())
    (ROOT / "media").mkdir(exist_ok=True)
    added = 0
    for task in tasks:
        for kind in OPTS:
            if task.get("category") and VIDEO_KIND[task["category"]] != kind:
                continue
            for path in sorted((args.directory / task["id"] / kind).glob("*")):
                ext = path.suffix.lower()
                if not path.is_file() or ext not in (".mp4", ".webm"):
                    continue
                data = path.read_bytes()
                if not ((ext == ".mp4" and data[4:8] == b"ftyp") or
                        (ext == ".webm" and data.startswith(bytes.fromhex("1a45dfa3")))):
                    continue
                rel = "media/" + hashlib.sha256(data).hexdigest() + ext
                videos = updates.setdefault(task["id"], {}).setdefault("videos", {}).setdefault(kind, [])
                if not (ROOT / rel).exists():
                    atomic_write(ROOT / rel, data)
                if not any(v["path"] == rel for v in videos):
                    videos.append({"name": path.name, "path": rel})
                    added += 1
    if added:
        atomic_write(dest, (json.dumps(updates, ensure_ascii=False, indent=2) + "\n").encode())
    print(f"新增 {added} 个视频")


if __name__ == "__main__":
    main()
