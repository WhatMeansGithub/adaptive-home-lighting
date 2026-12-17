from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

import pytest

from .test_integration import DEFAULT_ALARMS, ENTRY_DATA, lights  # noqa: F401

DOMAIN = "adaptive_home"


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations):
    yield


async def test_page_registers_and_serves_script(hass, lights, hass_client):  # noqa: F811
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data=ENTRY_DATA, subentries_data=DEFAULT_ALARMS)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    from homeassistant.components import frontend

    panel = hass.data[frontend.DATA_PANELS]["adaptive-home"]
    assert panel.component_name == "custom"
    config = panel.config["_panel_custom"]
    assert config["name"] == "adaptive-home-panel"
    assert panel.config["entry_id"] == entry.entry_id
    client = await hass_client()
    resp = await client.get(config["module_url"])
    assert resp.status == 200
    assert "customElements.define(\"adaptive-home-panel\"" in await resp.text()
    # Reload (settings saved) keeps it working
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert "adaptive-home" in hass.data[frontend.DATA_PANELS]
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "adaptive-home" not in hass.data[frontend.DATA_PANELS]
