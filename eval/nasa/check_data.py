"""Verify the local Kaggle CSV copy of the NASA cells and record its provenance.

    uv run python -m eval.nasa.check_data       # writes data/raw/nasa_pcoe/MANIFEST.json
                                                # and the committed eval/nasa/manifest.json
    uv run python -m eval.nasa.capacity_check   # runs the validation

There is deliberately **no download code**: the dataset is a manual, local copy of the public
Kaggle CSV conversion ("NASA Battery Dataset", patrickfleith) of the NASA PCoE Battery Data Set
(Saha & Goebel 2007). The original `.mat` archive is no longer served — as of 2026-12-06 the
PCoE repository's S3 zip answers 403 for every key and the data.nasa.gov record says "This
dataset has no data" — so a traceable CSV re-export is what we validate against.

If the folder is missing or incomplete this prints where to put it and exits **2**. When it is
present it writes a small JSON manifest (row count, cycle counts, SHA-256 of `metadata.csv`) so
the report can state exactly which copy produced its numbers, and so anyone can re-hash the
file to prove it has not been swapped.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from eval.nasa.load_kaggle import (
    CELL_IDS,
    DEFAULT_DATA_DIR,
    METADATA_NAME,
    DatasetMissingError,
    read_metadata,
)

__all__ = [
    "CITATION",
    "DEFAULT_MANIFEST",
    "DEFAULT_MANIFEST_COPY",
    "KAGGLE_URL",
    "LABEL",
    "build_manifest",
    "main",
    "manual_instructions",
    "write_manifest",
]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = DEFAULT_DATA_DIR.parents[1] / "MANIFEST.json"
"""``data/raw/nasa_pcoe/MANIFEST.json`` — local, gitignored, next to the data."""

DEFAULT_MANIFEST_COPY = REPO_ROOT / "eval" / "nasa" / "manifest.json"
"""A committed copy so the provenance travels with the code."""

LABEL = (
    "NASA PCoE Battery Data Set (Saha & Goebel 2007), " "via Kaggle CSV conversion (patrickfleith)"
)

CITATION = (
    "B. Saha and K. Goebel (2007), Battery Data Set, NASA Prognostics Data Repository, "
    "NASA Ames Research Center, Moffett Field, CA"
)

KAGGLE_URL = "https://www.kaggle.com/datasets/patrickfleith/nasa-battery-dataset"


def manual_instructions(dest: Path, *, reason: str) -> str:
    """Return the text to show when the local dataset directory is missing or incomplete."""
    return f"""{reason}

This project no longer downloads the NASA data. Copy the Kaggle CSV conversion by hand:

  1. Open {KAGGLE_URL}
     ("NASA Battery Dataset", a CSV conversion of the NASA PCoE Battery Data Set by
     patrickfleith). Download and unzip it.
  2. Put the folder here, so that it looks exactly like this:

    {dest}/
        metadata.csv
        data/00001.csv, data/00002.csv, ...

  3. Re-run:  uv run python -m eval.nasa.check_data

Do not substitute a different mirror or a re-derived dataset: this validation is quoted in the
deck as real-cell evidence, and {DEFAULT_MANIFEST_COPY.name} records the SHA-256 of the copy that
produced the report.
"""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _display_path(directory: Path) -> str:
    try:
        return str(directory.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(directory.resolve())


def build_manifest(dataset_dir: Path | None = None) -> dict[str, object]:
    """Verify the local copy and return the manifest dictionary."""
    directory = Path(dataset_dir) if dataset_dir is not None else DEFAULT_DATA_DIR
    if not directory.is_dir():
        raise DatasetMissingError(f"{directory} does not exist")

    metadata_path = directory / METADATA_NAME
    frame = read_metadata(directory)
    data_dir = directory / "data"
    if not data_dir.is_dir():
        raise DatasetMissingError(f"{data_dir} does not exist")

    missing = [name for name in frame["filename"].astype(str) if not (data_dir / name).exists()]
    if missing:
        raise DatasetMissingError(
            f"{len(missing)} of {len(frame)} cycle files are missing from {data_dir} "
            f"(e.g. {', '.join(missing[:3])})"
        )

    cycle_files = sum(1 for _ in data_dir.glob("*.csv"))
    by_type = {str(kind): int(count) for kind, count in frame["type"].value_counts().items()}
    cells = {
        cell_id: {
            str(kind): int(count)
            for kind, count in frame[frame["battery_id"] == cell_id]["type"].value_counts().items()
        }
        for cell_id in CELL_IDS
    }
    missing_cells = [cell_id for cell_id in CELL_IDS if not cells[cell_id]]
    if missing_cells:
        raise DatasetMissingError(f"{metadata_path} has no rows for {', '.join(missing_cells)}")

    return {
        "schema": 1,
        "label": LABEL,
        "citation": CITATION,
        "conversion": {
            "source": "Kaggle: NASA Battery Dataset (patrickfleith)",
            "url": KAGGLE_URL,
            "note": (
                "CSV re-export of the NASA PCoE .mat files. Capacity is recomputed from each "
                "cycle's current trace, so it can differ from NASA's stored Capacity in the "
                "last digits. Not an official NASA download."
            ),
        },
        "dataset_dir": _display_path(directory),
        "checked_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "metadata": {
            "file": METADATA_NAME,
            "rows": int(len(frame)),
            "bytes": int(metadata_path.stat().st_size),
            "sha256": _sha256(metadata_path),
        },
        "cycle_files": int(cycle_files),
        "cycles_by_type": by_type,
        "cells": cells,
    }


def write_manifest(manifest: dict[str, object], path: Path) -> Path:
    """Write the manifest as indented JSON (and create its parent directory)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: verify the local dataset and write both manifests, or explain what is missing."""
    parser = argparse.ArgumentParser(
        prog="python -m eval.nasa.check_data",
        description="Verify the local Kaggle CSV copy of the NASA PCoE cells and write its "
        "provenance manifest.",
    )
    parser.add_argument(
        "--data",
        "--raw",
        dest="data",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="dataset directory holding metadata.csv and data/",
    )
    parser.add_argument(
        "--manifest", type=Path, default=DEFAULT_MANIFEST, help="local manifest output path"
    )
    parser.add_argument(
        "--copy", type=Path, default=DEFAULT_MANIFEST_COPY, help="committed manifest copy"
    )
    args = parser.parse_args(argv)

    try:
        manifest = build_manifest(args.data)
    except DatasetMissingError as exc:
        print(manual_instructions(args.data, reason=str(exc)), file=sys.stderr)
        return 2

    write_manifest(manifest, args.manifest)
    write_manifest(manifest, args.copy)

    metadata = manifest["metadata"]
    assert isinstance(metadata, dict)
    print(f"Dataset OK: {manifest['dataset_dir']}")
    print(f"  label:      {manifest['label']}")
    print(f"  rows:       {metadata['rows']} in {METADATA_NAME}")
    print(f"  cycle files:{manifest['cycle_files']:>6}")
    print(f"  sha256:     {metadata['sha256']}")
    cells = manifest["cells"]
    assert isinstance(cells, dict)
    for cell_id, counts in cells.items():
        assert isinstance(counts, dict)
        detail = ", ".join(f"{count} {kind}" for kind, count in sorted(counts.items()))
        print(f"  {cell_id}:      {detail}")
    print(f"\nManifest: {args.manifest}")
    print(f"Copy:     {args.copy}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
