"""Property tests for §7.5 fusion, using Hypothesis.

The band on the generated SoH values (±0.5 points) with σ ≥ 1.0 keeps every example free of a
conflict, because |Δ| ≤ 1.0 < 3·√(1² + 1²) ≈ 4.24. The weights property is also checked over
conflicting sets, where the kept source takes the whole weight.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from revolt_core.config import load_config
from revolt_core.fusion import fuse
from revolt_core.types import EvidenceSource, Flag, Tier

CFG = load_config()


@st.composite
def _agreed_sources(draw: st.DrawFn) -> tuple[EvidenceSource, ...]:
    """A conflict-free evidence set: all SoH values within ±0.5 of one another, σ ≥ 1."""
    size = draw(st.integers(min_value=1, max_value=5))
    base = draw(st.floats(min_value=60.0, max_value=95.0, allow_nan=False))
    offsets = draw(
        st.lists(
            st.floats(-0.5, 0.5, allow_nan=False),
            min_size=size,
            max_size=size,
        )
    )
    sigmas = draw(
        st.lists(
            st.floats(1.0, 5.0, allow_nan=False),
            min_size=size,
            max_size=size,
        )
    )
    tiers = draw(st.lists(st.sampled_from([Tier.A, Tier.B, Tier.C]), min_size=size, max_size=size))
    return tuple(
        EvidenceSource(name=f"s{index}", tier=tier, soh=base + offset, sigma=sigma)
        for index, (tier, offset, sigma) in enumerate(zip(tiers, offsets, sigmas, strict=True))
    )


@st.composite
def _any_sources(draw: st.DrawFn) -> tuple[EvidenceSource, ...]:
    """Any evidence set, conflicts included."""
    size = draw(st.integers(min_value=1, max_value=5))
    sohs = draw(st.lists(st.floats(0.0, 100.0, allow_nan=False), min_size=size, max_size=size))
    sigmas = draw(st.lists(st.floats(0.2, 6.0, allow_nan=False), min_size=size, max_size=size))
    tiers = draw(st.lists(st.sampled_from(list(Tier)), min_size=size, max_size=size))
    return tuple(
        EvidenceSource(name=f"s{index}", tier=tier, soh=soh, sigma=sigma)
        for index, (tier, soh, sigma) in enumerate(zip(tiers, sohs, sigmas, strict=True))
    )


@given(_agreed_sources())
@settings(max_examples=100, deadline=None)
def test_fused_sigma_is_tighter_than_every_source(sources: tuple[EvidenceSource, ...]) -> None:
    result = fuse(sources, CFG)

    assert Flag.CONFLICT not in result.flags
    assert result.sigma <= min(source.sigma for source in sources) + 1e-9


@given(_agreed_sources())
@settings(max_examples=100, deadline=None)
def test_adding_a_source_never_widens_the_confidence_interval(
    sources: tuple[EvidenceSource, ...],
) -> None:
    before = fuse(sources, CFG)
    extra = EvidenceSource(
        name="extra",
        tier=Tier.B,
        soh=sources[0].soh,
        sigma=max(source.sigma for source in sources),
    )
    after = fuse([*sources, extra], CFG)

    assert Flag.CONFLICT not in after.flags
    assert after.ci_high - after.soh_mean <= before.ci_high - before.soh_mean + 1e-9


@given(_any_sources())
@settings(max_examples=100, deadline=None)
def test_weights_are_normalised(sources: tuple[EvidenceSource, ...]) -> None:
    result = fuse(sources, CFG)
    weights = [contribution.weight for contribution in result.contributions]

    assert sum(weights) == pytest.approx(1.0, abs=1e-9)
    assert all(weight >= 0.0 for weight in weights)
    assert len(weights) == len(sources)


@given(_any_sources())
@settings(max_examples=100, deadline=None)
def test_ci_is_centred_on_the_mean_and_uses_z90(
    sources: tuple[EvidenceSource, ...],
) -> None:
    result = fuse(sources, CFG)

    assert result.ci_high - result.soh_mean == pytest.approx(result.soh_mean - result.ci_low)
    assert result.ci_high - result.soh_mean == pytest.approx(CFG.fusion.z90 * result.sigma)
    assert result.lcb == result.ci_low
