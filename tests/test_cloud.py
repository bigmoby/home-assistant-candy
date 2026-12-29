"""Tests for the Simply-Fi cloud client — no live credentials required."""

from __future__ import annotations

import hashlib
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.candy.client.cloud import (
    CloudApplianceData,
    SimplyFiApplianceNotFoundError,
    SimplyFiAuthError,
    SimplyFiCloudError,
    _appliance_ip,
    _authenticate,
    _fetch_appliances,
    _fetch_dishwasher_downloadable_programs,
    _fetch_downloadable_programs,
    _generate_pkce_pair,
    _match_appliance,
    base64url,
    build_appliance_data,
    describe_appliance,
    fetch_appliance_data,
)

_TOKENS = {"id_token": "id-tok", "cognito_token": "cog-tok"}


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def test_base64url_no_padding():
    result = base64url(b"\xff\xfe\xfd")
    assert "=" not in result
    assert "+" not in result
    assert "/" not in result


def test_generate_pkce_pair():
    verifier, challenge = _generate_pkce_pair()
    assert isinstance(verifier, str)
    assert isinstance(challenge, str)
    assert "=" not in verifier
    assert "=" not in challenge
    assert challenge == base64url(hashlib.sha256(verifier.encode()).digest())


# ---------------------------------------------------------------------------
# _match_appliance (pure, no I/O)
# ---------------------------------------------------------------------------


def _appliance_entry(ip=None, key="secret-key", programs=None):
    appliance = {
        "mac_address": "AA:BB:CC:DD:EE:FF",
        "encryption_key": key,
        "appliance_model": "RO41274DWMSE/1-S",
        "sixteen_digits_code": "SN12345678901234",
        "purchase_date": "2024-01-01",
        "interface_type": "RAPIDO_4DIG_STM_NEL",
        "brand": "candy",
        "appliance_type": "washer",
        "programs": (
            programs
            if programs is not None
            else [
                {
                    "program": {
                        "id": "7e661414-b751-4483-b537-9bf8cf19ea00",
                        "name": "RESISTANT_COTTONS",
                    }
                }
            ]
        ),
        "current_status_parameters": {"ip_address": ip} if ip else {},
    }
    return {"appliance": appliance}


def test_match_appliance_by_ip():
    appliances = [_appliance_entry(ip="10.0.0.1"), _appliance_entry(ip="10.0.0.2")]
    result = _match_appliance(appliances, "10.0.0.1", [], [])
    assert isinstance(result, CloudApplianceData)
    assert result.mac_address == "AA:BB:CC:DD:EE:FF"
    assert result.encryption_key == "secret-key"
    assert result.downloadable_programs == []
    assert result.brand == "candy"
    assert result.appliance_type == "washer"


def test_match_appliance_single_fallback():
    appliances = [_appliance_entry(ip=None)]
    result = _match_appliance(appliances, "192.168.1.100", [{"id": 99}], [])
    assert isinstance(result, CloudApplianceData)
    assert result.downloadable_programs == [{"id": 99}]


def test_match_appliance_washer_dryer_hoover():
    entry = _appliance_entry(ip="10.0.0.1")
    entry["appliance"]["brand"] = "hoover"
    entry["appliance"]["appliance_type"] = "washer_dryer"
    result = _match_appliance([entry], "10.0.0.1", [], [])
    assert result.brand == "hoover"
    assert result.appliance_type == "washer_dryer"


def test_match_appliance_dishwasher():
    entry = _appliance_entry(ip="10.0.0.1")
    entry["appliance"]["appliance_type"] = "dishwasher"
    result = _match_appliance([entry], "10.0.0.1", [], [{"id": 42}])
    assert result.appliance_type == "dishwasher"
    assert result.downloadable_programs == [{"id": 42}]


def test_match_appliance_no_match_multiple():
    appliances = [_appliance_entry(ip="10.0.0.1"), _appliance_entry(ip="10.0.0.2")]
    with pytest.raises(SimplyFiCloudError, match="No Simply-Fi appliance matched"):
        _match_appliance(appliances, "10.0.0.99", [], [])


