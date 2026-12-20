"""Bounded form recovery. Keep website identity, upload and submission outside AI."""

import re
from urllib.parse import urlsplit

from . import core as c
from . import vision

EDITORS = "textarea:visible,input[type=text]:visible,input:not([type]):visible,[contenteditable=true]:visible"
CHALLENGE = re.compile(
    r"验证码|安全验证|身份验证|扫码登录|验证身份|人机验证|拼图验证|captcha|verify you are human|two.factor authentication",
    re.I,
)
SENSITIVE = re.compile(
    r"密码|搜索|手机号|验证码|隐私|验证|支付|地址|邮箱|身份证|search|password|email|address|phone|login|token|code|pin\b",
    re.I,
)
GUIDE = re.compile(r"新手引导|新版介绍|功能介绍|上传小贴士|quick tour|what.s new", re.I)
RISK = re.compile(
    r"同意|声明|授权|版权|支付|发布确认|删除|条款|consent|agree|copyright|payment|delete|terms",
    re.I,
)


def log(job, message):
    if not job.get("id"):
        return
    with c.db() as conn:
        j = c.get(conn, job["id"])
        if j.get("rev") == job["rev"] and j.get("state") == "running":
            j["steps"] = (j.get("steps", []) + [message])[-16:]
            c.save(conn, j)


def guard(page, job):
    expected = urlsplit(c.SITES[job["target"]["site"]])
    actual = urlsplit(page.url)
    c.require(
        actual.scheme == "https" and actual.netloc == expected.netloc,
        "页面已跳转，请核对账号",
    )
    c.require(
        not page.locator(
            'input[type=password]:visible,iframe[src*="captcha" i]:visible'
        ).count()
        and not page.get_by_text(CHALLENGE).filter(visible=True).count(),
        "需要手动完成登录或安全验证",
    )


def guide(page, job, record):
    guard(page, job)
    dialogs = page.locator(
        "[role=dialog]:visible, dialog[open]:visible, [role=alertdialog]:visible"
    )
    if not dialogs.count():
        return
    c.require(dialogs.count() == 1, "多个弹窗等待确认")
    text = dialogs.inner_text(timeout=1500)
    if not GUIDE.search(text) or RISK.search(text) or CHALLENGE.search(text):
        raise ValueError("未知弹窗，请人工确认")
    button = dialogs.get_by_role(
        "button", name=re.compile(r"^(关闭引导|跳过教程|Skip tour|Close tour)$", re.I)
    )
    c.require(button.count() == 1, "没有明确的关闭引导按钮")
    button.click(timeout=2500)
    dialogs.wait_for(state="hidden", timeout=2500)
    record("关闭功能引导并确认弹窗已消失")


def value(field):
    return field.evaluate("el => el.value ?? el.innerText").strip()


def label(field):
    return field.evaluate(
        """el=>[el.placeholder,el.getAttribute('aria-label'),el.getAttribute('data-placeholder'),el.getAttribute('data-text'),el.getAttribute('aria-description'),el.labels?.[0]?.innerText,el.name,el.autocomplete].filter(Boolean).join(' ')"""
    )


def kind(text):
    if SENSITIVE.search(text):
        return "private"
    if re.search(r"标题|title", text, re.I):
        return "title"
    if re.search(r"描述|文案|简介|正文|caption|description|作品介绍", text, re.I):
        return "body"
    return None


def candidates(page, skip):
    items = []
    for el in page.locator(EDITORS).element_handles()[:24]:
        if not el.is_editable() or kind(label(el)) == "private":
            continue
        if any(el.evaluate("(a,b)=>a===b", prev) for prev in skip):
            continue
        items.append(el)
    return items


