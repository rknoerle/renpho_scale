"""Active GATT reader for Renpho / OKOK / Chipsea scales.

Some Renpho scales (for example the R-A031) do not broadcast measurements as
BLE advertisements - they only transfer data over a GATT connection using
Chipsea's UART service 0xFFF0 (notifications usually on 0xFFF1 or 0xFFF4).

Whenever the scale wakes up (detected via its standby beacon in the BLE
advertisements) this module opens a short-lived connection, subscribes to
all notify characteristics and processes the incoming frames.

The exact frame layout differs between firmware variants.  Known OKOK /
Chipsea frame classes observed in the wild:

* 0xCA-framed packets (newer Chipsea-BLE firmware)
* marker 0x10: live (unsettled) weight frame
* marker 0x11: final / stabilized measurement frame (weight or full body
  composition, big endian values in newer 8-electrode scales)

This module therefore logs every raw frame when debug logging is enabled so
the layout can be calibrated for a concrete device.
"""

from __future__ import annotations

import asyncio
import logging
import struct

from homeassistant.components.bluetooth import async_ble_device_from_address

_LOGGER = logging.getLogger(__name__)

CHIPSEA_SERVICE_UUID = "0000fff0-0000-1000-8000-00805f9b34fb"

# How long to stay connected and listen after the scale woke up.
LISTEN_SECONDS = 60
# Cooldown between two GATT connection attempts.
COOLDOWN_SECONDS = 60


def _extract_weight(frame: list[int]) -> float | None:
    """Best-effort weight extraction from an OKOK/Chipsea frame.

    Tries the known candidate positions/formats and returns the first
    plausible human weight.  Returns None when no candidate is plausible.
    """
    candidates: list[tuple[str, float]] = []

    # classic OKOK: 16-bit little endian at offsets (7, 8) / (9, 10), /100
    for off in (7, 8, 9, 10):
        if off + 1 < len(frame):
            raw = frame[off] | (frame[off + 1] << 8)
            if raw:
                candidates.append((f"le16@{off}/100", raw / 100.0))
    # newer 8-electrode scales: big endian, 4 bytes at offset 1, /100
    if len(frame) >= 5:
        raw = (frame[1] << 24) | (frame[2] << 16) | (frame[3] << 8) | frame[4]
        if raw:
            candidates.append(("be32@1/100", raw / 100.0))
    # some variants: 16-bit at offsets (1, 2) or (2, 3), /10 or /100
    for off in (1, 2, 3):
        if off + 1 < len(frame):
            raw = frame[off] | (frame[off + 1] << 8)
            if raw:
                candidates.append((f"le16@{off}/10", raw / 10.0))
            raw_be = (frame[off] << 8) | frame[off + 1]
            if raw_be:
                candidates.append((f"be16@{off}/100", raw_be / 100.0))

    for label, weight in candidates:
        if 10.0 <= weight <= 300.0:
            return weight
    return None


def parse_frame(frame: list[int]) -> dict | None:
    """Parse a single OKOK/Chipsea notification frame.

    Returns a dict with weight_kg, stabilized and (best effort) impedance,
    or None if the frame does not carry a measurement.
    """
    if not frame:
        return None
    marker = frame[0]

    if marker == 0xCA:
        # Chipsea-BLE framed packet: class byte follows the 0xCA marker.
        # Layout varies; log-only for now (handled by caller logging).
        return None

    if marker in (0x10, 0x11):
        weight = _extract_weight(frame)
        if weight is None:
            return None
        # impedance: some firmwares carry a resistance byte at offset 7-9
        impedance = None
        for off in (7, 8, 9, 10, 11):
            if off < len(frame) and 0 < frame[off] <= 1000 and frame[off] not in (0x0A,):
                impedance = frame[off]
                break
        return {
            "weight_kg": round(weight, 2),
            "stabilized": marker == 0x11,
            "realtime": marker == 0x10,
            "impedance": impedance,
        }

    return None


async def gatt_session(hass, runtime, entry, debug, process_measurement) -> None:
    """Connect to the scale and listen for measurement frames."""
    address = runtime.address
    runtime.gatt_busy = True
    try:
        device = async_ble_device_from_address(hass, address, True)
        if device is None:
            _LOGGER.warning(
                "[renpho_scale] No connectable BLE device known for %s - "
                "cannot start GATT session. Is the scale in range?",
                address,
            )
            return

        _LOGGER.info("[renpho_scale] GATT: connecting to %s", address)
        try:
            # local import: bleak ships with Home Assistant
            from bleak import BleakClient
        except ImportError:  # pragma: no cover
            _LOGGER.error("[renpho_scale] bleak not available")
            return

        def _on_notification(*args) -> None:
            data = args[-1]
            char = args[0] if args else "?"
            frame = list(data)
            _LOGGER.info(
                "[renpho_scale] GATT frame from %s: %s",
                getattr(char, "uuid", char),
                frame,
            )
            parsed = parse_frame(frame)
            if debug and parsed:
                _LOGGER.info(
                    "[renpho_scale] GATT parsed: weight=%.2f kg stabilized=%s impedance=%s",
                    parsed["weight_kg"], parsed["stabilized"], parsed["impedance"],
                )
            if parsed and parsed["stabilized"]:
                process_measurement(
                    parsed["weight_kg"], parsed.get("impedance")
                )

        try:
            async with BleakClient(device, timeout=20.0) as client:
                _LOGGER.info("[renpho_scale] GATT: connected to %s", address)
                notified = 0
                for service in client.services:
                    if debug:
                        _LOGGER.info(
                            "[renpho_scale] GATT service %s",
                            service.uuid,
                        )
                    for char in service.characteristics:
                        props = char.properties
                        if "notify" in props or "indicate" in props:
                            await client.start_notify(char, _on_notification)
                            notified += 1
                            if debug:
                                _LOGGER.info(
                                    "[renpho_scale] GATT subscribed to %s (%s)",
                                    char.uuid, props,
                                )
                if notified == 0:
                    _LOGGER.warning(
                        "[renpho_scale] GATT: no notify characteristics found on %s",
                        address,
                    )
                await asyncio.sleep(LISTEN_SECONDS)
                _LOGGER.info("[renpho_scale] GATT: closing connection to %s", address)
        except TimeoutError:
            _LOGGER.warning(
                "[renpho_scale] GATT: connection to %s timed out", address
            )
        except Exception as err:  # noqa: BLE001 - log any BT stack error
            _LOGGER.warning("[renpho_scale] GATT session error: %s", err)
    finally:
        runtime.gatt_busy = False
        runtime.last_gatt = asyncio.get_running_loop().time()