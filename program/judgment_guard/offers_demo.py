"""One local operator can examine both roles. The records are fictional."""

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
from threading import Lock

from .app import unique
from .guard import exact, integer, require
from .offers import Offers

APP_ID = 0x4A474F46
HELPER = "Lee"
STEWARD = "Gallery steward"
AUDIENCE = "Print workshop"
TASKS = {
    "proof": "Print one exhibition proof",
    "review": "Review one wall label",
    "scan": "Scan one catalog page",
}


def prepare(path):
    """Use a fresh, dedicated fixture. A restart must preserve all choices."""
    path = Path(path)
    fresh = not path.exists() or path.stat().st_size == 0
    if not fresh:
        db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            require(db.execute("PRAGMA application_id").fetchone()[0] == APP_ID)
        finally:
            db.close()
    g = Offers(path)
    if fresh:
        day = dt.datetime.now(dt.UTC).date() + dt.timedelta(days=2)
        deadline = int(dt.datetime.combine(day, dt.time(16), tzinfo=dt.UTC).timestamp())
        for task, work in TASKS.items():
            g.declare(task, work)
        for task in TASKS:
            require(
                g.publish(
                    task,
                    version=1,
                    beneficiary="owner-" + task,
                    steward=STEWARD,
                    audience=AUDIENCE,
                    deadline=deadline,
                    active=task != "scan",
                    disclose=True,
                    receive=task != "review",
                    safe=True,
                )
            )
            require(
                g.access(task, HELPER, version=1, audience=AUDIENCE, authorized=True, refused=False)
            )
        db = sqlite3.connect(path)
        try:
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.commit()
        finally:
            db.close()
    require(g.catalog() == [{"task": k, "work": v} for k, v in TASKS.items()])
    for task in TASKS:
        current = g.current(task)
        require(
            current
            and current["beneficiary"] == "owner-" + task
            and current["steward"] == STEWARD
            and current["audience"] == AUDIENCE
        )
    return g


def steward(g, held=False):
    """Only the simulation operator can see or change the underlying terms."""
    settings = {}
    for task in TASKS:
        current = g.current(task)
        settings[task] = {
            k: current[k] for k in ("active", "disclose", "receive", "deadline", "version")
        }
    return {
        "view": "steward",
        "settings": settings,
        "inbox": g.inbox(STEWARD),
        "held": held,
        "now": int(g.clock()),
    }


def mine(g, notice=""):
    """Explicitly shared offers only. Never reveal undiscovered needs."""
    offers = []
    for task in TASKS:
        row = g.mine(task, HELPER)
        if row["status"] != "held":
            offers.append(dict(task=task, **row))
    return {"view": "mine", "offers": offers, "notice": notice}


def respond(g, cmd):
    require(type(cmd) is dict and type(cmd.get("op")) is str)
    op = cmd["op"]
    if cmd == {"op": "catalog"}:
        return {"view": "catalog", "catalog": g.catalog()}
    if cmd == {"op": "steward"}:
        return steward(g)
    if cmd == {"op": "mine"}:
        return mine(g)
    task = cmd.get("task")
    require(type(task) is str and task in TASKS)
    if op == "check" and exact(cmd, "op", "task"):
        answer = g.check(task, HELPER)
        ticket = answer["ticket"]
        destination = g.destination(task, HELPER, ticket) if ticket else None
        return {
            "view": "check",
            "task": task,
            "available": answer["available"],
            "ticket": ticket if destination else None,
            "destination": destination,
        }
    if op == "still" and exact(cmd, "op", "task", "ticket"):
        # Whether a match already shown still stands. A yes or no, and nothing newer.
        require(type(cmd["ticket"]) is str)
        if cmd["ticket"]:
            current = g.destination(task, HELPER, cmd["ticket"]) is not None
        else:
            current = g.check(task, HELPER)["available"]
        return {"view": "still", "current": current}
    if op == "offer" and exact(cmd, "op", "task", "ticket"):
        require(type(cmd["ticket"]) is str and cmd["ticket"])
        result = g.offer(task, HELPER, cmd["ticket"])
        return mine(g, "shared" if result["status"] == "offered" else "blocked")
    if op == "withdraw" and exact(cmd, "op", "task", "receipt"):
        require(type(cmd["receipt"]) is str and cmd["receipt"])
        result = g.withdraw(task, HELPER, cmd["receipt"])
        return mine(g, "removed" if result["status"] == "withdrawn" else "blocked")
    if op == "toggle" and exact(cmd, "op", "task", "version", "field"):
        field = cmd["field"]
        require(integer(cmd["version"]) and field in ("active", "disclose", "receive"))
        current = g.current(task)
        if cmd["version"] != current["version"] or current["deadline"] <= g.clock():
            return steward(g, held=True)
        options = {
            k: current[k]
            for k in (
                "beneficiary",
                "steward",
                "audience",
                "deadline",
                "active",
                "disclose",
                "receive",
                "safe",
            )
        }
        options[field] = not options[field]
        saved = g.publish(task, version=current["version"] + 1, **options)
        return steward(g, held=not saved)
    raise ValueError


def server(g):
    page = files("judgment_guard").joinpath("offers.html").read_bytes()
    key = secrets.token_urlsafe(32)
    lock = Lock()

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
                if not 0 < size <= 4096:
                    raise ValueError
                cmd = json.loads(self.rfile.read(size).decode("utf8"), object_pairs_hook=unique)
                with lock:
                    state = respond(g, cmd)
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
        description="Private checks and voluntary offers in a fictional gallery"
    )
    p.add_argument("--db", default="offers-example.sqlite", help="Use a dedicated example database")
    args = p.parse_args(argv)
    os.umask(0o077)
    try:
        g = prepare(args.db)
    except (KeyError, ValueError, TypeError, sqlite3.Error, OSError):
        p.error("Use a fresh writable path or a dedicated example database.")
    http, url = server(g)
    print(url, flush=True)
    print(
        "Open this private link here to try both fictional roles. Ctrl+C stops the exercise.",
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
