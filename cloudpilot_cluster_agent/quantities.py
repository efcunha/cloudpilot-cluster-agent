"""Parsing of the Kubernetes quantities.

The API server answers CPU in millicores ("3900m"), in cores ("2") or in
nanocores ("1200000000n"), and memory in binary suffixes ("16383816Ki") or
in decimal ones ("1M"). The wire contract wants millicores and bytes, so
the conversion happens here.
"""

from __future__ import annotations

#: The binary suffixes of a memory quantity.
BINARY_SUFFIXES: dict[str, int] = {
    "Ki": 1024,
    "Mi": 1024**2,
    "Gi": 1024**3,
    "Ti": 1024**4,
    "Pi": 1024**5,
    "Ei": 1024**6,
}

#: The decimal suffixes of a memory quantity.
DECIMAL_SUFFIXES: dict[str, int] = {
    "k": 1000,
    "K": 1000,
    "M": 1000**2,
    "G": 1000**3,
    "T": 1000**4,
    "P": 1000**5,
    "E": 1000**6,
}


def _parse_number(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def cpu_millicores(value: str | None) -> float | None:
    """A CPU quantity in millicores, or None when it is absent."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("n"):
        number = _parse_number(text[:-1])
        return None if number is None else number / 1_000_000
    if text.endswith("u"):
        number = _parse_number(text[:-1])
        return None if number is None else number / 1_000
    if text.endswith("m"):
        return _parse_number(text[:-1])
    number = _parse_number(text)
    return None if number is None else number * 1000


def memory_bytes(value: str | None) -> int | None:
    """A memory quantity in bytes, or None when it is absent."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    for suffix, factor in BINARY_SUFFIXES.items():
        if text.endswith(suffix):
            number = _parse_number(text[: -len(suffix)])
            return None if number is None else int(number * factor)
    for suffix, factor in DECIMAL_SUFFIXES.items():
        if text.endswith(suffix):
            number = _parse_number(text[: -len(suffix)])
            return None if number is None else int(number * factor)
    number = _parse_number(text)
    return None if number is None else int(number)


def is_memory_quantity(value: str | None) -> bool:
    """Whether a quantity carries a memory suffix.

    The VPA recommendation does not say which resource it bounds: the
    suffix is what tells a CPU bound from a memory one.
    """
    if not value:
        return False
    text = value.strip()
    if text.endswith(tuple(BINARY_SUFFIXES)):
        return True
    return any(text.endswith(suffix) for suffix in DECIMAL_SUFFIXES if suffix != "k")


__all__ = [
    "BINARY_SUFFIXES",
    "DECIMAL_SUFFIXES",
    "cpu_millicores",
    "is_memory_quantity",
    "memory_bytes",
]
