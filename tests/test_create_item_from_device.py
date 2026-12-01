"""The create_item_from_device action, against a real Home Assistant registry."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import area_registry as ar, device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.homebox import services
from custom_components.homebox.const import DOMAIN

SERVICE = "create_item_from_device"


async def _setup(hass: HomeAssistant, options: dict | None = None):
    source_entry = MockConfigEntry(domain="mqtt")
    source_entry.add_to_hass(hass)
    entry = MockConfigEntry(
        domain=DOMAIN, options=options or {}, state=ConfigEntryState.LOADED
    )
    entry.add_to_hass(hass)
    api = MagicMock()
    for method in (
        "async_ensure_link_tag",
        "async_ensure_location_by_name",
        "async_create_hb_item",
        "async_update_hb_item_details",
        "async_set_hb_item_tags",
        "async_delete_hb_item",
    ):
        setattr(api, method, AsyncMock(return_value="id"))
    api.async_create_hb_item.return_value = "item-1"
    entry.runtime_data = MagicMock(api=api)
    area = ar.async_get(hass).async_create("L3 Kitchen")
    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get_or_create(
        config_entry_id=source_entry.entry_id,
        identifiers={("mqtt", "plug-1")},
        name="Kettle Plug",
        manufacturer="Acme",
        model="P1",
        serial_number="SN9",
    )
    dev_reg.async_update_device(device.id, area_id=area.id)
    services.async_setup_services(hass)
    return entry, api, device


async def _call(hass: HomeAssistant, data: dict):
    return await hass.services.async_call(
        DOMAIN, SERVICE, data, blocking=True, return_response=True
    )


async def test_creates_from_device_details_and_saves_link(hass: HomeAssistant) -> None:
    entry, api, device = await _setup(hass)
    new_options = {"links": "saved"}
    with patch(
        "custom_components.homebox.config_flow.apply_link",
        AsyncMock(return_value=new_options),
    ):
        result = await _call(hass, {"device_id": device.id})

    assert result == {"hb_item_id": "item-1"}
    assert entry.options == new_options
    api.async_ensure_location_by_name.assert_awaited_once_with("L3 Kitchen")
    details = api.async_update_hb_item_details.await_args.kwargs
    assert details["name"] == "Kettle Plug"
    assert details["manufacturer"] == "Acme"
    assert details["serial_number"] == "SN9"


async def test_refuses_already_linked_device(hass: HomeAssistant) -> None:
    _, api, device = await _setup(hass)
    with patch.object(services, "get_link_maps", return_value=({device.id: "x"}, {})):
        with pytest.raises(ServiceValidationError):
            await _call(hass, {"device_id": device.id})
    api.async_create_hb_item.assert_not_awaited()


async def test_unknown_device_is_rejected(hass: HomeAssistant) -> None:
    await _setup(hass)
    with pytest.raises(ServiceValidationError):
        await _call(hass, {"device_id": "nope"})


async def test_failed_link_rolls_back_and_raises(hass: HomeAssistant) -> None:
    entry, api, device = await _setup(hass)
    with patch(
        "custom_components.homebox.config_flow.apply_link",
        AsyncMock(side_effect=ValueError),
    ):
        with pytest.raises(HomeAssistantError):
            await _call(hass, {"device_id": device.id})
    api.async_delete_hb_item.assert_awaited_once_with("item-1")
    assert entry.options == {}
