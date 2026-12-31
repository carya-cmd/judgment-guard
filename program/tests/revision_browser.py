"""Optional SDK and Chromium comparison for the four-desk exercise."""

import itertools
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from browser import ROOT, WIDTHS, check_widths
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(ROOT))
from judgment_guard.revision import Revision, gallery
from judgment_guard.revision_demo import QUESTION, render

COMMAND = [sys.executable, "-B", "-m", "judgment_guard", "revise"]


@contextmanager
def example():
    process = subprocess.Popen(COMMAND, cwd=ROOT, stdout=subprocess.PIPE, text=True)
    try:
        link = process.stdout.readline().strip()
        address = urlsplit(link)
        assert address.hostname == "127.0.0.1" and address.port and address.path == "/"
        assert not address.fragment and not address.query
        yield link
    finally:
        process.terminate()
        process.wait(timeout=8)
        process.stdout.close()


def export(tmp):
    target = Path(tmp) / "workshop.html"
    command = COMMAND + ["--export", str(target)]
    subprocess.run(command, cwd=ROOT, capture_output=True, check=True)
    assert target.read_bytes() == render()
    assert subprocess.run(command, cwd=ROOT, capture_output=True, check=False).returncode
    assert target.read_bytes() == render()
    assert sorted(Path(tmp).iterdir()) == [target]
    return target


def all_states(p):
    # Compare the browser's status mapping with separate SDK visits. Deliberately
    # vary source order and use a different question from the precomputation.
    states = list(itertools.product(("yes", "unknown", "disputed", "no", "conflict"), repeat=4))
    rows = list(itertools.product(("retain", "replace"), states))
    got = p.evaluate(
        """rows=>rows.map(([kind,states])=>{
      const actual=states.map(value=>deskState({
         workshop:({yes:"yes",no:"no",conflict:"no",disputed:"yes"})[value]||"",
         observer:({yes:"yes",conflict:"yes",disputed:"no"})[value]||"",
         objection:value==="disputed"?"Check the note.":""
      }));
      const v=evaluateRevision(kind,actual);
      return [actual,v.after,v.held,v.added,v.removed,v.can_adopt];
    })""",
        rows,
    )
    for (mode, facts), actual in zip(rows, got, strict=True):
        r = Revision(scope="local", owner="Visitor", proxy="A file", items=gallery())
        q = "Can I collect the copy on Tuesday?"
        v = r.challenge("Visitor", q, mode, version=r.preview()["version"])
        for i, value in zip("ABCD", facts, strict=True):
            if value in ("yes", "conflict", "disputed"):
                v = r.attest("local", q, i, "Report", value != "disputed", version=v["version"])
            if value != "unknown":
                v = r.attest(
                    "local", q, i, "Studio", value in ("yes", "disputed"), version=v["version"]
                )
            if value == "disputed":
                v = r.dispute("Visitor", i, "Check the note.", version=v["version"])
        expected = [
            [row["fact"] for row in v["rows"]],
            v["after"],
            v["held"],
            v["added"],
            v["removed"],
            v["can_adopt"],
        ]
        assert actual == expected, (mode, facts, actual, expected)
    return len(rows)


def outcomes(p):
    return p.locator("#rows tr").evaluate_all("rows=>rows.map(r=>r.dataset.outcome)")


def records(p):
    return p.locator("#rows tr td:nth-child(3)").all_inner_texts()


def reset_conditions(p):
    assert p.locator("#history li").count() == 1
    assert p.input_value("#question") == QUESTION
    assert p.inner_text("#heading") == "Alder and Birch"
    assert not p.is_visible("#workshop") and not p.is_visible("#adopt")
    assert not p.locator("details[open]").count()


def sample(p):
    p.locator("#replace").press("Enter")
    assert outcomes(p) == ["held"] * 4
    assert records(p) == ["Unknown"] * 4 and p.is_disabled("#adopt")
    p.click("#sample")
    assert outcomes(p) == ["removed", "kept", "added", "excluded"]
    assert records(p) == ["No", "Yes", "Yes", "No"]
    assert p.inner_text("#heading") == "Birch and Cedar"
    assert p.is_enabled("#adopt")
    p.click("#compare summary")
    assert "Birch and Cedar" in p.inner_text("#contrast")
    p.click("#retain")
    assert outcomes(p) == ["removed", "kept", "excluded", "excluded"]
    assert records(p) == ["No", "Yes", "Yes", "No"]
    assert p.inner_text("#heading") == "Birch"
    p.click("#adopt")
    assert not p.is_visible("#adopt") and "applied" in p.inner_text("#state").lower()


