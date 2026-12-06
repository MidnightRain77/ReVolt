"""ReVolt core: pure-Python battery-intelligence algorithms.

Phase 0 only establishes the package. Later phases add the modules specified in
CLAUDE.md §7: capacity, prior, residual, fusion, exceptions, timeline, offer,
router and explain. Every function stays pure (evidence in, result out) so the
ml-service remains stateless and horizontally scalable.
"""

__version__ = "0.1.0"
