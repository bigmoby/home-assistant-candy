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


@dataclasses.dataclass
class CloudFetchResult:
    """Result of fetching and resolving Simply-Fi cloud appliances.

    When a single appliance can be determined, `matched` is populated.
    When multiple compatible appliances exist, `matched` is None and
    `candidates` contains the validated options for user selection.
    """

    matched: CloudApplianceData | None
    candidates: list[CloudApplianceData]


class SimplyFiCloudError(Exception):
    """Raised when cloud auth or appliance fetch fails."""


class SimplyFiAuthError(SimplyFiCloudError):
    """Raised when Simply-Fi rejected the user's credentials."""


class SimplyFiNoApplianceError(SimplyFiCloudError):
    """Raised when auth succeeded but no compatible usable appliance was found."""


def format_appliance_label(appliance: CloudApplianceData) -> str:
    """Format a human-readable label for an appliance picker option."""
    parts = [
        p
        for p in (
            appliance.brand.strip().title(),
            appliance.appliance_model.strip(),
        )
        if p
    ]
    label = " ".join(parts) or "Unknown appliance"
    identifier = appliance.mac_address.strip() or appliance.serial_number.strip()
    return f"{label} ({identifier})" if identifier else label


async def fetch_appliance_data(
    session: aiohttp.ClientSession,
    email: str,
    password: str,
    device_ip: str,
    *,
    expected_types: frozenset[str] = frozenset(),
    known_mac: str = "",
    known_serial: str = "",
) -> CloudFetchResult:
    """Authenticate against Simply-Fi cloud and resolve appliance data.

    Credentials are used only for this call and must not be stored by the caller.
    Raises SimplyFiAuthError on rejected credentials, SimplyFiNoApplianceError
    when no compatible appliance is found, or SimplyFiCloudError on other failures.
    """
    tokens = await _authenticate(session, email, password)
    appliances = await _fetch_appliances(session, tokens)
    is_dw_only = expected_types == frozenset({"dishwasher"})
    downloadable_programs = (
        [] if is_dw_only else await _fetch_downloadable_programs(session, tokens)
    )
    dw_downloadable_programs = (
        await _fetch_dishwasher_downloadable_programs(session, tokens)
        if not expected_types or "dishwasher" in expected_types
        else []
    )
    return _resolve_appliances(
        appliances,
        device_ip,
        downloadable_programs,
        dw_downloadable_programs,
        expected_types,
        known_mac,
        known_serial,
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
        if resp.status in (400, 401, 403):
            text = await resp.text()
            raise SimplyFiAuthError(
                f"CIAM authorize failed (HTTP {resp.status}): {text[:200]}"
            )
        if resp.status != 200:
            text = await resp.text()
            raise SimplyFiCloudError(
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
        if resp.status in (400, 401, 403):
            text = await resp.text()
            raise SimplyFiAuthError(
                f"CIAM token exchange failed (HTTP {resp.status}): {text[:200]}"
            )
        if resp.status != 200:
            text = await resp.text()
            raise SimplyFiCloudError(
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


def _raw_appliance_type(raw: dict[str, Any]) -> str:
    """Extract normalized appliance type from a raw Simply-Fi appliance dict."""
    return (
        str(raw.get("appliance_type") or raw.get("applianceTypeName") or "")
        .strip()
        .lower()
    )


def _build_appliance_data(
    raw: dict[str, Any],
    downloadable_programs: list[dict[str, Any]],
    dw_downloadable_programs: list[dict[str, Any]],
    allow_empty_programs: bool,
) -> CloudApplianceData | None:
    """Convert a raw Simply-Fi appliance dict into CloudApplianceData.

    Returns None when a non-dishwasher appliance has no program data.
    """
    app_type = _raw_appliance_type(raw)
    programs = raw.get("programs") or []
    is_dishwasher = app_type == "dishwasher"

    if not programs and not (allow_empty_programs or is_dishwasher):
        _LOGGER.warning(
            "Skipping Simply-Fi appliance %s (%s): missing programs",
            raw.get("appliance_model", ""),
            raw.get("mac_address", ""),
        )
        return None

    dl_progs = dw_downloadable_programs if is_dishwasher else downloadable_programs

    return CloudApplianceData(
        mac_address=str(raw.get("mac_address") or ""),
        encryption_key=str(raw.get("encryption_key") or ""),
        appliance_model=str(raw.get("appliance_model") or ""),
        serial_number=str(raw.get("sixteen_digits_code") or ""),
        purchase_date=str(raw.get("purchase_date") or ""),
        programs=programs,
        interface_type=str(raw.get("interface_type") or ""),
        downloadable_programs=dl_progs,
        brand=str(raw.get("brand") or ""),
        appliance_type=app_type,
    )


def _find_exact_raw_match(
    raw_candidates: list[dict[str, Any]],
    device_ip: str,
    expected_types: frozenset[str],
    known_mac: str,
    known_serial: str,
) -> dict[str, Any] | None:
    """Attempt deterministic matching by MAC, serial number, or cloud-reported IP."""
    norm_mac = known_mac.strip().lower()
    if norm_mac:
        for raw in raw_candidates:
            if str(raw.get("mac_address") or "").strip().lower() == norm_mac:
                return raw

    norm_serial = known_serial.strip()
    if norm_serial:
        for raw in raw_candidates:
            if str(raw.get("sixteen_digits_code") or "").strip() == norm_serial:
                return raw

    if device_ip:
        for raw in raw_candidates:
            status_params = raw.get("current_status_parameters")
            if (
                isinstance(status_params, dict)
                and status_params.get("ip_address") == device_ip
            ):
                app_type = _raw_appliance_type(raw)
                if not expected_types or not app_type or app_type in expected_types:
                    return raw

    return None


def _resolve_appliances(
    appliances: list[dict[str, Any]],
    device_ip: str,
    downloadable_programs: list[dict[str, Any]],
    dw_downloadable_programs: list[dict[str, Any]],
    expected_types: frozenset[str],
    known_mac: str,
    known_serial: str,
) -> CloudFetchResult:
    """Resolve Simply-Fi appliances to a single match or a list of compatible candidates."""
    raw_candidates = [
        entry["appliance"]
        for entry in appliances
        if isinstance(entry, dict) and isinstance(entry.get("appliance"), dict)
    ]

    for raw in raw_candidates:
        _LOGGER.debug(
            "Simply-Fi appliance candidate: brand=%s model=%s type=%s mac=%s",
            raw.get("brand"),
            raw.get("appliance_model"),
            _raw_appliance_type(raw),
            raw.get("mac_address"),
        )

    allow_empty_programs = expected_types == frozenset({"dishwasher"})

    exact = _find_exact_raw_match(
        raw_candidates, device_ip, expected_types, known_mac, known_serial
    )
    if exact is not None:
        built = _build_appliance_data(
            exact, downloadable_programs, dw_downloadable_programs, allow_empty_programs
        )
        if built is None:
            raise SimplyFiCloudError(
                "Appliance data missing programs — cannot proceed with Full Control setup"
            )
        return CloudFetchResult(matched=built, candidates=[built])

    if expected_types:
        typed = [
            raw for raw in raw_candidates if _raw_appliance_type(raw) in expected_types
        ]
        filtered = (
            typed
            if typed
            else [raw for raw in raw_candidates if not _raw_appliance_type(raw)]
        )
    else:
        filtered = raw_candidates

    built_candidates = [
        built
        for raw in filtered
        if (
            built := _build_appliance_data(
                raw,
                downloadable_programs,
                dw_downloadable_programs,
                allow_empty_programs,
            )
        )
        is not None
    ]

    if not built_candidates:
        raise SimplyFiNoApplianceError(
            f"No compatible Simply-Fi appliance found for device IP {device_ip} "
            f"(checked {len(raw_candidates)} registered appliance(s))."
        )

    if len(built_candidates) == 1:
        _LOGGER.debug(
            "Matched single compatible Simply-Fi appliance: %s",
            format_appliance_label(built_candidates[0]),
        )
        return CloudFetchResult(
            matched=built_candidates[0], candidates=built_candidates
        )

    _LOGGER.debug(
        "Found %d compatible Simply-Fi appliances for %s; manual selection required",
        len(built_candidates),
        device_ip,
    )
    return CloudFetchResult(matched=None, candidates=built_candidates)
