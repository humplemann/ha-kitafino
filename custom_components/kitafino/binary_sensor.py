"""Binary sensors for kitafino."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_LOW_BALANCE, DEFAULT_LOW_BALANCE
from .coordinator import KitafinoConfigEntry
from .entity import KitafinoEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KitafinoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the kitafino binary sensors."""
    coordinator = entry.runtime_data
    threshold = float(entry.options.get(CONF_LOW_BALANCE, DEFAULT_LOW_BALANCE))
    async_add_entities(
        KitafinoLowBalanceSensor(coordinator, child, threshold)
        for child in coordinator.data.values()
        if child.active
    )


class KitafinoLowBalanceSensor(KitafinoEntity, BinarySensorEntity):
    """On when the balance is below the configured threshold."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_translation_key = "low_balance"

    def __init__(self, coordinator, child, threshold: float) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, child, "low_balance")
        self._threshold = threshold

    @property
    def is_on(self) -> bool | None:
        """Return True if the balance is low."""
        if (child := self.child) is None:
            return None
        return child.balance_cents < round(self._threshold * 100)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the threshold and what is needed to top up."""
        child = self.child
        return {
            "threshold": self._threshold,
            "balance": round(child.balance_cents / 100, 2) if child else None,
            "reference_code": child.reference_code if child else None,
        }
