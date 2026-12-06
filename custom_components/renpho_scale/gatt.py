"""Active GATT reader for Renpho / OKOK / Chipsea scales.

Some Renpho scales (for example the R-A031) do not broadcast measurements as
BLE advertisements - they only transfer data over a GATT connection using
Chipsea's UART service 0xFFF0 (notifications usually on 0xFFF1 or 0xFFF4).

Whenever the scale wakes up (detected via its standby beacon in the BLE
advertisements) this module opens a short-lived connection, subscribes to
all notify characteristics and processes the incoming frames.

Renpho scales often only advertise as *connectable* a few seconds after
waking up, therefore the connection is retried several times.

Known OKOK / Chipsea frame classes observed in the wild:

* 0xCA-framed packets (newer Chipsea-BLE firmware)
* marker 0x10: live (unsettled) weight frame
* marker 0x11: final / stabilized measurement frame
"""

from __future__ import annotations

import asyncio
import logging

from homeassistant.components.bluetooth import async_ble_device_from_address

_LOGGER = logging.getLogger(__name__)

# How long to stay connected and listen after the scale woke up.
LISTEN_SECONDS = 60
# Cooldown between two GATT session attempts.
COOLDOWN_SECONDS = 60
# Connection retries (the scale needs a moment to advertise connectable).
CONNECT_RETRIES = 6
CONNECT_RETRY_DELAY = 5.0


def _extract_weight(frame: list[int]) -> float | None:
    """Best-effort weight extraction from an OKOK/Chipsea frame.

    Tries the known candidate positions/formats and returns the first
    plausible human weight.  Returns None when no candidate is plausible.
    """
    candidates: list[float] = []

    # classic OKOK: 16-bit little endian, /100
    for off in (7, 8, 9, 10):
        if off + 1 < len(frame):
            raw = frame[off] | (frame[off + 1] << 8)
            if raw:
                candidates.append(raw / 100.0)
    # newer 8-electrode scales: big endian, 4 bytes at offset 1, /100
    if len(frame) >= 5:
        raw = (frame[1] << 24) | (frame[2] << 16) | (frame[3] << 8) | frame[4]
        if raw:
            candidates.append(raw / 100.0)
    # some variants: 16-bit at offsets 1-3, /10 or /100
    for off in (1, 2, 3):
        if off + 1 < len(frame):
            raw = frame[off] | (frame[off + 1] << 8)
            if raw:
                candidates.append(raw / 10.0)
            raw_be = (frame[off] << 8) | frame[off + 1]
            if raw_be:
                candidates.append(raw_be / 100.0)

    for weight in candidates:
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
        # Layout varies; raw frame is logged by the notification handler.
        return None

    if marker in (0x10, 0x11):
        weight = _extract_weight(frame)
        if weight is None:
            return None
        # impedance: some firmwares carry a resistance byte mid-frame
        impedance = None
        for off in (7, 8, 9, 10, 11):
            if off < len(frame) and 0 < frame[off] <= 1000 and frame[off] != 0x0A:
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

        for attempt in range(1, CONNECT_RETRIES + 1):
            device = async_ble_device_from_address(hass, address, True)
            _LOGGER.info(
                "[renpho_scale] GATT: connecting to %s (attempt %s/%s)",
                address, attempt, CONNECT_RETRIES,
            )
            try:
                if device is None:
                    raise ValueError("no connectable device in bluetooth history yet")
                async with BleakClient(device, timeout=15.0) as client:
                    _LOGGER.info("[renpho_scale] GATT: connected to %s", address)
                    notified = 0
                    for service in client.services:
                        if debug:
                            _LOGGER.info(
                                "[renpho_scale] GATT service %s", service.uuid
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
                    _LOGGER.info(
                        "[renpho_scale] GATT: closing connection to %s", address
                    )
                return
            except Exception as err:  # noqa: BLE001 - log any BT stack error
                _LOGGER.info(
                    "[renpho_scale] GATT: attempt %s/%s failed: %s",
                    attempt, CONNECT_RETRIES, err,
                )
                if attempt < CONNECT_RETRIES:
                    await asyncio.sleep(CONNECT_RETRY_DELAY)

        _LOGGER.warning(
            "[renpho_scale] GATT: could not connect to %s after %s attempts",
            address, CONNECT_RETRIES,
        )
    finally:
        runtime.gatt_busy = False
        runtime.last_gatt = asyncio.get_running_loop().time()