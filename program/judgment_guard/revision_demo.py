"""Offline exercise with the four-desk classification and two distinct roles."""

import argparse
import json
import os
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from itertools import product
from pathlib import Path

from .revision import Revision, gallery

QUESTION = "Does the original stay with me throughout?"
STATES = ("unknown", "yes", "no", "conflict", "disputed")
MODES = ("replace", "retain")


def preview(mode, states):
    """Obtain a representative SDK preview for four already scoped answer states."""
    case = Revision(scope="copy", owner="Lee", items=gallery(), proxy="Digital copy")
    v = case.challenge("Lee", QUESTION, mode, version=case.preview()["version"])
    for i, fact in zip("ABCD", states, strict=True):
        if fact == "disputed":
            v = case.dispute("Lee", i, "Please check this answer.", version=v["version"])
        if fact in ("yes", "no", "conflict"):
            v = case.attest("copy", QUESTION, i, "Workshop", fact != "no", version=v["version"])
        if fact == "conflict":
            v = case.attest("copy", QUESTION, i, "Observer", False, version=v["version"])
    if tuple(r["fact"] for r in v["rows"]) != states:
        raise RuntimeError("Unexpected answer states")
    return v


def guide():
    """Exhaust both modes and every combination of the five per-desk states.

    Each entry stores the SDK outcome for all four desks and permission to adopt
    the view. A new question in the browser always starts with fresh evidence.
    Only the public example can load the example notes.
    """
    catalog = gallery()
    if (
        [(r["id"], r["title"]) for r in catalog]
        != list(zip("ABCD", ("Alder", "Birch", "Cedar", "Elm"), strict=True))
        or [r["id"] for r in catalog if r["proxy"]] != ["A", "B"]
        or not all(r["eligible"] for r in catalog)
    ):
        raise RuntimeError("The example needs four eligible desks in the original order")
    tables = {}
    code = {"held": "h", "match": "m", "excluded": "x"}
    for mode in MODES:
        commands = []
        for states in product(STATES, repeat=4):
            v = preview(mode, states)
            commands.append(
                "".join(code[r["result"]] for r in v["rows"]) + str(int(v["can_adopt"]))
            )
        tables[mode] = commands
    return {"catalog": catalog, "question": QUESTION, "states": STATES, "tables": tables}


@lru_cache(maxsize=1)
def render():
    """Generate the same self-contained file for export or local viewing."""
    template = files("judgment_guard").joinpath("revision.html").read_text(encoding="utf-8")
    data = json.dumps(guide(), ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    if template.count("@@REVISION@@") != 1:
        raise ValueError("Invalid revision template.")
    return template.replace("@@REVISION@@", data.replace("<", r"\u003c")).encode("utf-8")


def server(page):
    class Page(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def do_GET(self):
            ok = self.headers.get_all("Host") == [host] and self.path == "/"
            data = page if ok else b""
            self.send_response(200 if ok else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "font-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

    http = ThreadingHTTPServer(("127.0.0.1", 0), Page)
    host = "127.0.0.1:" + str(http.server_port)
    return http, "http://" + host + "/"


def main(argv=None):
    cli = argparse.ArgumentParser(
        description="Revise a classification in a fictional copy workshop"
    )
    cli.add_argument(
        "--export",
        type=Path,
        metavar="NEW_HTML",
        help="Write a new self-contained HTML file instead of starting a server",
    )
    args = cli.parse_args(argv)
    os.umask(0o077)
    page = render()
    if args.export is not None:
        if args.export.suffix.lower() != ".html":
            cli.error("Provide a new .html file path.")
        try:
            with args.export.open("xb") as handle:
                handle.write(page)
        except OSError:
            cli.error("Use a new .html file name in a writable directory.")
        print(args.export.absolute())
        return
    http, address = server(page)
    print(address, flush=True)
    print("Open the exercise on this computer. Ctrl+C stops the local server.", flush=True)
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        http.server_close()


if __name__ == "__main__":
    main()
