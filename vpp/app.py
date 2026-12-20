import argparse
import json
import secrets
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import core as c
from . import engine as e
from . import scheduler, vision

WEB = Path(__file__).parent / "web"


def pick(kind):
    import tkinter as tk
    from tkinter import filedialog

    window = tk.Tk()
    window.withdraw()
    window.attributes("-topmost", True)
    try:
        if kind == "dir":
            return filedialog.askdirectory(parent=window)
        return filedialog.askopenfilename(
            parent=window, filetypes=[("Video", "*.mp4 *.mov *.m4v *.webm")]
        )
    finally:
        window.destroy()


def dispatch(q):
    a = q["op"]
    if a == "rehearse":
        from .rehearsal import run

        return run()
    if a == "state":
        with c.db() as conn:
            return dict(
                config=c.get(conn),
                jobs=[dict(j, issues=c.problems(j)) for j in c.jobs(conn)],
                sites=c.SITES,
            )
    if a == "config":
        return c.configure(q["config"])
    if a == "pick":
        return pick(q["kind"])
    if a == "discover":
        return c.discover(q["path"])[2]
    if a == "prepare":
        return c.prepare(q["path"], q["profile"], q.get("choices"))
    if a == "login":
        with c.db() as conn:
            target = next(
                t
                for p in c.get(conn)["profiles"]
                for t in p["targets"]
                if t == q["target"]
            )
        threading.Thread(
            target=e.worker, args=({"target": target}, True), daemon=True
        ).start()
        return True
    if a == "folder":
        with c.db() as conn:
            j = c.get(conn, q["id"])
        f = str(Path(j["cover"]).parent)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", j["cover"]])
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", f])
        return True
    id, rev = q["id"], q["rev"]
    if a == "schedule":
        return scheduler.plan(id, rev, q["when"])
    if a == "cancel":
        return scheduler.cancel(id, rev)
    if a == "review":
        return e.review(id, rev)
    if a == "launch":
        return e.launch(id, rev)
    if a == "edit":
        return c.change(id, rev, "edit", q["title"], q["body"])
    if a in ("submitted", "draft"):
        return c.change(id, rev, a, note="人工确认")
    raise ValueError("Unknown request")


def server():
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, data, mime="application/json", status=200):
            self.send_response(status)
            for k, v in [
                ("Content-Type", mime),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
                ("Referrer-Policy", "no-referrer"),
                (
                    "Content-Security-Policy",
                    "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
                ),
            ]:
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def valid(self):
            return self.headers.get("Host") == self.server.address

        def do_GET(self):
            if not self.valid():
                return self.send_error(403)
            if self.path in ("/", "/app.js", "/style.css"):
                self.send(
                    (WEB / (self.path[1:] or "index.html")).read_bytes(),
                    {
                        "/": "text/html; charset=UTF-8",
                        "/app.js": "text/javascript; charset=UTF-8",
                        "/style.css": "text/css",
                    }[self.path],
                )
            else:
                self.send_error(404)

        def do_POST(self):
            if (
                not self.valid()
                or self.path != "/api"
                or self.headers.get("X-VPP") != token
            ):
                return self.send_error(403)
            try:
                n = int(self.headers["Content-Length"])
                c.require(0 < n < 2000000, "Invalid size")
                q = json.loads(self.rfile.read(n))
                if q["op"] == "image":
                    with c.db() as conn:
                        f = c.get(conn, q["id"])["cover"]
                    return self.send(Path(f).read_bytes(), "image/jpeg")
                self.send(json.dumps(dispatch(q)).encode())
            except Exception as err:
                self.send(
                    json.dumps(dict(error=str(err) or type(err).__name__)).encode(),
                    status=400,
                )

    s = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    s.address = "127.0.0.1:" + str(s.server_port)
    s.url = "http://" + s.address + "/#" + token
    return s


