"""Small statistical helpers shared by the timeline and the offer.

Only the standard library is used: one normal CDF, so ``offer``, ``timeline`` and the tests all
agree on the same tail probability to the last bit.
"""

from __future__ import annotations

import math

__all__ = ["normal_cdf"]


def normal_cdf(x: float) -> float:
    """Standard normal CDF ``Φ(x)``, evaluated with ``math.erf`` (no SciPy dependency)."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))
