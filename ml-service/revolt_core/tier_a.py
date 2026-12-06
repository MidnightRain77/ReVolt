"""§7.4 — Tier A evidence: OBD, partner scores and the cell-imbalance test.

* ``obd_source(soce, cfg)`` → a Tier A source with ``SoH_A = soce_pct`` and ``σ_A = sigma_obd``.
* ``partner_source(score, cfg)`` → a Tier A source with the optimistic-modelled-score bias
  applied (``score + bias_partner``) and ``σ = sigma_partner``.
* ``cell_imbalance(cell_voltages_v, cfg)`` → ``(flag, worst_z, worst_dev_mv)`` from
  ``z_j = (v_j − mean) / std``.
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence

from revolt_core.config import ReVoltConfig
from revolt_core.types import EvidenceSource, ImbalanceReport, Tier

__all__ = [
    "OBD_SOURCE_NAME",
    "PARTNER_SOURCE_NAME",
    "cell_imbalance",
    "obd_source",
    "partner_source",
]

OBD_SOURCE_NAME = "obd"
PARTNER_SOURCE_NAME = "partner"


def obd_source(soce_pct: float, cfg: ReVoltConfig, name: str = OBD_SOURCE_NAME) -> EvidenceSource:
    """Turn a BMS-reported SoH into a Tier A evidence source (CLAUDE.md §7.4).

    Args:
        soce_pct: The SOCE / SoH value the BMS reported, in SoH points.
        cfg: The loaded config (``tierA.sigma_obd``).
        name: Label for the source in ``contributions``; defaults to ``"obd"``.

    Returns:
        A Tier A :class:`EvidenceSource` with ``sigma_obd``.
    """
    return EvidenceSource(name=name, tier=Tier.A, soh=soce_pct, sigma=cfg.tierA.sigma_obd)


def partner_source(
    score_pct: float,
    cfg: ReVoltConfig,
    name: str = PARTNER_SOURCE_NAME,
) -> EvidenceSource:
    """Apply the partner-bias correction and return a Tier A evidence source (§7.4).

    Modelled scores read optimistic, so the configured (negative) ``bias_partner`` is added
    before the value enters fusion, with ``sigma_partner`` as its uncertainty.

    Args:
        score_pct: The vendor's reported score, in SoH points.
        cfg: The loaded config (``tierA.sigma_partner``, ``tierA.bias_partner``).
        name: Label for the source in ``contributions``; defaults to ``"partner"``.

    Returns:
        A Tier A :class:`EvidenceSource` with the bias applied.
    """
    return EvidenceSource(
        name=name,
        tier=Tier.A,
        soh=score_pct + cfg.tierA.bias_partner,
        sigma=cfg.tierA.sigma_partner,
    )


def cell_imbalance(
    cell_voltages_v: Sequence[float],
    cfg: ReVoltConfig,
) -> ImbalanceReport:
    """Test the pack for a weak cell group at rest (CLAUDE.md §7.4).

    A flag is raised when a single cell satisfies **both** conditions: ``|z_j| > imbalance_z``
    and a deviation from the pack mean above ``imbalance_min_mv``. Requiring both keeps a pack
    of near-identical cells from tripping the test, because there a few millivolts already
    produce a large z-score.

    Args:
        cell_voltages_v: Resting cell (or group) voltages in volts; at least two for a spread.
        cfg: The loaded config (``tierA.imbalance_z``, ``tierA.imbalance_min_mv``).

    Returns:
        :class:`ImbalanceReport` — the verdict plus ``worst_z`` (the largest ``|z|``) and
        ``worst_dev_mv`` (the largest absolute deviation, in mV) across the pack.

    Raises:
        ValueError: If any voltage is not positive.
    """
    voltages = list(cell_voltages_v)
    if len(voltages) < 2:
        return ImbalanceReport(False, 0.0, 0.0)
    if any(v <= 0 for v in voltages):
        raise ValueError("cell voltages must be positive volts")

    mean = statistics.fmean(voltages)
    deviations_mv = [abs(v - mean) * 1000 for v in voltages]
    worst_dev_mv = max(deviations_mv)

    std = statistics.pstdev(voltages)
    if std == 0:
        return ImbalanceReport(False, 0.0, worst_dev_mv)

    z_scores = [abs(v - mean) / std for v in voltages]
    tier_a = cfg.tierA
    flagged = any(
        z > tier_a.imbalance_z and dev > tier_a.imbalance_min_mv
        for z, dev in zip(z_scores, deviations_mv, strict=True)
    )
    return ImbalanceReport(flagged, max(z_scores), worst_dev_mv)
