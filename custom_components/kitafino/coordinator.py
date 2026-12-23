"""Data update coordinator for kitafino."""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    KitafinoAuthError,
    KitafinoChild,
    KitafinoClient,
    KitafinoConnectionError,
    KitafinoError,
)
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

type KitafinoConfigEntry = ConfigEntry[KitafinoCoordinator]


class KitafinoCoordinator(DataUpdateCoordinator[dict[str, KitafinoChild]]):
    """Fetches all children (balance + account statement) of one account."""

    config_entry: KitafinoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: KitafinoConfigEntry,
        client: KitafinoClient,
    ) -> None:
        """Initialize the coordinator."""
        minutes = float(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=minutes),
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, KitafinoChild]:
        try:
            children = await self.client.get_children()
        except KitafinoAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except KitafinoError as err:
            raise UpdateFailed(str(err)) from err

        previous = self.data or {}
        for child in children:
            if not child.active:
                continue  # archived children get no entities
            # The statement is a bonus: the balance must stay available even
            # if it cannot be loaded.
            try:
                child.transactions = await self.client.get_transactions(child.id)
            except KitafinoAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except KitafinoConnectionError as err:
                _LOGGER.debug("Statement of %s not loaded: %s", child.id, err)
                if child.id in previous:
                    child.transactions = previous[child.id].transactions
            except KitafinoError as err:
                _LOGGER.warning(
                    "kitafino account statement could not be read: %s", err
                )
        return {child.id: child for child in children}
