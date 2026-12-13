"""Demo asset transfer client and optional standalone storage receiver (Python 3.9+)."""
import argparse
import hashlib
import hmac
import http.client
import json
import os
import re
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID

ROOT = Path(__file__).resolve().parent
ASSET_TYPES = {
    "vla": ("weights", "raw", "inference", "intervention"),
    "codePolicy": ("policy_data", "generated_code"),
    "codeSkill": ("skill", "toolkit"),
}
TYPES = frozenset(kind for kinds in ASSET_TYPES.values() for kind in kinds)
MAX_BYTES = 256 * 1024**3
ID = re.compile(r"[a-zA-Z0-9_-]{1,100}")


def respond(handler, status, data):
    payload = json.dumps(data, ensure_ascii=False).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    handler.wfile.write(payload)


def metadata(query, headers):
    demo, kind, name = (query[k][0] for k in ("id", "type", "name"))
    batch = str(UUID(query["batch"][0]))
    size = int(headers.get("Content-Length", "-1"))
    if not ID.fullmatch(demo) or kind not in TYPES or not 0 <= size <= MAX_BYTES:
        raise ValueError
    if len(name.encode()) > 2048 or re.search(r"[\\\x00-\x1f\x7f]", name):
        raise ValueError
    if any(part in ("", ".", "..") or len(part.encode()) > 255 for part in name.split("/")):
        raise ValueError
    return dict(id=demo, type=kind, name=name, batch=batch), size


def chunks(stream, size, digest):
    while size:
        buf = stream.read(min(size, 1024 * 1024))
        if not buf:
            raise OSError("Incomplete upload")
        digest.update(buf)
        size -= len(buf)
        yield buf


def save_file(root, item, size, stream):
    base = root / item["id"] / item["type"] / item["batch"]
    dest = base / item["name"]
    if not dest.resolve().is_relative_to(root.resolve()) or dest.is_symlink():
        raise ValueError
    dest.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            for buf in chunks(stream, size, digest):
                f.write(buf)
            f.close()
            # Publishing is atomic. A retry may reuse the same file but never replace it.
            try:
                os.link(tmp, dest)
            except FileExistsError:
                old = hashlib.sha256()
                with dest.open("rb") as existing:
                    for buf in iter(lambda: existing.read(1024 * 1024), b""):
                        old.update(buf)
                if old.digest() != digest.digest():
                    raise
        finally:
            tmp.unlink(missing_ok=True)
    return digest.hexdigest()


def targets():
    config = ROOT / "vla-servers.json"
    result = {"local": {"label": "本机存储", "id": "local"}}
    if config.exists():
        for target in json.loads(config.read_text()):
            key = target["id"]
            url = urlsplit(target["url"])
            if (not ID.fullmatch(key) or key in result or not target["label"].strip()
                    or not url.hostname or url.username is not None or url.query or url.fragment
                    or not ID.fullmatch(target["tokenEnv"])
                    or not (url.scheme == "https" or
                            (url.scheme == "http" and url.hostname in ("127.0.0.1", "localhost")))):
                raise ValueError("Invalid upload target")
            result[key] = target
    return result


def remote(target, item=None, size=0, stream=None):
    url = urlsplit(target["url"])
    token = os.environ.get(target["tokenEnv"], "")
    if not token:
        raise ConnectionError("Missing token")
    cls = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    digest = hashlib.sha256()
    with closing(cls(url.hostname, url.port, timeout=120 if item else 8)) as conn:
        path = url.path.rstrip("/") + ("/files?" + urlencode(item) if item else "/health")
        conn.putrequest("PUT" if item else "GET", path)
        conn.putheader("Authorization", "Bearer " + token)
        conn.putheader("Content-Length", str(size))
        conn.endheaders()
        if item:
            for buf in chunks(stream, size, digest):
                conn.send(buf)
        response = conn.getresponse()
        if response.status == 409:
            raise FileExistsError
        if response.status not in (200, 201):
            raise ConnectionError("Storage rejected request")
        try:
            receipt = json.loads(response.read(4096))
        except ValueError as error:
            raise ConnectionError("Invalid receipt") from error
        if not isinstance(receipt, dict) or receipt.get("service") != "vla-storage-v1":
            raise ConnectionError("Unexpected service")
        if item and (receipt.get("sha256") != digest.hexdigest() or receipt.get("size") != size):
            raise ConnectionError("Checksum mismatch")
    return digest.hexdigest()


