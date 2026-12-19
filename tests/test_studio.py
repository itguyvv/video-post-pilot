import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from vpp import app, engine, recipe
from vpp import core as c


class Studio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        home = patch.object(c, "HOME", self.base / "data")
        home.start()
        self.addCleanup(home.stop)
        self.video = self.base / "中文.mp4"
        self.video.write_bytes(b"placeholder")
        fp = patch.object(c, "frame", return_value="cover.jpg")
        fp.start()
        self.addCleanup(fp.stop)
        self.target = dict(
            site="视频号", account="studio", lang="zh", titleMax=16, descMax=100
        )
        self.cfg = c.configure(
            dict(
                c.DEFAULT, profiles=[dict(id="lab", name="lab", targets=[self.target])]
            )
        )
        (self.base / "publish.json").write_text(
            json.dumps(
                dict(
                    copy=dict(
                        zh=dict(
                            title="full", shortTitle="short", body="one\nMusic: test"
                        )
                    )
                )
            ),
            encoding="utf8",
        )
        self.job = c.prepare(self.base, "lab")[0]
        self.id = self.job["id"]

    def scheduled(self):
        from datetime import datetime, timezone

        from vpp import scheduler

        app.external(self.id, 1, "title", self.job["body"], "ok")
        spec = {
            key: "#" + key
            for key in "account video title body ready visibility visibilityText submit receipt".split()
        }
        spec["useDefaultCover"] = True
        folder = c.HOME / "recipes"
        folder.mkdir()
        self.rule = folder / (self.target["site"] + ".json")
        self.rule.write_text(json.dumps(spec))
        with patch.object(scheduler.time, "time", return_value=1000):
            return scheduler.plan(
                self.id, 2, datetime.fromtimestamp(1100, timezone.utc).isoformat()
            )

    def test_queued_once(self):
        from vpp import scheduler

        self.scheduled()
        with (
            patch.object(scheduler.time, "time", return_value=1101),
            patch.object(engine, "worker") as worker,
        ):
            scheduler.tick()
            scheduler.tick()
            self.assertEqual(worker.call_count, 1)

    def test_cancel(self):
        from vpp import scheduler

        job = self.scheduled()
        scheduler.cancel(self.id, job["rev"])
        with patch.object(engine, "worker") as worker:
            scheduler.tick()
            worker.assert_not_called()

    def test_changed_rule(self):
        from vpp import scheduler

        self.scheduled()
        self.rule.write_text(self.rule.read_text().replace("#submit", "#other"))
        with (
            patch.object(scheduler.time, "time", return_value=1101),
            patch.object(engine, "worker") as worker,
        ):
            scheduler.tick()
            worker.assert_not_called()
        with c.db() as conn:
            self.assertEqual(c.get(conn, self.id)["state"], "blocked")

    def test_expired(self):
        from vpp import scheduler

        self.scheduled()
        scheduler.tick()
        with c.db() as conn:
            self.assertEqual(c.get(conn, self.id)["state"], "blocked")

    def test_transient_network(self):
        from unittest.mock import Mock

        page = Mock()
        page.goto.side_effect = [Mock(status=503), Mock(status=200)]
        with patch.object(engine.time, "sleep"):
            engine.navigate(page, "https://example.org")
        self.assertEqual(page.goto.call_count, 2)
        page.goto.side_effect = [Mock(status=403)]
        with self.assertRaises(ValueError):
            engine.navigate(page, "https://example.org")
        self.assertEqual(page.goto.call_count, 3)

    def test_dedup(self):
        self.assertEqual(self.id, c.prepare(self.base, "lab")[0]["id"])
        self.assertEqual(self.job["title"], "short")

    def test_version_conflict(self):
        (self.base / "v2.mp4").write_bytes(b"new")
        with self.assertRaises(ValueError):
            c.prepare(self.base, "lab")

    def test_protect_credit(self):
        with self.assertRaises(ValueError):
            app.external(self.id, 1, "ok", "missing", "reviewed")

    def test_review_lock(self):
        with self.assertRaises(ValueError):
            c.change(self.id, 1, "running")
        app.external(self.id, 1, "title", self.job["body"], "approved")
        with self.assertRaises(ValueError):
            c.change(self.id, 1, "edit")
        c.change(self.id, 2, "running")
        with self.assertRaises(ValueError):
            c.change(self.id, 3, "running")
        c.change(self.id, 3, "unknown")
        with self.assertRaises(ValueError):
            c.change(self.id, 4, "running")

    def test_hash(self):
        app.external(self.id, 1, "title", self.job["body"], "ok")
        self.video.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            engine.launch(self.id, 2)

    def test_length(self):
        with self.assertRaises(ValueError):
            app.external(self.id, 1, "x" * 17, self.job["body"], "ok")

    def test_local_model(self):
        class Model(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                self.send_response(200)
                self.end_headers()
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                draft = json.loads(data["messages"][1]["content"])
                result = json.dumps(
                    dict(ok=True, title="ok", body=draft["body"], note="approved")
                )
                self.wfile.write(
                    json.dumps(
                        dict(choices=[dict(message=dict(content=result))])
                    ).encode()
                )

        with HTTPServer(("127.0.0.1", 0), Model) as s:
            threading.Thread(target=s.handle_request, daemon=True).start()
            c.configure(
                dict(
                    self.cfg,
                    mode="local",
                    url="http://127.0.0.1:" + str(s.server_port) + "/v1",
                    model="test",
                )
            )
            self.assertEqual(engine.review(self.id, 1)["state"], "reviewed")

    def test_api_guard(self):
        with app.server() as server:
            threading.Thread(target=server.handle_request, daemon=True).start()
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen("http://" + server.address + "/api", data=b"{}")
            self.assertEqual(ctx.exception.code, 403)

    def test_no_recipe(self):
        with self.assertRaises(ValueError):
            recipe.load(self.job)

    @unittest.skipUnless(os.getenv("VPP_BROWSER_TEST"), "Requires Chrome")
    def test_browser(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="chrome")
            page = b.new_page()
            page.route(
                "**/*",
                lambda r: r.fulfill(
                    content_type="text/html",
                    body="""<span id="account">studio</span>
   <input id="video" type="file" accept="video/*"><input type="text" id="title" placeholder="Title"><textarea id="body" placeholder="Description"></textarea>
   <div id="visibility">Private</div><div id="ready">Ready</div>
   <button id="submit" onclick="document.querySelector('#receipt').hidden=false">Submit</button>
   <span id="receipt" hidden>Saved</span>""",
                ),
            )
            page.goto(c.SITES["视频号"])
            self.assertTrue(engine.upload(page, self.job))
            self.assertEqual(engine.fill(page, self.job), ["title", "body"])
            spec = {
                k: "#" + k
                for k in "account video title body visibility ready submit receipt".split()
            }
            spec.update(visibilityText="Public", useDefaultCover=True)
            with self.assertRaises(ValueError):
                recipe.publish(page, self.job, spec)
            self.assertFalse(page.locator("#receipt").is_visible())
            spec["visibilityText"] = "Private"
            self.assertEqual(recipe.publish(page, self.job, spec), "Saved")
            b.close()
