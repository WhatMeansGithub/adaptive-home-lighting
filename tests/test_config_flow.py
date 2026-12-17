from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
import pytest

DOMAIN = "adaptive_home"


@pytest.fixture(autouse=True)
def auto_enable(enable_custom_integrations):
    yield


async def test_user_flow(hass):
    hass.states.async_set("light.a", "on", {"supported_color_modes": ["color_temp"]})
    hass.states.async_set("light.b", "off", {"supported_color_modes": ["color_temp"]})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"lights": ["light.a", "light.b"]}
    )
    assert result["step_id"] == "wake_up"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"wake_up_lights": ["light.b"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"lights": ["light.a", "light.b"], "wake_up_lights": ["light.b"]}
    await hass.async_block_till_done()
    assert hass.states.get("switch.adaptive_home_sleep_mode") is not None
    # only one instance
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
