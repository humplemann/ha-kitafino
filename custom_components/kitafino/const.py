"""Constants for the kitafino integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "kitafino"

CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_LOW_BALANCE: Final = "low_balance_threshold"
CONF_TOP_UP_AMOUNT: Final = "top_up_amount"
CONF_LUNCH_INTERVAL: Final = "lunch_interval"
CONF_LUNCH_START: Final = "lunch_start"
CONF_LUNCH_END: Final = "lunch_end"

DEFAULT_SCAN_INTERVAL: Final = 30  # minutes
MIN_SCAN_INTERVAL: Final = 10
MAX_SCAN_INTERVAL: Final = 1440
DEFAULT_LOW_BALANCE: Final = 10.0  # EUR
DEFAULT_TOP_UP_AMOUNT: Final = 20.0  # EUR, 0 = QR code without amount
MAX_TOP_UP_AMOUNT: Final = 500.0

# Faster polling around lunch on weekdays (0 = off)
DEFAULT_LUNCH_INTERVAL: Final = 10  # minutes
MIN_LUNCH_INTERVAL: Final = 5
MAX_LUNCH_INTERVAL: Final = 60
DEFAULT_LUNCH_START: Final = "11:30:00"
DEFAULT_LUNCH_END: Final = "14:00:00"

EVENT_TOP_UP: Final = "top_up"
EVENT_DEBIT: Final = "debit"
EVENT_CREDIT: Final = "credit"

RECENT_TRANSACTIONS: Final = 10

PORTAL_URL: Final = "https://kitafino.app/eltern/kinder"
ISSUES_URL: Final = "https://github.com/humplemann/ha-kitafino/issues"
