"""Diagnostics for kitafino (names and payment details are left out)."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import KitafinoConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: KitafinoConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    children = []
    for child in coordinator.data.values():
        transactions = child.transactions
        children.append(
            {
                "active": child.active,
                "balance_cents": child.balance_cents,
                "chip_present": child.chip_present,
                "has_facility": child.facility is not None,
                "has_bank_details": child.bank is not None,
                "transactions": None
                if transactions is None
                else [
                    {
                        "kind": tx.kind,
                        "amount_cents": tx.amount_cents,
                        "booking_date": str(tx.booking_date),
                        "cancelled": tx.cancelled,
                    }
                    for tx in transactions[-20:]
                ],
            }
        )
    return {
        "options": dict(entry.options),
        "last_update_success": coordinator.last_update_success,
        "update_interval": str(coordinator.update_interval),
        "children": children,
    }
