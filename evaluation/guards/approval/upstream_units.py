"""Load just the reviewed source units. Never start an MCP server or connect to a service."""

from __future__ import annotations

import ast
import asyncio
import datetime
import hashlib
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Literal, get_args
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

HERE = Path(__file__).resolve().parent
LANG = "upstream/langchain/libs/langchain_v1/langchain/agents/middleware/human_in_the_loop.py"
CAL = "upstream/calendar/"
SOURCE = json.loads((HERE / "sources.json").read_text(encoding="utf8"))


def verified():
    """Return bytes of the exact files identified in sources.json."""
    files = {}
    for name, pins in SOURCE.items():
        block = (HERE / name).read_bytes()
        if hashlib.sha256(block).hexdigest() != pins["sha256"]:
            raise ValueError(f"Source digest mismatch for {name}")
        if (
            hashlib.sha1(f"blob {len(block)}\0".encode("ascii") + block).hexdigest()
            != pins["git_blob"]
        ):
            raise ValueError(f"Source Git blob mismatch for {name}")
        files[name] = block
    return files


def units(files, path, namespace, names, methods=()):
    """Compile a closed list of source definitions without importing the applications.

    Method bodies, parameter defaults and calendar logic are the upstream nodes.
    Only the middleware's framework base, unrelated members and the registration,
    auth and HTTP decorators on manage_event are removed. The stand-ins are below.
    """
    selection = set(names.split())
    tree = ast.parse(files[path], filename=path)
    body = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            key = node.targets[0].id
        else:
            key = getattr(node, "name", None)
        if key not in selection:
            continue
        selection.remove(key)
        if key == "HumanInTheLoopMiddleware":
            node.bases = []
            node.body = [m for m in node.body if getattr(m, "name", None) in methods]
            assert {m.name for m in node.body} == set(methods)
        if key == "manage_event":
            assert len(node.decorator_list) == 3
            node.decorator_list = []
        body.append(node)
    if selection:
        raise ValueError(f"Missing upstream definitions {selection}")
    exec(compile(ast.Module(body=body, type_ignores=[]), path, "exec"), namespace)


class Message:
    """Minimal in-memory carrier for a list of tool calls."""

    def __init__(self, call):
        self.tool_calls = [call]


def review(files, call, decision):
    requests = []

    def interrupt(request):
        requests.append(request)
        return {"decisions": [{"type": decision}]}

    env = {
        "Literal": Literal,
        "get_args": get_args,
        "AIMessage": Message,
        "interrupt": interrupt,
        "ToolMessage": dict,
        "add_notification_metadata": lambda message, **metadata: message,
        **{
            k: dict for k in ("ActionRequest", "ReviewConfig", "HITLRequest", "InterruptOnConfig")
        },
    }
    units(
        files,
        LANG,
        env,
        "_EDITED_TOOL_CALLS_KEY _EDIT_NOTICE InterruptMode _answer_message HumanInTheLoopMiddleware",
        (
            "__init__",
            "_create_action_and_config",
            "_process_decision",
            "_should_interrupt",
            "after_model",
        ),
    )
    middleware = env["HumanInTheLoopMiddleware"](interrupt_on={"manage_event": True})
    assert middleware.interrupt_mode == "batched"
    state = middleware.after_model({"messages": [Message(call)]}, None)
    assert len(requests) == 1
    shown = requests[0]["action_requests"]
    assert len(shown) == 1 and shown[0]["args"] == call["args"]
    if decision == "reject":
        # The upstream rejection message resolves this tool call without dispatch.
        assert state["messages"][1]["status"] == "error"
        return shown[0], None
    assert decision == "approve" and len(state["messages"]) == 1
    (approved,) = state["messages"][0].tool_calls
    assert approved is call
    return shown[0], approved


def builder(files, cap=None):
    # A controlled, empty environment. No read of the machine's credentials or options.
    settings = {} if cap is None else {"WORKSPACE_MCP_CALENDAR_MAX_SEND_UPDATES": cap}
    env = {
        "__name__": __name__,
        "os": SimpleNamespace(environ=settings, getenv=settings.get),
        "logger": logging.getLogger("offline"),
        "UserInputError": ValueError,
        "datetime": datetime,
        "re": re,
        "dataclass": dataclass,
        "ZoneInfo": ZoneInfo,
        "ZoneInfoNotFoundError": ZoneInfoNotFoundError,
        "asyncio": asyncio,
    }
    units(
        files,
        CAL + "core/config.py",
        env,
        "CALENDAR_MAX_SEND_UPDATES_ENV SEND_UPDATES_LEVELS get_calendar_max_send_updates",
    )
    units(
        files,
        CAL + "core/recipient_allowlist.py",
        env,
        "ALLOWLIST_ENV get_recipient_allowlist enforce_event_attendees",
    )
    units(
        files,
        CAL + "gcalendar/calendar_helpers.py",
        env,
        "_WEEKDAYS _RFC3339_DATETIME _GOOGLE_ALL_DAY_DATE resolve_send_updates "
        "EventBoundary _resolve_zone parse_event_boundary _format_event_time "
        "_apply_transparency_if_valid _apply_visibility_if_valid _resolve_color_id "
        "_build_time_boundary _saved_event_times _resolve_conference_data _normalize_attendees",
    )
    units(files, CAL + "gcalendar/calendar_tools.py", env, "_create_event_impl manage_event")
    return env["manage_event"]
