"""QR code for topping up a kitafino account by bank transfer ("GiroCode")."""

from __future__ import annotations

import io
from typing import Any

import segno

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import KitafinoChild
from .const import CONF_TOP_UP_AMOUNT, DEFAULT_TOP_UP_AMOUNT
from .coordinator import KitafinoConfigEntry, KitafinoCoordinator
from .entity import KitafinoEntity

PARALLEL_UPDATES = 0


def _render_png(payload: str) -> bytes:
    """Draw the EPC QR code (error correction level M is mandatory)."""
    qr = segno.make_qr(payload.encode("utf-8"), error="m", boost_error=False)
    buffer = io.BytesIO()
    qr.save(buffer, kind="png", scale=10, border=4)
    return buffer.getvalue()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KitafinoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the kitafino QR codes."""
    coordinator = entry.runtime_data
    amount = float(entry.options.get(CONF_TOP_UP_AMOUNT, DEFAULT_TOP_UP_AMOUNT))
    async_add_entities(
        KitafinoTransferCodeImage(hass, coordinator, child, round(amount * 100))
        for child in coordinator.data.values()
        if child.active
    )


class KitafinoTransferCodeImage(KitafinoEntity, ImageEntity):
    """A GiroCode with recipient, IBAN, amount and reference of one child."""

    _attr_content_type = "image/png"
    _attr_translation_key = "transfer_code"

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: KitafinoCoordinator,
        child: KitafinoChild,
        amount_cents: int,
    ) -> None:
        """Initialize the image."""
        super().__init__(coordinator, child, "transfer_code")
        ImageEntity.__init__(self, hass)
        self._amount_cents = max(amount_cents, 0)
        self._payload = self._current_payload()
        self._png: bytes | None = None
        self._attr_image_last_updated = dt_util.utcnow()

    def _current_payload(self) -> str | None:
        child = self.child
        if child is None or child.bank is None:
            return None
        return child.bank.epc_qr_payload(self._amount_cents)

    @property
    def available(self) -> bool:
        """Return True if kitafino delivered bank details."""
        return super().available and self._payload is not None

    @callback
    def _handle_coordinator_update(self) -> None:
        """Draw a new code only when its content changed."""
        payload = self._current_payload()
        if payload != self._payload:
            self._payload = payload
            self._png = None
            self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        """Return the QR code as PNG."""
        if (payload := self._payload) is None:
            return None
        if self._png is None:
            png = await self.hass.async_add_executor_job(_render_png, payload)
            if payload != self._payload:
                return png
            self._png = png
        return self._png

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the transfer details as text (for notifications)."""
        child = self.child
        if child is None or child.bank is None:
            return {}
        bank = child.bank
        return {
            "recipient": bank.recipient,
            "iban": bank.iban,
            "bic": bank.bic,
            "reference": bank.reference,
            "amount": round(self._amount_cents / 100, 2) or None,
            "note": bank.note,
        }
