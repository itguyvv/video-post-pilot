"""Local profile store, media discovery and immutable publishing drafts."""

import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

HOME = Path(os.getenv("VPP_HOME", Path.home() / ".video-post-pilot")).resolve()
SITES = {
    "视频号": "https://channels.weixin.qq.com/platform/post/create",
    "快手": "https://cp.kuaishou.com/article/publish/video",
    "抖音": "https://creator.douyin.com/creator-micro/content/upload",
    "Bilibili": "https://member.bilibili.com/platform/upload/video/frame",
    "小红书": "https://creator.xiaohongshu.com/publish/publish",
    "YouTube": "https://studio.youtube.com/",
    "TikTok": "https://www.tiktok.com/tiktokstudio/upload",
    "Instagram": "https://www.instagram.com/",
}
DEFAULT = {"mode": "external", "model": "", "url": "", "profiles": [], "vision": False}


def uid():
    return uuid.uuid4().hex[:12]


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


@contextmanager
def db():
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    c = sqlite3.connect(HOME / "studio.db", timeout=15)
    try:
        with c:
            c.execute("create table if not exists items(id text primary key,data text)")
            c.execute("begin immediate")
            yield c
    finally:
        c.close()


def save(c, obj):
    c.execute(
        "insert or replace into items values(?,?)",
        (obj["id"], json.dumps(obj, ensure_ascii=False)),
    )
    return obj


def get(c, id="config"):
    row = c.execute("select data from items where id=?", (id,)).fetchone()
    if row:
        return json.loads(row[0])
    require(id == "config", "Unknown draft")
    return dict(DEFAULT, id="config")


def jobs(c):
    return [
        json.loads(row[0])
        for row in c.execute(
            "select data from items where id!='config' order by rowid desc"
        )
    ]


def configure(data):
    require(data["mode"] in ("local", "external", "cloud"), "模型模式无效")
    ids = set()
    for p in data["profiles"]:
        require(p["name"].strip() and p["id"] not in ids, "组合名称为空或 ID 重复")
        ids.add(p["id"])
        seen = set()
        for t in p["targets"]:
            key = (t["site"], t["account"].strip())
            require(
                t["site"] in SITES
                and key[1]
                and key not in seen
                and t["lang"] in ("zh", "en"),
                "请检查重复或无效账号",
            )
            seen.add(key)
            for k in ("titleMax", "descMax"):
                require(
                    isinstance(t.get(k, 0), int) and t.get(k, 0) >= 0,
                    "长度应为非负整数",
                )
    with db() as c:
        old = get(c)
        require(old.get("revision", 0) == data.get("revision", 0), "设置被更新，请刷新")
        return save(
            c,
            dict(
                id="config",
                revision=old.get("revision", 0) + 1,
                **{k: data.get(k, default) for k, default in DEFAULT.items()},
            ),
        )


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def frame(path, key):
    out = HOME / (key + ".jpg")
    if not out.exists():
        exe = shutil.which("ffmpeg")
        if not exe:
            import imageio_ffmpeg

            exe = imageio_ffmpeg.get_ffmpeg_exe()
        tmp = HOME / (uid() + ".jpg")
        subprocess.run(
            [
                exe,
                "-loglevel",
                "error",
                "-nostdin",
                "-protocol_whitelist",
                "file",
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(tmp),
            ],
            check=True,
            timeout=40,
        )
        require(tmp.is_file(), "无法提取首帧")
        tmp.replace(out)
    return str(out)


def materials(base):
    m = base / "publish.json"
    if m.is_file():
        return json.loads(m.read_text(encoding="utf-8-sig"))
    info = {"copy": {"zh": {}, "en": {}}, "videos": {}}
    for n in ("发布材料_复制即用.md", "发布材料.md", "发布材料.txt"):
        if (base / n).is_file():
            s = (base / n).read_text(encoding="utf-8-sig")
            for lang, tag in [("zh", "中文"), ("en", "英文")]:
                item = info["copy"][lang]
                match = re.search(r"\|\s*" + tag + r"\s*\|([^|\n]+)\|([^|\n]+)\|", s)
                if match:
                    item["shortTitle"], item["title"] = [
                        re.sub(r"（\d+\s*字[符]?）$", "", v.strip())
                        for v in match.groups()
                    ]
            for section in re.split("(?m)^## +", s):
                header, _, body = section.partition("\n")
                if "描述" in header:
                    lang = "en" if re.search("英文|海外", header) else "zh"
                    block = re.search(r"\x60{3}\w*\s*\n(.*?)\x60{3}", body, re.S)
                    if block:
                        info["copy"][lang]["body"] = block[1].strip()
            zh = info["copy"]["zh"]
            match = re.search(r"(?:^发布标题\s*\n|^1[.、] )([^\n]+)", s, re.M)
            if match:
                zh.setdefault("title", match[1].strip())
            if "\n发布文案\n" in s:
                zh["body"] = s.split("\n发布文案\n", 1)[1].strip()
            for lang, label in [("zh", "中文版成品"), ("en", "海外版成品")]:
                found = re.search(label + r"[：:]\s*\x60([^\x60]+)\x60", s)
                if found:
                    info["videos"][lang] = found[1]
            break
    return info


