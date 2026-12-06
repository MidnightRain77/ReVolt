"""§7.5 — fusion + exception handling, ``fusion.fuse()``.

1. **Conflict check (pairwise):** if ``|SoH_i − SoH_j| > conflict_k · √(σ_i² + σ_j²)``, set
   :attr:`Flag.CONFLICT` and do not average blindly: keep the highest-trust source as the mean
   (A > B > C/D) and widen σ to ``max(σ_of_kept, |Δ| / 2)``.
2. Otherwise inverse-variance fusion: ``SoH* = Σ w_k·SoH_k / Σ w_k`` with ``w_k = 1/σ_k²`` and
   ``σ* = (Σ w_k)^(−1/2)``.
3. Apply σ penalties (the cell-imbalance multiplier from §7.4).
4. ``CI90 = SoH* ± z90·σ*``, ``LCB = SoH* − z90·σ*``.
5. Return the normalised contributions, the flags and the tiers present.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from revolt_core.config import ReVoltConfig
from revolt_core.types import (
    FLAG_ORDER,
    Contribution,
    EvidenceSource,
    Flag,
    FusionResult,
    Tier,
)

__all__ = ["find_conflict", "fuse"]

#: A source is "prior only" (LOW_EVIDENCE) when it carries no measured or observed evidence.
_PRIOR_ONLY_TIERS = frozenset({Tier.C, Tier.D})


def find_conflict(
    sources: Sequence[EvidenceSource],
    conflict_k: float,
) -> tuple[bool, float]:
    """Return ``(conflict, largest_gap)`` over every pair of sources (CLAUDE.md §7.5 step 1).

    Pairs are compared regardless of tier: two measurements that disagree are a conflict even
    when they arrive at the same tier. ``largest_gap`` is the widest ``|SoH_i − SoH_j|`` among
    the conflicting pairs, and is what widens σ in the conflict branch.

    Args:
        sources: The evidence sources to compare.
        conflict_k: The number of combined standard deviations allowed before it is a conflict.

    Returns:
        ``(True, |Δ|)`` when any pair conflicts, otherwise ``(False, 0.0)``.
    """
    conflict = False
    largest_gap = 0.0
    for i, first in enumerate(sources):
        for second in sources[i + 1 :]:
            gap = abs(first.soh - second.soh)
            limit = conflict_k * math.sqrt(first.sigma**2 + second.sigma**2)
            if gap > limit:
                conflict = True
                largest_gap = max(largest_gap, gap)
    return conflict, largest_gap


def _kept_source(sources: Sequence[EvidenceSource]) -> EvidenceSource:
    """The mean kept under conflict: highest-trust tier, then tightest σ, then input order."""
    best = max(source.tier.trust for source in sources)
    return min(
        (source for source in sources if source.tier.trust == best),
        key=lambda source: source.sigma,
    )


def _sorted_flags(flags: set[Flag]) -> tuple[Flag, ...]:
    return tuple(sorted(flags, key=lambda flag: FLAG_ORDER[flag]))


def fuse(
    sources: Sequence[EvidenceSource],
    cfg: ReVoltConfig,
    penalties: Sequence[float] = (),
) -> FusionResult:
    """Fuse evidence into one SoH with σ, CI90 and LCB (CLAUDE.md §7.5).

    Args:
        sources: One entry per piece of evidence; names must be unique.
        cfg: The loaded config (``fusion.conflict_k``, ``fusion.z90``).
        penalties: Multiplicative σ factors applied after fusion, e.g.
            ``[cfg.tierA.imbalance_sigma_mult]`` when :attr:`Flag.CELL_IMBALANCE` is set.
            Each must be positive.

    Returns:
        :class:`FusionResult` with the mean, σ, CI90, LCB, normalised contributions, flags and
        the tiers present (highest trust first).

    Raises:
        ValueError: If ``sources`` is empty, a name repeats, or a penalty is not positive.
    """
    evidence = tuple(sources)
    if not evidence:
        raise ValueError("fuse() needs at least one evidence source")

    names = [source.name for source in evidence]
    duplicates = {name for name in names if names.count(name) > 1}
    if duplicates:
        raise ValueError(f"evidence source names must be unique, repeated: {sorted(duplicates)}")

    multipliers: list[float] = []
    for penalty in penalties:
        if not math.isfinite(penalty) or penalty <= 0:
            raise ValueError(f"penalty multipliers must be positive and finite, got {penalty}")
        multipliers.append(penalty)

    flags: set[Flag] = set()
    conflict, largest_gap = find_conflict(evidence, cfg.fusion.conflict_k)
    if conflict:
        kept = _kept_source(evidence)
        weights = {source.name: (1.0 if source.name == kept.name else 0.0) for source in evidence}
        mean = kept.soh
        sigma = max(kept.sigma, largest_gap / 2)
        precisions = dict(weights)
        flags.add(Flag.CONFLICT)
    else:
        precisions = {source.name: 1 / source.sigma**2 for source in evidence}
        total = sum(precisions.values())
        weights = {name: precision / total for name, precision in precisions.items()}
        mean = sum(weights[source.name] * source.soh for source in evidence)
        sigma = 1 / math.sqrt(total)

    for multiplier in multipliers:
        sigma *= multiplier

    if all(source.tier in _PRIOR_ONLY_TIERS for source in evidence):
        flags.add(Flag.LOW_EVIDENCE)

    z90 = cfg.fusion.z90
    ci_low = mean - z90 * sigma
    ci_high = mean + z90 * sigma

    contributions = tuple(
        Contribution(
            name=source.name,
            tier=source.tier,
            soh=source.soh,
            sigma=source.sigma,
            weight=weights[source.name],
            precision=precisions[source.name],
        )
        for source in evidence
    )
    tiers_present = tuple(
        sorted({source.tier for source in evidence}, key=lambda tier: tier.trust, reverse=True)
    )

    return FusionResult(
        soh_mean=mean,
        sigma=sigma,
        ci_low=ci_low,
        ci_high=ci_high,
        lcb=ci_low,
        contributions=contributions,
        flags=_sorted_flags(flags),
        tiers_present=tiers_present,
    )
