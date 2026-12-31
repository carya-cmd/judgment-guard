"""One fictional gallery case. The private link exercises both demo roles.

Use the Refusal API with separate authenticated principals in an integration.
This demonstration never imports live cases or contacts anyone.
"""

import argparse
import datetime as dt
import hmac
import json
import os
import secrets
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path

from .app import unique
from .refusal import Refusal

CASE = "exhibition-proof"
VOLUNTEER = "Lee"
BENEFICIARY = "Mira"
WORK = "Print one exhibition proof"
LEAD = 7200
APP_ID = 0x4A475246


def prepare(path):
    """Create an isolated demonstration database, or reopen this example."""
    path = Path(path)
    fresh = not path.exists() or path.stat().st_size == 0
    if not fresh:
        db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            if db.execute("PRAGMA application_id").fetchone()[0] != APP_ID:
                raise ValueError("Use a dedicated example database.")
        finally:
            db.close()
    g = Refusal(path)
    if fresh:
        day = dt.datetime.now(dt.UTC).date() + dt.timedelta(days=2)
        deadline = int(dt.datetime.combine(day, dt.time(16), tzinfo=dt.UTC).timestamp())
        g.register(CASE, VOLUNTEER, BENEFICIARY, WORK, deadline)
        db = sqlite3.connect(path)
        try:
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.commit()
        finally:
            db.close()
    s = g.view(CASE)
    if (s["volunteer"], s["beneficiary"], s["work"]) != (VOLUNTEER, BENEFICIARY, WORK):
        raise ValueError("Unexpected example case.")
    return g


def respond(g, cmd):
    """Only the simulation operator can alter cover here. All facts are fixtures."""
    if type(cmd) is not dict or type(cmd.get("op")) is not str:
        raise ValueError
    op = cmd["op"]
    if cmd == {"op": "view"}:
        return g.view(CASE)
    if (
        set(cmd) != {"op", "epoch"}
        or type(cmd["epoch"]) is not int
        or not 0 <= cmd["epoch"] < 2**53
    ):
        raise ValueError
    epoch = cmd["epoch"]
    if op in ("yes", "no", "defer", "withdraw"):
        return g.reply(CASE, VOLUNTEER, cmd)
    if op == "invite":
        return g.invite(CASE, epoch=epoch)
    if op == "revoke":
        return g.revoke(CASE, epoch=epoch)
    if op == "reserve":
        s = g.view(CASE)
        if int(g.clock()) >= s["deadline"] - LEAD:
            return dict(s, rejected="booking_cutoff")
        version = s["version"] + 1
        name = {1: "Alder Press", 2: "Birch Press", 3: "Cedar Press"}.get(
            version, f"Press {version}"
        )
        return g.reserve(
            CASE,
            version=version,
            slot=f"proof-{version}",
            provider=name,
            work=WORK,
            ready=s["deadline"] - LEAD,
            through=s["deadline"] + 3600,
            authorized=True,
            agreed=True,
            accepted=True,
            unencumbered=True,
            epoch=epoch,
        )
    raise ValueError


def server(g):
    page = files("judgment_guard").joinpath("refusal.html").read_bytes()
    key = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def reply(self, code, data=None):
            body = page if data is None else json.dumps(data, allow_nan=False).encode("ascii")
            self.send_response(code)
            mime = "text/html" if data is None else "application/json"
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; "
                "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get_all("Host") != [host] or self.path != "/":
                return self.reply(404, {})
            self.reply(200)

        def do_POST(self):
            if (
                self.path != "/example"
                or self.headers.get_all("Host") != [host]
                or self.headers.get_all("Origin") != [origin]
                or not hmac.compare_digest(
                    self.headers.get("X-Example-Token", "").encode("latin-1"), key.encode()
                )
            ):
                return self.reply(403, {})
            try:
                if (
                    self.headers.get_content_type() != "application/json"
                    or "Transfer-Encoding" in self.headers
                    or len(self.headers.get_all("Content-Length", [])) != 1
                ):
                    raise ValueError
                size = int(self.headers["Content-Length"])
                if not 0 < size <= 1024:
                    raise ValueError
                cmd = json.loads(self.rfile.read(size).decode("utf8"), object_pairs_hook=unique)
                state = respond(g, cmd)
                state["server_time"] = int(g.clock())
                state["booking_cutoff"] = state["deadline"] - LEAD
            except (TypeError, ValueError, OverflowError, RecursionError):
                return self.reply(400, {})
            except (KeyError, PermissionError):
                return self.reply(403, {})
            except sqlite3.Error:
                return self.reply(503, {})
            self.reply(200, state)

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    host = "127.0.0.1:" + str(http.server_port)
    origin = "http://" + host
    return http, origin + "/#" + key


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Local refusal exercise with a fictional gallery and two roles"
    )
    p.add_argument(
        "--db", default="refusal-example.sqlite", help="Database reserved for this exercise"
    )
    args = p.parse_args(argv)
    os.umask(0o077)
    try:
        g = prepare(args.db)
    except (KeyError, ValueError, sqlite3.Error, OSError):
        p.error("Use a writable example database or a fresh file path.")
    http, url = server(g)
    print(url, flush=True)
    print(
        "Open this private demo link on this computer. It controls both fictional roles. Ctrl+C stops the session.",
        flush=True,
    )
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        http.server_close()


if __name__ == "__main__":
    main()
