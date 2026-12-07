"""The numeric guardrail (CLAUDE.md §2 rule 5, §15).

Every number in an LLM answer must exist in the input JSON after rounding to the precision the
answer displays. A model that invents a price, a percentage or a date is discarded wholesale and
the caller falls back to the deterministic template.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

__all__ = ["GuardrailResult", "allowed_numbers", "check_text", "numbers_in_text"]

# A number not glued to letters (so VIN fragments are skipped), optionally currency/percent
# decorated. Commas are allowed as thousands separators.
_NUMBER = re.compile(r"(?<![A-Za-z0-9])-?\$?\d[\d,]*(?:\.\d+)?%?(?![A-Za-z0-9])")
_YEAR = re.compile(r"(?<!\d)(19|20)\d{2}(?!\d)")
_DATE = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")


@dataclass(frozen=True, slots=True)
class GuardrailResult:
    """Whether an answer stayed inside the supplied numbers."""

    ok: bool
    offenders: tuple[str, ...]
    checked: int


def _collect(value: Any, numbers: set[float], years: set[int]) -> None:
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        numbers.add(float(value))
        return
    if isinstance(value, str):
        for match in _YEAR.finditer(value):
            years.add(int(match.group(0)))
        # Date components are allowed too: a model that restates an input date (2026-12-01)
        # must not be rejected for the month and day.
        for match in _DATE.finditer(value):
            year, month, day = (int(part) for part in match.groups())
            years.add(year)
            numbers.update({float(year), float(month), float(day)})
        return
    if isinstance(value, Mapping):
        for item in value.values():
            _collect(item, numbers, years)
        return
    if isinstance(value, Sequence):
        for item in value:
            _collect(item, numbers, years)


def allowed_numbers(payload: Any) -> tuple[set[float], set[int]]:
    """All numbers and four-digit years present anywhere in the input."""
    numbers: set[float] = set()
    years: set[int] = set()
    _collect(payload, numbers, years)
    return numbers, years


def numbers_in_text(text: str) -> list[tuple[str, float, int]]:
    """``(raw_token, value, displayed_decimals)`` for every number in ``text``."""
    found: list[tuple[str, float, int]] = []
    for match in _NUMBER.finditer(text):
        raw = match.group(0)
        cleaned = raw.replace("$", "").replace("%", "").replace(",", "")
        decimals = len(cleaned.split(".", 1)[1]) if "." in cleaned else 0
        try:
            found.append((raw, float(cleaned), decimals))
        except ValueError:
            continue
    return found


def check_text(text: str, payload: Any) -> GuardrailResult:
    """Check ``text`` against the numbers in ``payload``.

    A displayed value matches when the input number, rounded to the same number of decimals,
    equals it — so an input 89.19 may be shown as "89.2%" and 1234.4 as "$1,234". Years written
    in input strings (dates, model years) are allowed too.
    """
    numbers, years = allowed_numbers(payload)
    offenders: list[str] = []
    checked = 0
    for raw, value, decimals in numbers_in_text(text):
        checked += 1
        tolerance = 0.5 * (10 ** -decimals) + 1e-9
        if any(abs(candidate - value) < tolerance for candidate in numbers):
            continue
        if decimals == 0 and value.is_integer() and int(value) in years:
            continue
        offenders.append(raw)

    return GuardrailResult(ok=not offenders, offenders=tuple(offenders), checked=checked)
