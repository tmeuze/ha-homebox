"""The discovery option controls whether unlinked items raise discovery cards."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from custom_components.homebox.coordinator import HomeBoxDataUpdateCoordinator


def _coordinator(options: dict) -> MagicMock:
    hass = MagicMock()
    hass.config_entries.flow.async_progress_by_handler.return_value = [
        {"flow_id": "mine", "context": {"unique_id": "entry-1:item-a"}},
        {"flow_id": "other-entry", "context": {"unique_id": "entry-2:item-b"}},
        {"flow_id": "no-id", "context": {}},
    ]
    fake = MagicMock()
    fake.hass = hass
    fake.config_entry = SimpleNamespace(entry_id="entry-1", options=options)
    fake._async_abort_linking_discovery_flows = lambda: (
        HomeBoxDataUpdateCoordinator._async_abort_linking_discovery_flows(fake)
    )
    return fake


ITEMS = [SimpleNamespace(hb_item_id="item-a", name="Drill")]


@pytest.mark.parametrize("options", [{}, {"enable_discovery": True}])
def test_discovery_is_on_by_default(options: dict) -> None:
    fake = _coordinator(options)
    with patch(
        "custom_components.homebox.coordinator.discovery_flow.async_create_flow"
    ) as create:
        HomeBoxDataUpdateCoordinator._async_create_linking_discovery_flows(fake, ITEMS)
    create.assert_called_once()
    fake.hass.config_entries.flow.async_abort.assert_not_called()


def test_disabled_creates_nothing_and_dismisses_only_own_cards() -> None:
    fake = _coordinator({"enable_discovery": False})
    with patch(
        "custom_components.homebox.coordinator.discovery_flow.async_create_flow"
    ) as create:
        HomeBoxDataUpdateCoordinator._async_create_linking_discovery_flows(fake, ITEMS)
    create.assert_not_called()
    fake.hass.config_entries.flow.async_abort.assert_called_once_with("mine")


async def test_settings_step_saves_choice_and_keeps_links(hass) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.homebox.config_flow import HomeBoxOptionsFlow

    links = {"ha_device_to_hb_item": {"dev": "item"}}
    entry = MockConfigEntry(domain="homebox", options={"links": links})
    entry.add_to_hass(hass)
    flow = HomeBoxOptionsFlow(entry)
    flow.hass = hass

    form = await flow.async_step_settings()
    assert form["data_schema"]({}) == {"enable_discovery": True}

    result = await flow.async_step_settings({"enable_discovery": False})
    assert result["data"] == {"links": links, "enable_discovery": False}
