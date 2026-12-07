"""Write support for the Pentair cloud API.

pypentair only reads. The Pentair Home app changes a device by sending a PUT
with `{"payload": {<field>: <value>}}` to the same device endpoint that
pypentair reads from, signed with the same Cognito/SigV4 credentials. The
body must be part of the signature, so the request is signed here with it.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Final
from urllib.parse import urljoin

from botocore.awsrequest import AWSRequest
from pypentair import Pentair
from pypentair.pentair import BASE_URL, DEVICE_PATH
import requests

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT: Final = 10
SET_SUCCESS_CODE: Final = "set_device_success"


class PentairWriteError(Exception):
    """The Pentair cloud did not accept a change."""


def set_device_fields(client: Pentair, device_id: str, fields: dict[str, str]) -> Any:
    """Set fields on a device. Blocking: run it in the executor."""
    body = json.dumps({"payload": fields})
    url = urljoin(BASE_URL, DEVICE_PATH.format(device_id=device_id))
    request = AWSRequest(
        method="PUT",
        url=url,
        data=body,
        headers={
            "x-amz-id-token": client.id_token,
            "content-type": "application/json; charset=UTF-8",
        },
    )
    client.get_auth().add_auth(request)
    prepped = request.prepare()
    _LOGGER.debug("Setting device fields %s on ***%s", fields, device_id[-4:])
    response = requests.put(
        prepped.url,
        headers=prepped.headers,
        data=body,
        timeout=REQUEST_TIMEOUT,
    )
    if response.status_code != 200:
        # Raises HTTPError, which is_auth_error recognises for a 401
        response.raise_for_status()
    try:
        result = response.json()
    except ValueError as err:
        raise PentairWriteError("Unexpected response from Pentair") from err
    code = (result.get("data") or {}).get("code") if isinstance(result, dict) else None
    if code != SET_SUCCESS_CODE:
        raise PentairWriteError(f"Pentair did not accept the change: {code}")
    return result
