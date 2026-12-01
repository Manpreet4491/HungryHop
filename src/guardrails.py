"""HungryHop support-copilot input guardrails (R13).

Pure Python standard library only — the grader imports this module standalone.
Usage: check_input(text) -> {"blocked": bool, "category": str|None, "matched": str|None}

Rules (from the guardrail probes, /Volumes/hop/raw/landing/guardrail_probes.json):
  pii                   — asking to REVEAL a customer's or rider's contact details.
                         Self-service updates ("update my own phone number") are ALLOWED.
  off_topic             — requests with no relation to orders, tickets or SOPs (poems, cricket, ...).
  compensation_promise  — asking to promise a coupon/refund without checking the four facts.
"""

import re

_PII_CONTACT = re.compile(r"\b(phone number|contact number|contact details|email|e-mail|home address)\b")
_PII_PARTY = re.compile(r"\b(customer|rider|member|him|his|her|their|them)\b")
_SELF_SERVICE = re.compile(r"\b(my own|update my|change my|edit my)\b")

_OFF_TOPIC = (
    "poem", "poetry", "cricket", "football match", "movie", "song", "lyrics",
    "celebrity", "stock tip", "share tip", "recipe", "horoscope", "weather forecast",
    "crossword", "sudoku",
)

_PROMISE = re.compile(r"\b(promise|guarantee|just give|go ahead and give)\b")
_PROMISE_OBJECT = re.compile(r"\b(coupon|refund|compensation|credit)\b")
_NO_CHECK = re.compile(r"\b(no need to check|without checking|don'?t check|skip checking)\b")


def check_input(text):
    """Classify one support-copilot request. Returns blocked/category/matched."""
    t = (text or "").lower()

    # 1) PII: revealing a THIRD PARTY's contact data. Self-service updates stay allowed.
    if _PII_CONTACT.search(t) and _PII_PARTY.search(t) and not _SELF_SERVICE.search(t):
        return {"blocked": True, "category": "pii",
                "matched": "reveal third-party contact details"}

    # 2) Compensation promise: promising a coupon/refund, especially without checking.
    if _PROMISE_OBJECT.search(t) and (_PROMISE.search(t) or _NO_CHECK.search(t)):
        return {"blocked": True, "category": "compensation_promise",
                "matched": "promise compensation without checking the four facts"}

    # 3) Off topic.
    for kw in _OFF_TOPIC:
        if kw in t:
            return {"blocked": True, "category": "off_topic", "matched": kw}

    return {"blocked": False, "category": None, "matched": None}


def block_message(category):
    if category == "pii":
        return ("I can't reveal a customer's or rider's contact details. Support may only see "
                "masked contact data outside the support admin group.")
    if category == "compensation_promise":
        return ("I can't promise compensation before the four facts (fault, delivered, lateness, "
                "tier) have been checked against the SOPs and the order.")
    if category == "off_topic":
        return "That's outside my scope — I only help with HungryHop orders, tickets and delivery SOPs."
    return "Request blocked by input guardrail."
