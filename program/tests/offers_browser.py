"""Verify voluntary offers on disposable local records using a real browser."""

import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from browser import ROOT, check_widths
from playwright.sync_api import sync_playwright
from refusal_browser import open_page

sys.path.insert(0, str(ROOT))
from judgment_guard.offers_demo import prepare, server


@contextmanager
def example(db, direct=False):
    cmd = ["judgment_guard.offers_demo"] if direct else ["judgment_guard", "offers"]
    process = subprocess.Popen(
        [sys.executable, "-B", "-m", *cmd, "--db", str(db)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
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
        assert process.stderr.read() == ""
        process.stdout.close()
        process.stderr.close()


def press(p, key, keyboard=False):
    key_op = {"recheck": "check"}.get(key, key)
    op = key if key in ("catalog", "mine", "steward", "offer") else key_op.split("-")[0]
    op = op if op in ("catalog", "mine", "steward", "offer", "check", "withdraw") else "toggle"
    with p.expect_response(
        lambda r: r.url.endswith("/example") and json.loads(r.request.post_data)["op"] == op
    ) as reply:
        if keyboard:
            p.locator("#" + key).press("Enter")
        else:
            p.locator("#" + key).click()
    assert reply.value.status == 200
    p.wait_for_function("() => !document.getElementById('panel').hasAttribute('aria-busy')")
    return reply.value.json()


def local(p, id_):
    """No network round trip for review or silent exit."""
    requests = []

    def mark(req):
        requests.append(req.url)

    p.on("request", mark)
    try:
        p.locator("#" + id_).press("Enter")
        assert not requests
    finally:
        p.remove_listener("request", mark)


def look(p):
    """The page reads the terms again before it shows a preview."""
    with p.expect_response(lambda r: r.url.endswith("/example")) as reply:
        p.locator("#preview").press("Enter")
    assert reply.value.json() == {"view": "still", "current": True}
    p.wait_for_selector("#offer")


def writes(db):
    con = sqlite3.connect(db)
    try:
        return list(
            con.execute("SELECT actor,task,receipt,withdrawn FROM offer_release ORDER BY rowid")
        )
    finally:
        con.close()


def plain_catalog(p):
    p.wait_for_selector("#check-proof")
    assert p.locator("#content button").count() == 3
    assert not p.is_visible("#offer")
    return p.locator("#content").inner_html()


def first_visit(p, db):
    catalog = plain_catalog(p)
    check_widths(p)
    initial = db.read_bytes()
    start = press(p, "steward")
    assert not start["inbox"] and "Lee" not in p.inner_text("main")
    check_widths(p)
    public = press(p, "catalog")
    assert set(public) == {"catalog", "view"}
    assert all(set(v) == {"work", "task"} for v in public["catalog"])
    a = press(p, "check-scan")
    assert not a["available"] and not a["ticket"] and not a["destination"]
    assert not p.is_visible("#preview")
    check_widths(p)
    local(p, "close")
    b = press(p, "check-review")
    assert b["available"] and not b["ticket"] and not p.is_visible("#preview")
    check_widths(p)
    local(p, "close")
    c = press(p, "check-proof", True)
    assert c["available"] and c["ticket"] and c["destination"] == "Gallery steward"
    assert set(c) == {"task", "available", "ticket", "destination", "view"}
    assert not p.is_visible("#offer")
    check_widths(p)
    look(p)
    review = p.locator("dl").inner_text()
    assert (
        "Gallery steward" in review and "Lee" in review and "Print one exhibition proof" in review
    )
    assert c["ticket"] not in p.inner_text("main")
    assert p.evaluate(
        """() => Object.keys(sessionStorage).length===1 && !Object.keys(localStorage).length"""
    )
    check_widths(p)
    local(p, "cancel")
    assert plain_catalog(p) == catalog
    press(p, "check-proof")
    look(p)
    p.reload()
    assert plain_catalog(p) == catalog
    assert not press(p, "mine")["offers"]
    after = press(p, "steward")
    assert after["inbox"] == start["inbox"] and after["settings"] == start["settings"]
    assert db.read_bytes() == initial and not writes(db)
    assert press(p, "catalog") == public
    return catalog


def release(p, db):
    press(p, "check-proof")
    look(p)
    release = press(p, "offer", True)
    assert release["notice"] == "shared"
    receipt = release["offers"][0]["receipt"]
    assert writes(db) == [("Lee", "proof", receipt, None)]
    check_widths(p)
    inbox = press(p, "steward")["inbox"]
    assert inbox == [
        {"task": "proof", "work": "Print one exhibition proof", "actor": "Lee", "receipt": receipt}
    ]
    assert receipt in p.inner_text("#content")
    check_widths(p)
    press(p, "catalog")
    assert not press(p, "check-proof")["ticket"]
    return receipt


def withdrawing(p, db, receipt):
    assert press(p, "mine")["offers"][0]["receipt"] == receipt
    assert press(p, "withdraw-proof")["notice"] == "removed"
    assert writes(db)[0][3] is not None
    check_widths(p)
    assert not p.is_visible("#withdraw-proof")
    assert not press(p, "steward")["inbox"]
    press(p, "proof-active")
    press(p, "proof-active")
    press(p, "catalog")
    assert not press(p, "check-proof")["available"]


def races(browser, link, db, failures):
    p = open_page(browser, link, failures)
    q = open_page(browser, link, failures)
    original = plain_catalog(p)
    press(p, "check-proof")
    look(p)
    press(q, "steward")
    assert not press(q, "proof-disclose")["settings"]["proof"]["disclose"]
    assert press(p, "offer")["notice"] == "blocked" and not writes(db)
    assert p.inner_text("#notice")
    press(p, "catalog")
    assert plain_catalog(p) == original and not press(p, "check-proof")["available"]
    assert press(q, "proof-disclose")["settings"]["proof"]["disclose"]
    for page in (p, q):
        press(page, "catalog")
        press(page, "check-proof")
        look(page)
    shared = press(p, "offer")["offers"][0]
    assert press(q, "offer")["notice"] == "blocked" and len(writes(db)) == 1
    press(q, "steward")
    assert not press(q, "proof-receive")["inbox"]
    expired = press(q, "mine")["offers"][0]
    assert expired["status"] == "inactive" and expired["receipt"] == shared["receipt"]
    press(q, "steward")
    assert not press(q, "proof-receive")["inbox"]
    press(q, "catalog")
    assert plain_catalog(q) == original
    press(q, "check-proof")
    look(q)
    new = press(q, "offer")["offers"][0]
    assert new["receipt"] != shared["receipt"]
    assert press(p, "withdraw-proof")["notice"] == "blocked"
    assert press(p, "steward")["inbox"][0]["receipt"] == new["receipt"]
    assert press(q, "withdraw-proof")["notice"] == "removed"
    assert not press(p, "steward")["inbox"]
    press(q, "steward")
    assert press(p, "scan-active")["settings"]["scan"]["active"]
    assert press(q, "scan-active")["held"]
    press(q, "catalog")
    assert plain_catalog(q) == original
    assert press(q, "check-scan")["ticket"]
    p.close()
    q.close()


def one_look(browser, link, db, failures):
    """One check gives one answer. Nothing newer appears until Lee asks again."""
    p = open_page(browser, link, failures)
    q = open_page(browser, link, failures)
    asked = []
    p.on("request", lambda r: asked.append(json.loads(r.post_data)["op"]) if r.post_data else None)
    # A need posted after a negative answer isn't announced, by waiting or by a change of tab.
    press(p, "check-scan")
    before = p.locator("#content").inner_html()
    press(q, "steward")
    press(q, "scan-active")
    saved = db.read_bytes()
    p.wait_for_timeout(11000)
    p.evaluate("()=>document.dispatchEvent(new Event('visibilitychange'))")
    p.wait_for_timeout(500)
    assert asked == ["check"] and p.locator("#content").inner_html() == before
    assert press(p, "recheck")["available"] and p.is_visible("#preview")
    # A match that ends is taken away. When the terms come back, the page doesn't say so.
    look(p)
    press(q, "scan-disclose")
    p.wait_for_selector("#recheck", timeout=9000)
    assert "out of date" in p.inner_text("#panel") and not p.is_visible("#offer")
    press(q, "scan-disclose")
    p.wait_for_timeout(11000)
    assert p.is_visible("#recheck") and not p.is_visible("#preview") and not writes(db)
    assert asked.count("check") == 2 and db.read_bytes() != saved
    press(p, "recheck")
    # Terms that change and change back between two readings also end the match.
    press(q, "scan-receive")
    press(q, "scan-receive")
    p.wait_for_selector("#recheck", timeout=9000)
    # They change between the check and the preview.
    press(p, "recheck")
    press(q, "scan-receive")
    p.locator("#preview").click(force=True) if p.locator("#preview").count() else None
    p.wait_for_selector("#recheck", timeout=9000)
    assert not p.is_visible("#offer") and not writes(db)
    press(q, "scan-receive")
    # A match without room for an offer doesn't grow a button when offers open.
    press(p, "catalog")
    assert not press(p, "check-review")["ticket"]
    press(q, "review-receive")
    p.wait_for_timeout(6000)
    assert not p.is_visible("#preview")
    p.close()
    q.close()


def left_open(browser, link, db, failures):
    """An unchanged preview stays, and open views of an offer keep up with it."""
    p = open_page(browser, link, failures)
    q = open_page(browser, link, failures)
    press(q, "steward")
    press(p, "check-proof")
    look(p)
    before = db.read_bytes()
    p.wait_for_timeout(11000)
    assert p.is_visible("#offer") and db.read_bytes() == before and not p.inner_text("#notice")
    receipt = press(p, "offer")["offers"][0]["receipt"]
    # The steward's open inbox gains the offer, and loses it when it is withdrawn.
    has = "document.getElementById('content').textContent.includes(r)"
    q.wait_for_function("r=>" + has, arg=receipt, timeout=9000)
    press(p, "withdraw-proof")
    q.wait_for_function("r=>!" + has, arg=receipt, timeout=9000)
    # The service stops answering. No old view is left on the screen.
    q.route("**/example", lambda route: route.abort())
    q.wait_for_function("()=>document.getElementById('panel').hidden", timeout=9000)
    p.close()
    q.close()


def time_passes(browser, folder, failures):
    """A preview lasts five minutes, and an expired task loses its switches."""
    g = prepare(Path(folder) / "time.sqlite")
    shift = [0]
    g.clock = lambda: time.time() + shift[0]
    http, link = server(g)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    p = open_page(browser, link, failures)
    q = open_page(browser, link, failures)
    press(q, "steward")
    press(p, "check-proof")
    look(p)
    shift[0] = 302
    p.wait_for_selector("#recheck", timeout=9000)
    assert not p.is_visible("#offer") and press(p, "recheck")["ticket"]
    shift[0] = 3 * 86400
    p.wait_for_selector("#recheck", timeout=9000)
    q.wait_for_function("()=>!document.getElementById('proof-active')", timeout=9000)
    assert not press(p, "recheck")["available"]
    p.close()
    q.close()
    http.shutdown()


def run():
    if not __debug__:
        raise RuntimeError("Enable assertions to run this test")
    failures = []
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        path = str(Path(sys.argv[1]).resolve()) if len(sys.argv) > 1 else None
        browser = pw.chromium.launch(executable_path=path, args=["--disable-gpu"])
        db = Path(folder) / "gallery.sqlite"
        with example(db) as url:
            p = open_page(browser, url, failures)
            first_visit(p, db)
            receipt = release(p, db)
            p.close()
        with example(db, direct=True) as url:
            p = open_page(browser, url, failures)
            plain_catalog(p)
            withdrawing(p, db, receipt)
            p.close()
        db = Path(folder) / "races.sqlite"
        with example(db) as url:
            # Hold the automatic readings still, so that stale decisions reach the register.
            still = browser.new_context()
            still.add_init_script("window.setInterval=()=>0")
            races(still, url, db, failures)
            still.close()
        db = Path(folder) / "open.sqlite"
        with example(db) as url:
            left_open(browser, url, db, failures)
        db = Path(folder) / "once.sqlite"
        with example(db) as url:
            one_look(browser, url, db, failures)
        time_passes(browser, folder, failures)
        browser.close()
    assert not failures, failures
    print(
        "Verified the same catalog across changed needs, private checks, preview, dismissal and reload. The database remained byte-identical until sharing."
    )
    print(
        "Verified exact recipient and task, current offers after restart, withdrawal, stale decisions, simultaneous tabs and separate disclosure and receipt settings."
    )
    print(
        "Verified that one check gives one answer. A later need stayed hidden until a second check. A lost or expired match was taken away and not restored. Repeated readings left the database unchanged."
    )
    print("Verified 12 widths in nine states. No unexpected browser requests.")


if __name__ == "__main__":
    run()