def discover(path):
    path = Path(path).expanduser().resolve(strict=True)
    base = path if path.is_dir() else path.parent
    info = materials(base)
    groups = {"en": [], "zh": []}
    for f in [path] if path.is_file() else sorted(base.iterdir()):
        if (
            not f.is_file()
            or f.suffix.lower() not in (".mp4", ".mov", ".webm", ".m4v")
            or re.match("第[0-9]+段", f.name)
        ):
            continue
        require(f.resolve().parent == base, "不接受指向其他目录的链接")
        lang = (
            "en"
            if re.search(r"双语|英文|海外|(?:^|[._ -])en(?:[._ -]|$)", f.name, re.I)
            else "zh"
        )
        groups[lang].append(f.name)
    if path.is_dir():
        for lang, f in info.get("videos", {}).items():
            if lang == "bilingual":
                lang = "en"
            require(
                f in groups["zh"] + groups["en"] and lang in groups,
                "清单中的视频不存在或不在本目录",
            )
            groups[lang] = [f]
    return base, info, groups


def prepare(path, profile, choices=None):
    with db() as c:
        cfg = get(c)
    p = next((p for p in cfg["profiles"] if p["id"] == profile), None)
    require(p and p["targets"], "先为组合添加账号")
    base, info, groups = discover(path)
    created = []
    cache = {}
    for t in p["targets"]:
        lang = t["lang"]
        options = groups[lang]
        if not options:
            continue
        name = (choices or {}).get(lang) or (options[0] if len(options) == 1 else "")
        require(name in options, "请选择成片版本 " + lang + " · " + " / ".join(options))
        path = base / name
        if name not in cache:
            h = digest(path)
            cache[name] = (h, frame(path, h))
        h, cover = cache[name]
        item = info.get("copy", {}).get(lang, {})
        title = item.get("title") or path.stem
        body = item.get("body", item.get("description", ""))
        if t["site"] == "视频号":
            title = item.get("shortTitle") or title
        if t["site"] == "快手":
            body = item.get("shortBody") or body
        credits = item.get("required", []) + [
            l
            for l in item.get("body", "").splitlines()
            if re.match(r"音乐[:：]|Music:", l, re.I)
        ]
        for line in credits:
            if line not in body:
                body += "\n" + line
        created.append(
            dict(
                id=uid(),
                profile=p["id"],
                brand=p["name"],
                target=t,
                video=str(path),
                cover=cover,
                sha=h,
                title=title,
                body=body,
                required=credits,
                state="draft",
                rev=1,
                created=int(time.time()),
                note="",
            )
        )
    require(created, "没有与账号语言匹配的成片，请检查文件名或 publish.json")
    with db() as c:
        result = []
        for j in created:
            match = next((v for v in jobs(c) if identity(v) == identity(j)), None)
            if match:
                require(match["profile"] == profile, "同一账号已在另一个组合导入该视频")
            result.append(match or save(c, j))
        return result


def identity(j):
    return j["sha"], j["target"]["site"], j["target"]["account"].strip()


def problems(j):
    issues = []
    for field, cap in [("title", "titleMax"), ("body", "descMax")]:
        limit = j["target"].get(cap, 0)
        if limit and len(j[field]) > limit:
            issues.append(f"{field} 超出 {len(j[field]) - limit} 字")
    if not j["title"].strip():
        issues.append("缺少标题")
    if any(line not in j["body"] for line in j["required"]):
        issues.append("缺少必须保留的署名")
    return issues


def change(id, rev, action, title=None, body=None, note=""):
    with db() as c:
        j = get(c, id)
        require(j.get("rev") == rev, "版本已更新，请刷新")
        state = j["state"]
        if action in ("edit", "review"):
            require(state in ("draft", "reviewed", "blocked"), "任务已锁定")
            if title is not None:
                j["title"] = title
            if body is not None:
                j["body"] = body
            require(
                all(isinstance(j[k], str) for k in ("title", "body")), "文案必须是文本"
            )
            for key in ("approval", "due", "coverHash"):
                j.pop(key, None)
            j["state"] = "draft"
            if action == "review":
                issues = problems(j)
                require(not issues, " · ".join(issues))
                require(isinstance(note, str) and note.strip(), "需填写模型审核意见")
                j["state"] = "reviewed"
        else:
            transitions = {
                "running": ["reviewed"],
                "submitted": ["handoff", "unknown", "running"],
                "handoff": ["running"],
                "unknown": ["running"],
                "blocked": ["running", "reviewed", "scheduled"],
                "draft": ["handoff", "unknown"],
            }
            require(state in transitions.get(action, []), "状态不允许此操作")
            j["state"] = action
        j["note"] = note
        j["rev"] += 1
        return save(c, j)
