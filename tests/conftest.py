"""Gemeinsame Vorbereitung der Tests."""

import pytest


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Eigene Integrationen im Test-Home-Assistant erlauben."""
