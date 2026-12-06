"""Active GATT reader for Renpho 0x55aa scales.

Uses the community library ``renpho-escs20m`` (the same library that powers
the renpho_fitness_scale_ble integration) which implements the 0x55aa GATT
protocol used by Renpho R-A0xx / ES-CS20M-B1/B2 family scales:

* Vendor service 0x1A10, notification characteristic 0x2A10
* Frames: [0x55, 0xAA, cmd, len_hi, len_lo, payload..., checksum]
* The scale streams realtime weight (cmd 0x14) and emits a final frame
  with weight and bioimpedance (resistance in ohms) once the measurement
  completes.
* Basic-flavor scales (like the R-A031, model id 0x0033) need no profile
  write; body composition is computed off-scale from the impedance.
"""

from __future__ import annotations

import asyncio
import logging

from homeassistant.components.bluetooth import async_ble_device_from_address

_LOGGER = logging.getLogger(__name__)

# How long to stay connected and listen after the scale woke up.
LISTEN_SECONDS = 120
# Cooldown between two GATT session attempts.
COOLDOWN_SECONDS = 60


async def gatt_session(hass, runtime, entry, debug, process_measurement) -> None:
    """Connect to the scale via renpho-escs20m and listen for measurements."""
    address = runtime.address
    runtime.gatt_busy = True

    def _on_measurement(data) -> None:
        """Called once per completed measurement by the library."""
        measurements = data.measurements
        weight = measurements.get("weight")
        resistance = measurements.get("resistance_1")
        _LOGGER.info(
            "[renpho_scale] GATT measurement: weight=%s kg resistance=%s Ohm",
            weight, resistance,
        )
        if weight is not None:
            process_measurement(weight, resistance)

    try:
        try:
            from renpho_escs20m import Renpho55AAScale
        except ImportError:
            _LOGGER.error(
                "[renpho_scale] The library renpho-escs20m is not installed. "
                "Restart Home Assistant so the requirement from manifest.json "
                "gets installed."
            )
            return

        _LOGGER.info("[renpho_scale] GATT: starting library session for %s", address)
        scale = Renpho55AAScale(address, _on_measurement)
        try:
            await scale.async_start()
            _LOGGER.info("[renpho_scale] GATT: session running for %s", address)
            await asyncio.sleep(LISTEN_SECONDS)
        finally:
            await scale.async_stop()
        _LOGGER.info("[renpho_scale] GATT: session ended for %s", address)
    except Exception as err:  # noqa: BLE001 - log any BT stack error
        _LOGGER.warning("[renpho_scale] GATT session error: %s", err)
    finally:
        runtime.gatt_busy = False
        runtime.last_gatt = asyncio.get_running_loop().time()