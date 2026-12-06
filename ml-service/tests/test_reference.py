"""Tests for revolt_core.reference: the catalogue contract, validation and the check CLI."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import pytest
from revolt_core.reference import (
    COLUMNS,
    DEFAULT_REFERENCE_PATH,
    EvModel,
    ReferenceError,
    load_ev_models,
    main,
)

VALID_ROW: dict[str, str] = {
    "id": "test-car",
    "make": "Test",
    "model": "Car",
    "year_from": "2020",
    "year_to": "2024",
    "usable_kwh": "75",
    "chemistry": "NMC",
    "warranty_years": "8",
    "warranty_miles": "100000",
    "warranty_soh_floor_pct": "70",
    "msrp_usd": "45000",
    "pack_replacement_cost_usd": "15500",
    "source": "assumption — verify on OEM spec/warranty page",
    "verified": "false",
}


def _write(rows: list[dict[str, str]], tmp_path: Path) -> Path:
    path = tmp_path / "ev_models.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _rows(**overrides: Any) -> list[dict[str, str]]:
    return [{**VALID_ROW, **overrides}]


def test_real_catalogue_loads_twelve_rows() -> None:
    models = load_ev_models()

    assert len(models) == 12
    assert len({model.id for model in models}) == 12
    assert DEFAULT_REFERENCE_PATH.name == "ev_models.csv"


def test_every_row_is_flagged_unverified_and_cites_an_assumption() -> None:
    models = load_ev_models()

    assert all(not model.verified for model in models)
    assert all("assumption" in model.source.lower() for model in models)
    assert all("180 + 2000" in model.source for model in models)


def test_pack_cost_follows_the_documented_estimate() -> None:
    for model in load_ev_models():
        assert model.pack_replacement_cost_usd == pytest.approx(
            model.usable_kwh * 180 + 2000
        ), model.id


def test_rows_use_supported_chemistries_and_plausible_warranties() -> None:
    for model in load_ev_models():
        assert model.chemistry in {"NMC", "LFP"}
        assert 50 <= model.warranty_soh_floor_pct <= 90
        assert model.year_from <= model.year_to
        assert 8 <= model.warranty_years <= 10
        assert model.warranty_miles in {100_000, 120_000}


def test_negative_usable_kwh_is_rejected(tmp_path: Path) -> None:
    path = _write(_rows(usable_kwh="-10"), tmp_path)

    with pytest.raises(ReferenceError, match=r":2:.*usable_kwh"):
        load_ev_models(path)


def test_soh_floor_outside_50_to_90_is_rejected(tmp_path: Path) -> None:
    path = _write(_rows(warranty_soh_floor_pct="95"), tmp_path)

    with pytest.raises(ReferenceError, match=r"warranty_soh_floor_pct"):
        load_ev_models(path)


def test_unknown_chemistry_is_rejected(tmp_path: Path) -> None:
    path = _write(_rows(chemistry="LTO"), tmp_path)

    with pytest.raises(ReferenceError, match=r"chemistry"):
        load_ev_models(path)


def test_years_out_of_order_are_rejected(tmp_path: Path) -> None:
    path = _write(_rows(year_from="2024", year_to="2020"), tmp_path)

    with pytest.raises(ReferenceError, match=r"year_to"):
        load_ev_models(path)


def test_missing_column_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "ev_models.csv"
    path.write_text("id,make,model\nfoo,Foo,Bar\n", encoding="utf-8")

    with pytest.raises(ReferenceError, match=r"missing columns.*usable_kwh"):
        load_ev_models(path)


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    path = _write([VALID_ROW, {**VALID_ROW, "make": "Other"}], tmp_path)

    with pytest.raises(ReferenceError, match=r"duplicate ids.*test-car"):
        load_ev_models(path)


def test_model_exposes_a_readable_label(tmp_path: Path) -> None:
    model = load_ev_models(_write(_rows(), tmp_path))[0]

    assert isinstance(model, EvModel)
    assert model.label == "Test Car (2020-2024)"


def test_check_cli_prints_the_table_and_the_warning(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check"]) == 0

    output = capsys.readouterr().out
    assert "Tesla" in output
    assert "kWh" in output
    assert "12 rows not yet verified by the team" in output


def test_check_cli_reports_a_bad_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _write(_rows(usable_kwh="0"), tmp_path)

    assert main(["check", "--path", str(path)]) == 1
    assert "usable_kwh" in capsys.readouterr().err
