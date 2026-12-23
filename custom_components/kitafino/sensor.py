"""Sensors for kitafino."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import CURRENCY_EURO
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import KitafinoChild, KitafinoTransaction
from .coordinator import KitafinoConfigEntry
from .entity import KitafinoEntity

PARALLEL_UPDATES = 0


def _euro(cents: int) -> float:
    return round(cents / 100, 2)


def _transaction_attributes(tx: KitafinoTransaction | None) -> dict[str, Any]:
    if tx is None:
        return {}
    return {
        "amount": _euro(tx.amount_cents),
        "kind": tx.kind,
        "booking_date": tx.booking_date.isoformat() if tx.booking_date else None,
        "created_at": tx.created_at.isoformat() if tx.created_at else None,
        "receipt_no": tx.receipt_no,
        "purpose": tx.purpose,
        "note": tx.note,
        "sender": tx.sender,
        "meal_date": tx.meal_date.isoformat() if tx.meal_date else None,
        "cancelled": tx.cancelled,
    }


@dataclass(frozen=True, kw_only=True)
class KitafinoSensorDescription(SensorEntityDescription):
    """Describes a kitafino sensor."""

    value_fn: Callable[[KitafinoChild], float | datetime | None]
    attributes_fn: Callable[[KitafinoChild], dict[str, Any]] = lambda _: {}


SENSORS: tuple[KitafinoSensorDescription, ...] = (
    KitafinoSensorDescription(
        key="balance",
        translation_key="balance",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=CURRENCY_EURO,
        suggested_display_precision=2,
        value_fn=lambda child: _euro(child.balance_cents),
        attributes_fn=lambda child: {
            "reference_code": child.reference_code,
            "facility": child.facility,
            "group": child.group,
            "active": child.active,
            "chip_present": child.chip_present,
        },
    ),
    KitafinoSensorDescription(
        key="last_top_up",
        translation_key="last_top_up",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda child: (
            child.last_top_up.created_at if child.last_top_up else None
        ),
        attributes_fn=lambda child: _transaction_attributes(child.last_top_up),
    ),
    KitafinoSensorDescription(
        key="last_transaction",
        translation_key="last_transaction",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY_EURO,
        suggested_display_precision=2,
        value_fn=lambda child: (
            _euro(child.last_transaction.amount_cents)
            if child.last_transaction
            else None
        ),
        attributes_fn=lambda child: _transaction_attributes(child.last_transaction),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KitafinoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the kitafino sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        KitafinoSensor(coordinator, child, description)
        for child in coordinator.data.values()
        if child.active
        for description in SENSORS
    )


class KitafinoSensor(KitafinoEntity, SensorEntity):
    """A kitafino sensor."""

    entity_description: KitafinoSensorDescription

    def __init__(self, coordinator, child, description) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, child, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | datetime | None:
        """Return the state."""
        if (child := self.child) is None:
            return None
        return self.entity_description.value_fn(child)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional details."""
        if (child := self.child) is None:
            return {}
        return self.entity_description.attributes_fn(child)
