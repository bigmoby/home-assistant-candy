"""Simply-Fi cloud client for one-time appliance data fetch during setup."""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import logging
import secrets
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

_CIAM_BASE = "https://api-iot.he.services"
_SIMPLY_FI_BASE = "https://simply-fi.herokuapp.com"

_HON_USER_AGENT = "hOn/3 CFNetwork/1240.0.4 Darwin/20.6.0"


def _generate_pkce_pair() -> tuple[str, str]:
    """Return (verifier, challenge) as base64url strings."""
    verifier = base64url(secrets.token_bytes(64))
    challenge = base64url(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge


def base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@dataclasses.dataclass
class CloudApplianceData:
    """Appliance data fetched from Simply-Fi cloud during config setup."""

    mac_address: str
    encryption_key: str
    appliance_model: str
    serial_number: str
    purchase_date: str
    programs: list[dict[str, Any]]
    interface_type: str
    downloadable_programs: list[dict[str, Any]]
    brand: str
    appliance_type: str


class SimplyFiCloudError(Exception):
    """Raised when cloud auth or appliance fetch fails."""


class SimplyFiAuthError(SimplyFiCloudError):
    """Raised when the Simply-Fi credentials themselves were rejected."""


class SimplyFiApplianceNotFoundError(SimplyFiCloudError):
    """Raised when authentication succeeded but no appliance could be matched.

    Carries everything needed to finish the setup once the user picks an
    appliance, so credentials never have to be kept or re-sent.
    """

    def __init__(
        self,
        message: str,
        candidates: list[dict[str, Any]],
        downloadable_programs: list[dict[str, Any]],
        dw_downloadable_programs: list[dict[str, Any]],
    ) -> None:
        super().__init__(message)
        self.candidates = candidates
        self.downloadable_programs = downloadable_programs
        self.dw_downloadable_programs = dw_downloadable_programs


def describe_appliance(appliance: dict[str, Any]) -> str:
    """Human readable label for an appliance entry, used in the picker."""
    parts = [
        str(appliance.get(key) or "").strip()
        for key in ("brand", "appliance_model", "appliance_type")
    ]
    label = " ".join(p for p in parts if p) or "Unknown appliance"
    mac = str(appliance.get("mac_address") or appliance.get("macaddress") or "")
    return f"{label} ({mac})" if mac else label


async def fetch_appliance_data(
    session: aiohttp.ClientSession,
    email: str,
    password: str,
    device_ip: str,
) -> CloudApplianceData:
    """Authenticate against Simply-Fi cloud and return appliance data for the given device IP.

    Credentials are used only for this call and must not be stored by the caller.
    Raises SimplyFiCloudError on any failure.
    """
    tokens = await _authenticate(session, email, password)
    appliances = await _fetch_appliances(session, tokens)
    downloadable_programs = await _fetch_downloadable_programs(session, tokens)
    dw_downloadable_programs = await _fetch_dishwasher_downloadable_programs(
        session, tokens
    )
    return _match_appliance(
        appliances, device_ip, downloadable_programs, dw_downloadable_programs
    )


async def _authenticate(
    session: aiohttp.ClientSession,
    email: str,
    password: str,
) -> dict[str, Any]:
    """Perform PKCE auth against hOn CIAM. Returns token dict."""
    verifier, challenge = _generate_pkce_pair()

    # Step 1: GET /ciam/authorize
    # The hOn CIAM endpoint only accepts GET (POST returns 403). Credentials are sent
    # as query parameters because that is what the vendor API requires — not a design choice.
    async with session.get(
        f"{_CIAM_BASE}/ciam/authorize",
        params={"username": email, "password": password, "code_challenge": challenge},
        headers={"User-Agent": _HON_USER_AGENT},
    ) as resp:
        if resp.status != 200:
            text = await resp.text()
            raise SimplyFiAuthError(
                f"CIAM authorize failed (HTTP {resp.status}): {text[:200]}"
            )
        authorize_data = await resp.json()

    session_id = authorize_data.get("session_id")
    if not session_id:
        raise SimplyFiCloudError(
            f"CIAM authorize response missing session_id: {authorize_data}"
        )

    # Step 2: POST /ciam/token
    async with session.post(
        f"{_CIAM_BASE}/ciam/token",
        json={"session_id": session_id, "code_verifier": verifier},
        headers={"User-Agent": _HON_USER_AGENT},
    ) as resp:
        if resp.status != 200:
            text = await resp.text()
            raise SimplyFiAuthError(
                f"CIAM token exchange failed (HTTP {resp.status}): {text[:200]}"
            )
        token_data = await resp.json()

    tokens = token_data.get("tokens")
    if not tokens or "id_token" not in tokens or "cognito_token" not in tokens:
        raise SimplyFiCloudError(
            f"CIAM token response missing expected fields: {list(token_data.keys())}"
        )

    _LOGGER.debug("Simply-Fi cloud authentication succeeded")
    return tokens


async def _fetch_appliances(
    session: aiohttp.ClientSession,
    tokens: dict[str, Any],
) -> list[dict[str, Any]]:
    """Fetch appliance list from Simply-Fi."""
    headers = {
        "id-token": tokens["id_token"],
        "cognito-token": tokens["cognito_token"],
        "Authorization": f"Bearer {tokens['id_token']}",
        "Salesforce-Auth": "1",
        "User-Agent": _HON_USER_AGENT,
    }
    async with session.get(
        f"{_SIMPLY_FI_BASE}/api/v1/appliances.json?with_hidden_programs=1",
        headers=headers,
    ) as resp:
        if resp.status != 200:
            text = await resp.text()
            raise SimplyFiCloudError(
                f"Simply-Fi appliances fetch failed (HTTP {resp.status}): {text[:200]}"
            )
        data = await resp.json()

    if not isinstance(data, list):
        raise SimplyFiCloudError(
            f"Unexpected appliances response format: {type(data).__name__}"
        )

    _LOGGER.debug("Fetched %d appliance(s) from Simply-Fi", len(data))
    return data


async def _fetch_downloadable_programs(
    session: aiohttp.ClientSession,
    tokens: dict[str, Any],
) -> list[dict[str, Any]]:
    """Fetch global downloadable programs catalog from Simply-Fi."""
    headers = {
        "id-token": tokens["id_token"],
        "cognito-token": tokens["cognito_token"],
        "Authorization": f"Bearer {tokens['id_token']}",
        "Salesforce-Auth": "1",
        "User-Agent": _HON_USER_AGENT,
    }
    async with session.get(
        f"{_SIMPLY_FI_BASE}/api/v1/wm_wd_programs.json",
        headers=headers,
        params={"interface_type": "Bianca"},
    ) as resp:
        if resp.status != 200:
            text = await resp.text()
            raise SimplyFiCloudError(
                f"Simply-Fi downloadable programs fetch failed (HTTP {resp.status}): {text[:200]}"
            )
        data = await resp.json()

    raw = data if isinstance(data, list) else data.get("wm_wd_programs", [])
    programs = [e.get("wm_wd_program", e) for e in raw if isinstance(e, dict)]
    _LOGGER.debug("Fetched %d downloadable program(s) from Simply-Fi", len(programs))
    return programs


async def _fetch_dishwasher_downloadable_programs(
    session: aiohttp.ClientSession,
    tokens: dict[str, Any],
) -> list[dict[str, Any]]:
    """Fetch downloadable dishwasher recipes catalog from Simply-Fi if available."""
    headers = {
        "id-token": tokens["id_token"],
        "cognito-token": tokens["cognito_token"],
        "Authorization": f"Bearer {tokens['id_token']}",
        "Salesforce-Auth": "1",
        "User-Agent": _HON_USER_AGENT,
    }
    try:
        async with session.get(
            f"{_SIMPLY_FI_BASE}/api/v1/dw_nfc_download_programs.json",
            headers=headers,
        ) as resp:
            if resp.status != 200:
                return []
            data = await resp.json()
            raw = (
                data
                if isinstance(data, list)
                else data.get("dw_nfc_download_programs", [])
            )
            return [
                e.get("dw_nfc_download_program", e) for e in raw if isinstance(e, dict)
            ]
    except Exception:
        return []


def _appliance_ip(appliance: dict[str, Any]) -> str | None:
    """Best effort extraction of the LAN IP the cloud knows for this appliance."""
    status_params = appliance.get("current_status_parameters") or {}
    for source in (status_params, appliance):
        if not isinstance(source, dict):
            continue
        for key in ("ip_address", "ipAddress", "ip", "local_ip", "lan_ip"):
            value = source.get(key)
            if value:
                return str(value).strip()
    return None


def _match_appliance(
    appliances: list[dict[str, Any]],
    device_ip: str,
    downloadable_programs: list[dict[str, Any]],
    dw_downloadable_programs: list[dict[str, Any]],
) -> CloudApplianceData:
    """Find the appliance that matches device_ip.

    The Simply-Fi appliance payload does not reliably carry the LAN IP of the
    Wi-Fi module, so when the match fails and more than one appliance is
    registered we raise SimplyFiApplianceNotFoundError and let the config flow
    ask the user which appliance to use, instead of failing the setup.
    """
    candidates = [
        entry.get("appliance", {})
        for entry in appliances
        if isinstance(entry, dict) and isinstance(entry.get("appliance"), dict)
    ]

    for appliance in candidates:
        _LOGGER.debug(
            "Simply-Fi appliance candidate: %s (type=%s, cloud ip=%s)",
            describe_appliance(appliance),
            appliance.get("appliance_type") or appliance.get("applianceTypeName"),
            _appliance_ip(appliance),
        )

    matched = next(
        (app for app in candidates if _appliance_ip(app) == device_ip), None
    )

    if matched is None:
        if len(candidates) == 1:
            _LOGGER.debug(
                "Could not match appliance by IP %s; using the only registered appliance",
                device_ip,
            )
            matched = candidates[0]
        else:
            raise SimplyFiApplianceNotFoundError(
                f"No Simply-Fi appliance matched device IP {device_ip}. "
                f"Found {len(candidates)} appliance(s); "
                "the Simply-Fi cloud does not report the local IP of the Wi-Fi "
                "module, so the appliance has to be chosen manually.",
                candidates,
                downloadable_programs,
                dw_downloadable_programs,
            )

    return build_appliance_data(
        matched, downloadable_programs, dw_downloadable_programs
    )


def build_appliance_data(
    matched: dict[str, Any],
    downloadable_programs: list[dict[str, Any]],
    dw_downloadable_programs: list[dict[str, Any]],
) -> CloudApplianceData:
    """Convert a raw Simply-Fi appliance dict into CloudApplianceData."""
    encryption_key = matched.get("encryption_key") or ""

    programs = matched.get("programs", [])
    if not programs:
        raise SimplyFiCloudError(
            "Appliance data missing programs \u2014 cannot proceed with Full Control setup"
        )

    app_type = matched.get("appliance_type") or matched.get("applianceTypeName", "")
    dl_progs = (
        dw_downloadable_programs if app_type == "dishwasher" else downloadable_programs
    )

    return CloudApplianceData(
        mac_address=matched.get("mac_address") or matched.get("macaddress", ""),
        encryption_key=encryption_key,
        appliance_model=matched.get("appliance_model", ""),
        serial_number=matched.get("sixteen_digits_code", ""),
        purchase_date=matched.get("purchase_date", ""),
        programs=programs,
        interface_type=matched.get("interface_type", ""),
        downloadable_programs=dl_progs,
        brand=matched.get("brand", ""),
        appliance_type=app_type,
    )
