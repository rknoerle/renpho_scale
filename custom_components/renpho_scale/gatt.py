"""Active GATT reader for Renpho / OKOK / Chipsea scales.

Some Renpho scales (for example the R-A031) do not broadcast measurements as
BLE advertisements - they only transfer data over a GATT connection.

Protocol (confirmed on a Renpho R-A031):

* Notification characteristic: 0x2a10 (service 0x1a10)
* Frame format:  [0x55, 0xAA, cmd, len_hi, len_lo, payload..., checksum]
  where checksum = (sum of all previous bytes) & 0xFF
* Observed commands:
  - 0x11: status / report frame (payload not fully decoded yet)
  - 0x14: realtime weight, streamed ~5x per second while someone stands
    on the scale; weight = big endian payload[3:5] / 100 (kg)
  - 0x15: final body-composition frame (expected after a full weigh-in)

Finalization: the last realtime weight is accepted as the measurement once
the realtime stream has been silent for a few seconds (user left the scale)
or when a final 0x15 frame arrives.
"""

from __future__ import annotations

import asyncio
import logging

from homeassistant.components.bluetooth import async_ble_device_from_address

_LOGGER = logging.getLogger(__name__)

# How long to stay connected and listen after the scale woke up.
LISTEN_SECONDS = 90
# Cooldown between two GATT session attempts.
COOLDOWN_SECONDS = 60
# Connection retries (the scale needs a moment to advertise connectable).
CONNECT_RETRIES = 6
CONNECT_RETRY_DELAY = 5.0
# Silence on the realtime stream after which we accept the last value.
REALTIME_SILENCE_SECONDS = 8.0

CMD_STATUS = 0x11
CMD_REALTIME_WEIGHT = 0x14
CMD_FINAL_BODY = 0x15


def parse_55aa(frame: list[int]) -> dict | None:
    """Parse a 0x55AA-framed OKOK/Chipsea notification frame.

    Returns a dict with cmd, payload and checksum_ok, or None if the frame
    does not carry the expected header.
    """
    if len(frame) < 6 or frame[0] != 0x55 or frame[1] != 0xAA:
        return None
    cmd = frame[2]
    length = (frame[3] << 8) | frame[4]
    # payload is everything between header block and checksum
    payload = frame[5:-1]
    checksum = frame[-1]
    expected = sum(frame[:-1]) & 0xFF
    checksum_ok = checksum == expected
    if not checksum_ok:
        _LOGGER.debug(
            "[renpho_scale] GATT checksum mismatch: got %s expected %s (cmd=0x%02x)",
            checksum, expected, cmd,
        )
    return {"cmd": cmd, "payload": payload, "checksum_ok": checksum_ok, "length": length}


def extract_weight(payload: list[int]) -> float | None:
    """Extract the weight from an OKOK realtime/final payload (kg)."""
    if len(payload) < 5:
        return None
    raw = (payload[3] << 8) | payload[4]
    if raw == 0:
        return None
    weight = raw / 100.0
    if 10.0 <= weight <= 300.0:
        return weight
    return None


async def gatt_session(hass, runtime, entry, debug, process_measurement) -> None:
    """Connect to the scale and listen for measurement frames."""
    address = runtime.address
    runtime.gatt_busy = True

    state: dict = {
        "last_realtime": None,   # (weight, monotonic_time)
        "finalized": False,
        "final_weight": None,
    }

    def finalize(weight: float, impedance: int | None = None) -> None:
        if state["finalized"] or weight is None:
            return
        state["finalized"] = True
        state["final_weight"] = weight
        _LOGGER.info(
            "[renpho_scale] GATT: final measurement %.2f kg (impedance=%s)",
            weight, impedance,
        )
        process_measurement(weight, impedance)

    def _on_notification(*args) -> None:
        data = args[-1]
        char = args[0] if args else "?"
        frame = list(data)
        parsed = parse_55aa(frame)
        if parsed is None:
            _LOGGER.info(
                "[renpho_scale] GATT frame from %s (raw, no 0x55AA header): %s",
                getattr(char, "uuid", char), frame,
            )
            return

        cmd = parsed["cmd"]
        payload = parsed["payload"]
        _LOGGER.info(
            "[renpho_scale] GATT frame cmd=0x%02x payload=%s checksum_ok=%s",
            cmd, payload, parsed["checksum_ok"],
        )
        if not parsed["checksum_ok"]:
            return

        if cmd == CMD_REALTIME_WEIGHT:
            weight = extract_weight(payload)
            if weight is not None:
                _LOGGER.info(
                    "[renpho_scale] GATT realtime weight: %.2f kg", weight
                )
                state["last_realtime"] = (weight, asyncio.get_running_loop().time())
        elif cmd == CMD_FINAL_BODY:
            weight = extract_weight(payload)
            if weight is not None:
                # impedance / body fields: position still to be calibrated
                impedance = None
                finalize(weight, impedance)
        elif cmd == CMD_STATUS:
            _LOGGER.info(
                "[renpho_scale] GATT status frame payload=%s (not decoded yet)",
                payload,
            )

    try:
        try:
            from bleak import BleakClient
        except ImportError:  # pragma: no cover
            _LOGGER.error("[renpho_scale] bleak not available")
            return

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
                    # listen and finalize when the realtime stream goes silent
                    deadline = asyncio.get_running_loop().time() + LISTEN_SECONDS
                    while asyncio.get_running_loop().time() < deadline:
                        await asyncio.sleep(1.0)
                        last = state["last_realtime"]
                        if (
                            not state["finalized"]
                            and last is not None
                            and asyncio.get_running_loop().time() - last[1]
                            > REALTIME_SILENCE_SECONDS
                        ):
                            finalize(last[0])
                            # keep listening a bit for potential final frames
                            deadline = min(
                                deadline,
                                asyncio.get_running_loop().time() + 30.0,
                            )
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