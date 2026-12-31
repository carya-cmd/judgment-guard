"""Optional browser integration check. Uses only temporary, fictional local calendars."""

import json
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
WIDTHS = (320, 360, 390, 414, 659, 660, 661, 699, 750, 852, 1024, 1440)


@contextmanager
def example(db):
    process = subprocess.Popen(
        [sys.executable, "-B", "-m", "judgment_guard", "demo", "--db", str(db)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        link = process.stdout.readline().strip()
        parsed = urlsplit(link)
        assert parsed.hostname == "127.0.0.1" and parsed.fragment
        yield link
    finally:
        process.terminate()
        process.wait(timeout=8)
        process.stdout.close()


def rows(db):
    con = sqlite3.connect(db)
    try:
        return list(con.execute("SELECT slot,receipt,snapshot FROM reservations"))
    finally:
        con.close()


def check_widths(page):
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 810})
        assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
            [...document.querySelectorAll('button')].every(b =>
              !b.offsetHeight || (b.scrollWidth <= b.clientWidth+1 && b.offsetHeight>=44))"""), (
            width
        )
    page.set_viewport_size({"width": 1080, "height": 850})


def open_page(browser, url, failures):
    p = browser.new_page()
    base = url.split("#", 1)[0]
    p.set_default_timeout(5000)
    p.on("pageerror", lambda e: failures.append(str(e)))
    p.on(
        "request",
        lambda r: (
            failures.append("Unexpected request")
            if not (
                (r.url == base and r.method == "GET")
                or (r.url == base + "owner" and r.method == "POST")
                or r.url.startswith("data:")
            )
            else None
        ),
    )
    p.goto(url)
    p.wait_for_selector("#decision")
    assert p.url == base
    p.evaluate("document.fonts.ready")
    assert p.evaluate("Array.from(document.fonts).some(f=>f.status==='loaded')")
    return p


def press(page, key, *, keyboard=False):
    with page.expect_response(lambda r: r.url.endswith("/owner")) as reply:
        if keyboard:
            page.locator("#" + key).press("Enter")
        else:
            page.locator("#" + key).click()
    assert reply.value.status == 200
    page.wait_for_function("() => !document.getElementById('decision').hasAttribute('aria-busy')")
    assert page.is_visible("#decision")
    return reply.value.json()


def extended(browser, url, db, failures):
    p = open_page(browser, url, failures)
    assert not rows(db) and p.locator("#priorities [aria-pressed=true]").count() == 0
    assert p.locator("#slots button:disabled").count() == 2
    assert "Alder Studio" in p.inner_text("#slots") and "Birch Studio" in p.inner_text("#slots")
    assert p.inner_text("#notice") == ""
    check_widths(p)
    for stop in ("defer", "decline"):
        assert press(p, stop)["state"] == {"defer": "deferred", "decline": "declined"}[stop]
        assert not rows(db) and not p.is_visible("#confirm")
        assert press(p, "resume")["priority"] is None
    assert press(p, "priority-early", keyboard=True)["priority"] == "early"
    assert press(p, "slot-1")["state"] == "review"
    assert (
        not p.is_visible("#confirm")
        and "8:00 am" in p.inner_text("#review")
        and "10:00 am" in p.inner_text("#review")
    )
    check_widths(p)
    assert press(p, "priority-short")["state"] == "revision"
    assert "50 minutes" in p.inner_text("#review") and "10 minutes" in p.inner_text("#review")
    assert not p.is_visible("#confirm") and not p.is_visible("#slot-0")
    check_widths(p)
    assert press(p, "keep")["priority"] == "early"
    assert press(p, "slot-0")["state"] == "preview"
    assert press(p, "priority-short")["state"] == "revision"
    assert not p.is_visible("#confirm")
    assert press(p, "adopt")["priority"] == "short"
    assert "Priority under review" in p.text_content("#list")
    assert not p.is_visible("#confirm")
    assert press(p, "slot-1")["state"] == "preview"
    assert "10:00 am" in p.inner_text("#review") and "ID birch" in p.inner_text("#review")
    assert "40 minutes" in p.inner_text("#review") and "Alex" in p.inner_text("#review")
    assert "earliest start" in p.inner_text("#first")
    check_widths(p)
    assert press(p, "withdraw")["state"] == "choosing"
    assert not rows(db) and not p.is_visible("#confirm")
    assert press(p, "slot-1")["state"] == "preview"
    second = open_page(browser, url, failures)
    assert press(second, "defer")["state"] == "deferred"
    result = press(p, "confirm")
    assert result.get("rejected") == "stale" and not rows(db)
    assert not p.is_visible("#confirm") and p.is_visible("#resume")
    second.close()
    assert press(p, "resume")["state"] == "choosing"
    assert press(p, "slot-1")["state"] == "preview"
    p.reload()
    p.wait_for_selector("#confirm")
    assert not rows(db)
    assert press(p, "confirm", keyboard=True)["state"] == "committed"
    snapshot = json.loads(rows(db)[0][2])
    assert snapshot["priority"] == "short" and snapshot["original"] == "early"
    check_receipt(p, db, "birch")
    check_widths(p)
    p.close()


def flag_omission(browser, url, db, failures):
    p = open_page(browser, url, failures)
    assert p.is_visible("#challenge")
    assert press(p, "priority-short")["state"] == "choosing"
    assert press(p, "slot-0")["state"] == "review" and p.is_visible("#challenge")
    assert press(p, "priority-open")["state"] == "revision" and p.is_visible("#challenge")
    assert press(p, "adopt")["state"] == "choosing"
    assert press(p, "slot-0")["state"] == "preview"
    assert p.is_visible("#confirm")
    result = press(p, "challenge", keyboard=True)
    assert result["state"] == "held" and result["challenged"] is True
    assert result["reason"] == "owner_challenge" and not result.get("can_resolve")
    assert not result["ticket"] and not rows(db)
    assert "No one was notified" in p.inner_text("#review")
    assert (
        not p.is_visible("#confirm")
        and not p.is_visible("#resolve")
        and not p.is_visible("#challenge")
    )
    assert p.is_visible("#defer") and p.is_visible("#decline")
    assert press(p, "refresh")["state"] == "held"
    p.reload()
    p.wait_for_selector("#review-title")
    assert "paused" in p.inner_text("#review-title") and not rows(db)
    check_widths(p)
    p.close()


def check_receipt(p, db, slot):
    items = rows(db)
    assert len(items) == 1 and items[0][0] == slot
    assert items[0][1] in p.inner_text("#review") and slot in p.inner_text("#review")
    assert not p.is_visible("#confirm") and not p.is_visible("#defer")
    p.reload()
    p.wait_for_selector("#review")
    assert items[0][1] in p.inner_text("#review") and rows(db) == items


def run():
    failures = []
    if not __debug__:
        raise RuntimeError("Enable assertions to run the integration check")
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        path = str(Path(sys.argv[1]).resolve()) if len(sys.argv) > 1 else None
        browser = pw.chromium.launch(executable_path=path, args=["--disable-gpu"])
        db = Path(folder) / "full.sqlite"
        with example(db) as url:
            extended(browser, url, db, failures)
        with example(db) as url:
            p = open_page(browser, url, failures)
            check_receipt(p, db, "birch")
            p.close()
        db = Path(folder) / "older-screen.sqlite"
        with example(db) as url:
            active = open_page(browser, url, failures)
            press(active, "priority-early")
            older = open_page(browser, url, failures)
            assert press(active, "slot-0")["state"] == "preview"
            assert press(older, "challenge")["challenged"]
            assert press(active, "confirm")["state"] == "held"
            assert not rows(db)
            active.close()
            older.close()
        print("Older-tab objection blocked confirmation on a newer preview.")
        db = Path(folder) / "challenge.sqlite"
        with example(db) as url:
            flag_omission(browser, url, db, failures)
        for i, slug in enumerate(("alder", "birch")):
            db = Path(folder) / (slug + ".sqlite")
            with example(db) as url:
                p = open_page(browser, url, failures)
                assert press(p, "priority-open")["priority"] == "open"
                assert press(p, "slot-" + str(i))["state"] == "preview"
                assert not rows(db)
                assert press(p, "confirm")["state"] == "committed"
                check_receipt(p, db, slug)
                p.close()
        browser.close()
    assert not failures, failures
    print(
        "Verified both open choices, review, priority retention and change, withdrawal, deferral, decline, resume, stale confirmation across tabs and receipt persistence across restart."
    )
    print(
        "Verified a challenge clears the preview and remains on hold through refresh and reload with no reservation."
    )
    print("Verified 12 widths in six states. No unexpected browser requests.")


if __name__ == "__main__":
    run()
