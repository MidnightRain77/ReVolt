"""Smoke test for the ml-service member: both packages import and report a version."""

from app import __version__ as app_version
from revolt_core import __version__ as core_version


def test_revolt_core_is_importable() -> None:
    assert core_version == "0.1.0"


def test_app_is_importable() -> None:
    assert app_version == "0.1.0"