def bridge():
    from mcp.server.fastmcp import FastMCP

    app = FastMCP("video-post-pilot")

    @app.tool()
    def drafts() -> list:
        """List drafts and their revision numbers."""
        with c.db() as conn:
            return [e.brief(j) | dict(state=j["state"]) for j in c.jobs(conn)]

    @app.tool()
    def review_draft(id: str, rev: int, title: str, body: str, note: str) -> dict:
        """Submit an external AI review. Never uploads or publishes."""
        return external(id, rev, title, body, note)

    @app.tool()
    def pending_fields() -> list:
        """Retrieve pending field-identification requests with base64 PNG crops."""
        return vision.pending()

    @app.tool()
    def identify_fields(request: str, action: str, fields: dict[str, int]) -> dict:
        """Map title/body to zero-based field IDs or request wait/pause."""
        return vision.resolve(request, dict(action=action, fields=fields))

    app.run()


def external(id, rev, title, body, note):
    with c.db() as conn:
        c.require(c.get(conn)["mode"] == "external", "未启用外部 AI 模式")
    return e.brief(c.change(id, rev, "review", title, body, note))


def main():
    parser = argparse.ArgumentParser(prog="vpp")
    sub = parser.add_subparsers(dest="cmd")
    for n in ("ui", "profiles", "list", "mcp", "worker", "observe"):
        sub.add_parser(n)
    f = sub.add_parser("import")
    f.add_argument("path")
    f.add_argument("--profile", required=True)
    for n in ("brief", "review", "open", "submit", "recover", "schedule", "cancel"):
        f = sub.add_parser(n)
        f.add_argument("id")
        if n != "brief":
            f.add_argument("--rev", required=True, type=int)
        if n == "review":
            f.add_argument(
                "--external", action="store_true", help="read review JSON from stdin"
            )
        if n == "schedule":
            f.add_argument("--at", required=True)
        if n in ("submit", "schedule"):
            f.add_argument("--confirm-submit", action="store_true", required=True)
        if n == "recover":
            f.add_argument("--browser-closed", action="store_true", required=True)
        if n in ("open", "submit", "schedule"):
            f.add_argument("--allow-upload", action="store_true", required=True)
    sub.add_parser("rehearse").add_argument("--use-model", action="store_true")
    sub.add_parser("decide").add_argument("request")
    a = parser.parse_args()
    if a.cmd == "rehearse":
        from .rehearsal import run

        print(json.dumps(run(a.use_model), ensure_ascii=True))
        return
    if a.cmd == "observe":
        print(json.dumps(vision.pending()))
        return
    if a.cmd == "decide":
        print(
            json.dumps(
                vision.resolve(
                    a.request, json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
                )
            )
        )
        return
    if a.cmd == "worker":
        return scheduler.listen()
    if a.cmd in (None, "ui"):
        threading.Thread(target=scheduler.listen, daemon=True).start()
        with server() as s:
            print("VideoPostPilot · keep this window open / Ctrl+C to quit")
            if not webbrowser.open(s.url):
                print(s.url)
            try:
                s.serve_forever()
            except KeyboardInterrupt:
                pass
        return
    if a.cmd == "mcp":
        return bridge()
    if a.cmd == "schedule":
        result = scheduler.plan(a.id, a.rev, a.at)
    elif a.cmd == "cancel":
        result = scheduler.cancel(a.id, a.rev)
    elif a.cmd == "import":
        result = c.prepare(a.path, a.profile)
    elif a.cmd == "recover":
        result = c.change(a.id, a.rev, "unknown", note="Verify submission before retry")
    elif a.cmd in ("open", "submit"):
        result = e.launch(a.id, a.rev, False, submit=a.cmd == "submit")
    elif a.cmd == "review":
        if a.external:
            data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
            result = external(a.id, a.rev, data["title"], data["body"], data["note"])
        else:
            result = e.review(a.id, a.rev)
    else:
        with c.db() as conn:
            if a.cmd == "profiles":
                result = c.get(conn)["profiles"]
            elif a.cmd == "list":
                result = c.jobs(conn)
            else:
                result = e.brief(c.get(conn, a.id))
    print(json.dumps(result, ensure_ascii=True))
    if a.cmd == "submit" and result["state"] != "submitted":
        raise SystemExit(6)
