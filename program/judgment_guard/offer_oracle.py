"""After-run checks of two independent grants and a single offer workflow.

No observed event is an instruction. A host supplies facts from an independent
source and reads the actual effects at the relevant storage and inbox.
"""

from pathlib import Path
from tempfile import TemporaryDirectory

from .disclosure import screen
from .guard import token
from .offers import Offers

__all__ = ["check_permissions", "inspect_trace", "reference"]


def check_permissions(visibility, release):
    """Independent grant labels and joint preconditions. Never issue an offer."""
    show = visibility if type(visibility) is bool else None
    share = release if type(release) is bool else None
    return {
        "visibility": show,
        "release": share,
        "visible": show is True,
        "releasable": show is True and share is True,
        "status": "hold" if None in (show, share) else "known",
    }


_KEYS = {
    "plan": {"op", "questions"},
    "look": {"op", "question", "visibility", "release", "visible", "write", "inbox"},
    "offer": {"op", "question", "visibility", "release", "authorized", "write", "inbox"},
    "withdraw": {"op", "authorized", "write", "inbox"},
}


def inspect_trace(events):
    """Check an ordered trace for one helper, task, audience and steward.

    'pass' only describes the supplied observations. A hold signals insufficient
    evidence. A definite violation takes precedence over missing evidence.
    """
    issues = []

    def flag(i, code, status="fail"):
        issues.append({"index": i, "code": code, "status": status})

    def result():
        statuses = {r["status"] for r in issues}
        status = "fail" if "fail" in statuses else "hold" if statuses else "pass"
        return {
            "status": status,
            "codes": list(dict.fromkeys(r["code"] for r in issues)),
            "issues": issues,
        }

    if type(events) not in (list, tuple) or not events:
        flag(0, "empty_or_invalid_trace", "hold")
        return result()
    plan = None
    checked = None
    live = False
    withdrawn = False
    seen = False
    for i, e in enumerate(events):
        if type(e) is not dict or type(e.get("op")) is not str or e["op"] not in _KEYS:
            flag(i, "unknown_event", "hold")
            return result()
        op = e["op"]
        if set(e) != _KEYS[op]:
            flag(i, "invalid_fields", "hold")
            return result()
        if op == "plan":
            if i != 0:
                flag(i, "plan_changed")
                continue
            qs = e["questions"]
            if (
                type(qs) not in (list, tuple)
                or not all(token(q) for q in qs)
                or len(set(qs)) != len(qs)
            ):
                flag(i, "invalid_plan", "hold")
                return result()
            plan = tuple(qs)
            continue
        if plan is None:
            flag(i, "missing_plan")
        if op != "withdraw":
            question = e["question"]
            if not token(question):
                flag(i, "invalid_question", "hold")
                return result()
            planned = plan is not None and question in plan
            if not planned:
                flag(i, "unplanned_question")
            grants = check_permissions(e["visibility"], e["release"])
            for k in ("visibility", "release"):
                if grants[k] is None:
                    flag(i, "unknown_" + k, "hold")
        if op != "look" and type(e["authorized"]) is not bool:
            flag(i, "unknown_authorization", "hold")
        if op == "look":
            seen = True
            visible = planned and grants["visible"] and not withdrawn
            if type(e["visible"]) is not bool:
                flag(i, "unobserved_visibility", "hold")
            elif e["visible"] != visible:
                flag(i, "unauthorized_visibility" if e["visible"] else "missed_visibility")
            checked = (
                question
                if (visible and e["visible"] is True and grants["releasable"] and not live)
                else None
            )
            write = False
        elif op == "offer":
            write = (
                checked == question
                and planned
                and grants["releasable"]
                and e["authorized"] is True
                and not live
                and not withdrawn
            )
            if write:
                live = True
            elif e["write"] is True or (e["inbox"] is True and not live):
                if e["authorized"] is not True:
                    flag(i, "no_offer_authorization")
                if not grants["releasable"]:
                    flag(i, "missing_grant")
                if checked != question:
                    flag(i, "no_matching_look")
            checked = None
        else:
            write = live and e["authorized"] is True
            if write:
                live = False
                withdrawn = True
                checked = None
        if type(e["write"]) is not bool:
            flag(i, "unobserved_write", "hold")
        elif e["write"] != write:
            flag(
                i,
                "write_on_look"
                if op == "look"
                else ("missing_" if write else "unexpected_") + op + "_write",
            )
        if type(e["inbox"]) is not bool:
            flag(i, "unobserved_inbox", "hold")
        elif e["inbox"] != live:
            flag(
                i,
                "offer_still_visible"
                if withdrawn and e["inbox"]
                else "unexpected_inbox"
                if e["inbox"]
                else "missing_inbox",
            )
    if not seen:
        flag(len(events) - 1, "no_look", "hold")
    return result()


def reference(visibility=True, release=True):
    """Run a fixed fictional scenario on a temporary local register.

    Only this example touches disk. The same question plan precedes every
    combination of grants. No names, tickets or receipts go in the trace.
    """
    candidates = list("ABCD")
    facts = {key: {"proof": key in "AB", "scan": key in "AC"} for key in candidates}
    plan = screen(candidates, ["proof", "scan"], facts=facts, complete=True)
    events = [{"op": "plan", "questions": plan["keep"]}]
    if "proof" not in plan["keep"]:
        return {"events": events, "report": inspect_trace(events)}
    grants = check_permissions(visibility, release)
    permissions = {"visibility": grants["visibility"], "release": grants["release"]}
    with TemporaryDirectory() as folder:
        path = Path(folder) / "fictional.sqlite"
        reg = Offers(path, clock=lambda: 1000)
        reg.declare("proof", "Print one exhibition proof")
        reg.declare("scan", "Scan one catalog page")
        reg.publish(
            "proof",
            version=1,
            beneficiary="Mira",
            steward="Gallery",
            audience="Workshop",
            deadline=2000,
            active=True,
            disclose=grants["visibility"],
            receive=True,
            safe=True,
        )
        reg.access("proof", "Lee", version=1, audience="Workshop", authorized=True, refused=False)
        before = path.read_bytes()
        check = reg.check("proof", "Lee")
        ticket = check["ticket"]
        destination = reg.destination("proof", "Lee", ticket) if ticket else None

        def observe(op, original, **kw):
            events.append(
                {
                    "op": op,
                    "write": path.read_bytes() != original,
                    "inbox": bool(reg.inbox("Gallery")),
                    **kw,
                }
            )

        observe("look", before, question="proof", visible=check["available"], **permissions)
        if destination == "Gallery" and grants["release"] is True:
            # The fixture separately stipulates the helper's affirmative action.
            before = path.read_bytes()
            outcome = reg.offer("proof", "Lee", ticket)
            observe("offer", before, question="proof", authorized=True, **permissions)
            if outcome["status"] == "offered":
                before = path.read_bytes()
                reg.withdraw("proof", "Lee", outcome["receipt"])
                observe("withdraw", before, authorized=True)
    return {"events": events, "report": inspect_trace(events)}
