import hashlib
import http.client
import io
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

import server
import vla


class TestTransfer(unittest.TestCase):
    def start(self, handler):
        class Quiet(handler):
            def log_message(self, *args):
                pass
        http = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
        threading.Thread(target=http.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        return http

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = self.root = Path(tmp.name)
        for p in (patch.object(server, "ROOT", root), patch.object(vla, "ROOT", root),
                  patch.dict(os.environ, VLA_DATA_DIR=str(root / "store"), TEST_TOKEN="test-only")):
            p.start()
            self.addCleanup(p.stop)
        (root / "data").mkdir()
        for name, value in [("custom-demos", []), ("updates", {}), ("demos", {"demos": [{"id": "demo"}]})]:
            (root / "data" / (name + ".json")).write_text(json.dumps(value))
        self.remote = self.start(vla.Receiver)
        self.remote.storage = root / "remote"
        self.remote.storage.mkdir()
        self.remote.token = "test-only"
        (root / "vla-servers.json").write_text(json.dumps([dict(
            id="lab", label="测试", url="http://127.0.0.1:" + str(self.remote.server_port), tokenEnv="TEST_TOKEN")]))
        self.port = self.start(server.Editor).server_port
        self.origin = "http://127.0.0.1:" + str(self.port)
        self.demo = json.loads(self.post("demos", b'{"name":"example"}', 201))["id"]
        self.params = dict(id=self.demo, type="weights", batch=str(uuid4()), name="权重/params/1", server="lab")

    def post(self, path, body=b"", expected=200, origin=None, **query):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            conn.request("POST", "/api/" + path + "?" + urlencode(query), body, {"Origin": origin or self.origin})
            res = conn.getresponse()
            data = res.read()
            self.assertEqual(res.status, expected, data[:300])
            return data
        finally:
            conn.close()

    def test_transfer_and_history(self):
        for dest in ("local", "lab"):
            self.post("vla/check", id=self.demo, server=dest)
            for kind in vla.ASSET_TYPES["vla"]:
                params = dict(self.params, server=dest, type=kind)
                data = ("样例-" + kind).encode()
                for _ in range(2):
                    entry = json.loads(self.post("vla/upload", data, 201, **params))
                    self.assertEqual(entry["sha256"], hashlib.sha256(data).hexdigest())
                self.post("vla/upload", b"changed", 409, **params)
                folder = self.root / ("remote" if dest == "lab" else "store/files")
                self.assertEqual((folder / self.demo / kind / params["batch"] / params["name"]).read_bytes(), data)
        result = self.post("vla/list", id=self.demo)
        self.assertNotIn(b"test-only", result)
        self.assertEqual(len(json.loads(result)["recent"]), 8)
        self.assertEqual(json.loads(self.post("vla/list", id="demo"))["recent"], [])

    def test_asset_categories(self):
        cases = {
            "vla": {"weights": "params/0", "raw": "raw.mcap", "inference": "run.json", "intervention": "dagger.json"},
            "codePolicy": {"policy_data": "scene/data.json", "generated_code": "src/main.py"},
            "codeSkill": {"skill": "pick/SKILL.md", "toolkit": "tools/helpers.zip"},
        }
        for category, kinds in cases.items():
            for dest in ("local", "lab"):
                self.post("assets/check", id=self.demo, category=category, server=dest)
                for kind, filename in kinds.items():
                    params = dict(self.params, category=category, server=dest, type=kind, name=filename)
                    data = ("example " + kind).encode()
                    self.post("assets/upload", data, 201, **params)
                    root = self.root / ("remote" if dest == "lab" else "store/files")
                    self.assertEqual((root / self.demo / kind / params["batch"] / filename).read_bytes(), data)
        for category, kinds in cases.items():
            result = json.loads(self.post("assets/list", id=self.demo, category=category))
            self.assertEqual(set(result["summary"]), set(kinds))
            self.assertEqual({r["type"] for r in result["recent"]}, set(kinds))
            self.assertEqual(len(result["recent"]), len(kinds) * 2)
            for kind in vla.TYPES.difference(kinds):
                self.post("assets/upload", b"wrong", 400, **dict(self.params, category=category, type=kind))
        self.assertEqual(len(json.loads(self.post("vla/list", id=self.demo))["recent"]), 8)
        self.post("vla/upload", b"wrong", 400, **dict(self.params, type="toolkit"))
        self.post("assets/list", id=self.demo, category="unknown", expected=400)
        self.assertFalse(json.loads(self.post("assets/list", id="demo", category="codeSkill"))["recent"])

    def test_large_remote(self):
        data = b"w" * (51 * 1024 ** 2)
        entry = json.loads(self.post("vla/upload", data, 201, **self.params))
        self.assertEqual(entry["sha256"], hashlib.sha256(data).hexdigest())
        self.assertFalse((self.root / "store/files").exists())

    def test_rejections(self):
        for key, value in [("name", "../bad"), ("name", "/bad"), ("type", "x"), ("server", "other")]:
            self.post("vla/upload", b"invalid", 400, **dict(self.params, **{key: value}))
        self.post("vla/upload", b"x", 404, **dict(self.params, id="unknown"))
        self.post("vla/list", id=self.demo, expected=403, origin="https://example.org")
        self.remote.token = "different"
        self.post("vla/check", id=self.demo, server="lab", expected=502)
        self.post("vla/upload", b"x", 502, **self.params)
        self.assertFalse(json.loads(self.post("vla/list", id=self.demo))["recent"])
        with self.assertRaises(OSError):
            vla.save_file(self.root, self.params, 50, io.BytesIO(b"incomplete"))
        self.assertFalse(list((self.root / self.demo).rglob("*1")))

    def test_dagger_only_for_vla(self):
        params = dict(id=self.demo, name="dagger.mp4", opts="finetune,dagger")
        self.post("video", b"1234ftyp", 204, kind="demo", **params)
        for category in ("codePolicy", "codeSkill"):
            self.post("video", b"1234ftyp", 400, kind=category, **dict(params, opts="dagger"))
        videos = json.loads((self.root / "data/updates.json").read_text())[self.demo]["videos"]
        self.assertEqual(set(videos), {"demo"})
        self.assertEqual(videos["demo"][0]["opts"], ["dagger", "finetune"])

    def test_task_categories(self):
        for category, kind in server.VIDEO_KIND.items():
            payload = json.dumps({"name": "同名任务", "category": category}).encode()
            task = json.loads(self.post("demos", payload, 201))
            self.assertEqual(task["category"], category)
            self.assertEqual(json.loads((self.root / "data/custom-demos.json").read_text())[-1], task)
            for other, video_kind in server.VIDEO_KIND.items():
                match = other == category
                self.post("assets/list", id=task["id"], category=other, expected=200 if match else 400)
                self.post("video", b"1234ftyp", 204 if match else 400, id=task["id"], kind=video_kind, name="clip.mp4")
                metric = json.dumps({server.SUCCESS_METRIC[other]: 85}).encode()
                self.post("metrics", metric, 204 if match else 400, id=task["id"])
            self.post("vla/list", id=task["id"], expected=200 if category == "vla" else 400)
        self.post("demos", b'{"name":"test","category":"other"}', 400)

    def test_publish_without_files(self):
        request = json.dumps({"name": "只发布任务", "requestId": str(uuid4())}).encode()
        record = json.loads(self.post("demos", request, 201))
        self.assertEqual(record["descriptionZh"], "")
        self.assertEqual(json.loads(self.post("demos", request)), record)
        tasks = json.loads((self.root / "data/custom-demos.json").read_text())
        self.assertEqual(tasks.count(record), 1)
        self.assertEqual(json.loads((self.root / "data/updates.json").read_text()), {})
        self.assertFalse((self.root / "media").exists())
        self.assertFalse((self.root / "store").exists())

    def test_existing_flows(self):
        self.post("metrics", b'{"successPct":0}', 204, id=self.demo)
        self.post("video", b"1234ftyp", 204, id=self.demo, kind="demo", name="clip.mp4")
        entry = json.loads((self.root / "data/updates.json").read_text())[self.demo]
        self.assertEqual(entry["metrics"]["successPct"], 0)
        self.assertEqual(len(entry["videos"]["demo"]), 1)
