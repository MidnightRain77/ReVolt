"""Smoke test for the simulator member."""

import simulator


def test_simulator_package_is_importable() -> None:
    assert simulator.__version__ == "0.1.0"
