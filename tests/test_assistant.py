import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from vpp import assistant, engine, rehearsal, vision
from vpp import core as c


class Decisions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        ctx = patch.object(c, "HOME", Path(temp.name))
        ctx.start()
        self.addCleanup(ctx.stop)

    def test_denied_actions(self):
        for action in ("submit", "delete", "click", "navigate", "upload", ""):
            with self.assertRaises(ValueError):
                vision.validate({"action": action}, [], 1)

    def test_invalid_mapping(self):
        for ids in ((0, 0), (1, 2), (-1, 0), (False, 1), ("0", 1)):
            with self.assertRaises(ValueError):
                vision.validate(
                    dict(action="map", fields=dict(zip(["title", "body"], ids))),
                    ["title", "body"],
                    2,
                )

    def test_no_screenshot_without_permission(self):
        with self.assertRaises(ValueError):
            vision.decide({"mode": "cloud"}, ["title"], [b"png"])

    def test_request_only_once(self):
        with c.db() as conn:
            vision.init(conn)
            conn.execute(
                "insert into observations values(?,?,?,NULL)",
                (
                    "sample",
                    time.time() + 30,
                    json.dumps(dict(need=["body"], crops=["img"])),
                ),
            )
        self.assertEqual(len(vision.pending()), 1)
        vision.resolve("sample", dict(action="pause"))
        with self.assertRaises(ValueError):
            vision.resolve("sample", dict(action="pause"))
        self.assertEqual(vision.pending(), [])

    def test_model_correction(self):
        c.configure(dict(c.DEFAULT, mode="local"))
        with c.db() as conn:
            c.save(
                conn,
                dict(
                    id="job",
                    state="draft",
                    rev=1,
                    brand="demo",
                    title="test",
                    body="Music: x",
                    target=dict(site="demo", lang="en", titleMax=4),
                    required=["Music: x"],
                ),
            )
        wrong = dict(ok=True, title="too long", body="oops", note="no")
        fixed = dict(ok=True, title="lake", body="Music: x", note="ok")
        with patch.object(engine, "chat", side_effect=[wrong, fixed]) as chat:
            saved = engine.review("job", 1)
            self.assertEqual(chat.call_count, 2)
            self.assertEqual(saved["title"], "lake")
            self.assertEqual(saved["rev"], 2)

    def test_no_model_override(self):
        with patch.object(engine, "chat", return_value=dict(action="submit")):
            with self.assertRaises(ValueError):
                vision.decide(dict(mode="local", vision=True), ["body"], [b"png"])


@unittest.skipUnless(os.getenv("VPP_BROWSER_TEST"), "Requires Chrome")
class Chrome(unittest.TestCase):
    def test_recovery(self):
        result = rehearsal.run()
        self.assertEqual(result["submissions"], 1)
        self.assertTrue(any("重新定位" in s for s in result["steps"]))

    def test_interlocks(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(offline=True)
            page.route(
                "**/*",
                lambda r: r.fulfill(content_type="text/html", body="<main></main>"),
            )
            job = {
                "target": {"site": "YouTube"},
                "body": "Description",
                "title": "Lake",
            }
            page.goto(c.SITES["YouTube"])
            for html in [
                "<input type=password>",
                "<dialog open>功能介绍 版权声明<button>关闭引导</button></dialog>",
                "<span>安全验证</span>",
            ]:
                page.set_content(html)
                with self.assertRaises(ValueError):
                    assistant.guide(page, job, lambda m: None)
            page.set_content(
                '<input placeholder="Title" value="Do not overwrite"><textarea placeholder="Description"></textarea>'
            )
            with self.assertRaises(ValueError):
                assistant.complete(page, job, lambda: None, {}, lambda m: None)
            self.assertEqual(page.locator("input").input_value(), "Do not overwrite")
            page.set_content(
                '<input placeholder="Title" maxlength="2"><textarea placeholder="Description"></textarea>'
            )
            with self.assertRaises(ValueError):
                assistant.complete(page, job, lambda: None, {}, lambda m: None)
            page.set_content(
                '<label for="editor">Headline</label><input id="editor"><input placeholder="Search"><input type="email">'
            )

            def change(cfg, need, crops):
                self.assertEqual(len(crops), 1)
                page.locator("label").evaluate("el=>el.innerText='Location'")
                return dict(action="map", fields=dict(title=0))

            with self.assertRaises(ValueError):
                assistant.match(
                    page,
                    job,
                    ["title"],
                    dict(vision=True),
                    lambda m: None,
                    lambda: None,
                    [],
                    change,
                )
            self.assertEqual(page.locator("#editor").input_value(), "")
            browser.close()
