"""Helpers."""

from __future__ import annotations

from datetime import UTC, datetime
import logging
from time import time
from typing import Any

from botocore.exceptions import ClientError
from pypentair import PentairAuthenticationError
from pypentair.utils import get_api_field_name_and_value
from requests import HTTPError

_LOGGER = logging.getLogger(__name__)


def convert_timestamp(_ts: float) -> datetime:
    """Convert a timestamp to a datetime."""
    return datetime.fromtimestamp(_ts / (1000 if _ts > time() else 1), UTC)


def is_auth_error(err: BaseException) -> bool:
    """Return True if the error means the stored credentials are no longer valid.

    pypentair only wraps errors from the initial token check. A revoked or
    expired refresh token surfaces later as a Cognito `NotAuthorizedException`,
    and a rejected id token as an HTTP 401 from the API.
    """
    if isinstance(err, PentairAuthenticationError):
        return True
    if isinstance(err, ClientError):
        error = (err.response or {}).get("Error") or {}
        return error.get("Code") == "NotAuthorizedException"
    if isinstance(err, HTTPError) and err.response is not None:
        return err.response.status_code == 401
    return False


def get_field_value(key: str, data: dict) -> Any:
    """Get field value."""
    name, value = get_api_field_name_and_value(key, data["fields"].get(key))
    if key not in data["fields"]:
        _LOGGER.warning('%s key "%s" is missing in fields data', name, key)
    return value.get("value", value) if isinstance(value, dict) else value


class _Missing:
    """Placeholder for a key that is absent on one side of a diff."""

    def __repr__(self) -> str:
        return "<missing>"


MISSING = _Missing()


def diff_data(old: Any, new: Any, path: str = "root") -> dict[str, tuple[Any, Any]]:
    """Return `{path: (old, new)}` for each value that differs between two payloads.

    Nested dicts are compared key by key, and a key present on only one side is
    reported as `MISSING` on the other. Other values, including lists, are
    compared as a whole.
    """
    if isinstance(old, dict) and isinstance(new, dict):
        changes: dict[str, tuple[Any, Any]] = {}
        for key in [*old, *(key for key in new if key not in old)]:
            changes |= diff_data(
                old.get(key, MISSING), new.get(key, MISSING), f"{path}[{key!r}]"
            )
        return changes
    return {} if old == new else {path: (old, new)}


IF31_DEVICE_TYPE = "IF31"  # IntelliFlo3 variable speed and flow pump

# Sensor keys with readable names and units on IntelliFlo3 pumps (see sensor.py);
# its other raw field sensors are disabled by default
IF31_READABLE_SENSOR_KEYS = frozenset(
    {"active_program", "last_report", "s17", "s18", "s19", "s20", "s26", "s28"}
    | {"s38", "s39", "s40"}
)

# The Pentair Home app shows programs 1-9; 10-14 are the pump's external and
# thermal programs, which the app doesn't let you run.
APP_PROGRAMS = range(1, 10)

# Program reference (zp<n>e3): what the program's value (zp<n>e4) sets
REFERENCE_FLOW = 2  # value is gallons per minute x 10
REFERENCE_SPEED = 3  # value is percent of maximum speed x 10


def get_raw_value(key: str, data: dict) -> Any:
    """Return a field's raw value from the device data, or None."""
    field = data.get("fields", {}).get(key)
    return field.get("value") if isinstance(field, dict) else field


def get_int_value(key: str, data: dict) -> int | None:
    """Return a field's raw value as an int, or None."""
    try:
        return int(float(get_raw_value(key, data)))
    except (TypeError, ValueError):
        return None


def get_programs(data: dict) -> list[tuple[int, str]]:
    """Return (number, name) for each program that exists on the pump."""
    return [
        (number, str(get_raw_value(f"zp{number}e2", data) or f"Program {number}"))
        for number in APP_PROGRAMS
        if get_int_value(f"zp{number}e13", data) == 1
    ]
