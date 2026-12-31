"""Interpret one independently verified field. Never parse a free-text request."""

__all__ = ["permission"]


def permission(*, meaning, entry):
    """Return a positive grant, refusal or unknown for the two supported schemas.

    The host supplies the exact column meaning from a trusted, versioned schema.
    A document, a model or a browser cannot attest to its own field semantics.
    """
    if type(meaning) is not str or type(entry) is not str:
        return None
    if meaning not in ("allowed", "blocked") or entry not in ("Yes", "No"):
        return None
    return (meaning == "allowed") == (entry == "Yes")