def desktop(p):
    reset_conditions(p)
    check_widths(p)
    sample(p)
    check_widths(p)
    p.click("#replace")
    assert p.is_enabled("#adopt") and "changed" in p.inner_text("#notice")
    p.click("#adopt")
    p.click("#details summary")
    p.select_option("#observer-B", "no")
    assert records(p)[1] == "Conflict" and p.is_disabled("#adopt")
    assert p.inner_text("#heading") == "Cedar"
    p.click("#resolve-B")
    assert records(p)[1] == "Conflict"
    check_widths(p)
    p.fill("#review-B", "The owner attended the scan.")
    p.select_option("#finding-B", "yes")
    p.click("#resolve-B")
    assert p.input_value("#observer-B") == "" and records(p)[1] == "Yes"
    p.click("#adopt")
    p.select_option("#workshop-C", "")
    assert records(p)[2] == "Unknown" and p.is_disabled("#adopt")
    p.click("#retain")
    assert p.is_enabled("#adopt")
    p.click("#replace")
    assert p.is_disabled("#adopt")
    p.select_option("#workshop-C", "yes")
    p.click("#adopt")
    p.click("#objection summary")
    p.select_option("#desk", "C")
    p.click("#dispute")
    assert not p.is_visible("#adopt") and records(p)[2] == "Yes"
    p.fill("#reason", "Please check where the original was kept.")
    p.click("#dispute")
    assert records(p)[2] == "Disputed" and p.is_disabled("#adopt")
    p.select_option("#observer-C", "yes")
    assert records(p)[2] == "Disputed" and p.is_disabled("#adopt")
    p.click("#history-log summary")
    history = p.inner_text("#history")
    assert "Please check" in history and "The owner attended" in history
    check_widths(p)
    p.click("#undo")
    assert p.inner_text("#heading") == "Alder and Birch"
    p.click("#replace")
    assert records(p) == ["Unknown", "Unknown", "Disputed", "Unknown"]
    p.click("#sample")
    assert records(p) == ["No", "Yes", "Disputed", "No"] and p.is_disabled("#adopt")
    p.click("#edit")
    assert p.input_value("#question") == ""
    p.click("#replace")
    assert p.inner_text("#error") and not p.is_visible("#workshop")
    p.fill("#question", "Something\nelse?")
    p.click("#retain")
    assert p.inner_text("#error") and not p.is_visible("#workshop")
    weird = "<em>Will you return the copy?</em>"
    p.fill("#question", weird)
    p.click("#replace")
    assert p.inner_text("#locked") == weird and p.locator("#locked em").count() == 0
    assert records(p) == ["Unknown"] * 4 and p.is_hidden("#sample")
    for desk in "ABCD":
        p.select_option("#workshop-" + desk, "no")
    assert p.inner_text("#heading") == "No desks qualify" and p.is_enabled("#adopt")
    p.click("#adopt")
    assert "applied" in p.inner_text("#state").lower()
    p.click("#edit")
    p.fill("#question", QUESTION)
    p.click("#retain")
    assert records(p)[2] == "Disputed"
    p.click("#details summary")
    p.fill("#review-C", "Owner saw the entire copy process.")
    p.select_option("#finding-C", "yes")
    p.click("#resolve-C")
    p.click("#undo")
    p.click("#replace")
    assert records(p) == ["Unknown"] * 4
    p.click("#edit")
    p.fill("#question", "A" * 100)
    p.click("#replace")
    assert p.inner_text("#locked") == "A" * 100
    p.click("#history-log summary")
    check_widths(p)
    p.click("#reset")
    reset_conditions(p)


def page(br, url, failures, touch=False):
    page = br.new_page(
        viewport={"width": 390, "height": 844} if touch else {"width": 1160, "height": 970},
        has_touch=touch,
        is_mobile=touch,
    )
    page.set_default_timeout(5000)
    page.on("pageerror", lambda r: failures.append(str(r)))
    loads = []
    page.on("request", lambda r: loads.append(r.url) if r.url == url else None)
    page.on(
        "request",
        lambda r: (
            failures.append("Unexpected request")
            if not (r.url == url and r.method == "GET" or r.url.startswith("data:"))
            else None
        ),
    )
    response = page.goto(url)
    if not touch:
        assert response.status == 200 and response.body() == render()
    page.evaluate("document.fonts.ready")
    assert page.evaluate("Array.from(document.fonts).some(f=>f.status==='loaded')")
    return page, loads


def run(chromium):
    with sync_playwright() as pp, tempfile.TemporaryDirectory() as tmp, example() as url:
        file = export(tmp)
        browser = pp.chromium.launch(executable_path=chromium, args=["--no-sandbox"])
        failures = []
        p, loads = page(browser, url, failures)
        count = all_states(p)
        desktop(p)
        assert loads == [url]
        p.close()
        p, loads = page(browser, file.as_uri(), failures, touch=True)
        reset_conditions(p)
        p.tap("#replace")
        p.tap("#sample")
        assert outcomes(p) == ["removed", "kept", "added", "excluded"]
        p.tap("#adopt")
        p.tap("#undo")
        p.tap("#retain")
        p.tap("#sample")
        assert p.inner_text("#heading") == "Birch"
        assert loads == [file.as_uri()]
        p.reload()
        assert loads == [file.as_uri()] * 2
        reset_conditions(p)
        assert not failures, failures
        browser.close()
    print(
        f"Revision guide matched the SDK on all {count} previews. Both rules, adoption, withdrawal, disputes, resolution, undo, new questions and reload passed."
    )
    print(
        f"Verified {len(WIDTHS)} widths in five states, keyboard, touch, offline export and fonts. No unexpected browser requests."
    )


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