def test_match_appliance_missing_encryption_key():
    """Missing or empty encryption_key in cloud data is allowed (local transport governs)."""
    appliances = [_appliance_entry(ip="10.0.0.1", key="")]
    result = _match_appliance(appliances, "10.0.0.1", [], [])
    assert result.encryption_key == ""

    appliances_none = [_appliance_entry(ip="10.0.0.1", key=None)]
    result_none = _match_appliance(appliances_none, "10.0.0.1", [], [])
    assert result_none.encryption_key == ""


def test_match_appliance_missing_programs():
    appliances = [_appliance_entry(ip="10.0.0.1", programs=[])]
    with pytest.raises(SimplyFiCloudError, match="missing programs"):
        _match_appliance(appliances, "10.0.0.1", [], [])


# ---------------------------------------------------------------------------
# HTTP mock helpers
# ---------------------------------------------------------------------------


def _make_resp(status: int, json_data=None, text: str = "error"):
    resp = MagicMock()
    resp.status = status
    resp.json = AsyncMock(return_value=json_data)
    resp.text = AsyncMock(return_value=text)
    resp.__aenter__ = AsyncMock(return_value=resp)
    resp.__aexit__ = AsyncMock(return_value=False)
    return resp


def _make_session(get_resps=None, post_resps=None):
    session = MagicMock()
    if get_resps is not None:
        it = iter(get_resps)
        session.get = MagicMock(side_effect=lambda *a, **kw: next(it))
    if post_resps is not None:
        it2 = iter(post_resps)
        session.post = MagicMock(side_effect=lambda *a, **kw: next(it2))
    return session


# ---------------------------------------------------------------------------
# _authenticate
# ---------------------------------------------------------------------------

_GOOD_AUTHORIZE = {"session_id": "sess-abc"}
_GOOD_TOKEN = {"tokens": _TOKENS}


async def test_authenticate_success():
    session = _make_session(
        get_resps=[_make_resp(200, _GOOD_AUTHORIZE)],
        post_resps=[_make_resp(200, _GOOD_TOKEN)],
    )
    tokens = await _authenticate(session, "user@example.com", "pass")
    assert tokens["id_token"] == "id-tok"
    assert tokens["cognito_token"] == "cog-tok"


async def test_authenticate_authorize_non_200():
    session = _make_session(get_resps=[_make_resp(401, text="Unauthorized")])
    with pytest.raises(SimplyFiCloudError, match="CIAM authorize failed"):
        await _authenticate(session, "u", "p")


async def test_authenticate_missing_session_id():
    session = _make_session(get_resps=[_make_resp(200, {})])
    with pytest.raises(SimplyFiCloudError, match="missing session_id"):
        await _authenticate(session, "u", "p")


async def test_authenticate_token_non_200():
    session = _make_session(
        get_resps=[_make_resp(200, _GOOD_AUTHORIZE)],
        post_resps=[_make_resp(500, text="Server Error")],
    )
    with pytest.raises(SimplyFiCloudError, match="CIAM token exchange failed"):
        await _authenticate(session, "u", "p")


async def test_authenticate_missing_tokens():
    # tokens dict present but missing cognito_token
    session = _make_session(
        get_resps=[_make_resp(200, _GOOD_AUTHORIZE)],
        post_resps=[_make_resp(200, {"tokens": {"id_token": "x"}})],
    )
    with pytest.raises(SimplyFiCloudError, match="missing expected fields"):
        await _authenticate(session, "u", "p")


# ---------------------------------------------------------------------------
# _fetch_appliances
# ---------------------------------------------------------------------------


async def test_fetch_appliances_success():
    appliances = [{"appliance": {"mac_address": "AA:BB:CC:DD:EE:FF"}}]
    session = _make_session(get_resps=[_make_resp(200, appliances)])
    result = await _fetch_appliances(session, _TOKENS)
    assert result == appliances


async def test_fetch_appliances_non_200():
    session = _make_session(get_resps=[_make_resp(403, text="Forbidden")])
    with pytest.raises(SimplyFiCloudError, match="appliances fetch failed"):
        await _fetch_appliances(session, _TOKENS)


