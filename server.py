"""Local Demo editor. Run from any directory with python3 server.py."""
import argparse
import hashlib
import json
import math
import os
import re
import tempfile
from uuid import UUID, uuid4
from threading import Lock
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import vla

ROOT = Path(__file__).resolve().parent
LIMIT = 50 * 1024 * 1024
UPDATE_LOCK = Lock()
METRICS = {"successPct", "codePolicySuccessPct", "codeSkillSuccessPct", "completionSeconds", "rms", "p95", "peak"}
# Video category -> optimization methods it may be tagged with. Mirrors CATEGORIES in integration.js.
OPTS = {"demo": {"finetune", "rtc", "dagger", "rl", "bspline", "smooth"}, "codePolicy": {"harness"},
        "codeSkill": set()}


VIDEO_KIND = {"vla": "demo", "codePolicy": "codePolicy", "codeSkill": "codeSkill"}
SUCCESS_METRIC = {"vla": "successPct", "codePolicy": "codePolicySuccessPct", "codeSkill": "codeSkillSuccessPct"}


class Editor(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def allowed_read(self):
        path = urlsplit(self.path).path
        return path in {"/", "/index.html", "/manage.html", "/integration.js", "/vla.js",
                        "/data/demos.json", "/data/custom-demos.json", "/data/updates.json"} or re.fullmatch(
            r"/media/[a-f0-9]{64}\.(mp4|webm)", path)

    def send_head(self):
        if not self.allowed_read():
            self.send_error(404)
            return None
        return super().send_head()

    def create_demo(self):
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= 8192:
                return self.send_error(413)
            values = json.loads(self.rfile.read(size))
            if not isinstance(values, dict) or values.keys() - {"name", "descriptionZh", "requestId", "category"}:
                raise ValueError
            if "category" in values and values["category"] not in VIDEO_KIND:
                raise ValueError
            name = values["name"].strip()
            description = values.get("descriptionZh", "").strip()
            if not name or len(name) > 160 or len(description) > 1000:
                raise ValueError
            uid = UUID(values["requestId"]) if "requestId" in values else uuid4()
        except (ValueError, AttributeError, TypeError, KeyError, UnicodeError):
            return self.send_error(400, "Invalid demo input")
        record = {"id": "local-" + str(uid), "name": name, "descriptionZh": description}
        if "category" in values:
            record["category"] = values["category"]
        path = ROOT / "data/custom-demos.json"
        with UPDATE_LOCK:
            records = json.loads(path.read_text())
            existing = next((r for r in records if r["id"] == record["id"]), None)
            if existing and existing != record:
                return self.send_error(409, "Request ID already used")
            if not existing:
                records.append(record)
                atomic_write(path, (json.dumps(records, ensure_ascii=False, indent=2) + "\n").encode())
        data = json.dumps(record, ensure_ascii=False).encode()
        self.send_response(200 if existing else 201)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        host = self.headers.get("Host", "")
        if host not in {f"{h}:{self.server.server_port}" for h in ("localhost", "127.0.0.1")} or self.headers.get("Origin") != "http://" + host:
            return self.send_error(403)
        route = urlsplit(self.path)
        if route.path == "/api/demos":
            return self.create_demo()
        query = parse_qs(route.query)
        demo = query.get("id", [""])[0]
        records = json.loads((ROOT / "data/demos.json").read_text())["demos"]
        records += json.loads((ROOT / "data/custom-demos.json").read_text())
        task = next((r for r in records if r["id"] == demo), None)
        if not task:
            return self.send_error(404, "Unknown demo ID")
        # Older tasks may have multiple video categories. Only explicitly classified tasks are fixed.
        category = task.get("category")
        if category:
            if route.path.startswith("/api/assets/") and query.get("category", [""])[0] != category:
                return self.send_error(400, "Task category mismatch")
            if route.path.startswith("/api/vla/") and category != "vla":
                return self.send_error(400, "Task category mismatch")
            if route.path == "/api/video" and query.get("kind", [""])[0] != VIDEO_KIND[category]:
                return self.send_error(400, "Task category mismatch")
        if route.path.startswith("/api/assets/"):
            return vla.handle(self, route.path[len("/api/assets/"):], query, demo, query.get("category", [""])[0])
        if route.path.startswith("/api/vla/"):
            return vla.handle(self, route.path[len("/api/vla/"):], query, demo, "vla")
        if route.path not in {"/api/video", "/api/metrics"}:
            return self.send_error(404)
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= (4096 if route.path == "/api/metrics" else LIMIT):
                return self.send_error(413)
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError("Incomplete request")
            with UPDATE_LOCK:
                dest = ROOT / "data/updates.json"
                updates = json.loads(dest.read_text())
                entry = updates.setdefault(demo, {})
                if route.path == "/api/metrics":
                    values = json.loads(body)
                    if not isinstance(values, dict) or not values or values.keys() - METRICS:
                        raise ValueError("Unknown or empty metrics")
                    if category and any(k in SUCCESS_METRIC.values() and k != SUCCESS_METRIC[category] for k in values):
                        raise ValueError("Wrong category for success rate")
                    for key, val in values.items():
                        if type(val) not in (float, int) or not 0 <= val < math.inf or (key.lower().endswith("successpct") and val > 100):
                            raise ValueError("Metric is outside its range")
                    entry.setdefault("metrics", {}).update(values)
                else:
                    kind = query.get("kind", [""])[0]
                    name = query.get("name", [""])[0]
                    ext = Path(name).suffix.lower()
                    opts = [o for o in query.get("opts", [""])[0].split(",") if o]
                    rate = query.get("successPct", [""])[0]
                    rate = float(rate) if rate else None
                    if kind not in OPTS or set(opts) - OPTS[kind] or (rate is not None and not 0 <= rate <= 100):
                        raise ValueError("Unknown category, method or success rate")
                    if len(name) > 255 or not (
                        (ext == ".mp4" and body[4:8] == b"ftyp") or
                        (ext == ".webm" and body.startswith(bytes.fromhex("1a45dfa3")))
                    ):
                        raise ValueError("Expected MP4 or WebM and a valid video type")
                    rel = "media/" + hashlib.sha256(body).hexdigest() + ext
                    (ROOT / "media").mkdir(exist_ok=True)
                    if not (ROOT / rel).exists():
                        atomic_write(ROOT / rel, body)
                    videos = entry.setdefault("videos", {}).setdefault(kind, [])
                    item = {"name": Path(name).name, "path": rel, "opts": sorted(opts)}
                    if rate is not None:
                        item["successPct"] = rate
                    # Same file with different tags is a different experiment, so dedupe on both;
                    # re-uploading the same pair updates its success rate.
                    same = next((v for v in videos if v["path"] == rel and v.get("opts") == item["opts"]), None)
                    if same:
                        same.update(item)
                    else:
                        videos.append(item)
                atomic_write(dest, (json.dumps(updates, ensure_ascii=False, indent=2) + "\n").encode())
        except (ValueError, UnicodeError):
            return self.send_error(400, "Invalid metric or video input")
        self.send_response(204)
        self.end_headers()


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--port", default=8765, type=int)
    args.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets the LAN browse; uploads stay local-only")
    opts = args.parse_args()
    print(f"Demo 平台 http://{'127.0.0.1' if opts.host == '0.0.0.0' else opts.host}:{opts.port}/", flush=True)
    ThreadingHTTPServer((opts.host, opts.port), Editor).serve_forever()
