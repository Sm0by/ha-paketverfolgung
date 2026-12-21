"""Einrichtung, Optionen und der Dialog „Paket hinzufügen“."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .carriers import FETCHERS, is_valid_number, normalize_number
from .const import (
    CARRIER_AUTO,
    CONF_CARRIER,
    CONF_INTERVAL,
    CONF_KEEP_DAYS,
    CONF_NUMBER,
    CONF_POSTCODE,
    DEFAULT_INTERVAL,
    DEFAULT_KEEP_DAYS,
    DOMAIN,
    MAX_INTERVAL,
    MAX_KEEP_DAYS,
    MIN_INTERVAL,
    SUBENTRY_PARCEL,
)
from .coordinator import default_name, find_parcel

_CARRIER_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[CARRIER_AUTO, *FETCHERS],
        translation_key="carrier",
        mode=SelectSelectorMode.DROPDOWN,
    )
)


def _number(minimum: int, maximum: int, unit: str) -> vol.All:
    return vol.All(
        NumberSelector(
            NumberSelectorConfig(
                min=minimum,
                max=maximum,
                step=1,
                unit_of_measurement=unit,
                mode=NumberSelectorMode.BOX,
            )
        ),
        vol.Coerce(int),
    )


_SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_POSTCODE): TextSelector(),
        vol.Required(CONF_INTERVAL, default=DEFAULT_INTERVAL): _number(
            MIN_INTERVAL, MAX_INTERVAL, "min"
        ),
        vol.Required(CONF_KEEP_DAYS, default=DEFAULT_KEEP_DAYS): _number(
            0, MAX_KEEP_DAYS, "d"
        ),
    }
)


def _check_settings(user_input: dict[str, Any]) -> dict[str, str]:
    postcode = user_input.get(CONF_POSTCODE, "").strip()
    user_input[CONF_POSTCODE] = postcode
    if postcode and not re.fullmatch(r"\d{5}", postcode):
        return {CONF_POSTCODE: "invalid_postcode"}
    return {}


class PaketConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtung der Integration."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PaketOptionsFlow:
        """Optionen."""
        return PaketOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Pakete sind Untereinträge."""
        return {SUBENTRY_PARCEL: ParcelFlow}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """PLZ und Intervalle abfragen."""
        errors: dict[str, str] = {}
        if user_input is not None and not (errors := _check_settings(user_input)):
            return self.async_create_entry(
                title="Paketverfolgung", data={}, options=user_input
            )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                _SETTINGS_SCHEMA, user_input
            ),
            errors=errors,
        )


class PaketOptionsFlow(OptionsFlow):
    """Einstellungen ändern."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Einziger Schritt."""
        errors: dict[str, str] = {}
        if user_input is not None and not (errors := _check_settings(user_input)):
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                _SETTINGS_SCHEMA, user_input or self.config_entry.options
            ),
            errors=errors,
        )


class ParcelFlow(ConfigSubentryFlow):
    """Paket hinzufügen oder umbenennen."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Neues Paket."""
        errors: dict[str, str] = {}
        if user_input is not None:
            number = normalize_number(user_input[CONF_NUMBER])
            if not is_valid_number(number):
                errors[CONF_NUMBER] = "invalid_number"
            elif find_parcel(self._get_entry(), number):
                errors[CONF_NUMBER] = "already_tracked"
            else:
                return self.async_create_entry(
                    title=user_input.get(CONF_NAME, "").strip() or default_name(number),
                    data={
                        CONF_NUMBER: number,
                        CONF_CARRIER: user_input[CONF_CARRIER],
                    },
                    unique_id=number,
                )
        schema = vol.Schema(
            {
                vol.Required(CONF_NUMBER): TextSelector(),
                vol.Optional(CONF_NAME): TextSelector(),
                vol.Required(CONF_CARRIER, default=CARRIER_AUTO): _CARRIER_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Name oder Paketdienst ändern."""
        subentry = self._get_reconfigure_subentry()
        if user_input is not None:
            return self.async_update_and_abort(
                self._get_entry(),
                subentry,
                title=user_input[CONF_NAME].strip()
                or default_name(subentry.data[CONF_NUMBER]),
                data_updates={CONF_CARRIER: user_input[CONF_CARRIER]},
            )
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): TextSelector(),
                vol.Required(CONF_CARRIER): _CARRIER_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                schema, {CONF_NAME: subentry.title, **subentry.data}
            ),
            description_placeholders={"number": subentry.data[CONF_NUMBER]},
        )