async def test_fetch_appliances_non_list_response():
    session = _make_session(get_resps=[_make_resp(200, {"error": "unexpected"})])
    with pytest.raises(
        SimplyFiCloudError, match="Unexpected appliances response format"
    ):
        await _fetch_appliances(session, _TOKENS)


# ---------------------------------------------------------------------------
# _fetch_downloadable_programs
# ---------------------------------------------------------------------------


async def test_fetch_downloadable_programs_list_response():
    programs = [
        {
            "wm_wd_program": {
                "id": "899838a1-1d15-4d15-814e-a6894c279be6",
                "name": "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_BED_LINEN",
            }
        },
        {
            "wm_wd_program": {
                "id": "e40658f7-883e-42ab-8255-5aff9bfa528c",
                "name": "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_NEW_CLOTHES",
            }
        },
    ]
    session = _make_session(get_resps=[_make_resp(200, programs)])
    result = await _fetch_downloadable_programs(session, _TOKENS)
    assert result == [
        {
            "id": "899838a1-1d15-4d15-814e-a6894c279be6",
            "name": "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_BED_LINEN",
        },
        {
            "id": "e40658f7-883e-42ab-8255-5aff9bfa528c",
            "name": "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_NEW_CLOTHES",
        },
    ]


async def test_fetch_downloadable_programs_dict_wrapper():
    data = {
        "wm_wd_programs": [
            {
                "id": "52ab9121-e1be-47db-b419-1f468e5ad830",
                "name": "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_CASHMERE",
            },
            {
                "id": "2db4e142-ff5b-42ea-a417-10ffb6a3ce28",
                "name": "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_GYM_FIT",
            },
        ]
    }
    session = _make_session(get_resps=[_make_resp(200, data)])
    result = await _fetch_downloadable_programs(session, _TOKENS)
    assert result == [
        {
            "id": "52ab9121-e1be-47db-b419-1f468e5ad830",
            "name": "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_CASHMERE",
        },
        {
            "id": "2db4e142-ff5b-42ea-a417-10ffb6a3ce28",
            "name": "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_GYM_FIT",
        },
    ]


async def test_fetch_downloadable_programs_non_200():
    session = _make_session(get_resps=[_make_resp(403, text="Forbidden")])
    with pytest.raises(SimplyFiCloudError, match="downloadable programs fetch failed"):
        await _fetch_downloadable_programs(session, _TOKENS)


async def test_fetch_dw_downloadable_programs_dict_and_list_format():
    dict_payload = {
        "dw_nfc_download_programs": [
            {
                "dw_nfc_download_program": {
                    "id": "dw-prog-1",
                    "name": "DW_DL_SANITIZE",
                }
            }
        ]
    }
    session_dict = _make_session(get_resps=[_make_resp(200, dict_payload)])
    res_dict = await _fetch_dishwasher_downloadable_programs(session_dict, _TOKENS)
    assert res_dict == [{"id": "dw-prog-1", "name": "DW_DL_SANITIZE"}]

    list_payload = [{"id": "dw-prog-2", "name": "DW_DL_CRYSTAL"}]
    session_list = _make_session(get_resps=[_make_resp(200, list_payload)])
    res_list = await _fetch_dishwasher_downloadable_programs(session_list, _TOKENS)
    assert res_list == [{"id": "dw-prog-2", "name": "DW_DL_CRYSTAL"}]


async def test_fetch_dw_downloadable_programs_errors():
    session_404 = _make_session(get_resps=[_make_resp(404, text="Not Found")])
    assert await _fetch_dishwasher_downloadable_programs(session_404, _TOKENS) == []

    session_err = _make_session(get_resps=[_make_resp(200, text="not-valid-json")])
    assert await _fetch_dishwasher_downloadable_programs(session_err, _TOKENS) == []


# ---------------------------------------------------------------------------
# fetch_appliance_data (end-to-end with patched internals)
# ---------------------------------------------------------------------------


