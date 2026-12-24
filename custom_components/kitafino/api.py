"""Client for the (unofficial) kitafino parent portal API.

kitafino.app is a TanStack Start application on top of Supabase:

* Login is a normal Supabase password login (``/auth/v1/token``).
* Data is read through TanStack "server functions" (``/_serverFn/<id>``)
  that are called with the Supabase access token as bearer token and
  answer in the seroval JSON format.

The server function ids are build artefacts. Should they change after a
kitafino release, the client looks the new ids up in the public frontend
bundle (see ``_discover``), so the integration heals itself.

This module has no Home Assistant imports so it can be tested standalone.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import date, datetime
import json
import logging
import re
import time
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

BASE_URL = "https://kitafino.app"
SUPABASE_URL = "https://anglmjgpocspuzhdpvtn.supabase.co"
# Public ("anon") key of the kitafino Supabase project. It is shipped to every
# browser in the frontend bundle and is not a secret.
SUPABASE_ANON_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImFuZ2xtamdwb2NzcHV6aGRwdnRuIiwicm9sZSI6ImFub24iLCJpYXQiOjE3ODg3ODgyNjAsImV4cCI6MjEwNDM2NDI2MH0.siRxguLU0bYzBugJluDCjl4HP53jW7sN3yWdtsr65uY"

FN_CHILDREN = "children"
FN_LEDGER = "ledger"
FN_BANK = "bank"

# Server function ids known to work (December 2026).
DEFAULT_FUNCTION_IDS: dict[str, str] = {
    FN_CHILDREN: "3339cefaeab4df15838c36d64f6a98a4119d00acf43ccce0c23ff5a595cc02e4",
    FN_LEDGER: "0989867800a13bf0e54982f064c305961fd180c31e917105174b6047fefceebd",
    FN_BANK: "2a1946729b197f931e4fc8240caa45918e1f6bad767216b1422a6291047c740a",
}

KIND_TOP_UP = "aufladung"

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
TOKEN_EXPIRY_MARGIN = 120  # seconds

_RE_INDEX_BUNDLE = re.compile(r"/assets/index-[\w-]+\.js")
_RE_FUNCTIONS_BUNDLE = re.compile(r"assets/kinderkonto\.functions-[\w-]+\.js")
_RE_GET_FUNCTION = re.compile(
    r"method:[`'\"]GET[`'\"]\}\)(?:\.\w+\([^()]*\))*?\.handler\(\w+\([`'\"]([0-9a-f]{64})"
)


class KitafinoError(Exception):
    """Generic kitafino error."""


class KitafinoConnectionError(KitafinoError):
    """kitafino could not be reached."""


class KitafinoAuthError(KitafinoError):
    """E-mail or password were rejected."""


class KitafinoApiChangedError(KitafinoError):
    """The portal changed in a way this client does not understand."""


class _FunctionGoneError(KitafinoError):
    """A server function id is no longer known to the server."""


class _TokenRejectedError(KitafinoError):
    """The server function rejected our access token."""


@dataclass(slots=True)
class KitafinoTransaction:
    """One line of the account statement (Kontoauszug)."""

    id: str
    receipt_no: int | None
    kind: str | None
    amount_cents: int
    booking_date: date | None
    created_at: datetime | None
    purpose: str | None
    note: str | None
    sender: str | None
    meal_date: date | None
    cancelled: bool

    @property
    def is_top_up(self) -> bool:
        """Return True if this line is an incoming payment."""
        return self.kind == KIND_TOP_UP and self.amount_cents > 0 and not self.cancelled


@dataclass(slots=True, frozen=True)
class KitafinoBankDetails:
    """What is needed to top up a child account by bank transfer."""

    recipient: str
    iban: str
    bic: str | None
    reference: str
    note: str | None

    def epc_qr_payload(self, amount_cents: int = 0) -> str:
        """Return the content of an EPC QR code ("GiroCode") for a transfer.

        Same layout as the code on the kitafino top-up page. Without an
        amount the banking app asks for it.
        """
        amount = f"EUR{amount_cents / 100:.2f}" if amount_cents > 0 else ""
        return "\n".join(
            (
                "BCD",
                "002",
                "1",  # UTF-8
                "SCT",
                self.bic or "",
                self.recipient[:70],
                self.iban,
                amount,
                "",
                "",
                self.reference[:140],
                "",
            )
        )


@dataclass(slots=True)
class KitafinoChild:
    """A child account including its balance."""

    id: str
    first_name: str
    last_name: str
    reference_code: str | None
    active: bool
    facility: str | None
    group: str | None
    balance_cents: int
    chip_present: bool | None
    # None = statement could not be loaded, [] = no bookings yet
    transactions: list[KitafinoTransaction] | None = field(default=None)
    # None = bank details could not be loaded (yet)
    bank: KitafinoBankDetails | None = field(default=None)

    @property
    def name(self) -> str:
        """Full name of the child."""
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def last_transaction(self) -> KitafinoTransaction | None:
        """Most recent booking."""
        if not self.transactions:
            return None
        return max(self.transactions, key=transaction_sort_key)

    @property
    def last_top_up(self) -> KitafinoTransaction | None:
        """Most recent incoming payment."""
        top_ups = [tx for tx in self.transactions or [] if tx.is_top_up]
        if not top_ups:
            return None
        return max(top_ups, key=transaction_sort_key)

    def recent_transactions(self, limit: int = 10) -> list[KitafinoTransaction]:
        """Return the newest bookings, newest first."""
        ordered = sorted(
            self.transactions or [], key=transaction_sort_key, reverse=True
        )
        return ordered[:limit]


def transaction_sort_key(tx: KitafinoTransaction) -> tuple[float, int]:
    created = tx.created_at.timestamp() if tx.created_at else 0.0
    return (created, tx.receipt_no or 0)


# --------------------------------------------------------------------------
# seroval (the wire format of TanStack server functions)
# --------------------------------------------------------------------------

_SEROVAL_CONSTANTS: dict[int, Any] = {
    0: None,  # null
    1: None,  # undefined
    2: True,
    3: False,
    4: -0.0,
    5: float("inf"),
    6: float("-inf"),
    7: float("nan"),
}


class SerovalError(dict):
    """A serialized JavaScript error ({"message": ...})."""


def seroval_decode(node: Any, refs: dict[int, Any] | None = None) -> Any:
    """Turn a seroval JSON node into plain Python data.

    Only the node types that occur in kitafino answers are supported,
    everything else decodes to None.
    """
    if refs is None:
        refs = {}
    if not isinstance(node, dict):
        return None
    node_type = node.get("t")
    index = node.get("i")

    if node_type in (0, 1):  # number, string
        return node.get("s")
    if node_type == 2:  # constant
        return _SEROVAL_CONSTANTS.get(node.get("s"))
    if node_type == 3:  # bigint
        try:
            return int(node.get("s"))
        except (TypeError, ValueError):
            return None
    if node_type == 4:  # reference to an earlier node
        return refs.get(index)
    if node_type == 5:  # Date
        return node.get("s")
    if node_type == 9:  # array
        result_list: list[Any] = []
        if index is not None:
            refs[index] = result_list
        result_list.extend(seroval_decode(item, refs) for item in node.get("a") or [])
        return result_list
    if node_type in (10, 11):  # object, null-prototype object
        result_dict: dict[str, Any] = {}
        if index is not None:
            refs[index] = result_dict
        props = node.get("p") or {}
        for key, value in zip(props.get("k") or [], props.get("v") or [], strict=False):
            if isinstance(key, str):
                result_dict[key] = seroval_decode(value, refs)
        return result_dict
    if node_type == 25:  # plugin node, used for errors ("$TSR/Error")
        payload = node.get("s")
        fields = payload if isinstance(payload, dict) else {}
        return SerovalError({k: seroval_decode(v, refs) for k, v in fields.items()})
    return None


def seroval_encode_payload(data: dict[str, str | int | float | bool | None]) -> str:
    """Serialize the ``data`` argument of a server function call."""
    counter = 1

    def _value(value: str | int | float | bool | None) -> dict[str, Any]:
        if value is None:
            return {"t": 2, "s": 0}
        if isinstance(value, bool):
            return {"t": 2, "s": 2 if value else 3}
        if isinstance(value, (int, float)):
            return {"t": 0, "s": value}
        return {"t": 1, "s": str(value)}

    inner = {
        "t": 10,
        "i": counter,
        "p": {"k": list(data), "v": [_value(v) for v in data.values()]},
        "o": 0,
    }
    envelope = {
        "t": {"t": 10, "i": 0, "p": {"k": ["data"], "v": [inner]}, "o": 0},
        "f": 127,
        "m": [],
    }
    return json.dumps(envelope, separators=(",", ":"), ensure_ascii=False)


# --------------------------------------------------------------------------
# Client
# --------------------------------------------------------------------------


def _is_children_result(result: Any) -> bool:
    return isinstance(result, list) and all(
        isinstance(item, dict) and "saldoCents" in item and "referenzCode" in item
        for item in result
    )


def _is_ledger_result(result: Any) -> bool:
    return (
        isinstance(result, dict)
        and isinstance(result.get("zeilen"), list)
        and "saldoCents" in result
    )


def _is_bank_result(result: Any) -> bool:
    return (
        isinstance(result, dict)
        and isinstance(result.get("iban"), str)
        and "empfaenger" in result
        and "kindReferenz" in result
    )


_VALIDATORS = {
    FN_CHILDREN: _is_children_result,
    FN_LEDGER: _is_ledger_result,
    FN_BANK: _is_bank_result,
}


class KitafinoClient:
    """Talks to kitafino.app with the credentials of a parent account."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
    ) -> None:
        """Initialize the client."""
        self._session = session
        self._email = email
        self._password = password
        self._access_token: str | None = None
        self._refresh_token: str | None = None
        self._expires_at: float = 0
        self._function_ids = dict(DEFAULT_FUNCTION_IDS)
        self._auth_lock = asyncio.Lock()
        self.user_id: str | None = None

    # -- authentication ----------------------------------------------------

    async def login(self) -> str:
        """Log in with e-mail and password and return the kitafino user id."""
        async with self._auth_lock:
            await self._password_login()
        assert self.user_id is not None
        return self.user_id

    async def _token_request(self, grant_type: str, payload: dict[str, str]) -> None:
        url = f"{SUPABASE_URL}/auth/v1/token"
        try:
            async with self._session.post(
                url,
                params={"grant_type": grant_type},
                json=payload,
                headers={"apikey": SUPABASE_ANON_KEY},
                timeout=REQUEST_TIMEOUT,
            ) as resp:
                status = resp.status
                try:
                    body = await resp.json(content_type=None)
                except (ValueError, aiohttp.ContentTypeError):
                    body = {}
        except (aiohttp.ClientError, TimeoutError) as err:
            raise KitafinoConnectionError(f"Login request failed: {err}") from err

        if not isinstance(body, dict):
            body = {}
        if status == 200 and body.get("access_token"):
            self._access_token = body["access_token"]
            self._refresh_token = body.get("refresh_token")
            expires_in = body.get("expires_in") or 3600
            self._expires_at = time.time() + float(expires_in)
            user = body.get("user")
            if isinstance(user, dict) and user.get("id"):
                self.user_id = user["id"]
            return

        code = body.get("error_code") or body.get("error") or ""
        message = body.get("msg") or body.get("error_description") or f"HTTP {status}"
        if status in (400, 401, 403) and code != "over_request_rate_limit":
            raise KitafinoAuthError(f"{message} ({code})" if code else message)
        if status >= 500 or status == 429:
            raise KitafinoConnectionError(f"Login temporarily unavailable: {message}")
        raise KitafinoError(f"Login failed: {message}")

    async def _password_login(self) -> None:
        await self._token_request(
            "password", {"email": self._email, "password": self._password}
        )

    async def _ensure_token(self, *, force: bool = False) -> str:
        async with self._auth_lock:
            fresh = time.time() < self._expires_at - TOKEN_EXPIRY_MARGIN
            if self._access_token and fresh and not force:
                return self._access_token
            if self._refresh_token:
                try:
                    await self._token_request(
                        "refresh_token", {"refresh_token": self._refresh_token}
                    )
                except KitafinoAuthError:
                    # refresh tokens are single use and can be revoked; fall
                    # back to the stored credentials
                    self._refresh_token = None
                else:
                    assert self._access_token is not None
                    return self._access_token
            await self._password_login()
            assert self._access_token is not None
            return self._access_token

    # -- server functions --------------------------------------------------

    async def _raw_call(
        self, function_id: str, data: dict[str, Any] | None, token: str
    ) -> Any:
        params = {"payload": seroval_encode_payload(data)} if data else None
        try:
            async with self._session.get(
                f"{BASE_URL}/_serverFn/{function_id}",
                params=params,
                headers={
                    "x-tsr-serverFn": "true",
                    "accept": "application/json",
                    "Authorization": f"Bearer {token}",
                },
                timeout=REQUEST_TIMEOUT,
            ) as resp:
                status = resp.status
                content_type = resp.headers.get("content-type", "")
                text = await resp.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise KitafinoConnectionError(f"Request failed: {err}") from err

        if "json" not in content_type:
            if status in (404, 500):
                # unknown ids are answered with an HTML error page
                raise _FunctionGoneError(f"Server function {function_id[:8]} is gone")
            if status in (502, 503, 504):
                raise KitafinoConnectionError(f"kitafino answered with HTTP {status}")
            raise KitafinoApiChangedError(
                f"Unexpected answer (HTTP {status}, {content_type or 'no content type'})"
            )
        try:
            decoded = seroval_decode(json.loads(text))
        except ValueError as err:
            raise KitafinoApiChangedError("Answer is not valid JSON") from err
        if not isinstance(decoded, dict) or "result" not in decoded:
            raise KitafinoApiChangedError("Answer has an unknown structure")

        error = decoded.get("error")
        if error:
            message = error.get("message") if isinstance(error, dict) else str(error)
            message = str(message or "unknown error")
            if "unauthorized" in message.lower():
                raise _TokenRejectedError(message)
            raise KitafinoError(message)
        return decoded["result"]

    async def _authorized_call(
        self, function_id: str, data: dict[str, Any] | None
    ) -> Any:
        token = await self._ensure_token()
        try:
            return await self._raw_call(function_id, data, token)
        except _TokenRejectedError:
            token = await self._ensure_token(force=True)
        try:
            return await self._raw_call(function_id, data, token)
        except _TokenRejectedError as err:
            raise KitafinoAuthError(str(err)) from err

    async def _call(self, key: str, data: dict[str, Any] | None = None) -> Any:
        validator = _VALIDATORS[key]
        try:
            result = await self._authorized_call(self._function_ids[key], data)
        except _FunctionGoneError:
            _LOGGER.info("kitafino function '%s' moved, looking up the new id", key)
            return await self._discover(key, data)
        if not validator(result):
            raise KitafinoApiChangedError(f"Unexpected data for '{key}'")
        return result

    async def _fetch_text(self, url: str) -> str:
        try:
            async with self._session.get(url, timeout=REQUEST_TIMEOUT) as resp:
                if resp.status != 200:
                    raise KitafinoApiChangedError(f"HTTP {resp.status} for {url}")
                return await resp.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise KitafinoConnectionError(f"Request failed: {err}") from err

    async def _candidate_function_ids(self) -> list[str]:
        """Read the ids of all read-only server functions from the frontend."""
        html = await self._fetch_text(f"{BASE_URL}/")
        index_match = _RE_INDEX_BUNDLE.search(html)
        if not index_match:
            raise KitafinoApiChangedError("Frontend bundle not found")
        index_js = await self._fetch_text(f"{BASE_URL}{index_match.group(0)}")
        functions_match = _RE_FUNCTIONS_BUNDLE.search(index_js)
        if not functions_match:
            raise KitafinoApiChangedError("Server function list not found")
        functions_js = await self._fetch_text(f"{BASE_URL}/{functions_match.group(0)}")
        ids = list(dict.fromkeys(_RE_GET_FUNCTION.findall(functions_js)))
        if not ids:
            raise KitafinoApiChangedError("No server functions found in bundle")
        return ids

    async def _discover(self, key: str, data: dict[str, Any] | None) -> Any:
        """Find the server function that delivers ``key`` after an update.

        Only functions declared as GET (read-only) are tried.
        """
        validator = _VALIDATORS[key]
        taken = {v for k, v in self._function_ids.items() if k != key}
        for function_id in await self._candidate_function_ids():
            if function_id in taken:
                continue
            try:
                result = await self._authorized_call(function_id, data)
            except (KitafinoAuthError, KitafinoConnectionError):
                raise
            except KitafinoError:
                continue
            if validator(result):
                _LOGGER.info(
                    "kitafino function '%s' is now %s", key, function_id[:8]
                )
                self._function_ids[key] = function_id
                return result
        raise KitafinoApiChangedError(
            f"kitafino changed its portal: no server function for '{key}' found"
        )

    # -- public API --------------------------------------------------------

    async def get_children(self) -> list[KitafinoChild]:
        """Return all children of the account with their balance."""
        result = await self._call(FN_CHILDREN)
        return [_parse_child(item) for item in result if item.get("id")]

    async def get_transactions(self, child_id: str) -> list[KitafinoTransaction]:
        """Return the account statement of one child."""
        result = await self._call(FN_LEDGER, {"kindId": child_id})
        return [
            _parse_transaction(line)
            for line in result["zeilen"]
            if isinstance(line, dict) and line.get("id")
        ]

    async def get_bank_details(self, child_id: str) -> KitafinoBankDetails | None:
        """Return recipient, IBAN and reference for topping up one child.

        None if kitafino has no complete bank details for the child.
        """
        result = await self._call(FN_BANK, {"kindId": child_id})
        recipient = _clean(result.get("empfaenger"))
        iban = re.sub(r"\s+", "", str(result.get("iban") or "")).upper()
        reference = _clean(result.get("kindReferenz"))
        if not recipient or not iban or not reference:
            return None
        bic = re.sub(r"\s+", "", str(result.get("bic") or "")).upper()
        return KitafinoBankDetails(
            recipient=recipient,
            iban=iban,
            bic=bic or None,
            reference=reference,
            note=_clean(result.get("hinweistext")) or None,
        )


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _clean(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _as_int(value: Any) -> int:
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return 0


def _sub_name(value: Any) -> str | None:
    if isinstance(value, dict) and isinstance(value.get("name"), str):
        return value["name"]
    return None


def _parse_child(item: dict[str, Any]) -> KitafinoChild:
    chip = item.get("chipVorhanden")
    return KitafinoChild(
        id=str(item["id"]),
        first_name=str(item.get("vorname") or ""),
        last_name=str(item.get("nachname") or ""),
        reference_code=item.get("referenzCode"),
        active=item.get("aktiv") is not False,
        facility=_sub_name(item.get("einrichtung")),
        group=_sub_name(item.get("gruppe")),
        balance_cents=_as_int(item.get("saldoCents")),
        chip_present=chip if isinstance(chip, bool) else None,
    )


def _parse_transaction(line: dict[str, Any]) -> KitafinoTransaction:
    receipt = line.get("belegNr")
    return KitafinoTransaction(
        id=str(line["id"]),
        receipt_no=_as_int(receipt) if receipt is not None else None,
        kind=line.get("art"),
        amount_cents=_as_int(line.get("betragCents")),
        booking_date=_parse_date(line.get("buchungsdatum")),
        created_at=_parse_datetime(line.get("erstelltAm")),
        purpose=line.get("verwendungszweck"),
        note=line.get("bemerkung"),
        sender=line.get("bankAbsenderName"),
        meal_date=_parse_date(line.get("essenDatum")),
        cancelled=bool(line.get("storniertDurchId")),
    )
