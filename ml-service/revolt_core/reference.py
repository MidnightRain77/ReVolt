"""Load and validate the EV reference catalogue, ``data/reference/ev_models.csv``.

The catalogue describes one row per model (its most common battery variant): usable kWh,
chemistry, warranty terms, MSRP and an estimated pack replacement cost. Every value here is a
**draft**: CLAUDE.md agent rule 7 forbids presenting unverified real-world numbers as fact, so
each row carries a ``source`` and a ``verified`` flag, and the CLI reports how many rows still
need checking against OEM specs and warranty pages.

    uv run --directory ml-service python -m revolt_core.reference check
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

__all__ = [
    "COLUMNS",
    "DEFAULT_REFERENCE_PATH",
    "EvModel",
    "ReferenceError",
    "load_ev_models",
    "main",
]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REFERENCE_PATH = REPO_ROOT / "data" / "reference" / "ev_models.csv"

COLUMNS: tuple[str, ...] = (
    "id",
    "make",
    "model",
    "year_from",
    "year_to",
    "usable_kwh",
    "chemistry",
    "warranty_years",
    "warranty_miles",
    "warranty_soh_floor_pct",
    "msrp_usd",
    "pack_replacement_cost_usd",
    "source",
    "verified",
)

Chemistry = Literal["NMC", "LFP"]


class ReferenceError(RuntimeError):
    """The reference table is missing, malformed, or contains an invalid row."""


class EvModel(BaseModel):
    """One EV model/battery variant from the catalogue."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    make: str = Field(min_length=1)
    model: str = Field(min_length=1)
    year_from: int = Field(ge=2010, le=2035)
    year_to: int = Field(ge=2010, le=2035)
    usable_kwh: float = Field(gt=0)
    chemistry: Chemistry
    warranty_years: int = Field(gt=0, le=20)
    warranty_miles: int = Field(gt=0)
    warranty_soh_floor_pct: float = Field(ge=50, le=90)
    msrp_usd: float = Field(gt=0)
    pack_replacement_cost_usd: float = Field(gt=0)
    source: str = Field(min_length=1)
    verified: bool

    @field_validator("id", "make", "model", "source")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @model_validator(mode="after")
    def _years_in_order(self) -> EvModel:
        if self.year_to < self.year_from:
            raise ValueError(f"year_to ({self.year_to}) is before year_from ({self.year_from})")
        return self

    @property
    def label(self) -> str:
        """Human label, e.g. ``Tesla Model 3 (2017-2025)``."""
        return f"{self.make} {self.model} ({self.year_from}-{self.year_to})"


def _describe(exc: ValidationError) -> str:
    parts = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"])
        parts.append(f"{location}: {error['msg']}" if location else error["msg"])
    return "; ".join(parts)


def load_ev_models(path: str | Path | None = None) -> list[EvModel]:
    """Read, validate and return every catalogue row, in file order."""
    resolved = Path(path).expanduser().resolve() if path else DEFAULT_REFERENCE_PATH

    try:
        handle = resolved.open(newline="", encoding="utf-8")
    except OSError as exc:
        raise ReferenceError(f"cannot read reference table {resolved}: {exc}") from exc

    with handle:
        reader = csv.DictReader(handle)
        header = tuple(reader.fieldnames or ())
        missing = [column for column in COLUMNS if column not in header]
        if missing:
            raise ReferenceError(
                f"{resolved} is missing columns: {', '.join(missing)} "
                f"(expected {', '.join(COLUMNS)})"
            )

        models: list[EvModel] = []
        for line_no, row in enumerate(reader, start=2):
            cleaned: dict[str, Any] = {key: (row.get(key) or "").strip() for key in COLUMNS}
            try:
                models.append(EvModel.model_validate(cleaned))
            except ValidationError as exc:
                raise ReferenceError(f"{resolved}:{line_no}: {_describe(exc)}") from exc

    if not models:
        raise ReferenceError(f"{resolved} contains no rows")

    seen: set[str] = set()
    duplicates: set[str] = set()
    for model in models:
        if model.id in seen:
            duplicates.add(model.id)
        seen.add(model.id)
    if duplicates:
        raise ReferenceError(f"{resolved} has duplicate ids: {', '.join(sorted(duplicates))}")

    return models


def _format_table(models: Sequence[EvModel]) -> str:
    rows = [
        (
            m.id,
            m.label,
            f"{m.usable_kwh:g}",
            m.chemistry,
            f"{m.warranty_years}y/{m.warranty_miles // 1000}k mi",
            f"{m.warranty_soh_floor_pct:g}%",
            f"{m.msrp_usd:,.0f}",
            f"{m.pack_replacement_cost_usd:,.0f}",
            "yes" if m.verified else "NO",
        )
        for m in models
    ]
    header = ("id", "model", "kWh", "chem", "warranty", "floor", "MSRP $", "pack $", "verified")
    widths = [max(len(str(row[i])) for row in (header, *rows)) for i in range(len(header))]

    def line(cells: Sequence[str]) -> str:
        padded = (str(cell).ljust(width) for cell, width in zip(cells, widths, strict=True))
        return "  ".join(padded).rstrip()

    separator = "  ".join("-" * width for width in widths)
    return "\n".join([line(header), separator, *(line(row) for row in rows)])


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point: ``python -m revolt_core.reference check``."""
    parser = argparse.ArgumentParser(
        prog="python -m revolt_core.reference",
        description="Inspect the ReVolt EV reference catalogue.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    check = subparsers.add_parser("check", help="print the catalogue and its verification status")
    check.add_argument(
        "--path",
        type=Path,
        default=None,
        help=f"CSV to read (default: {DEFAULT_REFERENCE_PATH})",
    )
    args = parser.parse_args(argv)

    try:
        models = load_ev_models(args.path)
    except ReferenceError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(_format_table(models))
    unverified = sum(1 for model in models if not model.verified)
    print()
    print(f"{unverified} rows not yet verified by the team")
    print("Check them against the OEM spec/warranty page, then set verified=true.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
