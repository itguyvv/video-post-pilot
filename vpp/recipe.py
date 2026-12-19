"""Optional strict publishing flow. Only locally installed recipes can submit."""

import json

from . import core as c


def load(job):
    site = job["target"]["site"]
    c.require(site in c.SITES, "Unknown target")
    path = c.HOME / "recipes" / (site + ".json")
    c.require(path.is_file(), f"Install a verified recipe first: {path}")
    spec = json.loads(path.read_text(encoding="utf-8-sig"))
    for key in (
        "account",
        "video",
        "title",
        "body",
        "ready",
        "visibility",
        "visibilityText",
        "submit",
        "receipt",
    ):
        c.require(
            isinstance(spec.get(key), str) and spec[key].strip(),
            f"Missing selector: {key}",
        )
    return spec


def publish(page, job, spec):
    from urllib.parse import urlsplit

    def field(name):
        return page.locator(spec[name])

    def verify():
        expected = urlsplit(c.SITES[job["target"]["site"]])
        actual = urlsplit(page.url)
        c.require(
            actual.scheme == "https" and expected.netloc == actual.netloc,
            "Unexpected website",
        )
        account = field("account")
        account.wait_for(state="visible", timeout=60000)
        c.require(
            account.inner_text().strip() == job["target"]["account"], "Account mismatch"
        )

    verify()
    if job.get("approval"):
        import time

        from .scheduler import GRACE

        c.require(time.time() <= job["due"] + GRACE, "排期已超时")
    field("video").set_input_files(job["video"])
    if spec.get("cover"):
        field("cover").set_input_files(job["cover"])
    else:
        c.require(spec.get("useDefaultCover") is True, "Check cover policy")
    for k in ("title", "body"):
        field(k).fill(job[k])
    field("ready").wait_for(state="visible", timeout=600000)
    verify()
    for k in ("title", "body"):
        c.require(
            field(k).evaluate("el => el.value ?? el.innerText").strip()
            == job[k].strip(),
            "Edited or truncated text",
        )
    c.require(
        field("visibility").is_visible()
        and field("visibility").inner_text().strip() == spec["visibilityText"],
        "Visibility mismatch",
    )
    c.require(not field("receipt").is_visible(), "Existing receipt")
    c.require(field("submit").is_enabled(), "Submission unavailable")
    if job.get("approval"):
        import time

        from .scheduler import GRACE, fingerprint

        c.require(time.time() <= job["due"] + GRACE, "排期已超时")
        c.require(fingerprint(job, load(job)) == job["approval"], "网页规则已变更")
        with c.db() as conn:
            latest = c.get(conn, job["id"])
            c.require(
                latest["state"] == "running" and latest["rev"] == job["rev"],
                "任务状态已变更",
            )
            c.require(
                any(
                    p["id"] == job["profile"] and job["target"] in p["targets"]
                    for p in c.get(conn)["profiles"]
                ),
                "账号已变更",
            )
    field("submit").click(timeout=5000)
    field("receipt").wait_for(state="visible", timeout=60000)
    receipt = field("receipt").inner_text().strip()
    c.require(receipt, "Empty receipt")
    return receipt[:240]
