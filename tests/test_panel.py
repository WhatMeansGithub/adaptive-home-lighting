from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

import pytest

from .test_integration import DEFAULT_ALARMS, ENTRY_DATA, lights  # noqa: F401

DOMAIN = "adaptive_home"


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations):
    yield


async def test_panel_registers(hass, lights, hass_ws_client):  # noqa: F811
    assert await async_setup_component(hass, "lovelace", {})
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data=ENTRY_DATA, subentries_data=DEFAULT_ALARMS)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    from homeassistant.components import frontend

    assert "adaptive-home" in hass.data[frontend.DATA_PANELS]
    client = await hass_ws_client(hass)
    await client.send_json({"id": 5, "type": "lovelace/config", "url_path": "adaptive-home"})
    msg = await client.receive_json()
    assert msg["success"], msg
    assert len(msg["result"]["views"][0]["sections"]) == 2
    assert "/config/integrations/integration/adaptive_home" in str(msg["result"])
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "adaptive-home" not in hass.data[frontend.DATA_PANELS]