async def test_fetch_appliance_data_delegates():
    entry = _appliance_entry(ip="10.0.0.1")
    with (
        patch(
            "custom_components.candy.client.cloud._authenticate",
            AsyncMock(return_value=_TOKENS),
        ),
        patch(
            "custom_components.candy.client.cloud._fetch_appliances",
            AsyncMock(return_value=[entry]),
        ),
        patch(
            "custom_components.candy.client.cloud._fetch_downloadable_programs",
            AsyncMock(return_value=[]),
        ),
    ):
        result = await fetch_appliance_data(
            MagicMock(), "user@x.com", "pass", "10.0.0.1"
        )

    assert isinstance(result, CloudApplianceData)
    assert result.encryption_key == "secret-key"
    assert result.downloadable_programs == []


# ---------------------------------------------------------------------------
# Appliance picker (#51)
#
# The Simply-Fi cloud does not report the LAN IP of the Wi-Fi module, so the
# IP match fails for every account with more than one registered appliance.
# Instead of aborting setup the client hands the candidates to the config flow.
# ---------------------------------------------------------------------------


def _bare_appliance(model="RO41274DWMSE/1-S", appliance_type="washer", **extra):
    """Build an appliance dict without any IP, as the cloud really returns it."""
    appliance = {
        "mac_address": "AA:BB:CC:DD:EE:FF",
        "encryption_key": "secret-key",
        "appliance_model": model,
        "sixteen_digits_code": "SN12345678901234",
        "purchase_date": "2024-01-01",
        "interface_type": "RAPIDO_4DIG_STM_NEL",
        "brand": "candy",
        "appliance_type": appliance_type,
        "programs": [{"program": {"id": "p1", "name": "RESISTANT_COTTONS"}}],
    }
    appliance.update(extra)
    return appliance


def test_match_appliance_no_ip_anywhere_raises_not_found():
    """Four appliances and no IP in the payload: the exact situation of issue #51."""
    appliances = [{"appliance": _bare_appliance(f"MODEL-{i}")} for i in range(4)]

    with pytest.raises(SimplyFiApplianceNotFoundError) as excinfo:
        _match_appliance(appliances, "192.168.102.211", [{"id": "wm"}], [{"id": "dw"}])

    err = excinfo.value
    assert len(err.candidates) == 4
    assert [c["appliance_model"] for c in err.candidates] == [
        f"MODEL-{i}" for i in range(4)
    ]
    # the fetched catalogs travel with the error, so picking needs no second auth
    assert err.downloadable_programs == [{"id": "wm"}]
    assert err.dw_downloadable_programs == [{"id": "dw"}]


def test_appliance_not_found_is_a_cloud_error():
    """Callers that only catch SimplyFiCloudError keep working."""
    assert issubclass(SimplyFiApplianceNotFoundError, SimplyFiCloudError)
    assert issubclass(SimplyFiAuthError, SimplyFiCloudError)


def test_match_appliance_skips_malformed_entries():
    appliances = [
        {"not_an_appliance": {}},
        "garbage",
        {"appliance": _bare_appliance()},
    ]
    result = _match_appliance(appliances, "10.0.0.1", [], [])
    assert result.appliance_model == "RO41274DWMSE/1-S"


@pytest.mark.parametrize(
    ("appliance", "expected"),
    [
        ({"current_status_parameters": {"ip_address": "10.0.0.5"}}, "10.0.0.5"),
        ({"current_status_parameters": {"ipAddress": "10.0.0.6"}}, "10.0.0.6"),
        ({"current_status_parameters": {"ip": " 10.0.0.7 "}}, "10.0.0.7"),
        ({"ip_address": "10.0.0.8"}, "10.0.0.8"),
        ({"current_status_parameters": {}}, None),
        ({"current_status_parameters": "not-a-dict"}, None),
        ({}, None),
    ],
)
def test_appliance_ip_variants(appliance, expected):
    assert _appliance_ip(appliance) == expected


