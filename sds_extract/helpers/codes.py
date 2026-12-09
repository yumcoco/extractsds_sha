"""Hazard codes: find, split, deduplicate and validate."""
from __future__ import annotations

import re
from functools import lru_cache

from ..config import CLP_FILE

# Lookarounds instead of \b, so codes glued to text are found: "H225Licht"
CODE = re.compile(r"(?<![A-Za-z0-9])(EUH|H)\s?(\d{3})([A-Za-z]{0,2})")
COMBINED = re.compile(r"(?<![A-Za-z0-9])(?:EUH|H)\s?\d{3}[A-Za-z]{0,2}(?:\s*\+\s*(?:EUH|H)\s?\d{3}[A-Za-z]{0,2})*")
# Looser form for the safety net only: lower case, hyphen or dot ("h319", "H-319", "EUH.066")
LOOSE = re.compile(r"(?<![A-Za-z0-9])(EUH|H)\s?[-–.]?\s?(\d{3})(?!\d)", re.IGNORECASE)
SUFFIX_LETTERS = set("FfDdiA")


@lru_cache(maxsize=1)
def clp_codes() -> frozenset[str]:
    codes = set()
    for line in CLP_FILE.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            codes.update(line.split())
    return frozenset(codes)


def normalise(prefix: str, digits: str, letters: str) -> str:
    """Keep a letter suffix only if code plus suffix is in the CLP list, longest first."""
    base = f"{prefix}{digits}"
    for n in (2, 1):
        if len(letters) >= n and base + letters[:n] in clp_codes():
            return base + letters[:n]
    return base


def base(code: str) -> str:
    """The code without its letter suffix: H361f -> H361."""
    m = re.match(r"(EUH|H)\d{3}", code)
    return m.group(0) if m else code


@lru_cache(maxsize=1)
def clp_bases() -> frozenset[str]:
    return frozenset(base(c) for c in clp_codes())


def _suspect(prefix: str, digits: str, letters: str, code: str, next_char: str) -> str | None:
    """Letters that look like a suffix but are not a CLP suffix for this code.

    "H361D" and "H360fd" keep the base code, but the dropped letters are reported, not lost silently.
    Text glued to a code ("H225Licht") is no suffix: the letters go on, or are not suffix letters.
    """
    dropped = letters[len(code) - len(prefix) - len(digits):]
    if dropped and not next_char.isalpha() and set(letters) <= SUFFIX_LETTERS:
        return f"{prefix}{digits}{letters}: suffix {letters!r} is not in the CLP list"
    return None


def find_codes(text: str) -> list[dict]:
    """All codes in document order, combined codes split, repeats removed.

    Each item: code, as_written (the combined form if it was combined), valid (in the CLP list),
    suspect (why the code as written needs a look, or None).
    """
    out, seen = [], set()
    for group in COMBINED.finditer(text):
        written = group.group(0)
        for m in CODE.finditer(written):
            code = normalise(*m.groups())
            next_char = (written[m.end():] or text[group.end():])[:1]
            if code not in seen:
                seen.add(code)
                out.append({"code": code, "as_written": written.strip(), "valid": code in clp_codes(),
                            "suspect": _suspect(*m.groups(), code, next_char)})
    return out


def loose_bases(text: str) -> list[str]:
    """Base codes written in a looser form, for the safety net: "h319", "H-319" -> H319.

    Only numbers that are a real CLP base count, so "24 h 100" is not taken for a code.
    """
    out = []
    for m in LOOSE.finditer(text):
        b = m.group(1).upper() + m.group(2)
        if b in clp_bases() and b not in out:
            out.append(b)
    return out
