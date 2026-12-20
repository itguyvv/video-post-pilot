"""Run the same publication checks with browser networking disabled."""

import tempfile
from pathlib import Path

from . import core as c
from . import recipe

HTML = """<!doctype html><meta charset="UTF-8">
<style>label{display:block;width:280px;color:#16354d;background:white;padding:12px;font:600 22px Arial}</style>
<span id="account">Example Studio</span>
<dialog open><b>功能介绍</b><button onclick="this.parentElement.close()">关闭引导</button></dialog>
<input id="video" type="file" accept="video/*">
<label for="copy">Video summary</label><textarea id="copy"></textarea>
<label for="headline">Headline</label><input type="text" id="headline">
<div id="visibility">Private</div><div id="ready" hidden>Ready</div>
<button id="submit" onclick="window.sent++;document.querySelector('#receipt').hidden=false">Simulate</button>
<span id="receipt" hidden>LOCAL-OK</span>
<script>
window.sent=0
document.querySelector('#headline').addEventListener('input',()=>{
 const original=document.querySelector('#headline')
 const next=document.createElement('input')
 next.type='text';next.id='headline'
 setTimeout(()=>{original.replaceWith(next);document.querySelector('#ready').hidden=false},60)
},{once:true})
</script>"""


def run(use_model=False):
    from playwright.sync_api import sync_playwright

    steps = []

    def demo(cfg, need, crops):
        c.require(
            len(crops) == len(need) and all(im.startswith(b"\x89PNG") for im in crops),
            "未收到演练图像",
        )
        return dict(action="map", fields={k: i for i, k in enumerate(sorted(need))})

    with c.db() as conn:
        cfg = c.get(conn)
    if use_model:
        c.require(cfg.get("vision"), "请先开启视觉辅助")
    else:
        cfg = {"vision": True}
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        for channel in ("chrome", "msedge", None):
            try:
                browser = pw.chromium.launch(channel=channel, headless=True)
                break
            except Exception:
                if channel is None:
                    raise ValueError("需要安装 Chrome、Edge 或 Playwright Chromium")
        try:
            f = Path(folder) / "example.mp4"
            f.write_bytes(b"fixture only")
            job = dict(
                target=dict(site="YouTube", account="Example Studio"),
                title="Mountain light",
                body="A morning in the Alps.",
                video=str(f),
            )
            spec = {
                key: "#" + key
                for key in "account video title body ready visibility submit receipt".split()
            }
            spec.update(
                visibilityText="Private", useDefaultCover=True, recoverFields=True
            )
            ctx = browser.new_context(offline=True, service_workers="block")
            page = ctx.new_page()
            page.set_default_timeout(3500)
            ctx.route("**/*", lambda r: r.fulfill(content_type="text/html", body=HTML))
            page.goto(c.SITES[job["target"]["site"]])
            steps.append("启动隔离浏览器，使用模拟页面")
            receipt = recipe.publish(
                page,
                job,
                spec,
                cfg=cfg,
                record=steps.append,
                ask=None if use_model else demo,
            )
            c.require(
                page.locator("#headline").input_value() == job["title"]
                and page.locator("#copy").input_value() == job["body"],
                "字段识别结果不正确",
            )
            c.require(
                receipt == "LOCAL-OK" and page.evaluate("window.sent") == 1,
                "模拟回执异常",
            )
            steps.append("收到本地模拟回执 LOCAL-OK")
            return dict(steps=steps, mode=cfg.get("mode", "fixture"), submissions=1)
        finally:
            browser.close()
