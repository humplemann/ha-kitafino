"""Button to poll kitafino right now."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KitafinoConfigEntry
from .entity import KitafinoEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KitafinoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the kitafino buttons."""
    coordinator = entry.runtime_data
    async_add_entities(
        KitafinoRefreshButton(coordinator, child, "refresh")
        for child in coordinator.data.values()
        if child.active
    )


class KitafinoRefreshButton(KitafinoEntity, ButtonEntity):
    """Fetch balance and account statement without waiting for the next poll."""

    _attr_translation_key = "refresh"

    @property
    def available(self) -> bool:
        """Stay usable after a failed poll, that is when it is needed most."""
        return True

    async def async_press(self) -> None:
        """Poll kitafino now."""
        await self.coordinator.async_request_refresh()
