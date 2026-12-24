"""Config flow for kitafino."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)

from .api import (
    KitafinoAuthError,
    KitafinoClient,
    KitafinoConnectionError,
    KitafinoError,
)
from .const import (
    CONF_LOW_BALANCE,
    CONF_LUNCH_END,
    CONF_LUNCH_INTERVAL,
    CONF_LUNCH_START,
    CONF_SCAN_INTERVAL,
    CONF_TOP_UP_AMOUNT,
    DEFAULT_LOW_BALANCE,
    DEFAULT_LUNCH_END,
    DEFAULT_LUNCH_INTERVAL,
    DEFAULT_LUNCH_START,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TOP_UP_AMOUNT,
    DOMAIN,
    MAX_LUNCH_INTERVAL,
    MAX_SCAN_INTERVAL,
    MAX_TOP_UP_AMOUNT,
    MIN_LUNCH_INTERVAL,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

_PASSWORD_SELECTOR = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
)
USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")
        ),
        vol.Required(CONF_PASSWORD): _PASSWORD_SELECTOR,
    }
)
REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): _PASSWORD_SELECTOR})
OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_LOW_BALANCE, default=DEFAULT_LOW_BALANCE): NumberSelector(
            NumberSelectorConfig(
                min=0,
                max=500,
                step=0.5,
                unit_of_measurement="€",
                mode=NumberSelectorMode.BOX,
            )
        ),
        vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): NumberSelector(
            NumberSelectorConfig(
                min=MIN_SCAN_INTERVAL,
                max=MAX_SCAN_INTERVAL,
                step=5,
                unit_of_measurement="min",
                mode=NumberSelectorMode.BOX,
            )
        ),
        vol.Required(CONF_TOP_UP_AMOUNT, default=DEFAULT_TOP_UP_AMOUNT): NumberSelector(
            NumberSelectorConfig(
                min=0,
                max=MAX_TOP_UP_AMOUNT,
                step=0.5,
                unit_of_measurement="€",
                mode=NumberSelectorMode.BOX,
            )
        ),
        vol.Required(
            CONF_LUNCH_INTERVAL, default=DEFAULT_LUNCH_INTERVAL
        ): NumberSelector(
            NumberSelectorConfig(
                min=0,
                max=MAX_LUNCH_INTERVAL,
                step=1,
                unit_of_measurement="min",
                mode=NumberSelectorMode.BOX,
            )
        ),
        vol.Required(CONF_LUNCH_START, default=DEFAULT_LUNCH_START): TimeSelector(),
        vol.Required(CONF_LUNCH_END, default=DEFAULT_LUNCH_END): TimeSelector(),
    }
)


class KitafinoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow for kitafino."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> KitafinoOptionsFlow:
        """Return the options flow."""
        return KitafinoOptionsFlow()

    async def _async_try_login(
        self, email: str, password: str, errors: dict[str, str]
    ) -> str | None:
        """Log in and return the user id; fill ``errors`` on failure."""
        client = KitafinoClient(async_get_clientsession(self.hass), email, password)
        try:
            user_id = await client.login()
            await client.get_children()
        except KitafinoAuthError:
            errors["base"] = "invalid_auth"
        except KitafinoConnectionError:
            errors["base"] = "cannot_connect"
        except KitafinoError:
            _LOGGER.exception("Unexpected answer from kitafino")
            errors["base"] = "unknown"
        else:
            return user_id
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the kitafino login."""
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            user_id = await self._async_try_login(
                email, user_input[CONF_PASSWORD], errors
            )
            if user_id:
                await self.async_set_unique_id(user_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=email,
                    data={CONF_EMAIL: email, CONF_PASSWORD: user_input[CONF_PASSWORD]},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                USER_SCHEMA, {CONF_EMAIL: (user_input or {}).get(CONF_EMAIL)}
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication after the password was rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new password."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            user_id = await self._async_try_login(
                entry.data[CONF_EMAIL], user_input[CONF_PASSWORD], errors
            )
            if user_id:
                await self.async_set_unique_id(user_id)
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            description_placeholders={"email": entry.data[CONF_EMAIL]},
            errors=errors,
        )


class KitafinoOptionsFlow(OptionsFlowWithReload):
    """Low balance threshold, polling intervals and the amount in the QR code."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            lunch = float(user_input[CONF_LUNCH_INTERVAL])
            if 0 < lunch < MIN_LUNCH_INTERVAL:
                errors[CONF_LUNCH_INTERVAL] = "lunch_interval_too_short"
            elif lunch > 0 and (
                str(user_input[CONF_LUNCH_START]) >= str(user_input[CONF_LUNCH_END])
            ):
                errors[CONF_LUNCH_END] = "lunch_window_invalid"
            else:
                return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, user_input or self.config_entry.options
            ),
            errors=errors,
        )
