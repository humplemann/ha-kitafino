"""Data update coordinator for kitafino."""

from __future__ import annotations

from datetime import datetime, time, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    KitafinoApiChangedError,
    KitafinoAuthError,
    KitafinoBankDetails,
    KitafinoChild,
    KitafinoClient,
    KitafinoConnectionError,
    KitafinoError,
    KitafinoTransaction,
    transaction_sort_key,
)
from .const import (
    CONF_LUNCH_END,
    CONF_LUNCH_INTERVAL,
    CONF_LUNCH_START,
    CONF_SCAN_INTERVAL,
    DEFAULT_LUNCH_END,
    DEFAULT_LUNCH_INTERVAL,
    DEFAULT_LUNCH_START,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    ISSUES_URL,
)

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
BANK_DETAILS_MAX_AGE = timedelta(hours=24)
MIN_INTERVAL = timedelta(minutes=1)
MAX_PENDING_TRANSACTIONS = 50

type KitafinoConfigEntry = ConfigEntry[KitafinoCoordinator]


def storage_key(entry_id: str) -> str:
    """Return the name of the file that remembers the known bookings."""
    return f"{DOMAIN}.{entry_id}"


def issue_id(entry_id: str) -> str:
    """Return the id of the repair issue of one account."""
    return f"api_changed_{entry_id}"


def next_interval(
    now: datetime,
    normal: timedelta,
    lunch: timedelta | None,
    start: time,
    end: time,
) -> timedelta:
    """Return how long to wait until the next poll.

    Monday to Friday between ``start`` and ``end`` the (shorter) lunch
    interval is used. Outside of it the wait is cut so that the first lunch
    poll is not missed.
    """
    if lunch is None or lunch >= normal or start >= end:
        return normal
    if now.weekday() < 5 and start <= now.time() < end:
        return lunch
    for days in range(8):
        day = now.date() + timedelta(days=days)
        if day.weekday() >= 5:
            continue
        window_start = datetime.combine(day, start, now.tzinfo)
        if window_start > now:
            return min(normal, max(window_start - now, MIN_INTERVAL))
    return normal


def _option_time(value: Any, default: str) -> time:
    parsed = dt_util.parse_time(value) if isinstance(value, str) else None
    if parsed is None:
        parsed = dt_util.parse_time(default)
    assert parsed is not None
    return parsed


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
        options = entry.options
        self._normal_interval = timedelta(
            minutes=float(options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        )
        lunch_minutes = float(options.get(CONF_LUNCH_INTERVAL, DEFAULT_LUNCH_INTERVAL))
        self._lunch_interval = (
            timedelta(minutes=lunch_minutes) if lunch_minutes > 0 else None
        )
        self._lunch_start = _option_time(
            options.get(CONF_LUNCH_START), DEFAULT_LUNCH_START
        )
        self._lunch_end = _option_time(options.get(CONF_LUNCH_END), DEFAULT_LUNCH_END)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=self._normal_interval,
        )
        self.client = client
        # bookings that appeared since the last poll, per child, oldest first;
        # the event entities take them from here
        self.pending_transactions: dict[str, list[KitafinoTransaction]] = {}
        self._known_ids: dict[str, set[str]] = {}
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, storage_key(entry.entry_id)
        )
        self._bank: dict[str, tuple[KitafinoBankDetails | None, datetime]] = {}

    async def _async_setup(self) -> None:
        """Load the bookings that were already known before the restart."""
        stored = await self._store.async_load()
        known = stored.get("known_transactions") if isinstance(stored, dict) else None
        if isinstance(known, dict):
            self._known_ids = {
                child_id: {str(tx_id) for tx_id in ids}
                for child_id, ids in known.items()
                if isinstance(ids, list)
            }

    def _data_to_store(self) -> dict[str, Any]:
        return {
            "known_transactions": {
                child_id: sorted(ids) for child_id, ids in self._known_ids.items()
            }
        }

    def _schedule_next(self) -> None:
        self.update_interval = next_interval(
            dt_util.now(),
            self._normal_interval,
            self._lunch_interval,
            self._lunch_start,
            self._lunch_end,
        )

    def _report_api_change(self, error: KitafinoError | None) -> None:
        """Show or clear the repair issue "kitafino changed its portal"."""
        entry = self.config_entry
        if error is None:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id(entry.entry_id))
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id(entry.entry_id),
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="api_changed",
            translation_placeholders={"account": entry.title, "error": str(error)},
            learn_more_url=ISSUES_URL,
        )

    async def _async_update_data(self) -> dict[str, KitafinoChild]:
        self._schedule_next()
        api_change: KitafinoApiChangedError | None = None
        try:
            children = await self.client.get_children()
        except KitafinoAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except KitafinoApiChangedError as err:
            self._report_api_change(err)
            raise UpdateFailed(str(err)) from err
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
            except KitafinoApiChangedError as err:
                api_change = err
                _LOGGER.warning(
                    "kitafino account statement could not be read: %s", err
                )
            except KitafinoError as err:
                _LOGGER.warning(
                    "kitafino account statement could not be read: %s", err
                )
            try:
                child.bank = await self._async_bank_details(child.id)
            except KitafinoAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except KitafinoApiChangedError as err:
                api_change = err
                if child.id in self._bank:
                    child.bank = self._bank[child.id][0]

        self._report_api_change(api_change)
        self._collect_new_transactions(children)
        return {child.id: child for child in children}

    async def _async_bank_details(self, child_id: str) -> KitafinoBankDetails | None:
        """Return the bank details of a child; they are only read once a day."""
        now = dt_util.utcnow()
        cached = self._bank.get(child_id)
        if cached and now - cached[1] < BANK_DETAILS_MAX_AGE:
            return cached[0]
        try:
            details = await self.client.get_bank_details(child_id)
        except (KitafinoAuthError, KitafinoApiChangedError):
            raise
        except KitafinoError as err:
            _LOGGER.debug("Bank details of %s not loaded: %s", child_id, err)
            return cached[0] if cached else None
        self._bank[child_id] = (details, now)
        return details

    def _collect_new_transactions(self, children: list[KitafinoChild]) -> None:
        """Remember which bookings are new since the last successful poll."""
        changed = False
        for child in children:
            if child.transactions is None:
                continue
            ids = {tx.id for tx in child.transactions}
            known = self._known_ids.get(child.id)
            if known is None:
                # first contact: everything that is already there is old
                self._known_ids[child.id] = ids
                changed = True
                continue
            new = [tx for tx in child.transactions if tx.id not in known]
            if not new:
                continue
            new.sort(key=transaction_sort_key)
            pending = self.pending_transactions.setdefault(child.id, [])
            pending.extend(new)
            del pending[:-MAX_PENDING_TRANSACTIONS]
            known.update(ids)
            changed = True
        if changed:
            self._store.async_delay_save(self._data_to_store, 5)

    async def async_flush(self) -> None:
        """Write the known bookings to disk now (before a reload)."""
        await self._store.async_save(self._data_to_store())

    def take_pending_transactions(self, child_id: str) -> list[KitafinoTransaction]:
        """Hand the new bookings of a child to its event entity (once)."""
        return self.pending_transactions.pop(child_id, [])
