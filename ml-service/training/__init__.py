"""Training entry points for the ML parts (CLAUDE.md §7.3, §7.7).

Nothing here is imported by the serving path: ``revolt_core.residual`` loads only the artefacts
these modules write, so the API never needs pandas, pyarrow or matplotlib at runtime.

    make train     # or: cd ml-service && uv run --group train python -m training.pipeline
"""
