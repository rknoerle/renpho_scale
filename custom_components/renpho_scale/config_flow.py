"""Config flow for the Renpho Smart Scale integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.components.bluetooth import (
    async_discovered_service_info,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

from . import is_renpho_name
from .const import (
    CONF_APP_COMPAT,
    CONF_DEBUG_LOGGING,
    CONF_USERS,
    CONF_USER_AGE,
    CONF_USER_ATHLETE,
    CONF_USER_HEIGHT,
    CONF_USER_MAX_WEIGHT,
    CONF_USER_MIN_WEIGHT,
    CONF_USER_NAME,
    CONF_USER_SEX,
    DOMAIN,
    SEX_FEMALE,
    SEX_MALE,
)

_LOGGER = logging.getLogger(__name__)


def _user_schema(defaults: dict | None = None, index: int = 1) -> dict:
    d = defaults or {}
    return {
        vol.Required(CONF_USER_NAME, default=d.get(CONF_USER_NAME, f"Person {index}")): str,
        vol.Required(CONF_USER_MIN_WEIGHT, default=d.get(CONF_USER_MIN_WEIGHT, 40)): float,
        vol.Required(CONF_USER_MAX_WEIGHT, default=d.get(CONF_USER_MAX_WEIGHT, 120)): float,
        vol.Required(CONF_USER_HEIGHT, default=d.get(CONF_USER_HEIGHT, 170)): float,
        vol.Required(CONF_USER_AGE, default=d.get(CONF_USER_AGE, 30)): int,
        vol.Required(CONF_USER_SEX, default=d.get(CONF_USER_SEX, SEX_MALE)): vol.In(
            [SEX_MALE, SEX_FEMALE]
        ),
        vol.Optional(CONF_USER_ATHLETE, default=bool(d.get(CONF_USER_ATHLETE, False))): bool,
    }


def _user_fields(prefix: str, d: dict, index: int) -> dict:
    """Fields for one user, keyed with a flat prefix."""
    return {
        vol.Optional(f"{prefix}_name", default=d.get(CONF_USER_NAME, "")): str,
        vol.Required(f"{prefix}_min_weight", default=d.get(CONF_USER_MIN_WEIGHT, 40)): float,
        vol.Required(f"{prefix}_max_weight", default=d.get(CONF_USER_MAX_WEIGHT, 120)): float,
        vol.Required(f"{prefix}_height", default=d.get(CONF_USER_HEIGHT, 170)): float,
        vol.Required(f"{prefix}_age", default=d.get(CONF_USER_AGE, 30)): int,
        vol.Required(f"{prefix}_sex", default=d.get(CONF_USER_SEX, SEX_MALE)): vol.In([SEX_MALE, SEX_FEMALE]),
        vol.Optional(f"{prefix}_athlete", default=bool(d.get(CONF_USER_ATHLETE, False))): bool,
    }


class RenphoScaleConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the config flow for a Renpho scale."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered: dict[str, str] = {}  # address -> name
        self._address: str | None = None
        self._name: str | None = None

    async def async_step_user(self, user_input: dict | None = None) -> FlowResult:
        if user_input is not None:
            self._address = user_input["address"]
            self._name = self._discovered.get(self._address, self._address)
            await self.async_set_unique_id(self._address)
            self._abort_if_unique_id_configured()
            return await self.async_step_users()

        # discover scales by known name prefixes, fall back to all BLE devices
        discovered_all = async_discovered_service_info(self.hass)
        seen: dict[str, str] = {}
        renpho: dict[str, str] = {}
        for info in discovered_all:
            if info.address in seen:
                continue
            name = info.name or info.local_name or info.address
            seen[info.address] = name
            if is_renpho_name(name):
                renpho[info.address] = name
        self._discovered = renpho or seen

        if not self._discovered:
            return self.async_abort(reason="no_devices_found")

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required("address"): vol.In(self._discovered),
                }
            ),
        )

    async def async_step_users(self, user_input: dict | None = None) -> FlowResult:
        errors: dict = {}
        if user_input is not None:
            users = []
            for i in (1, 2, 3, 4):
                prefix = f"user{i}"
                name = user_input.get(f"{prefix}_{CONF_USER_NAME}", "").strip()
                if not name:
                    continue
                users.append(
                    {
                        CONF_USER_NAME: name,
                        CONF_USER_MIN_WEIGHT: user_input[f"{prefix}_{CONF_USER_MIN_WEIGHT}"],
                        CONF_USER_MAX_WEIGHT: user_input[f"{prefix}_{CONF_USER_MAX_WEIGHT}"],
                        CONF_USER_HEIGHT: user_input[f"{prefix}_{CONF_USER_HEIGHT}"],
                        CONF_USER_AGE: user_input[f"{prefix}_{CONF_USER_AGE}"],
                        CONF_USER_SEX: user_input[f"{prefix}_{CONF_USER_SEX}"],
                        CONF_USER_ATHLETE: user_input[f"{prefix}_{CONF_USER_ATHLETE}"],
                    }
                )
            if not users:
                errors["base"] = "no_users"
            elif not any(u[CONF_USER_MAX_WEIGHT] > u[CONF_USER_MIN_WEIGHT] for u in users):
                errors["base"] = "invalid_range"
            else:
                return self.async_create_entry(
                    title=self._name or self._address,
                    data={"address": self._address, CONF_DEBUG_LOGGING: False},
                    options={CONF_USERS: users},
                )

        fields: dict = {}
        for i in (1, 2, 3, 4):
            fields.update(_user_fields(f"user{i}", {}, i))
        return self.async_show_form(step_id="users", data_schema=vol.Schema(fields), errors=errors)
        return self.async_show_form(step_id="users", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> RenphoOptionsFlow:
        return RenphoOptionsFlow(config_entry)


class RenphoOptionsFlow(config_entries.OptionsFlow):
    """Options flow: edit users and debug logging."""

    def __init__(self, entry: config_entries.ConfigEntry) -> None:
        self.entry = entry

    async def async_step_init(self, user_input: dict | None = None) -> FlowResult:
        errors: dict = {}
        if user_input is not None:
            users = []
            for i in (1, 2, 3, 4):
                prefix = f"user{i}"
                name = user_input.get(f"{prefix}_{CONF_USER_NAME}", "").strip()
                if not name:
                    continue
                users.append(
                    {
                        CONF_USER_NAME: name,
                        CONF_USER_MIN_WEIGHT: user_input[f"{prefix}_{CONF_USER_MIN_WEIGHT}"],
                        CONF_USER_MAX_WEIGHT: user_input[f"{prefix}_{CONF_USER_MAX_WEIGHT}"],
                        CONF_USER_HEIGHT: user_input[f"{prefix}_{CONF_USER_HEIGHT}"],
                        CONF_USER_AGE: user_input[f"{prefix}_{CONF_USER_AGE}"],
                        CONF_USER_SEX: user_input[f"{prefix}_{CONF_USER_SEX}"],
                        CONF_USER_ATHLETE: user_input[f"{prefix}_{CONF_USER_ATHLETE}"],
                    }
                )
            if not users:
                errors["base"] = "no_users"
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_USERS: users,
                        CONF_DEBUG_LOGGING: user_input.get(CONF_DEBUG_LOGGING, False),
                        CONF_APP_COMPAT: user_input.get(CONF_APP_COMPAT, False),
                    },
                )

        existing = self.entry.options.get(CONF_USERS, [])
        fields: dict = {}
        for i in (1, 2, 3, 4):
            defaults = existing[i - 1] if i - 1 < len(existing) else {}
            fields.update(_user_fields(f"user{i}", defaults, i))
        fields[vol.Optional(CONF_APP_COMPAT, default=self.entry.options.get(CONF_APP_COMPAT, False))] = bool
        fields[vol.Optional(CONF_DEBUG_LOGGING, default=self.entry.options.get(CONF_DEBUG_LOGGING, False))] = bool
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields), errors=errors)
