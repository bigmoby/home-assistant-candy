"""Tests for the Simply-Fi cloud client — no live credentials required."""

from __future__ import annotations

import hashlib
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.candy.client.cloud import (
    CloudApplianceData,
    CloudFetchResult,
    SimplyFiAuthError,
    SimplyFiCloudError,
    SimplyFiNoApplianceError,
    _authenticate,
    _fetch_appliances,
    _fetch_dishwasher_downloadable_programs,
    _fetch_downloadable_programs,
    _generate_pkce_pair,
    _resolve_appliances,
    base64url,
    fetch_appliance_data,
    format_appliance_label,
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


def _appliance_entry(
    ip=None,
    key="secret-key",
    programs=None,
    appliance_type="washer",
    model="RO41274DWMSE/1-S",
    mac="AA:BB:CC:DD:EE:FF",
    serial="SN12345678901234",
    brand="candy",
):
    appliance = {
        "mac_address": mac,
        "encryption_key": key,
        "appliance_model": model,
        "sixteen_digits_code": serial,
        "purchase_date": "2024-01-01",
        "interface_type": "RAPIDO_4DIG_STM_NEL",
        "brand": brand,
        "appliance_type": appliance_type,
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


def test_resolve_appliances_by_ip():
    appliances = [_appliance_entry(ip="10.0.0.1"), _appliance_entry(ip="10.0.0.2")]
    result = _resolve_appliances(
        appliances, "10.0.0.1", [], [], frozenset({"washer", "washer_dryer"}), "", ""
    )
    assert isinstance(result, CloudFetchResult)
    assert result.matched is not None
    assert result.matched.mac_address == "AA:BB:CC:DD:EE:FF"
    assert result.matched.encryption_key == "secret-key"
    assert result.matched.downloadable_programs == []
    assert result.matched.brand == "candy"
    assert result.matched.appliance_type == "washer"


def test_resolve_appliances_single_fallback():
    appliances = [_appliance_entry(ip=None)]
    result = _resolve_appliances(
        appliances, "192.168.1.100", [{"id": 99}], [], frozenset(), "", ""
    )
    assert result.matched is not None
    assert result.matched.downloadable_programs == [{"id": 99}]


def test_resolve_appliances_washer_dryer_hoover():
    entry = _appliance_entry(
        ip="10.0.0.1", brand="hoover", appliance_type="washer_dryer"
    )
    result = _resolve_appliances(
        [entry], "10.0.0.1", [], [], frozenset({"washer", "washer_dryer"}), "", ""
    )
    assert result.matched is not None
    assert result.matched.brand == "hoover"
    assert result.matched.appliance_type == "washer_dryer"


def test_resolve_appliances_dishwasher():
    entry = _appliance_entry(ip="10.0.0.1", appliance_type="dishwasher")
    result = _resolve_appliances(
        [entry], "10.0.0.1", [], [{"id": 42}], frozenset({"dishwasher"}), "", ""
    )
    assert result.matched is not None
    assert result.matched.appliance_type == "dishwasher"
    assert result.matched.downloadable_programs == [{"id": 42}]


def test_resolve_appliances_multiple_same_type_returns_candidates():
    appliances = [
        _appliance_entry(model="WASHER-1", mac="AA:BB:CC:DD:EE:01"),
        _appliance_entry(model="WASHER-2", mac="AA:BB:CC:DD:EE:02"),
    ]
    result = _resolve_appliances(
        appliances,
        "10.0.0.99",
        [{"id": 1}],
        [],
        frozenset({"washer", "washer_dryer"}),
        "",
        "",
    )
    assert result.matched is None
    assert [c.appliance_model for c in result.candidates] == ["WASHER-1", "WASHER-2"]


def test_resolve_appliances_mixed_household_auto_matches_by_type():
    """Four appliances of different types (no IP in cloud) auto-match by probed type."""
    appliances = [
        _appliance_entry(model="WM-1", appliance_type="washer"),
        _appliance_entry(model="TD-1", appliance_type="tumble_dryer"),
        _appliance_entry(model="DW-1", appliance_type="dishwasher"),
        _appliance_entry(model="OV-1", appliance_type="oven"),
    ]
    dryer_res = _resolve_appliances(
        appliances,
        "192.168.102.211",
        [{"id": "wm"}],
        [{"id": "dw"}],
        frozenset({"tumble_dryer"}),
        "",
        "",
    )
    assert dryer_res.matched is not None
    assert dryer_res.matched.appliance_model == "TD-1"

    dw_res = _resolve_appliances(
        appliances,
        "192.168.102.212",
        [{"id": "wm"}],
        [{"id": "dw"}],
        frozenset({"dishwasher"}),
        "",
        "",
    )
    assert dw_res.matched is not None
    assert dw_res.matched.appliance_model == "DW-1"
    assert dw_res.matched.downloadable_programs == [{"id": "dw"}]


def test_resolve_appliances_by_known_mac_and_serial():
    appliances = [
        _appliance_entry(
            model="WM-1", mac="AA:BB:CC:DD:EE:01", serial="1111111111111111"
        ),
        _appliance_entry(
            model="WM-2", mac="AA:BB:CC:DD:EE:02", serial="2222222222222222"
        ),
    ]
    by_mac = _resolve_appliances(
        appliances, "10.0.0.99", [], [], frozenset({"washer"}), "aa:bb:cc:dd:ee:02", ""
    )
    assert by_mac.matched is not None
    assert by_mac.matched.appliance_model == "WM-2"

    by_serial = _resolve_appliances(
        appliances, "10.0.0.99", [], [], frozenset({"washer"}), "", "1111111111111111"
    )
    assert by_serial.matched is not None
    assert by_serial.matched.appliance_model == "WM-1"


def test_resolve_appliances_zero_compatible_raises_no_appliance():
    appliances = [_appliance_entry(model="OV-1", appliance_type="oven")]
    with pytest.raises(SimplyFiNoApplianceError):
        _resolve_appliances(
            appliances, "10.0.0.99", [], [], frozenset({"tumble_dryer"}), "", ""
        )

    with pytest.raises(SimplyFiNoApplianceError):
        _resolve_appliances([], "10.0.0.99", [], [], frozenset({"washer"}), "", "")


def test_resolve_appliances_skips_malformed_and_empty_program_washers():
    appliances = [
        {"not_an_appliance": {}},
        "garbage",
        _appliance_entry(model="BROKEN-WM", programs=[]),
        _appliance_entry(model="GOOD-WM"),
    ]
    result = _resolve_appliances(
        appliances, "10.0.0.99", [], [], frozenset({"washer"}), "", ""
    )
    assert result.matched is not None
    assert result.matched.appliance_model == "GOOD-WM"


def test_resolve_appliances_dishwasher_allows_empty_programs():
    appliances = [
        _appliance_entry(model="DW-EMPTY", appliance_type="dishwasher", programs=[])
    ]
    result = _resolve_appliances(
        appliances, "10.0.0.99", [], [], frozenset({"dishwasher"}), "", ""
    )
    assert result.matched is not None
    assert result.matched.appliance_model == "DW-EMPTY"
    assert result.matched.programs == []


def test_resolve_appliances_missing_encryption_key():
    """Missing or empty encryption_key in cloud data is allowed (local transport governs)."""
    appliances = [_appliance_entry(ip="10.0.0.1", key="")]
    result = _resolve_appliances(appliances, "10.0.0.1", [], [], frozenset(), "", "")
    assert result.matched is not None
    assert result.matched.encryption_key == ""

    appliances_none = [_appliance_entry(ip="10.0.0.1", key=None)]
    result_none = _resolve_appliances(
        appliances_none, "10.0.0.1", [], [], frozenset(), "", ""
    )
    assert result_none.matched is not None
    assert result_none.matched.encryption_key == ""


def test_resolve_appliances_exact_match_missing_programs_raises():
    appliances = [_appliance_entry(ip="10.0.0.1", programs=[])]
    with pytest.raises(SimplyFiCloudError, match="missing programs"):
        _resolve_appliances(
            appliances, "10.0.0.1", [], [], frozenset({"washer"}), "", ""
        )


def test_format_appliance_label():
    app = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="",
        appliance_model="RO41274DWMSE/1-S",
        serial_number="SN1234",
        purchase_date="",
        programs=[],
        interface_type="",
        downloadable_programs=[],
        brand="candy",
        appliance_type="washer",
    )
    assert format_appliance_label(app) == "Candy RO41274DWMSE/1-S (AA:BB:CC:DD:EE:FF)"

    app_no_mac = CloudApplianceData(**{**app.__dict__, "mac_address": ""})
    assert format_appliance_label(app_no_mac) == "Candy RO41274DWMSE/1-S (SN1234)"

    app_empty = CloudApplianceData(
        **{
            **app.__dict__,
            "brand": "",
            "appliance_model": "",
            "mac_address": "",
            "serial_number": "",
        }
    )
    assert format_appliance_label(app_empty) == "Unknown appliance"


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
    with pytest.raises(SimplyFiAuthError, match="CIAM authorize failed"):
        await _authenticate(session, "u", "p")

    session_500 = _make_session(get_resps=[_make_resp(503, text="Unavailable")])
    with pytest.raises(SimplyFiCloudError, match="CIAM authorize failed") as exc_info:
        await _authenticate(session_500, "u", "p")
    assert not isinstance(exc_info.value, SimplyFiAuthError)


async def test_authenticate_missing_session_id():
    session = _make_session(get_resps=[_make_resp(200, {})])
    with pytest.raises(SimplyFiCloudError, match="missing session_id"):
        await _authenticate(session, "u", "p")


async def test_authenticate_token_non_200():
    session = _make_session(
        get_resps=[_make_resp(200, _GOOD_AUTHORIZE)],
        post_resps=[_make_resp(500, text="Server Error")],
    )
    with pytest.raises(
        SimplyFiCloudError, match="CIAM token exchange failed"
    ) as exc_info:
        await _authenticate(session, "u", "p")
    assert not isinstance(exc_info.value, SimplyFiAuthError)

    session_401 = _make_session(
        get_resps=[_make_resp(200, _GOOD_AUTHORIZE)],
        post_resps=[_make_resp(401, text="Unauthorized")],
    )
    with pytest.raises(SimplyFiAuthError, match="CIAM token exchange failed"):
        await _authenticate(session_401, "u", "p")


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

    assert isinstance(result, CloudFetchResult)
    assert result.matched is not None
    assert result.matched.encryption_key == "secret-key"
    assert result.matched.downloadable_programs == []


async def test_fetch_appliance_data_skips_unused_catalog_for_dishwasher():
    entry = _appliance_entry(appliance_type="Dishwasher")
    mock_wm = AsyncMock(return_value=[])
    mock_dw = AsyncMock(return_value=[{"id": "dw-1"}])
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
            mock_wm,
        ),
        patch(
            "custom_components.candy.client.cloud._fetch_dishwasher_downloadable_programs",
            mock_dw,
        ),
    ):
        result = await fetch_appliance_data(
            MagicMock(),
            "user@x.com",
            "pass",
            "10.0.0.99",
            expected_types=frozenset({"dishwasher"}),
        )

    mock_wm.assert_not_called()
    mock_dw.assert_called_once()
    assert result.matched is not None
    assert result.matched.appliance_type == "dishwasher"
    assert result.matched.downloadable_programs == [{"id": "dw-1"}]