def snapshot(el):
    # Screenshot one short, associated label, or an empty field with a placeholder.
    tag = el.evaluate_handle(
        """el=>el.labels?.[0] || document.getElementById(el.getAttribute('aria-labelledby')||'') || null"""
    ).as_element()
    target = tag or el
    box = target.bounding_box()
    if not box or box["height"] > 220 or box["width"] > 1300:
        return None
    if tag and (
        tag.query_selector("input,textarea,video,img,iframe,[contenteditable]")
        or SENSITIVE.search(tag.inner_text())
        or len(tag.inner_text()) > 100
    ):
        return None
    if not tag and (value(el) or not label(el).strip()):
        return None
    return target.screenshot(type="png", timeout=2500)


def match(page, job, need, cfg, record, verify, known, ask):
    items = candidates(page, known)
    found = {}
    for key in need:
        choices = [el for el in items if kind(label(el)) == key]
        if len(choices) == 1:
            found[key] = choices[0]
    missing = [k for k in need if k not in found]
    if not missing:
        return found
    c.require(cfg.get("vision") is True, "控件含义不明确，请核对或开启视觉辅助")
    choices = []
    for el in items:
        if el in found.values() or value(el) or kind(label(el)) not in (None, *missing):
            continue
        data = snapshot(el)
        if data:
            choices.append((el, data, label(el)))
        if len(choices) >= 6:
            break
    c.require(len(choices) >= len(missing), "没有足够的可识别空白控件")
    verify()
    record("请求视觉模型识别 " + str(len(choices)) + " 个控件局部图")
    answer = vision.validate(
        ask(cfg, missing, [x[1] for x in choices]), missing, len(choices)
    )
    verify()
    if answer["action"] == "wait":
        return None
    c.require(answer["action"] == "map", "视觉模型建议暂停")
    for key, i in answer["fields"].items():
        el, data, old = choices[i]
        c.require(
            el.is_visible()
            and el.is_editable()
            and label(el) == old
            and kind(old) in (None, key)
            and not value(el)
            and snapshot(el) == data,
            "模型判断期间页面发生变化",
        )
        found[key] = el
    record("已确认模型选择的控件仍然可见且未变化")
    return found


def complete(page, job, verify, cfg, record, selectors=None, ask=None, previous=None):
    """Recover only text fields. Never change approved copy, visibility or account."""
    selectors = selectors or {}
    ask = ask or vision.decide
    keys = [k for k in ("title", "body") if job[k] or k in selectors]
    for attempt in range(2):
        verify()
        guide(page, job, record)
        page.locator(EDITORS).first.wait_for(state="visible", timeout=12000)
        located = {
            k: f
            for k, f in (previous or {}).items()
            if f.is_visible() and value(f) == job[k].strip()
        }
        for k in keys:
            if k in located or k not in selectors:
                continue
            field = page.locator(selectors[k])
            if field.count() == 1 and field.is_visible() and field.is_editable():
                located[k] = field.element_handle(timeout=1500)
            else:
                c.require(
                    selectors.get("recoverFields") is True, "网页规则已变更，请重新核对"
                )
        missing = [k for k in keys if k not in located]
        if missing:
            extra = match(
                page, job, missing, cfg, record, verify, list(located.values()), ask
            )
            if extra is None:
                page.wait_for_timeout(750)
                continue
            located.update(extra)
        for k, field in located.items():
            verify()
            guard(page, job)
            c.require(field.is_visible() and field.is_editable(), "控件已失效")
            c.require(kind(label(field)) in (None, k), "控件用途发生变化")
            current = value(field)
            if current == job[k].strip():
                continue
            c.require(not current, "网页已有不同内容，保留现场")
            field.fill(job[k], timeout=4000)
            c.require(value(field) == job[k].strip(), "网页截断或修改了文案")
        page.wait_for_timeout(350)
        verify()
        if all(
            field.is_visible() and value(field) == job[k].strip()
            for k, field in located.items()
        ):
            record("已回读并核对 " + ", ".join(located))
            return located
        previous = located
        record("网页重新加载表单，重新定位空白字段")
    raise ValueError("表单未稳定，已停止继续尝试")
