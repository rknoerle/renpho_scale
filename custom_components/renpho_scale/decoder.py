"""Decoder for Chipsea/OKOK "CSB" broadcast packets used by Renpho scales.

Renpho body-fat scales (R-A031, R-A032, ES-32MD, ES-CS20M, Elis, ...)
are built on Chipsea chipsets and the OKOK/Chipsea firmware stack.  While a
weigh-in is in progress the scale continuously broadcasts the current
measurement as BLE *service data* on UUID 0xF00D (and some variants expose it
as manufacturer data).  This passive broadcast is what we decode - no
connection to the scale is required.

Packet layout (13 bytes, LSB first), as used by openScale's ChipseaSupport
and the OKOK broadcast protocol:

    byte 0  control flags
              0x80  measurement is stabilized (weight removed from scale
                     after a finished measurement in some firmwares)
              0x40  weight is stable / measurement finished
              0x20  real-time measurement (0 = historical replay)
              0x08  unit is pounds (otherwise kg)
              0x04  unit is Chinese jin (0.5 kg)
              0x02  impedance data present
    byte 1  year    - 2000
    byte 2  month (1-12)
    byte 3  day (1-31)
    byte 4  hours
    byte 5  minutes
    byte 6  seconds
    byte 7  resistance byte (used to compute impedance, 0 if no measurement)
    byte 8  impedance LSB (raw, 0 if not present)
    byte 9  impedance MSB
    byte 10 weight LSB (raw)
    byte 11 weight MSB
    byte 12 checksum / unknown

Raw weight is divided by 100 for kg and by 10 for lbs.

Note: some firmware variants slightly deviate from this layout.  The
integration therefore logs raw packets when debug logging is enabled so the
decoder can be calibrated from real captures.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging

_LOGGER = logging.getLogger(__name__)

FLAG_STABILIZED = 0x40
FLAG_REALTIME = 0x20
FLAG_LBS = 0x08
FLAG_JIN = 0x04
FLAG_IMPEDANCE = 0x02


@dataclass
class ScaleMeasurement:
    """A decoded measurement from a Chipsea/OKOK broadcast packet."""

    weight_kg: float
    stabilized: bool
    realtime: bool
    impedance: int | None = None
    measured_at: tuple[int, int, int, int, int, int] | None = None


def _as_ints(data: bytes) -> list[int]:
    return list(data)


def decode_csb(data: bytes) -> ScaleMeasurement | None:
    """Decode a Chipsea CSB service-data packet.

    Returns None if the packet does not look like a valid measurement.
    """
    if data is None or len(data) < 13:
        return None
    b = _as_ints(data)
    control = b[0]

    raw_weight = (b[11] << 8) | b[10]
    if raw_weight == 0:
        return None

    if control & FLAG_LBS:
        weight = raw_weight / 10.0
        weight = weight * 0.45359237  # lbs -> kg
    elif control & FLAG_JIN:
        weight = raw_weight / 10.0 * 0.5
    else:
        weight = raw_weight / 100.0

    # sanity checks - a human weighs between 10 and 300 kg
    if not 10.0 <= weight <= 300.0:
        _LOGGER.debug("Discarding implausible weight %.2f kg (raw=%s)", weight, raw_weight)
        return None

    impedance = None
    if control & FLAG_IMPEDANCE:
        raw_imp = (b[9] << 8) | b[8]
        if 0 < raw_imp <= 1000:
            impedance = raw_imp

    measured_at = (2000 + b[1], b[2], b[3], b[4], b[5], b[6])

    return ScaleMeasurement(
        weight_kg=round(weight, 2),
        stabilized=bool(control & FLAG_STABILIZED),
        realtime=bool(control & FLAG_REALTIME),
        impedance=impedance,
        measured_at=measured_at,
    )


def looks_like_chipsea_csb(data: bytes) -> bool:
    """Heuristic check whether raw service data looks like a CSB packet."""
    if data is None or len(data) < 13:
        return False
    b = _as_ints(data)
    control = b[0]
    # plausible month/day/hour range in the datetime block
    return (
        1 <= b[2] <= 12
        and 1 <= b[3] <= 31
        and b[4] <= 23
        and b[5] <= 59
        and b[6] <= 59
        and control != 0
    )
