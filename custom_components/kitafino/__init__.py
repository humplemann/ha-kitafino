"""The kitafino integration: canteen balance of your children in Home Assistant."""

from __future__ import annotations

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .api import KitafinoClient
from .const import DOMAIN
from .coordinator import (
    STORAGE_VERSION,
    KitafinoConfigEntry,
    KitafinoCoordinator,
    issue_id,
    storage_key,
)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: KitafinoConfigEntry) -> bool:
    """Set up kitafino from a config entry."""
    client = KitafinoClient(
        async_get_clientsession(hass),
        entry.data[CONF_EMAIL],
        entry.data[CONF_PASSWORD],
    )
    coordinator = KitafinoCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: KitafinoConfigEntry) -> bool:
    """Unload a config entry."""
    await entry.runtime_data.async_flush()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: KitafinoConfigEntry) -> None:
    """Clean up what the entry left outside of the entity registry."""
    ir.async_delete_issue(hass, DOMAIN, issue_id(entry.entry_id))
    await Store(hass, STORAGE_VERSION, storage_key(entry.entry_id)).async_remove()
