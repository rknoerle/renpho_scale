"""Support for Renpho / OKOK / Chipsea Bluetooth smart scales."""

from __future__ import annotations

import asyncio
import importlib

from dataclasses import dataclass, field
import logging

from homeassistant.components.bluetooth import (
    BluetoothScanningMode,
    async_register_callback,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import dispatcher_send

from . import gatt, user_matching
from .body_metrics import UserProfile, compute_metrics
from .const import (
    ATTR_UNASSIGNED,
    CONF_USERS,
    CSB_SERVICE_DATA_UUID,
    DOMAIN,
    SIGNAL_MEASUREMENT,
)
from .decoder import decode_csb, looks_like_chipsea_csb

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[str] = ["sensor"]

# Chipsea Technologies manufacturer id (seen in standby beacon)
CHIPSEA_MANUFACTURER_ID = 6672


@dataclass
class RuntimeData:
    """Runtime storage for a config entry."""

    address: str
    users: list[dict] = field(default_factory=list)
    last_measurement: dict = field(default_factory=dict)  # user -> metrics dict
    unassigned: dict | None = None
    gatt_busy: bool = False
    last_gatt: float = 0.0


def is_renpho_name(name: str | None) -> bool:
    """Check whether a BLE local name looks like a Renpho/OEM scale."""
    from .const import RENPHO_NAME_PREFIXES

    if not name:
        return False
    lower = name.lower()
    return any(lower.startswith(prefix) for prefix in RENPHO_NAME_PREFIXES)


def process_measurement(
    hass: HomeAssistant,
    entry: ConfigEntry,
    runtime: RuntimeData,
    weight_kg: float,
    impedance: int | None = None,
) -> None:
    """Assign a finished measurement to a user and update the sensors."""
    user_name = user_matching.match_user(weight_kg, runtime.users)
    if user_name is None or user_name == ATTR_UNASSIGNED:
        runtime.unassigned = {"weight_kg": weight_kg, "impedance": impedance}
        _LOGGER.info(
            "[renpho_scale] Unassigned measurement: %.2f kg (no matching user)",
            weight_kg,
        )
    else:
        user_matching.remember_weight(user_name, weight_kg)
        profile_dict = next(
            (u for u in runtime.users if u.get("name") == user_name), {}
        )
        profile = UserProfile(
            name=user_name,
            height_cm=float(profile_dict.get("height", 170)),
            age=int(profile_dict.get("age", 30)),
            sex=profile_dict.get("sex", "male"),
            athlete=bool(profile_dict.get("athlete", False)),
        )
        metrics = compute_metrics(weight_kg, profile, impedance)
        runtime.last_measurement[user_name] = {
            "weight_kg": weight_kg,
            "impedance": impedance,
            **{k: v for k, v in vars(metrics).items()},
        }
        runtime.unassigned = None
        _LOGGER.info(
            "[renpho_scale] Measurement for %s: %.2f kg", user_name, weight_kg
        )

    dispatcher_send(hass, f"{SIGNAL_MEASUREMENT}_{entry.entry_id}")


async def _async_update_options_listener(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Reload the entry when its options change.

    Users, the debug flag and the app-compat switch are read once when
    the entry is set up, so the entry is reloaded whenever the user
    saves the options flow.
    """
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a Renpho scale from a config entry."""
    runtime = RuntimeData(address=entry.unique_id or "")
    runtime.users = entry.options.get(CONF_USERS, entry.data.get(CONF_USERS, []))
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = runtime
    # Pre-import platform modules in the executor to avoid blocking I/O
    # (import_module) inside the event loop on Python 3.14 / HA 2026.x.
    await asyncio.gather(
        *(
            hass.async_add_executor_job(
                importlib.import_module,
                f"custom_components.{DOMAIN}.{platform}",
            )
            for platform in PLATFORMS
        )
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    debug = entry.options.get("debug_logging", entry.data.get("debug_logging", False))
    _LOGGER.info(
        "[renpho_scale] Listening for advertisements from %s (debug=%s)",
        runtime.address,
        debug,
    )

    @callback
    def _handle_discovery(service_info, *_args):
        name = service_info.name or service_info.local_name or ""
        address = service_info.address
        if address.upper() != runtime.address.upper():
            return

        if debug:
            _LOGGER.info(
                "[renpho_scale] Advertisement from %s: service_data=%s manufacturer_data=%s rssi=%s",
                name,
                {uuid: list(data) for uuid, data in service_info.service_data.items()},
                {cid: list(data) for cid, data in service_info.manufacturer_data.items()},
                service_info.advertisement.rssi if service_info.advertisement else None,
            )

        # The scale is awake: start a GATT session to receive the actual
        # measurement (most Renpho scales only send data via GATT, not
        # broadcast).  Respect the cooldown and skip while busy.
        now = asyncio.get_running_loop().time()
        if not runtime.gatt_busy and now - runtime.last_gatt > gatt.COOLDOWN_SECONDS:
            runtime.last_gatt = now
            # wrapper: gatt.py calls the callback with (weight, impedance)
            def _process_measurement(weight_kg: float, impedance=None) -> None:
                process_measurement(hass, entry, runtime, weight_kg, impedance)

            hass.async_create_task(
                gatt.gatt_session(hass, runtime, entry, debug, _process_measurement)
            )

        # also try the passive CSB broadcast (some scales do send it)
        payload = None
        for uuid, data in service_info.service_data.items():
            if uuid == CSB_SERVICE_DATA_UUID or uuid.endswith("-0000f00d-"):
                payload = data
                break
        if payload is None and service_info.manufacturer_data:
            # some firmware variants broadcast the same CSB packet as
            # manufacturer data instead of service data
            for data in service_info.manufacturer_data.values():
                if looks_like_chipsea_csb(data):
                    payload = data
                    break

        if payload is None:
            return

        if debug:
            _LOGGER.debug(
                "[renpho_scale] %s (%s) raw CSB packet: %s",
                name, address, list(payload),
            )

        measurement = decode_csb(payload)
        if measurement is None:
            return
        if debug:
            _LOGGER.debug(
                "[renpho_scale] decoded: weight=%.2f kg stabilized=%s realtime=%s impedance=%s",
                measurement.weight_kg, measurement.stabilized,
                measurement.realtime, measurement.impedance,
            )

        if not measurement.stabilized:
            return  # only accept finished measurements

        process_measurement(
            hass, entry, runtime, measurement.weight_kg, measurement.impedance
        )

    cancel = async_register_callback(
        hass,
        _handle_discovery,
        {"address": runtime.address},
        BluetoothScanningMode.PASSIVE,
    )
    entry.async_on_unload(cancel)

    # Options changes (users, debug logging, app compatibility) must
    # take effect without a restart: reload the entry when the user
    # saves the options flow.
    entry.async_on_unload(
        entry.add_update_listener(_async_update_options_listener)
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok