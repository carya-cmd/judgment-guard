"""Optional browser exercises. Each starts the gallery with a temporary local database."""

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

sys.path.insert(0, str(ROOT))
from judgment_guard.refusal_demo import CASE, prepare, respond, server


@contextmanager
def example(db, direct=False):
    cmd = ["judgment_guard.refusal_demo"] if direct else ["judgment_guard", "refusal"]
    process = subprocess.Popen(
        [sys.executable, "-B", "-m", *cmd, "--db", str(db)],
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


def live(db):
    con = sqlite3.connect(db)
    try:
        return list(
            con.execute("SELECT provider,receipt FROM relief_assignments WHERE revoked IS NULL")
        )
    finally:
        con.close()


def open_page(browser, url, failures):
    p = browser.new_page()
    base = url.split("#", 1)[0]
    p.set_default_timeout(5000)
    p.on("pageerror", lambda e: failures.append(str(e)))

    def traffic(r):
        if (r.url, r.method) not in (
            (base, "GET"),
            (base + "example", "POST"),
        ) and not r.url.startswith("data:"):
            failures.append("Unexpected request")

    p.on("request", traffic)
    p.goto(url)
    p.wait_for_selector("#panel")
    assert p.url == base
    p.evaluate("document.fonts.ready")
    assert p.evaluate("Array.from(document.fonts).some(f=>f.status==='loaded')")
    return p


def press(p, key, keyboard=False):
    asked = {"return": "view", "refresh": "view"}.get(key, key)
    with p.expect_response(
        lambda r: r.url.endswith("/example") and json.loads(r.request.post_data)["op"] == asked
    ) as reply:
        if keyboard:
            p.locator("#" + key).press("Enter")
        else:
            p.locator("#" + key).click()
    assert reply.value.status == 200
    p.wait_for_function("() => !document.getElementById('panel').hasAttribute('aria-busy')")
    p.wait_for_selector("#panel", state="visible")
    return reply.value.json()


def exercise(p, db):
    assert not live(db) and not p.is_visible("#invite") and not p.is_visible("#yes")
    check_widths(p)
    result = press(p, "reserve")
    receipt = result["receipt"]
    assert result["state"] == "covered" and not p.is_visible("#yes")
    assert live(db) == [("Alder Press", receipt)] and receipt in p.text_content("#receipt")
    check_widths(p)
    assert press(p, "invite", True)["state"] == "invited"
    assert p.locator("#answer button").all_inner_texts() == ["Decline", "Defer", "Accept"]
    assert p.evaluate("""()=>new Set([...document.querySelectorAll('#answer button')].map(b=>
      [b.offsetWidth,b.offsetHeight,getComputedStyle(b).backgroundColor,getComputedStyle(b).color].join())).size===1""")
    check_widths(p)
    assert press(p, "defer", True)["state"] == "deferred"
    assert not p.is_visible("#invite") and not p.is_visible("#yes")
    check_widths(p)
    press(p, "return")
    assert p.is_visible("#yes")
    p.locator("#back").click()
    assert not p.is_visible("#yes")
    press(p, "return", True)
    assert press(p, "yes")["state"] == "accepted"
    assert live(db) == [("Alder Press", receipt)] and p.is_visible("#withdraw")
    check_widths(p)
    assert press(p, "withdraw", True)["state"] == "withdrawn"
    assert live(db) == [("Alder Press", receipt)] and "Alder Press remains booked" in p.inner_text(
        "#detail"
    )
    check_widths(p)
    gone = press(p, "revoke")
    assert gone["state"] == "withdrawn" and not gone["protected"] and not live(db)
    check_widths(p)
    after = press(p, "reserve")
    assert (
        after["state"] == "withdrawn"
        and after["receipt"] != receipt
        and not p.is_visible("#invite")
    )
    assert live(db) == [("Birch Press", after["receipt"])]
    return after["receipt"]


def races(browser, url, db, failures):
    p = open_page(browser, url, failures)
    press(p, "reserve")
    press(p, "invite")
    old = open_page(browser, url, failures)
    assert press(p, "revoke")["state"] == "gap"
    assert press(old, "yes")["rejected"] == "stale"
    assert not live(db) and not old.is_visible("#yes") and old.inner_text("#notice")
    press(p, "reserve")
    press(p, "invite")
    assert press(p, "yes")["state"] == "accepted"
    lost = press(p, "revoke")
    assert lost["state"] == "gap" and lost["answer"] == "none"
    assert not live(db) and not p.is_visible("#yes") and not p.is_visible("#invite")
    assert press(p, "withdraw")["state"] == "withdrawn"
    old.close()
    p.close()


def pause_and_decline(p, db):
    press(p, "reserve")
    press(p, "invite")
    press(p, "defer")
    assert press(p, "revoke")["answer"] == "defer"
    result = press(p, "reserve")
    assert result["state"] == "deferred" and not p.is_visible("#invite")
    press(p, "return")
    assert "Birch Press" in p.inner_text("#detail")
    refusal = press(p, "no", True)
    assert refusal["state"] == "declined" and refusal["receipt"] == result["receipt"]
    assert live(db) == [("Birch Press", result["receipt"])]
    p.reload()
    p.wait_for_selector("#panel")
    assert p.inner_text("#reply") == "Declined" and not p.is_visible("#yes")
    check_widths(p)
    assert not press(p, "revoke")["protected"] and not live(db)
    assert press(p, "reserve")["state"] == "declined"
    assert not p.is_visible("#invite") and not p.is_visible("#yes")


def returning(browser, folder, failures):
    """Come back to a deferred request after the facts have changed, in a page left open."""

    def deferred(name):
        db = Path(folder) / name
        g = prepare(db)
        shift = [0]
        g.clock = lambda: time.time() + shift[0]
        http, url = server(g)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        first = open_page(browser, url, failures)
        for key in ("reserve", "invite", "defer"):
            press(first, key)
        return g, shift, http, url, first

    # The booking has gone. Then a different printer is booked.
    g, _, http, url, first = deferred("return-lost.sqlite")
    g.revoke(CASE)
    assert not press(first, "return")["protected"]
    assert not first.is_visible("#yes") and "Alder" not in first.inner_text("#panel")
    respond(g, {"op": "reserve", "epoch": g.view(CASE)["epoch"]})
    press(first, "refresh")
    press(first, "return")
    assert "Birch Press" in first.inner_text("#detail") and first.is_visible("#yes")
    # The booking goes while the question is on the screen. The page finds out by itself.
    g.revoke(CASE)
    first.wait_for_function("()=>!document.getElementById('yes')", timeout=9000)
    assert "Birch" not in first.inner_text("#panel") and first.inner_text("#notice")
    first.close()
    http.shutdown()

    # Nothing has changed, and then the service stops answering.
    g, _, http, url, first = deferred("return-same.sqlite")
    receipt = g.view(CASE)["receipt"]
    assert press(first, "return")["receipt"] == receipt and first.is_visible("#yes")
    # While the check is pending there is no assurance and no Accept, and a no still counts.
    first.locator("#back").click()
    held = []
    first.route("**/example", lambda route: route.continue_() if held else held.append(route))
    first.locator("#return").click()
    first.wait_for_function("()=>document.getElementById('provider').textContent==='Checking the booking'")
    assert not first.is_visible("#yes") and "Alder" not in first.inner_text("#panel")
    while not held:
        first.wait_for_timeout(50)
    held[0].continue_()
    first.wait_for_selector("#yes")
    first.unroute("**/example")
    first.route("**/example", lambda route: route.abort())
    first.locator("#back").click()
    first.locator("#return").click()
    first.wait_for_selector("#stop")
    assert not first.is_visible("#panel") and first.locator("#stop").inner_text() == "Decline"
    first.unroute("**/example")
    first.locator("#stop").click()
    first.wait_for_function("()=>document.getElementById('reply').textContent==='Declined'")
    assert g.view(CASE)["answer"] == "no" and g.view(CASE)["receipt"] == receipt
    first.close()
    http.shutdown()

    # The deadline passes a few seconds after the page was last drawn.
    g, shift, http, url, first = deferred("return-late.sqlite")
    shift[0] = g.view(CASE)["deadline"] - 6 - time.time()
    press(first, "return")
    assert first.is_visible("#yes")
    time.sleep(3)
    first.locator("#back").click()
    first.wait_for_function("()=>document.getElementById('reply').textContent==='Closed'", timeout=5500)
    assert not first.locator("#yes").count()
    first.close()
    http.shutdown()


def early_no(browser, folder, failures):
    db = Path(folder) / "early.sqlite"
    g = prepare(db)
    http, url = server(g)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    p = open_page(browser, url, failures)
    for key in ("reserve", "invite", "defer"):
        press(p, key)
    held = []
    p.route("**/example", lambda route: held.append(route) if not held else route.continue_())
    p.locator("#return").click()
    while not held:
        p.wait_for_timeout(50)
    p.locator("#no").click()
    held[0].continue_()
    p.wait_for_function("()=>document.getElementById('reply').textContent==='Declined'")
    assert g.view(CASE)["answer"] == "no" and g.view(CASE)["protected"]
    p.close()
    http.shutdown()


def run():
    if not __debug__:
        raise RuntimeError("Enable assertions to run the integration check")
    failures = []
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        path = str(Path(sys.argv[1]).resolve()) if len(sys.argv) > 1 else None
        browser = pw.chromium.launch(executable_path=path, args=["--disable-gpu"])
        db = Path(folder) / "full.sqlite"
        with example(db) as url:
            p = open_page(browser, url, failures)
            receipt = exercise(p, db)
            p.close()
        with example(db, direct=True) as url:
            p = open_page(browser, url, failures)
            assert p.inner_text("#reply") == "Withdrawn" and receipt in p.text_content("#receipt")
            assert not p.is_visible("#invite") and live(db) == [("Birch Press", receipt)]
            p.close()
        db = Path(folder) / "race.sqlite"
        with example(db) as url:
            races(browser, url, db, failures)
        db = Path(folder) / "defer.sqlite"
        with example(db) as url:
            p = open_page(browser, url, failures)
            pause_and_decline(p, db)
            p.close()
        returning(browser, folder, failures)
        early_no(browser, folder, failures)
        browser.close()
    assert not failures, failures
    print(
        "Verified separate booking and invitation, equal reply controls, deferral, voluntary return, decline, acceptance and withdrawal."
    )
    print(
        "Verified stale acceptance across tabs, loss and replacement of cover, persistent refusal and receipt retention across restart."
    )
    print(
        "Verified a return to a deferred request after a lost booking, a new printer, no change, no answer from the service and an expired deadline. A no pressed during a check was kept."
    )
    print("Verified 12 widths in eight states. No unexpected browser requests.")


if __name__ == "__main__":
    run()