def test_match_appliance_by_alternative_ip_key():
    first = _bare_appliance("FIRST")
    second = _bare_appliance("SECOND", current_status_parameters={"ip": "10.0.0.7"})
    result = _match_appliance(
        [{"appliance": first}, {"appliance": second}], "10.0.0.7", [], []
    )
    assert result.appliance_model == "SECOND"


# ---------------------------------------------------------------------------
# build_appliance_data
# ---------------------------------------------------------------------------


def test_build_appliance_data_from_picked_candidate():
    result = build_appliance_data(_bare_appliance("PICKED"), [{"id": "wm"}], [])
    assert isinstance(result, CloudApplianceData)
    assert result.appliance_model == "PICKED"
    assert result.serial_number == "SN12345678901234"
    assert result.downloadable_programs == [{"id": "wm"}]


def test_build_appliance_data_dishwasher_uses_dishwasher_catalog():
    appliance = _bare_appliance("CDIN", appliance_type="dishwasher")
    result = build_appliance_data(appliance, [{"id": "wm"}], [{"id": "dw"}])
    assert result.downloadable_programs == [{"id": "dw"}]


def test_build_appliance_data_accepts_macaddress_spelling():
    appliance = _bare_appliance()
    del appliance["mac_address"]
    appliance["macaddress"] = "11:22:33:44:55:66"
    assert build_appliance_data(appliance, [], []).mac_address == "11:22:33:44:55:66"


def test_build_appliance_data_without_programs():
    appliance = _bare_appliance()
    appliance["programs"] = []
    with pytest.raises(SimplyFiCloudError, match="missing programs"):
        build_appliance_data(appliance, [], [])


# ---------------------------------------------------------------------------
# describe_appliance — the label shown in the picker
# ---------------------------------------------------------------------------


def test_describe_appliance_full_label():
    label = describe_appliance(_bare_appliance("RO41274DWMSE/1-S"))
    assert "RO41274DWMSE/1-S" in label
    assert "candy" in label
    assert "AA:BB:CC:DD:EE:FF" in label


def test_describe_appliance_without_mac():
    appliance = _bare_appliance()
    del appliance["mac_address"]
    label = describe_appliance(appliance)
    assert "(" not in label


def test_describe_appliance_empty():
    assert describe_appliance({}) == "Unknown appliance"


# ---------------------------------------------------------------------------
# Authentication failures are reported as such, not as generic cloud errors
# ---------------------------------------------------------------------------


async def test_authorize_failure_raises_auth_error():
    session = _make_session(get_resps=[_make_resp(401, text="Unauthorized")])
    with pytest.raises(SimplyFiAuthError):
        await _authenticate(session, "u", "p")


async def test_token_exchange_failure_raises_auth_error():
    session = _make_session(
        get_resps=[_make_resp(200, _GOOD_AUTHORIZE)],
        post_resps=[_make_resp(500, text="Server Error")],
    )
    with pytest.raises(SimplyFiAuthError):
        await _authenticate(session, "u", "p")


async def test_fetch_appliance_data_propagates_not_found(monkeypatch):
    """A failed match must not be mistaken for an authentication failure."""

    async def _fake_auth(*_args, **_kwargs):
        return _TOKENS

    async def _fake_appliances(*_args, **_kwargs):
        return [{"appliance": _bare_appliance(f"MODEL-{i}")} for i in range(4)]

    async def _fake_programs(*_args, **_kwargs):
        return []

    monkeypatch.setattr(
        "custom_components.candy.client.cloud._authenticate", _fake_auth
    )
    monkeypatch.setattr(
        "custom_components.candy.client.cloud._fetch_appliances", _fake_appliances
    )
    monkeypatch.setattr(
        "custom_components.candy.client.cloud._fetch_downloadable_programs",
        _fake_programs,
    )
    monkeypatch.setattr(
        "custom_components.candy.client.cloud._fetch_dishwasher_downloadable_programs",
        _fake_programs,
    )

    with pytest.raises(SimplyFiApplianceNotFoundError):
        await fetch_appliance_data(
            MagicMock(), "user@example.com", "pass", "192.168.102.211"
        )
