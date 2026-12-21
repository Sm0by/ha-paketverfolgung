"""Gemeinsame Vorbereitung der Tests."""

from unittest.mock import AsyncMock, Mock

import pytest

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.core import HomeAssistant


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Eigene Integrationen im Test-Home-Assistant erlauben."""


@pytest.fixture(autouse=True)
def _frontend(hass: HomeAssistant):
    """Webserver und Frontend ersetzen, damit die Tests keinen Port öffnen."""
    hass.config.components |= {"http", "frontend"}
    hass.http = Mock(async_register_static_paths=AsyncMock())
    hass.data[DATA_EXTRA_MODULE_URL] = set()
