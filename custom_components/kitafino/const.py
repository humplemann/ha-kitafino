"""Constants for the kitafino integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "kitafino"

CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_LOW_BALANCE: Final = "low_balance_threshold"

DEFAULT_SCAN_INTERVAL: Final = 30  # minutes
MIN_SCAN_INTERVAL: Final = 10
MAX_SCAN_INTERVAL: Final = 1440
DEFAULT_LOW_BALANCE: Final = 10.0  # EUR

PORTAL_URL: Final = "https://kitafino.app/eltern/kinder"
