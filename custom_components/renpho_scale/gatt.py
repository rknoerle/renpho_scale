"""Active GATT reader for Renpho 0x55aa scales.

Uses the community library ``renpho-escs20m`` (the same library that powers
the renpho-escs20m integration) which implements the 0x55aa GATT protocol
used by Renpho R-A0xx / ES-CS20M-B1/B2 family scales:

* Vendor service 0x1A10, notification characteristic 0x2A10
* Frames: [0x55, 0xAA, cmd, len_hi, len_lo, payload..., checksum]
* The scale streams realtime weight (cmd 0x14) and normally emits a final
  frame with weight and bioimpedance (resistance in ohms) once the
  measurement completes.
* Basic-flavor scales (like the R-A031, model id 0x0033) need no profile
  write; body composition is computed off-scale from the impedance.

The library brings its own BLE scanner by default, which on a Home
Assistant host does not reliably see the scale's short advertisement
bursts next to Home Assistant's own scanner.  We therefore hand it
Home Assistant's already-running scanner (``async_get_scanner``) so it
sees every advertisement immediately.

Fallback: some scales (observed on the R-A031, e.g. with the Renpho
app's zero-current mode enabled) switch off without ever sending the
final measurement frame.  In that case the last settled realtime weight
is recovered from the library's diagnostic trace and delivered without
impedance, so at least the weight sensor updates.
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
# Weights below this are considered noise (hand on scale etc.).
MIN_PLAUSIBLE_WEIGHT_KG = 10.0


def _last_settled_weight(scale) -> float | None:
    """Recover the last settled realtime weight from the library trace.

    Walks the diagnostic trace backwards and decodes the most recent
    cmd 0x14 (realtime weight) frame.  Frame layout:
    [0x55, 0xAA, 0x14, len_hi, len_lo, payload..., checksum] with the
    weight as big endian /100 kg at payload bytes 3-4.
    """
    try:
        trace = scale.diagnostic_info.get("trace") or []
    except Exception:  # noqa: BLE001 - diagnostics must never break a session
        return None
    for entry in reversed(trace):
        for field in ("last", "data"):
            hexdata = entry.get(field) if isinstance(entry, dict) else None
            if not hexdata or entry.get("dir") != "rx":
                continue
            try:
                raw = bytes.fromhex(hexdata)
            except ValueError:
                continue
            if len(raw) < 10 or raw[0:2] != b"\x55\xaa" or raw[2] != 0x14:
                continue
            weight = int.from_bytes(raw[8:10], "big") / 100
            if weight >= MIN_PLAUSIBLE_WEIGHT_KG:
                return weight
    return None


async def gatt_session(hass, runtime, entry, debug, process_measurement) -> None:
    """Connect to the scale via renpho-escs20m and listen for measurements."""
    address = runtime.address
    runtime.gatt_busy = True
    delivered = False

    def _on_measurement(data) -> None:
        """Called once per completed measurement by the library."""
        nonlocal delivered
        measurements = data.measurements
        weight = measurements.get("weight")
        resistance = measurements.get("resistance_1")
        _LOGGER.info(
            "[renpho_scale] GATT measurement: weight=%s kg resistance=%s Ohm",
            weight, resistance,
        )
        if weight is not None:
            delivered = True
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
            if not delivered:
                weight = _last_settled_weight(scale)
                if weight is not None:
                    _LOGGER.warning(
                        "[renpho_scale] GATT: no final frame from the scale, "
                        "delivering settled weight only: %s kg (no impedance - "
                        "if this recurs, check that zero-current/pregnancy mode "
                        "is disabled in the Renpho app and weigh barefoot)",
                        weight,
                    )
                    process_measurement(weight, None)
                else:
                    _LOGGER.info(
                        "[renpho_scale] GATT: session ended without a "
                        "measurement for %s", address
                    )
        _LOGGER.info("[renpho_scale] GATT: session ended for %s", address)
    except Exception as err:  # noqa: BLE001 - log any BT stack error
        _LOGGER.warning("[renpho_scale] GATT session error: %s", err, exc_info=debug)
    finally:
        runtime.gatt_busy = False
        runtime.last_gatt = asyncio.get_running_loop().time()
