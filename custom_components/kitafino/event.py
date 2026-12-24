"""Event entity: fires for every new booking on a kitafino account."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.start import async_at_started

from .api import KitafinoTransaction
from .const import EVENT_CREDIT, EVENT_DEBIT, EVENT_TOP_UP
from .coordinator import KitafinoConfigEntry
from .entity import KitafinoEntity

PARALLEL_UPDATES = 0


def event_type_of(tx: KitafinoTransaction) -> str:
    """Sort a booking into one of the three event types."""
    if tx.is_top_up:
        return EVENT_TOP_UP
    if tx.amount_cents < 0:
        return EVENT_DEBIT
    return EVENT_CREDIT


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KitafinoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the kitafino event entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        KitafinoTransactionEvent(coordinator, child, "transaction")
        for child in coordinator.data.values()
        if child.active
    )


class KitafinoTransactionEvent(KitafinoEntity, EventEntity):
    """New booking: top-up, debit (e.g. a meal) or credit (e.g. a refund)."""

    _attr_translation_key = "transaction"
    _attr_event_types = [EVENT_TOP_UP, EVENT_DEBIT, EVENT_CREDIT]

    async def async_added_to_hass(self) -> None:
        """Fire for bookings that arrived while Home Assistant was starting."""
        await super().async_added_to_hass()
        # wait until automations are loaded, otherwise nobody would notice
        self.async_on_remove(async_at_started(self.hass, self._async_started))

    async def _async_started(self, hass: HomeAssistant) -> None:
        # After a reload this runs while the entity is still being added, and
        # Home Assistant ignores state writes until that is done. Firing one
        # loop iteration later makes the new booking a change from the
        # restored state instead of from "unavailable".
        handle = hass.loop.call_soon(self._fire_pending)
        self.async_on_remove(handle.cancel)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fire one event per new booking."""
        if self.hass.is_running:
            self._fire_pending()
        super()._handle_coordinator_update()

    @callback
    def _fire_pending(self) -> None:
        child = self.child
        balance = round(child.balance_cents / 100, 2) if child else None
        for tx in self.coordinator.take_pending_transactions(self._child_id):
            data: dict[str, Any] = {
                "amount": round(tx.amount_cents / 100, 2),
                "balance": balance,
                "kind": tx.kind,
                "booking_date": tx.booking_date.isoformat() if tx.booking_date else None,
                "receipt_no": tx.receipt_no,
                "purpose": tx.purpose,
                "note": tx.note,
                "sender": tx.sender,
                "meal_date": tx.meal_date.isoformat() if tx.meal_date else None,
                "cancelled": tx.cancelled,
            }
            self._trigger_event(event_type_of(tx), data)
            self.async_write_ha_state()
