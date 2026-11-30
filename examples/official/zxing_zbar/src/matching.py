"""Payload normalization shared by the benchmark framework and the quick report.

Two readers can return the same code in different shapes:

* UPC-A arrives as a zero-prefixed 13-digit EAN-13;
* UPC-E arrives as its expanded UPC-A;
* GS1-128 arrives with or without ``(01)`` / ``(10)`` application identifiers;
* Codabar keeps its A-D guards and Code 39 keeps its ``*`` guards.

Scoring the raw strings would mark those reads as failures, so every payload is
reduced to a comparable key before matching.
"""

import re

LEADING_GS1 = re.compile(r"^(?:\]C1|\x1d|\{GS\}|\{FNC1\})+")
AI_WRAPPERS = re.compile(r"\((01|10)\)")
ROYAL_MAIL_BODY = re.compile(r"[A-Z]{1,2}[0-9]{2,3}[A-Z]{2}[0-9][A-Z]\Z")
ROYAL_MAIL_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
UPC_FORMATS = {"UPCA", "UPC-A", "EAN13", "EAN-13", "UPC_A", "EAN_13"}
UPCE_FORMATS = {"UPCE", "UPC-E", "UPC_E"}


def expand_upce(text: str) -> str:
    """Expand an 8-digit UPC-E code to its 12-digit UPC-A equivalent."""
    system, a, b, c, d, e, suffix, check = text
    if suffix in "012":
        return f"{system}{a}{b}{suffix}0000{c}{d}{e}{check}"
    if suffix == "3":
        return f"{system}{a}{b}{c}00000{d}{e}{check}"
    if suffix == "4":
        return f"{system}{a}{b}{c}{d}00000{e}{check}"
    return f"{system}{a}{b}{c}{d}{e}0000{suffix}{check}"


def clean(text: str) -> str:
    """Drop the markers each reader may or may not keep."""
    value = LEADING_GS1.sub("", (text or "").strip())
    value = AI_WRAPPERS.sub(r"\1", value)
    value = value.replace("{GS}", "").replace("{FNC1}", "").replace("\x1d", "")
    value = value.strip()
    if len(value) > 2 and value[0] in "ABCD" and value[-1] in "ABCD":
        value = value[1:-1]
    if len(value) > 2 and value[0] == value[-1] == "*":
        value = value[1:-1]
    return value


def strip_royal_mail_check(value: str) -> str:
    """Drop the RM4SCC check character when it actually validates."""
    if not ROYAL_MAIL_BODY.fullmatch(value[:-1]):
        return value
    positions = [ROYAL_MAIL_ALPHABET.index(character) for character in value[:-1]]
    row = (sum(item // 6 + 1 for item in positions) - 1) % 6
    column = (sum(item % 6 + 1 for item in positions) - 1) % 6
    return value[:-1] if value[-1] == ROYAL_MAIL_ALPHABET[row * 6 + column] else value


def payload_key(text: str, barcode_format: str = "") -> str:
    """Reduce a payload to the form two readers can agree on."""
    value = clean(text)
    fmt = (barcode_format or "").upper().replace("_", "").replace("-", "")
    if fmt in {"UPCA", "EAN13"} and value.isdigit():
        if len(value) == 13 and value[0] == "0":
            value = value[1:]
    elif fmt == "UPCE" and value.isdigit():
        if len(value) == 8:
            value = expand_upce(value)
        if len(value) == 13 and value[0] == "0":
            value = value[1:]
    elif fmt == "POSTNET" and value.isdigit() and len(value) in (6, 10, 12):
        if sum(map(int, value)) % 10 == 0:
            value = value[:-1]
    elif fmt in {"ROYALMAIL", "RM4SCC"} and len(value) > 2:
        value = strip_royal_mail_check(value)
    return value


def matched_payloads(expected_texts, expected_formats, detected) -> int:
    """Greedy one-to-one match between annotated and returned payloads.

    ``expected_formats`` may be ``None`` or shorter than ``expected_texts``; a
    missing format simply means the payload is compared as plain text.
    """
    formats = list(expected_formats or [])
    formats += [""] * (len(expected_texts) - len(formats))
    remaining = [(text, fmt) for text, fmt in zip(expected_texts, formats)]
    matched = 0
    for item in detected:
        key = payload_key(item.get("data", ""), item.get("type", ""))
        for index, (text, fmt) in enumerate(remaining):
            if payload_key(text, fmt) == key:
                remaining.pop(index)
                matched += 1
                break
    return matched
