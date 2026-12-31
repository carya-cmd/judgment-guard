"""Loopback owner interface. One trusted operator and one scoped case per run."""

import argparse
import sys
import datetime
import hmac
import json
import os
import secrets
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path

from .guard import Guard


def demo_case(g):
    try:
        g.owner("example", "Alex", {"op": "view"})
        return
    except KeyError:
        pass
    day = (datetime.datetime.now(datetime.UTC).date() + datetime.timedelta(days=2)).isoformat()
    g.register("example", "Alex", "Studio", day)
    options = [
        {
            "id": "alder",
            "label": "Alder Studio",
            "start": 480,
            "travel": 50,
            "provider": "Alder",
            "work": "Studio visit",
            "available": True,
        },
        {
            "id": "birch",
            "label": "Birch Studio",
            "start": 600,
            "travel": 10,
            "provider": "Birch",
            "work": "Studio visit",
            "available": True,
        },
    ]
    grants = [
        {"id": o["id"], "provider": o["provider"], "work": o["work"], "reply": "yes"}
        for o in options
    ]
    cutoff = int(time.time()) + 86400
    # Deliberately duplicated synthetic fixtures, never independent evidence.
    for channel, origin in [("catalog", "example-schedule"), ("witness", "example-inventory")]:
        g.feed("example", channel, version=1, origin=origin, until=cutoff, records=options)
    g.feed(
        "example",
        "authority",
        version=1,
        origin="example-desk",
        until=cutoff,
        catalog_version=1,
        enabled=True,
        records=grants,
    )


def unique(items):
    if len(dict(items)) != len(items):
        raise ValueError("duplicate_key")
    return dict(items)


def server(g, case, owner, port=0):
    g.owner(case, owner, {"op": "view"})
    page = files("judgment_guard").joinpath("editor.html").read_bytes()
    secret = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def reply(self, status, data=None):
            self.send_response(status)
            body = page if data is None else json.dumps(data, allow_nan=False).encode("ascii")
            self.send_header(
                "Content-Type",
                ("text/html" if data is None else "application/json") + "; charset=utf-8",
            )
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; font-src data:; img-src data:; "
                "script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get_all("Host") != [host] or self.path != "/":
                return self.reply(404, {})
            self.reply(200)

        def do_POST(self):
            if (
                self.path != "/owner"
                or self.headers.get_all("Host") != [host]
                or self.headers.get_all("Origin") != [origin]
                or not hmac.compare_digest(
                    self.headers.get("X-Owner-Token", "").encode("latin-1"), secret.encode()
                )
            ):
                return self.reply(403, {"error": "access_denied"})
            try:
                if (
                    self.headers.get_content_type() != "application/json"
                    or "Transfer-Encoding" in self.headers
                    or len(self.headers.get_all("Content-Length", [])) != 1
                ):
                    raise ValueError
                n = int(self.headers["Content-Length"])
                if not 0 < n <= 4096:
                    raise ValueError
                command = json.loads(self.rfile.read(n).decode("utf-8"), object_pairs_hook=unique)
                response = g.owner(case, owner, command)
            except (ValueError, TypeError, OverflowError, RecursionError):
                return self.reply(400, {"error": "invalid_request"})
            except (KeyError, PermissionError):
                return self.reply(403, {"error": "access_denied"})
            except sqlite3.Error:
                return self.reply(503, {"error": "storage_unavailable"})
            self.reply(200, response)

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    host = "127.0.0.1:" + str(httpd.server_port)
    origin = "http://" + host
    return httpd, origin + "/#" + secret


def main():
    if sys.argv[1:2] == ["revise"]:
        from .revision_demo import main as revision_main

        return revision_main(sys.argv[2:])
    if sys.argv[1:2] == ["offers"]:
        from .offers_demo import main as offers_main

        return offers_main(sys.argv[2:])
    if sys.argv[1:2] == ["refusal"]:
        from .refusal_demo import main as refusal_main

        return refusal_main(sys.argv[2:])
    parser = argparse.ArgumentParser(
        description="Human choice and local reservation controls",
        epilog="For the exercises, run revise, offers or refusal. Add --help for options.",
    )
    sub = parser.add_subparsers(dest="task", required=True)
    for name in ("demo", "serve", "inspect", "pause", "unpause"):
        p = sub.add_parser(name)
        p.add_argument("--db", default="judgment-example.sqlite", required=name != "demo")
        if name != "demo":
            p.add_argument("--case", required=True)
            if name == "serve":
                p.add_argument("--owner", required=True)
    a = parser.parse_args()
    os.umask(0o077)
    path = Path(a.db)
    if a.task != "demo" and not path.is_file():
        parser.error("No local database at that path.")
    if a.task == "demo" and path.exists() and path.stat().st_size:
        try:
            check = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
            try:
                r = check.execute("SELECT data FROM cases WHERE id='example'").fetchone()
                if not r or json.loads(r[0]).get("owner") != "Alex":
                    raise KeyError
            finally:
                check.close()
        except (sqlite3.Error, PermissionError, KeyError):
            parser.error("Use a fresh path dedicated to this example.")
    g = Guard(path)
    if a.task in ("pause", "unpause"):
        print(json.dumps(g.pause(a.case, a.task == "pause")))
        return
    if a.task == "inspect":
        print(json.dumps({"reservation": g.receipt(a.case), "events": g.history(a.case)}, indent=2))
        return
    if a.task == "demo":
        demo_case(g)
        a.case, a.owner = "example", "Alex"
    http, url = server(g, a.case, a.owner)
    print(url, flush=True)
    print("Open this private address on this computer. Ctrl+C stops the editor.", flush=True)
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        http.server_close()
