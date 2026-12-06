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

The library brings its own BLE scanner by default, which on a Home
Assistant host does not reliably see the scale's short advertisement
bursts next to Home Assistant's own scanner.  We therefore hand it
Home Assistant's already-running scanner (``async_get_scanner``) so it
sees every advertisement immediately.
"""

from __future__ import annotations

import asyncio
import logging

from homeassistant.components.bluetooth import async_get_scanner

_LOGGER = logging.getLogger(__name__)

# How long to stay connected and listen after the scale woke up.
LISTEN_SECONDS = 120
# Cooldown between two GATT session attempts.
COOLDOWN_SECONDS = 60
# Connection retries per advertisement (the scale only advertises
# connectable for a few seconds after waking; the first attempt
# regularly fails while the BLE stack settles).
MAX_CONNECT_ATTEMPTS = 6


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

        # Reuse Home Assistant's running BLE scanner instead of the
        # library's own one: it already sees the scale's advertisements.
        try:
            scanner = async_get_scanner(hass)
        except Exception:  # noqa: BLE001 - fall back to the built-in scanner
            _LOGGER.warning(
                "[renpho_scale] Could not get Home Assistant BLE scanner, "
                "falling back to the library's own scanner"
            )
            scanner = None

        _LOGGER.info(
            "[renpho_scale] GATT: starting library session for %s (scanner=%s)",
            address, "home_assistant" if scanner is not None else "library",
        )
        scale = Renpho55AAScale(
            address,
            _on_measurement,
            bleak_scanner_backend=scanner,
            max_connect_attempts=MAX_CONNECT_ATTEMPTS,
            logger=_LOGGER,
        )
        try:
            await scale.async_start()
            _LOGGER.info("[renpho_scale] GATT: session running for %s", address)
            await asyncio.sleep(LISTEN_SECONDS)
        finally:
            await scale.async_stop()
            if debug:
                _LOGGER.info(
                    "[renpho_scale] GATT diagnostics: %s", scale.diagnostic_info
                )
        _LOGGER.info("[renpho_scale] GATT: session ended for %s", address)
    except Exception as err:  # noqa: BLE001 - log any BT stack error
        _LOGGER.warning("[renpho_scale] GATT session error: %s", err, exc_info=debug)
    finally:
        runtime.gatt_busy = False
        runtime.last_gatt = asyncio.get_running_loop().time()
