"""ISO 3779 VIN assembly, including the check digit at position 9.

Synthetic vehicles still need *plausible* VINs: the gateway treats the VIN as the only
identifier (CLAUDE.md §13), so the generator produces 17-character identifiers with the real
World Manufacturer Identifier of each make and a check digit that the standard algorithm
computes and validates. A random 17-character string would fail every downstream VIN check.

Layout::

    1 2 3   4..8    9      10        11     12..17
    WMI     VDS     check  model yr  plant  serial

    from simulator.vin import build_vin, is_valid_vin

    vin = build_vin("5YJ", "3EA1S", 2023, "F", serial=1)
    assert is_valid_vin(vin)
"""

from __future__ import annotations

__all__ = [
    "MODEL_VIN_PREFIX",
    "MODEL_YEAR_CODES",
    "TRANSLITERATION",
    "VIN_LENGTH",
    "WEIGHTS",
    "build_vin",
    "check_digit",
    "is_valid_vin",
    "vin_prefix",
]

VIN_LENGTH = 17

TRANSLITERATION: dict[str, int] = {
    "0": 0,
    "1": 1,
    "2": 2,
    "3": 3,
    "4": 4,
    "5": 5,
    "6": 6,
    "7": 7,
    "8": 8,
    "9": 9,
    "A": 1,
    "B": 2,
    "C": 3,
    "D": 4,
    "E": 5,
    "F": 6,
    "G": 7,
    "H": 8,
    "J": 1,
    "K": 2,
    "L": 3,
    "M": 4,
    "N": 5,
    "P": 7,
    "R": 9,
    "S": 2,
    "T": 3,
    "U": 4,
    "V": 5,
    "W": 6,
    "X": 7,
    "Y": 8,
    "Z": 9,
}

WEIGHTS: tuple[int, ...] = (8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2)

MODEL_YEAR_CODES: dict[int, str] = {
    2010: "A",
    2011: "B",
    2012: "C",
    2013: "D",
    2014: "E",
    2015: "F",
    2016: "G",
    2017: "H",
    2018: "J",
    2019: "K",
    2020: "L",
    2021: "M",
    2022: "N",
    2023: "P",
    2024: "R",
    2025: "S",
    2026: "T",
    2027: "V",
    2028: "W",
    2029: "X",
    2030: "Y",
    2031: "1",
    2032: "2",
    2033: "3",
    2034: "4",
    2035: "5",
}

# (WMI, 5-character VDS, plant code) per catalogue row. The WMI is the real prefix for the make
# (Tesla 5YJ, Chevrolet 1G1, Hyundai KM8, Kia KND, Ford 3FM/1FT, Volkswagen WVG, Nissan 1N4,
# BMW WBA, Polestar LPS); the VDS and plant are free-form synthetic codes in the legal alphabet.
MODEL_VIN_PREFIX: dict[str, tuple[str, str, str]] = {
    "tesla-model-3": ("5YJ", "3EA1S", "F"),
    "tesla-model-y": ("5YJ", "7EA1S", "F"),
    "chevrolet-bolt-ev": ("1G1", "FY6S1", "B"),
    "nissan-leaf": ("1N4", "AZ2CP", "S"),
    "hyundai-ioniq-5": ("KM8", "KR8A1", "U"),
    "kia-ev6": ("KND", "C3B1A", "K"),
    "ford-mustang-mach-e": ("3FM", "K1R5A", "M"),
    "volkswagen-id-4": ("WVG", "F1E1A", "D"),
    "ford-f-150-lightning": ("1FT", "6W1A1", "D"),
    "bmw-i4": ("WBA", "31A00", "M"),
    "hyundai-kona-electric": ("KM8", "K3A1A", "U"),
    "polestar-2": ("LPS", "VS1A1", "C"),
}


def vin_prefix(ev_model_id: str) -> tuple[str, str, str]:
    """Return ``(wmi, vds, plant)`` for a catalogue id, or raise for an unmapped model."""
    try:
        return MODEL_VIN_PREFIX[ev_model_id]
    except KeyError as exc:
        raise KeyError(
            f"no WMI/VDS/plant for {ev_model_id!r} — add it to simulator.vin.MODEL_VIN_PREFIX"
        ) from exc


def check_digit(vin: str) -> str:
    """Compute the ISO 3779 check character for a 17-character VIN.

    Position 9 carries weight 0, so passing a VIN that already holds any check character
    returns the correct one.
    """
    text = vin.upper()
    if len(text) != VIN_LENGTH:
        raise ValueError(f"a VIN is {VIN_LENGTH} characters, got {len(text)}: {vin!r}")

    total = 0
    for character, weight in zip(text, WEIGHTS, strict=True):
        try:
            total += TRANSLITERATION[character] * weight
        except KeyError as exc:
            raise ValueError(f"{character!r} is not a valid VIN character: {vin!r}") from exc

    remainder = total % 11
    return "X" if remainder == 10 else str(remainder)


def is_valid_vin(vin: str) -> bool:
    """True when ``vin`` is 17 legal characters and its position-9 check digit is correct."""
    if len(vin) != VIN_LENGTH:
        return False
    if any(character not in TRANSLITERATION for character in vin.upper()):
        return False
    return check_digit(vin) == vin[8].upper()


def build_vin(wmi: str, vds: str, model_year: int, plant: str, serial: int) -> str:
    """Assemble a VIN from its parts and fill in the check digit."""
    if len(wmi) != 3:
        raise ValueError(f"WMI must be 3 characters, got {wmi!r}")
    if len(vds) != 5:
        raise ValueError(f"VDS must be 5 characters, got {vds!r}")
    if len(plant) != 1:
        raise ValueError(f"plant code must be 1 character, got {plant!r}")
    if not 1 <= serial <= 999_999:
        raise ValueError(f"serial must be 1..999999, got {serial}")
    try:
        year_code = MODEL_YEAR_CODES[model_year]
    except KeyError as exc:
        raise ValueError(f"no ISO model-year code for {model_year}") from exc

    body = f"{wmi}{vds}".upper()
    tail = f"{year_code}{plant}{serial:06d}".upper()
    unfilled = f"{body}0{tail}"
    return f"{body}{check_digit(unfilled)}{tail}"