def history(folder, demo, category, entry=None):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(folder / "uploads.sqlite3")) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS uploads (
            id TEXT, type TEXT, batch TEXT, name TEXT, destination TEXT, label TEXT,
            size INTEGER, sha256 TEXT, saved TEXT,
            PRIMARY KEY(id, type, batch, name, destination))""")
        if entry:
            db.execute("""INSERT OR IGNORE INTO uploads VALUES
                (:id,:type,:batch,:name,:destination,:label,:size,:sha256,:saved)""", entry)
            return
        # Constrain the query before LIMIT so a large dataset cannot hide other categories.
        kinds = ASSET_TYPES[category]
        placeholders = ",".join("?" for _ in kinds)
        where = f"FROM uploads WHERE id=? AND type IN ({placeholders})"
        args = (demo, *kinds)
        return {
            "summary": {row["type"]: dict(row) for row in db.execute(
                f"SELECT type,count(*) AS count,sum(size) AS size {where} GROUP BY type", args)},
            "recent": [dict(row) for row in db.execute(
                f"SELECT * {where} ORDER BY rowid DESC LIMIT 100", args)]
        }


def handle(handler, action, query, demo, category):
    folder = Path(os.environ.get("VLA_DATA_DIR", ROOT / ".vla")).expanduser().resolve()
    try:
        if category not in ASSET_TYPES:
            return respond(handler, 400, {"error": "请选择正确的资料分类。"})
        servers = targets()
        if action == "list":
            info = history(folder, demo, category)
            info["servers"] = [dict(id=t["id"], label=t["label"],
                                    ready=t["id"] == "local" or bool(os.getenv(t["tokenEnv"])))
                               for t in servers.values()]
            return respond(handler, 200, info)
        target = servers[query["server"][0]]
        local = target["id"] == "local"
        if action == "check":
            if local:
                (folder / "files").mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryFile(dir=folder / "files"):
                    pass
            else:
                remote(target)
            return respond(handler, 200, {"ok": True})
        if action != "upload":
            return handler.send_error(404)
        item, size = metadata(query, handler.headers)
        if item["type"] not in ASSET_TYPES[category]:
            return respond(handler, 400, {"error": "文件类型与所选资料分类不匹配。"})
        if local:
            sha = save_file(folder / "files", item, size, handler.rfile)
        else:
            sha = remote(target, item, size, handler.rfile)
        entry = dict(item, destination=target["id"], label=target["label"], size=size,
                     sha256=sha, saved=datetime.now(timezone.utc).isoformat())
        history(folder, demo, category, entry)
        return respond(handler, 201, entry)
    except FileExistsError:
        return respond(handler, 409, {"error": "同一批次已有同名文件，请重新选择文件后再上传。"})
    except (ValueError, KeyError, TypeError, AttributeError):
        return respond(handler, 400, {"error": "请检查服务器配置、文件路径和大小（单文件上限 256 GiB）。"})
    except (OSError, http.client.HTTPException, sqlite3.Error):
        return respond(handler, 502, {"error": "传输或存储失败，请检查连接、令牌、磁盘空间和写入权限。"})


class Receiver(BaseHTTPRequestHandler):
    """Run separately on a storage host behind HTTPS or a private SSH tunnel."""

    def authorized(self):
        actual = self.headers.get("Authorization", "").encode()
        if hmac.compare_digest(actual, ("Bearer " + self.server.token).encode()):
            return True
        self.send_error(401)
        return False

    def do_GET(self):
        if not self.authorized():
            return
        if self.path != "/health":
            return self.send_error(404)
        try:
            with tempfile.TemporaryFile(dir=self.server.storage):
                pass
        except OSError:
            return self.send_error(507)
        respond(self, 200, {"service": "vla-storage-v1"})

    def do_PUT(self):
        if not self.authorized():
            return
        self.connection.settimeout(120)
        route = urlsplit(self.path)
        if route.path != "/files":
            return self.send_error(404)
        try:
            item, size = metadata(parse_qs(route.query), self.headers)
            sha = save_file(self.server.storage, item, size, self.rfile)
        except (KeyError, ValueError):
            return self.send_error(400)
        except FileExistsError:
            return self.send_error(409)
        except OSError:
            return self.send_error(507)
        respond(self, 201, {"service": "vla-storage-v1", "sha256": sha, "size": size})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Demo 资料接收服务")
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8788)
    args = parser.parse_args()
    token = os.getenv("VLA_RECEIVER_TOKEN")
    if not token:
        parser.error("请先设置 VLA_RECEIVER_TOKEN")
    args.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Receiver) as server:
        server.storage = args.directory.resolve()
        server.token = token
        server.serve_forever()
