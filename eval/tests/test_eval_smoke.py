"""Smoke test for the eval member."""

import eval as revolt_eval


def test_eval_package_is_importable() -> None:
    assert revolt_eval.__version__ == "0.1.0"
