"""Tests for custom_components/candy/__init__.py."""

from __future__ import annotations

import copy
from dataclasses import asdict, replace
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import UpdateFailed
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.candy import (
    CONF_KEY_USE_ENCRYPTION,
    DOMAIN,
    SCAN_INTERVAL_ACTIVE,
    SCAN_INTERVAL_RESTING,
    _extract_error_code,
    _make_off_status,
    _offline_dishwasher,
    _offline_oven,
    _offline_tumble_dryer,
    _offline_washing_machine,
    _offline_wine_cooler,
    _register_checkup_listener,
    _register_dishwasher_checkup_listener,
    _register_dishwasher_error_listener,
    _register_dishwasher_warning_listener,
    _register_dryer_checkup_listener,
    _register_dryer_error_listener,
    _register_dryer_warning_listener,
    _register_full_checkup_listener,
    _register_limescale_listener,
    _register_maintenance_notifications,
    _register_stats_refresh_listener,
    _register_wash_error_listener,
    _restore_last_known_statistics,
    _restore_last_known_status,
    async_unload_entry,
)
from custom_components.candy.client.model import (
    CheckUpResult,
    CheckUpState,
    DishwasherProgramPhase,
    DishwasherStatistics,
    DishwasherStatus,
    DryerCycleState,
    DryerProgramState,
    MachineState,
    OvenState,
    OvenStatus,
    TumbleDryerStatus,
    WasherDryerDryTarget,
    WashingMachineStatistics,
    WashingMachineStatus,
    WashProgramState,
    WineCoolerProgram,
    WineCoolerState,
    WineCoolerStatus,
)
from custom_components.candy.const import (
    CHECKUP_SCHEDULE_EVERY_CYCLE,
    CONF_KEY_CHECKUP_ENABLED,
    CONF_KEY_CHECKUP_LAST_DATE,
    CONF_KEY_CHECKUP_LAST_RESULT,
    CONF_KEY_CHECKUP_PENDING,
    CONF_KEY_CHECKUP_SCHEDULE,
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_IS_DISHWASHER,
    CONF_KEY_MAINTENANCE_ENABLED,
    CONF_KEY_MAINTENANCE_FILTER_ENABLED,
    CONF_KEY_MAINTENANCE_LAST_FILTER,
    CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP,
    CONF_KEY_MAINTENANCE_LAST_LIMESCALE,
    CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED,
    CONF_KEY_MODE,
    CONF_KEY_PROGRAM_LANGUAGE,
    CONF_KEY_PROGRAMS,
    CONF_KEY_WATER_HARDNESS,
    DATA_KEY_CLIENT,
    DATA_KEY_COORDINATOR,
    DATA_KEY_DRYER_CHECKUP_UNSUB,
    DATA_KEY_DRYER_ERROR_UNSUB,
    DATA_KEY_DRYER_WARNING_UNSUB,
    DATA_KEY_STATS_COORDINATOR,
    DATA_KEY_WASH_ERROR_UNSUB,
    DATA_KEY_WRITE_PENDING,
    MODE_FULL_CONTROL,
    MODE_READ_ONLY,
    NOTIF_ID_DRYER_FILTER,
    NOTIF_ID_DRYER_WATER_TANK,
    UNIQUE_ID_DISHWASHER,
    UNIQUE_ID_DISHWASHER_PROGRAM_DESCRIPTION,
    UNIQUE_ID_DISHWASHER_TOTAL_CYCLES,
    UNIQUE_ID_OVEN,
    UNIQUE_ID_TUMBLE_DRYER,
    UNIQUE_ID_WASH_DRY_TOTAL_CYCLES,
    UNIQUE_ID_WASH_TOTAL_CYCLES,
    UNIQUE_ID_WASHING_MACHINE,
    UNIQUE_ID_WINE_COOLER,
)

from .common import TEST_IP, init_integration

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

_STATUS_IDLE = """{
  "statusLavatrice": {
    "WiFiStatus": "1", "Err": "0", "MachMd": "1", "Pr": "1", "PrPh": "0",
    "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
    "DelVal": "0", "RemTime": "0", "FillR": "0"
  }
}"""

_STATUS_RUNNING = """{
  "statusLavatrice": {
    "WiFiStatus": "1", "Err": "0", "MachMd": "2", "Pr": "1", "PrPh": "1",
    "PrCode": "136", "SLevel": "2", "Temp": "40", "SpinSp": "8",
    "DelVal": "0", "RemTime": "45", "FillR": "30"
  }
}"""

_STATUS_ERROR_2 = """{
  "statusLavatrice": {
    "WiFiStatus": "1", "Err": "2", "MachMd": "1", "Pr": "1", "PrPh": "0",
    "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
    "DelVal": "0", "RemTime": "0", "FillR": "0"
  }
}"""

_STATUS_ERROR_3 = """{
  "statusLavatrice": {
    "WiFiStatus": "1", "Err": "3", "MachMd": "1", "Pr": "1", "PrPh": "0",
    "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
    "DelVal": "0", "RemTime": "0", "FillR": "0"
  }
}"""

_STATUS_TD_IDLE = """{
  "statusTD": {
    "StatoWiFi": "1", "StatoTD": "1", "CodiceErrore": "0", "Pr": "1", "PrPh": "0",
    "RemTime": "150", "DryLev": "2", "Time": "0", "Rapido": "0",
    "Refresh": "0", "CleanFilter": "0", "WaterTankFull": "0", "DryingManagerLevel": "1",
    "DelVal": "0", "DoorState": "1", "RecipeId": "NULL", "CheckUpState": "0"
  }
}"""

_STATUS_TD_ERROR_3 = """{
  "statusTD": {
    "StatoWiFi": "1", "StatoTD": "7", "CodiceErrore": "E03", "Pr": "1", "PrPh": "0",
    "RemTime": "0", "DryLev": "2", "Time": "0", "Rapido": "0",
    "Refresh": "0", "CleanFilter": "0", "WaterTankFull": "0", "DryingManagerLevel": "1",
    "DelVal": "0", "DoorState": "1", "RecipeId": "NULL", "CheckUpState": "0"
  }
}"""

_STATUS_TD_ERROR_7 = """{
  "statusTD": {
    "StatoWiFi": "1", "StatoTD": "7", "CodiceErrore": "E07", "Pr": "1", "PrPh": "0",
    "RemTime": "0", "DryLev": "2", "Time": "0", "Rapido": "0",
    "Refresh": "0", "CleanFilter": "0", "WaterTankFull": "0", "DryingManagerLevel": "1",
    "DelVal": "0", "DoorState": "1", "RecipeId": "NULL", "CheckUpState": "0"
  }
}"""

_STATS_OK = (
    '{"statusCounters": {"Temp0to30": "318", "Temp40": "70", "Temp60to90": "0"}}'
)

# ---------------------------------------------------------------------------
# _make_off_status — dishwasher and oven branches
# ---------------------------------------------------------------------------


def test_make_off_status_dishwasher():
    status = DishwasherStatus(
        machine_state=MachineState.RUNNING,
        program_phase=DishwasherProgramPhase.WASH,
        program="P1+",
        remaining_minutes=30,
        delayed_start_minutes=None,
        door_open=False,
        door_open_allowed=None,
        eco_mode=False,
        remote_control=True,
        salt_empty=False,
        rinse_aid_empty=False,
        running=True,
        half_load=False,
        extra_dry=False,
        three_in_one=False,
        error_code=None,
        buzzer_level=None,
        water_hardness=None,
        last_cycle_counter=None,
        remember_last_cycle=None,
        auto_clean_warning=False,
        checkup_state=None,
        checkup_result=None,
        r15=0,
        selector_position=None,
    )
    result = _make_off_status(status)
    assert result.machine_state == MachineState.OFF
    assert result.remaining_minutes == 0
    assert result.program == "P1+"


def test_make_off_status_oven():
    status = OvenStatus(
        machine_state=OvenState.HEATING,
        program=1,
        selection=2,
        temp=200.0,
        temp_reached=True,
        program_length_minutes=None,
        remote_control=True,
    )
    result = _make_off_status(status)
    assert result.machine_state == OvenState.IDLE
    assert result.temp == 200.0


# ---------------------------------------------------------------------------
# _restore_last_known_status — one test per device type
# ---------------------------------------------------------------------------


async def test_restore_last_known_status_washing_machine(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="test-restore-wm")
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASHING_MACHINE.format(entry.entry_id),
        config_entry=entry,
    )
    result = _restore_last_known_status(hass, entry.entry_id)
    assert isinstance(result, WashingMachineStatus)
    assert result.machine_state == MachineState.OFF
    assert result.checkup_state is None


async def test_restore_last_known_status_tumble_dryer(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="test-restore-td")
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_TUMBLE_DRYER.format(entry.entry_id),
        config_entry=entry,
    )
    result = _restore_last_known_status(hass, entry.entry_id)
    assert isinstance(result, TumbleDryerStatus)
    assert result.machine_state == MachineState.OFF


async def test_restore_last_known_status_dishwasher(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="test-restore-dw")
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_DISHWASHER.format(entry.entry_id),
        config_entry=entry,
    )
    result = _restore_last_known_status(hass, entry.entry_id)
    assert isinstance(result, DishwasherStatus)
    assert result.machine_state == MachineState.OFF


async def test_restore_last_known_status_oven(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="test-restore-oven")
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_OVEN.format(entry.entry_id),
        config_entry=entry,
    )
    result = _restore_last_known_status(hass, entry.entry_id)
    assert isinstance(result, OvenStatus)
    assert result.machine_state == OvenState.IDLE


async def test_restore_last_known_status_wine_cooler(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="test-restore-wc")
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WINE_COOLER.format(entry.entry_id),
        config_entry=entry,
    )
    result = _restore_last_known_status(hass, entry.entry_id)
    assert isinstance(result, WineCoolerStatus)
    assert result.machine_state == WineCoolerState.OFF


async def test_restore_last_known_status_returns_none_when_no_entity(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="test-restore-none")
    entry.add_to_hass(hass)
    result = _restore_last_known_status(hass, entry.entry_id)
    assert result is None


# ---------------------------------------------------------------------------
# _restore_last_known_statistics
# ---------------------------------------------------------------------------


async def test_restore_last_known_statistics_from_state(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="test-restore-stats")
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASH_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(ent.entity_id, "42")

    dry_ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASH_DRY_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(
        dry_ent.entity_id,
        "25",
        attributes={"cotton_cycles": 15, "synthetic_cycles": 10},
    )

    result = _restore_last_known_statistics(hass, entry.entry_id, False)
    assert result is not None
    assert result.total_cycles == 42
    assert result.total_drying_cycles == 25
    assert result.drying_cotton_cycles == 15
    assert result.drying_synthetic_cycles == 10

    # Test only drying cycles (wash cycles is None)
    entry_dry_only = MockConfigEntry(domain=DOMAIN, unique_id="test-restore-dry-only")
    entry_dry_only.add_to_hass(hass)
    dry_ent_only = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASH_DRY_TOTAL_CYCLES.format(entry_dry_only.entry_id),
        config_entry=entry_dry_only,
    )
    hass.states.async_set(dry_ent_only.entity_id, "30")
    res_dry = _restore_last_known_statistics(hass, entry_dry_only.entry_id, False)
    assert res_dry is not None
    assert res_dry.total_cycles == 0
    assert res_dry.total_drying_cycles == 30

    # Test non-digit state returns None
    entry_invalid = MockConfigEntry(domain=DOMAIN, unique_id="test-restore-invalid")
    entry_invalid.add_to_hass(hass)
    ent_inv = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASH_TOTAL_CYCLES.format(entry_invalid.entry_id),
        config_entry=entry_invalid,
    )
    hass.states.async_set(ent_inv.entity_id, "unknown")
    assert _restore_last_known_statistics(hass, entry_invalid.entry_id, False) is None

    dw_ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_DISHWASHER_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(dw_ent.entity_id, "55")
    dw_result = _restore_last_known_statistics(hass, entry.entry_id, True)
    assert dw_result is not None
    assert dw_result.total_cycles == 55


async def test_restore_last_known_statistics_non_digit_returns_none(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="test-restore-stats-invalid")
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASH_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(ent.entity_id, "unavailable")
    result = _restore_last_known_statistics(hass, entry.entry_id, False)
    assert result is None


# ---------------------------------------------------------------------------
# async_setup_entry — statistics seeded from state machine (line 363)
# ---------------------------------------------------------------------------


async def test_seeded_statistics_on_setup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """When total_cycles state exists before setup, coordinator is seeded without a fetch."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-seeded-stats",
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
        },
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)

    # Pre-register both entities so the restore helpers find them
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASHING_MACHINE.format(entry.entry_id),
        config_entry=entry,
    )
    cycles_ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASH_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(cycles_ent.entity_id, "50")

    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0", text=_STATUS_IDLE
    )

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    stats_coordinator = hass.data[DOMAIN][entry.entry_id].get(
        DATA_KEY_STATS_COORDINATOR
    )
    assert stats_coordinator is not None
    assert stats_coordinator.data.total_cycles == 50


# ---------------------------------------------------------------------------
# update_status — error paths when can_infer_off is False
# ---------------------------------------------------------------------------


async def test_update_fails_when_running_and_timeout(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """When machine is RUNNING and status fetch times out, UpdateFailed is raised."""
    entry = await init_integration(
        hass, aioclient_mock, _STATUS_RUNNING, statistics_response=_STATS_OK
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    with patch(
        "custom_components.candy.client.CandyClient.status_with_retry",
        side_effect=TimeoutError,
    ):
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    assert not coordinator.last_update_success


async def test_update_consecutive_timeouts_resting_to_off(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """When can_infer_off is True, 1st and 2nd timeouts keep last state; 3rd infers OFF."""
    entry = await init_integration(
        hass, aioclient_mock, _STATUS_IDLE, statistics_response=_STATS_OK
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    assert coordinator.data.machine_state == MachineState.IDLE
    assert coordinator.update_interval == SCAN_INTERVAL_ACTIVE

    with patch(
        "custom_components.candy.client.CandyClient.status",
        side_effect=TimeoutError,
    ):
        # 1st timeout: retain last known status, switch to resting interval
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert coordinator.data.machine_state == MachineState.IDLE
        assert coordinator.update_interval == SCAN_INTERVAL_RESTING

        # 2nd timeout: retain last known status, stay on resting interval
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert coordinator.data.machine_state == MachineState.IDLE
        assert coordinator.update_interval == SCAN_INTERVAL_RESTING

        # 3rd timeout: threshold reached, infer OFF
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert coordinator.data.machine_state == MachineState.OFF
        assert coordinator.update_interval == SCAN_INTERVAL_RESTING


async def test_update_consecutive_timeouts_resets_on_success(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Successful poll resets consecutive timeout counter and restores active interval."""
    entry = await init_integration(
        hass, aioclient_mock, _STATUS_IDLE, statistics_response=_STATS_OK
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    with patch(
        "custom_components.candy.client.CandyClient.status",
        side_effect=TimeoutError,
    ):
        # 2 consecutive timeouts
        for _ in range(2):
            await coordinator.async_refresh()
            await hass.async_block_till_done()

    assert coordinator.data.machine_state == MachineState.IDLE
    assert coordinator.update_interval == SCAN_INTERVAL_RESTING

    # Successful poll restores active interval
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.data.machine_state == MachineState.IDLE
    assert coordinator.update_interval == SCAN_INTERVAL_ACTIVE


async def test_update_raises_update_failed_on_generic_exception(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Any non-network exception from status_with_retry is wrapped in UpdateFailed."""
    entry = await init_integration(
        hass, aioclient_mock, _STATUS_RUNNING, statistics_response=_STATS_OK
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    with patch(
        "custom_components.candy.client.CandyClient.status_with_retry",
        side_effect=RuntimeError("unexpected"),
    ):
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    assert not coordinator.last_update_success


# ---------------------------------------------------------------------------
# update_statistics — error with cache fallback (lines 342-348)
# ---------------------------------------------------------------------------


async def test_stats_error_returns_cached_value(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """When statistics fetch fails but cache exists, coordinator returns cached data."""
    entry = await init_integration(
        hass, aioclient_mock, _STATUS_RUNNING, statistics_response=_STATS_OK
    )
    stats_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_STATS_COORDINATOR]
    assert stats_coordinator is not None
    first_data = stats_coordinator.data

    with patch(
        "custom_components.candy.client.CandyClient.statistics_with_retry",
        side_effect=TimeoutError,
    ):
        await stats_coordinator.async_request_refresh()
        await hass.async_block_till_done()

    assert stats_coordinator.data == first_data
    assert stats_coordinator.last_update_success


# ---------------------------------------------------------------------------
# Maintenance notification (line 450)
# ---------------------------------------------------------------------------


async def test_maintenance_notification_fires_when_due(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Persistent notification is created when a maintenance counter reaches zero."""
    # total_cycles=388 (from _STATS_OK), last=288 → elapsed=100 == threshold → due
    entry = await init_integration(
        hass,
        aioclient_mock,
        _STATUS_IDLE,
        statistics_response=_STATS_OK,
        extra_config_data={
            CONF_KEY_MAINTENANCE_ENABLED: True,
            CONF_KEY_WATER_HARDNESS: 2,
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 288,
        },
    )
    stats_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_STATS_COORDINATOR]

    with patch("custom_components.candy.pn_async_create") as mock_notify:
        stats_coordinator.async_set_updated_data(stats_coordinator.data)
        await hass.async_block_till_done()

    mock_notify.assert_called()


# ---------------------------------------------------------------------------
# Washing Machine Error Notifications
# ---------------------------------------------------------------------------


async def test_wash_error_notification_posted_on_startup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """When washing machine starts up with an active error, notification is immediately posted."""
    with patch("custom_components.candy.pn_async_create") as mock_notify:
        entry = await init_integration(
            hass,
            aioclient_mock,
            _STATUS_ERROR_2,
            statistics_response=_STATS_OK,
        )
    mock_notify.assert_called_once()
    assert (
        mock_notify.call_args.kwargs["notification_id"]
        == f"candy_{entry.entry_id}_wash_error"
    )
    assert "E02" in mock_notify.call_args.kwargs["title"]
    assert "E02-Troubles with loading water" in mock_notify.call_args.args[1]


async def test_wash_error_notification_lifecycle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Notification created on error, updated on error change, dismissed when cleared."""
    entry = await init_integration(
        hass,
        aioclient_mock,
        _STATUS_IDLE,
        statistics_response=_STATS_OK,
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    with (
        patch("custom_components.candy.pn_async_create") as mock_notify,
        patch("custom_components.candy.pn_async_dismiss") as mock_dismiss,
    ):
        # 1. Error occurs (Err: 2)
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0", text=_STATUS_ERROR_2
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        mock_notify.assert_called_once()
        assert (
            mock_notify.call_args.kwargs["notification_id"]
            == f"candy_{entry.entry_id}_wash_error"
        )
        assert "E02" in mock_notify.call_args.kwargs["title"]
        mock_dismiss.assert_not_called()

        # 2. Same error stays (Err: 2) -> no duplicate call
        mock_notify.reset_mock()
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        mock_notify.assert_not_called()
        mock_dismiss.assert_not_called()

        # 3. New error occurs (Err: 3) -> updated notification
        mock_notify.reset_mock()
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0", text=_STATUS_ERROR_3
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        mock_notify.assert_called_once()
        assert (
            mock_notify.call_args.kwargs["notification_id"]
            == f"candy_{entry.entry_id}_wash_error"
        )
        assert "E03" in mock_notify.call_args.kwargs["title"]
        mock_dismiss.assert_not_called()

        # 4. Error cleared (Err: 0) -> notification dismissed
        mock_notify.reset_mock()
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0", text=_STATUS_IDLE
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        mock_notify.assert_not_called()
        mock_dismiss.assert_called_once_with(hass, f"candy_{entry.entry_id}_wash_error")

        # 5. Stays cleared (Err: 0) -> dismiss not called again
        mock_dismiss.reset_mock()
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        mock_dismiss.assert_not_called()


async def test_wash_error_notification_respects_language(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Notification text matches configured wizard language."""
    with patch("custom_components.candy.pn_async_create") as mock_notify:
        await init_integration(
            hass,
            aioclient_mock,
            _STATUS_ERROR_2,
            statistics_response=_STATS_OK,
            extra_config_data={CONF_KEY_PROGRAM_LANGUAGE: "it"},
        )
    mock_notify.assert_called_once()
    assert mock_notify.call_args.kwargs["title"] == "Errore lavatrice: E02"
    assert "E02-Problema di carico acqua" in mock_notify.call_args.args[1]


async def test_wash_error_notification_unknown_code(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Unknown error code does not create notification and logs warning."""
    status_err_99 = """{
      "statusLavatrice": {
        "WiFiStatus": "1", "Err": "99", "MachMd": "1", "Pr": "1", "PrPh": "0",
        "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
        "DelVal": "0", "RemTime": "0", "FillR": "0"
      }
    }"""
    with (
        patch("custom_components.candy.pn_async_create") as mock_notify,
        patch("custom_components.candy._LOGGER.warning") as mock_warn,
    ):
        await init_integration(
            hass,
            aioclient_mock,
            status_err_99,
            statistics_response=_STATS_OK,
        )
    mock_notify.assert_not_called()
    mock_warn.assert_called_with("Unknown washing machine error code: %s", 99)


async def test_wash_error_listener_unloaded(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Wash error listener is cleaned up when entry is unloaded."""
    entry = await init_integration(
        hass,
        aioclient_mock,
        _STATUS_IDLE,
        statistics_response=_STATS_OK,
    )
    assert DATA_KEY_WASH_ERROR_UNSUB in hass.data[DOMAIN][entry.entry_id]

    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.entry_id not in hass.data.get(DOMAIN, {})


async def test_wash_error_notification_unknown_code_on_update(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Unknown error code appearing on status update logs warning and skips notification."""
    entry = await init_integration(
        hass,
        aioclient_mock,
        _STATUS_IDLE,
        statistics_response=_STATS_OK,
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    status_err_99 = """{
      "statusLavatrice": {
        "WiFiStatus": "1", "Err": "99", "MachMd": "6", "Pr": "1", "PrPh": "0",
        "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
        "DelVal": "0", "RemTime": "0", "FillR": "0"
      }
    }"""

    with (
        patch("custom_components.candy.pn_async_create") as mock_notify,
        patch("custom_components.candy._LOGGER.warning") as mock_warn,
    ):
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_err_99
        )
        aioclient_mock.get(
            f"http://{TEST_IP}/http-prepareStatistics.json?encrypted=0",
            text='{"response":"SUCCESS"}',
        )
        aioclient_mock.get(
            f"http://{TEST_IP}/http-getStatistics.json?encrypted=0",
            text=_STATS_OK,
        )
        await coordinator.async_request_refresh()
        await hass.async_block_till_done()

    mock_notify.assert_not_called()
    mock_warn.assert_called_with("Unknown washing machine error code: %s", 99)


def test_wash_error_listener_handles_none_status(hass: HomeAssistant):
    """Wash error listener safely ignores None coordinator data on update."""
    mock_coordinator = MagicMock()
    mock_coordinator.data = None
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener
    mock_entry = MagicMock()
    mock_entry.entry_id = "test-entry"
    mock_entry.data = {}

    unsub = _register_wash_error_listener(hass, mock_entry, mock_coordinator)
    assert callable(unsub)
    assert listener_cb is not None

    with patch("custom_components.candy.pn_async_create") as mock_notify:
        listener_cb()

    mock_notify.assert_not_called()


def test_checkup_listener_handles_none_status(hass: HomeAssistant):
    """Checkup listener safely ignores None coordinator data on update."""
    mock_coordinator = MagicMock()
    mock_coordinator.data = None
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener
    mock_entry = MagicMock()
    mock_entry.data = {}

    unsub = _register_checkup_listener(hass, mock_entry, mock_coordinator)
    assert callable(unsub)
    assert listener_cb is not None
    listener_cb()


def test_stats_refresh_listener_handles_none_status(hass: HomeAssistant):
    """Stats refresh listener safely ignores None coordinator data on update."""
    mock_coordinator = MagicMock()
    mock_coordinator.data = None
    mock_stats_coordinator = MagicMock()
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener
    mock_entry = MagicMock()

    unsub = _register_stats_refresh_listener(
        hass, mock_entry, mock_coordinator, mock_stats_coordinator
    )
    assert callable(unsub)
    assert listener_cb is not None
    listener_cb()
    mock_stats_coordinator.async_request_refresh.assert_not_called()


async def test_update_statistics_raises_when_no_restored_stats_and_fetch_fails(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """When machine is not off, no restored stats exist, and statistics fetch fails, UpdateFailed is raised."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0", text=_STATUS_IDLE
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json?encrypted=0",
        exc=aiohttp.ClientError("Failed to fetch statistics"),
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="stats_fail_test",
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_PASSWORD: "",
            CONF_KEY_USE_ENCRYPTION: False,
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert DATA_KEY_STATS_COORDINATOR not in hass.data[DOMAIN][entry.entry_id]


async def test_dryer_error_notification_posted_on_startup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """When tumble dryer starts up with an active error, notification is immediately posted."""
    with patch("custom_components.candy.pn_async_create") as mock_notify:
        entry = await init_integration(
            hass,
            aioclient_mock,
            _STATUS_TD_ERROR_3,
        )
    mock_notify.assert_called_once()
    assert (
        mock_notify.call_args.kwargs["notification_id"]
        == f"candy_{entry.entry_id}_dryer_error"
    )
    assert "E03" in mock_notify.call_args.kwargs["title"]
    assert "The water tank is full" in mock_notify.call_args.args[1]


async def test_dryer_error_notification_lifecycle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Dryer notification created on error, updated on error change, dismissed when cleared."""
    entry = await init_integration(
        hass,
        aioclient_mock,
        _STATUS_TD_IDLE,
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    with (
        patch("custom_components.candy.pn_async_create") as mock_notify,
        patch("custom_components.candy.pn_async_dismiss") as mock_dismiss,
    ):
        # 1. Error occurs (E03)
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0", text=_STATUS_TD_ERROR_3
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        mock_notify.assert_called_once()
        assert (
            mock_notify.call_args.kwargs["notification_id"]
            == f"candy_{entry.entry_id}_dryer_error"
        )
        assert "E03" in mock_notify.call_args.kwargs["title"]
        mock_dismiss.assert_not_called()

        # 2. Same error stays (E03) -> no duplicate call
        mock_notify.reset_mock()
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        mock_notify.assert_not_called()
        mock_dismiss.assert_not_called()

        # 3. New error occurs (E07) -> updated notification
        mock_notify.reset_mock()
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0", text=_STATUS_TD_ERROR_7
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        mock_notify.assert_called_once()
        assert (
            mock_notify.call_args.kwargs["notification_id"]
            == f"candy_{entry.entry_id}_dryer_error"
        )
        assert "E07" in mock_notify.call_args.kwargs["title"]
        mock_dismiss.assert_not_called()

        # 4. Error cleared (0) -> notification dismissed
        mock_notify.reset_mock()
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0", text=_STATUS_TD_IDLE
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        mock_notify.assert_not_called()
        mock_dismiss.assert_called_once_with(
            hass, f"candy_{entry.entry_id}_dryer_error"
        )


async def test_dryer_error_notification_respects_language(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Dryer notification text matches configured language."""
    with patch("custom_components.candy.pn_async_create") as mock_notify:
        await init_integration(
            hass,
            aioclient_mock,
            _STATUS_TD_ERROR_3,
            extra_config_data={CONF_KEY_PROGRAM_LANGUAGE: "it"},
        )
    mock_notify.assert_called_once()
    assert mock_notify.call_args.kwargs["title"] == "Errore asciugatrice: E03"
    assert "Tanica raccolta acqua piena" in mock_notify.call_args.args[1]


async def test_dryer_error_notification_unknown_code(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Unknown dryer error code logs warning and does not notify."""
    status_err_99 = """{
      "statusTD": {
        "StatoWiFi": "1", "StatoTD": "7", "CodiceErrore": "E99", "Pr": "1", "PrPh": "0",
        "RemTime": "0", "DryLev": "2", "Time": "0", "Rapido": "0",
        "Refresh": "0", "CleanFilter": "0", "WaterTankFull": "0", "DryingManagerLevel": "1",
        "DelVal": "0", "DoorState": "1", "RecipeId": "NULL", "CheckUpState": "0"
      }
    }"""
    with (
        patch("custom_components.candy.pn_async_create") as mock_notify,
        patch("custom_components.candy._LOGGER.warning") as mock_warn,
    ):
        await init_integration(
            hass,
            aioclient_mock,
            status_err_99,
        )
    mock_notify.assert_not_called()
    mock_warn.assert_called_with("Unknown tumble dryer error code: %s", 99)


async def test_dryer_error_listener_unloaded(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Dryer error listener is cleaned up when entry is unloaded."""
    entry = await init_integration(
        hass,
        aioclient_mock,
        _STATUS_TD_IDLE,
    )
    assert DATA_KEY_DRYER_ERROR_UNSUB in hass.data[DOMAIN][entry.entry_id]

    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.entry_id not in hass.data.get(DOMAIN, {})


def test_dryer_error_listener_handles_none_status(hass: HomeAssistant):
    """Dryer error listener safely handles None coordinator data."""
    mock_coordinator = MagicMock()
    mock_coordinator.data = None
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener
    mock_entry = MagicMock()
    mock_entry.entry_id = "test-entry"
    mock_entry.data = {}

    unsub = _register_dryer_error_listener(hass, mock_entry, mock_coordinator)
    assert callable(unsub)
    assert listener_cb is not None

    with patch("custom_components.candy.pn_async_create") as mock_notify:
        listener_cb()

    mock_notify.assert_not_called()


_STATUS_TD_CLEAN_FILTER = """{
  "statusTD": {
    "StatoWiFi": "1", "StatoTD": "1", "CodiceErrore": "0", "Pr": "1", "PrPh": "0",
    "RemTime": "150", "DryLev": "2", "Time": "0", "Rapido": "0",
    "Refresh": "0", "CleanFilter": "1", "WaterTankFull": "0", "DryingManagerLevel": "1",
    "DelVal": "0", "DoorState": "1", "RecipeId": "NULL", "CheckUpState": "0"
  }
}"""

_STATUS_TD_WATER_TANK_FULL = """{
  "statusTD": {
    "StatoWiFi": "1", "StatoTD": "1", "CodiceErrore": "0", "Pr": "1", "PrPh": "0",
    "RemTime": "150", "DryLev": "2", "Time": "0", "Rapido": "0",
    "Refresh": "0", "CleanFilter": "0", "WaterTankFull": "1", "DryingManagerLevel": "1",
    "DelVal": "0", "DoorState": "1", "RecipeId": "NULL", "CheckUpState": "0"
  }
}"""

_STATUS_TD_BOTH_WARNINGS = """{
  "statusTD": {
    "StatoWiFi": "1", "StatoTD": "1", "CodiceErrore": "0", "Pr": "1", "PrPh": "0",
    "RemTime": "150", "DryLev": "2", "Time": "0", "Rapido": "0",
    "Refresh": "0", "CleanFilter": "1", "WaterTankFull": "1", "DryingManagerLevel": "1",
    "DelVal": "0", "DoorState": "1", "RecipeId": "NULL", "CheckUpState": "0"
  }
}"""


async def test_dryer_warning_notifications_clean_filter_lifecycle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Clean filter notification is created when CleanFilter=1 and dismissed when 0."""
    entry = await init_integration(hass, aioclient_mock, _STATUS_TD_IDLE)
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    with (
        patch("custom_components.candy.pn_async_create") as mock_notify,
        patch("custom_components.candy.pn_async_dismiss") as mock_dismiss,
    ):
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0",
            text=_STATUS_TD_CLEAN_FILTER,
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        mock_notify.assert_called_once()
        _, kwargs = mock_notify.call_args
        assert kwargs["notification_id"] == NOTIF_ID_DRYER_FILTER.format(entry.entry_id)
        mock_dismiss.assert_not_called()

        mock_notify.reset_mock()
        mock_dismiss.reset_mock()

        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0",
            text=_STATUS_TD_IDLE,
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        mock_notify.assert_not_called()
        mock_dismiss.assert_called_once_with(
            hass, NOTIF_ID_DRYER_FILTER.format(entry.entry_id)
        )


async def test_dryer_warning_notifications_water_tank_lifecycle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Water tank full notification is created when WaterTankFull=1 and dismissed when 0."""
    entry = await init_integration(hass, aioclient_mock, _STATUS_TD_IDLE)
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    with (
        patch("custom_components.candy.pn_async_create") as mock_notify,
        patch("custom_components.candy.pn_async_dismiss") as mock_dismiss,
    ):
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0",
            text=_STATUS_TD_WATER_TANK_FULL,
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        mock_notify.assert_called_once()
        _, kwargs = mock_notify.call_args
        assert kwargs["notification_id"] == NOTIF_ID_DRYER_WATER_TANK.format(
            entry.entry_id
        )
        mock_dismiss.assert_not_called()

        mock_notify.reset_mock()
        mock_dismiss.reset_mock()

        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0",
            text=_STATUS_TD_IDLE,
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        mock_notify.assert_not_called()
        mock_dismiss.assert_called_once_with(
            hass, NOTIF_ID_DRYER_WATER_TANK.format(entry.entry_id)
        )


async def test_dryer_warning_on_startup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Starting HA with warning flags active creates notifications immediately."""
    with patch("custom_components.candy.pn_async_create") as mock_notify:
        entry = await init_integration(hass, aioclient_mock, _STATUS_TD_BOTH_WARNINGS)

    assert mock_notify.call_count == 2
    notif_ids = {call.kwargs["notification_id"] for call in mock_notify.call_args_list}
    assert NOTIF_ID_DRYER_FILTER.format(entry.entry_id) in notif_ids
    assert NOTIF_ID_DRYER_WATER_TANK.format(entry.entry_id) in notif_ids


async def test_dryer_listeners_unloaded(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Dryer warning and checkup listeners are cleaned up when entry is unloaded."""
    entry = await init_integration(
        hass,
        aioclient_mock,
        _STATUS_TD_IDLE,
    )
    assert DATA_KEY_DRYER_ERROR_UNSUB in hass.data[DOMAIN][entry.entry_id]
    assert DATA_KEY_DRYER_WARNING_UNSUB in hass.data[DOMAIN][entry.entry_id]
    assert DATA_KEY_DRYER_CHECKUP_UNSUB in hass.data[DOMAIN][entry.entry_id]

    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.entry_id not in hass.data.get(DOMAIN, {})


async def test_async_unload_entry_failure(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    with patch.object(
        hass.config_entries,
        "async_unload_platforms",
        AsyncMock(return_value=False),
    ):
        res = await async_unload_entry(hass, entry)
        assert res is False


def test_make_off_status_wine_cooler():
    wc_status = WineCoolerStatus(
        machine_state=WineCoolerState.ON,
        program=WineCoolerProgram.RED_WINE,
        temp=16,
        light=False,
        error=None,
        remote_control=True,
    )
    off_status = _make_off_status(wc_status)
    assert off_status.machine_state == WineCoolerState.OFF


async def test_coordinator_off_state_consecutive_timeout(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await init_integration(
        hass,
        aioclient_mock,
        _STATUS_IDLE,
        statistics_response='{"statusCounters": {"Program1": "10"}}',
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    aioclient_mock.clear_requests()
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0",
        exc=aiohttp.ClientError,
    )
    # 3 consecutive timeouts transition to OFF
    for _ in range(3):
        await coordinator.async_refresh()
    assert coordinator.data.machine_state == MachineState.OFF

    # 4th timeout while already in OFF triggers lines 408-410
    await coordinator.async_refresh()
    assert coordinator.data.machine_state == MachineState.OFF
    assert coordinator.update_interval == SCAN_INTERVAL_RESTING


async def test_stats_fetch_update_failed_when_no_prior_stats(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0",
        text=_STATUS_IDLE,
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json?encrypted=0",
        exc=aiohttp.ClientError,
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Integration sets up, but stats coordinator is absent because first fetch failed without cached stats
    assert DATA_KEY_STATS_COORDINATOR not in hass.data[DOMAIN][entry.entry_id]


def test_dryer_warning_and_checkup_null_data(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    mock_coordinator = MagicMock()
    mock_coordinator.data = None
    warning_cb = None
    checkup_cb = None

    def _capture_warning(cb):
        nonlocal warning_cb
        warning_cb = cb
        return MagicMock()

    def _capture_checkup(cb):
        nonlocal checkup_cb
        checkup_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_warning
    _register_dryer_warning_listener(hass, entry, mock_coordinator)
    assert warning_cb is not None
    # Test line 1052: status is None returns early
    warning_cb()

    mock_coordinator.async_add_listener = _capture_checkup
    mock_client = MagicMock()
    _register_dryer_checkup_listener(hass, entry, mock_coordinator, mock_client)
    assert checkup_cb is not None
    # Test line 1104: status is None returns early
    checkup_cb()


_STATUS_TD_CHECKUP_RUNNING = """{
  "statusTD": {
    "StatoWiFi": "1", "StatoTD": "2", "CodiceErrore": "0", "Pr": "1", "PrPh": "0",
    "RemTime": "0", "DryLev": "2", "Time": "0", "Rapido": "0",
    "Refresh": "0", "CleanFilter": "0", "WaterTankFull": "0", "DryingManagerLevel": "1",
    "DelVal": "0", "DoorState": "1", "RecipeId": "NULL", "CheckUpState": "1"
  }
}"""

_STATUS_TD_CHECKUP_COMPLETED = """{
  "statusTD": {
    "StatoWiFi": "1", "StatoTD": "1", "CodiceErrore": "0", "Pr": "1", "PrPh": "0",
    "RemTime": "0", "DryLev": "2", "Time": "0", "Rapido": "0",
    "Refresh": "0", "CleanFilter": "0", "WaterTankFull": "0", "DryingManagerLevel": "1",
    "DelVal": "0", "DoorState": "1", "RecipeId": "NULL", "CheckUpState": "2"
  }
}"""


async def test_dryer_checkup_reset_failure_logs_warning(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await init_integration(
        hass,
        aioclient_mock,
        _STATUS_TD_CHECKUP_RUNNING,
        extra_config_data={
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_INTERFACE_TYPE: "TD_DIGIT_A",
        },
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    client = hass.data[DOMAIN][entry.entry_id][DATA_KEY_CLIENT]

    with (
        patch.object(
            client, "send_command", side_effect=RuntimeError("Command failed")
        ),
        patch("custom_components.candy.asyncio.sleep", new_callable=AsyncMock),
    ):
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0",
            text=_STATUS_TD_CHECKUP_COMPLETED,
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()


async def test_legacy_entry_backfill_missing_keys(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Test legacy config entry without mode or appliance flags is backfilled on setup."""
    status_dishwasher = """{
      "statusDWash": {
        "StatoWiFi": "1", "CodiceErrore": "0", "StatoDWash": "2",
        "Program": "P1", "RemTime": "0", "StartStop": "0"
      }
    }"""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="legacy-dw-entry",
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
        },
    )
    entry.add_to_hass(hass)
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0",
        text=status_dishwasher,
    )
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_MODE] == MODE_READ_ONLY
    assert updated.data[CONF_KEY_IS_DISHWASHER] is True


async def test_dryer_checkup_reset_success(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await init_integration(
        hass,
        aioclient_mock,
        _STATUS_TD_CHECKUP_RUNNING,
        extra_config_data={
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_INTERFACE_TYPE: "TD_DIGIT_A",
        },
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    client = hass.data[DOMAIN][entry.entry_id][DATA_KEY_CLIENT]

    with (
        patch.object(client, "send_command", new_callable=AsyncMock) as mock_send,
        patch(
            "custom_components.candy.asyncio.sleep", new_callable=AsyncMock
        ) as mock_sleep,
    ):
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"http://{TEST_IP}/http-read.json?encrypted=0",
            text=_STATUS_TD_CHECKUP_COMPLETED,
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()

        mock_send.assert_awaited()
        mock_sleep.assert_any_await(5)


async def test_migrate_unique_ids_limestone_button(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-migrate-entry",
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
        },
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    old_id = f"{entry.entry_id}-wash_limestone_button"
    entity = registry.async_get_or_create(
        "button",
        DOMAIN,
        old_id,
        config_entry=entry,
    )
    assert entity.unique_id == old_id

    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0", text=_STATUS_IDLE
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json?encrypted=0",
        text='{"response": "OK"}',
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json?encrypted=0",
        text=_STATS_OK,
    )

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    migrated = registry.async_get(entity.entity_id)
    assert migrated.unique_id == f"{entry.entry_id}-wash_limescale_button"


async def test_update_statistics_machine_off_with_cached_stats(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-stats-off-cached",
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
        },
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASHING_MACHINE.format(entry.entry_id),
        config_entry=entry,
    )
    cycles_ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASH_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(cycles_ent.entity_id, "50")

    status_off = """{
      "statusLavatrice": {
        "WiFiStatus": "1", "Err": "0", "MachMd": "0", "Pr": "1", "PrPh": "0",
        "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
        "DelVal": "0", "RemTime": "0", "FillR": "0"
      }
    }"""
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_off)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    stats_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_STATS_COORDINATOR]
    res = await stats_coordinator._async_update_data()
    assert res.total_cycles == 50

    # Write pending skips statistics poll and returns cached data
    hass.data[DOMAIN][entry.entry_id][DATA_KEY_WRITE_PENDING] = 1
    with patch("custom_components.candy._LOGGER.debug") as mock_debug:
        skipped = await stats_coordinator._async_update_data()
        assert skipped.total_cycles == 50
        mock_debug.assert_called_with(
            "Skipping statistics poll: write operation pending"
        )
    hass.data[DOMAIN][entry.entry_id][DATA_KEY_WRITE_PENDING] = 0


async def test_update_statistics_machine_off_without_cached_stats(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-stats-off-nocache",
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
        },
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASHING_MACHINE.format(entry.entry_id),
        config_entry=entry,
    )
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASH_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )

    status_off = """{
      "statusLavatrice": {
        "WiFiStatus": "1", "Err": "0", "MachMd": "0", "Pr": "1", "PrPh": "0",
        "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
        "DelVal": "0", "RemTime": "0", "FillR": "0"
      }
    }"""
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_off)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    stats_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_STATS_COORDINATOR]
    client = hass.data[DOMAIN][entry.entry_id][DATA_KEY_CLIENT]
    main_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    with patch.object(client, "statistics_with_retry", new_callable=AsyncMock) as fetch:
        # An hourly/manual refresh while off is successful but has no counter yet.
        await stats_coordinator.async_refresh()
        assert stats_coordinator.data is None
        assert stats_coordinator.last_update_success is True
        fetch.assert_not_awaited()

        # Once the device wakes, fetch the missing counter without waiting an hour.
        fetch.return_value = WashingMachineStatistics(50, 0, 0, 0)
        awake = _offline_washing_machine()
        awake.machine_state = MachineState.IDLE
        main_coordinator.async_set_updated_data(awake)
        await hass.async_block_till_done()
        fetch.assert_awaited_once()
        assert stats_coordinator.data.total_cycles == 50

        # Switching off again keeps the real counter, without another request.
        main_coordinator.async_set_updated_data(_offline_washing_machine())
        await stats_coordinator.async_refresh()
        assert stats_coordinator.data.total_cycles == 50
        fetch.assert_awaited_once()


async def test_setup_machine_off_without_restored_stats_skips_fetch(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-setup-off-no-stats",
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
        },
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASHING_MACHINE.format(entry.entry_id),
        config_entry=entry,
    )

    status_off = """{
      "statusLavatrice": {
        "WiFiStatus": "1", "Err": "0", "MachMd": "0", "Pr": "1", "PrPh": "0",
        "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
        "DelVal": "0", "RemTime": "0", "FillR": "0"
      }
    }"""
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_off)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    stats_coordinator = hass.data[DOMAIN][entry.entry_id].get(
        DATA_KEY_STATS_COORDINATOR
    )
    assert stats_coordinator is not None
    assert stats_coordinator.data is None


async def test_dw_update_statistics_offline_and_error_paths(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-dw-stats-paths",
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_INTERFACE_TYPE: "DW_BRAVA",
        },
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_DISHWASHER.format(entry.entry_id),
        config_entry=entry,
    )
    cycles_ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_DISHWASHER_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(cycles_ent.entity_id, "42")

    status_dw = """{
      "statusDWash": {
        "StatoWiFi": "1", "CodiceErrore": "0", "StatoDWash": "2",
        "Program": "P1", "RemTime": "30", "StartStop": "1"
      }
    }"""
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_dw)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    dw_stats_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_STATS_COORDINATOR]
    main_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    client = hass.data[DOMAIN][entry.entry_id][DATA_KEY_CLIENT]

    # 1. coordinator.last_update_success = False with cached stats returns cached
    main_coordinator.last_update_success = False
    cached = await dw_stats_coordinator._async_update_data()
    assert cached.total_cycles == 42

    # Dishwasher write pending skips poll and returns cached data
    hass.data[DOMAIN][entry.entry_id][DATA_KEY_WRITE_PENDING] = 1
    with patch("custom_components.candy._LOGGER.debug") as mock_debug:
        skipped_dw = await dw_stats_coordinator._async_update_data()
        assert skipped_dw.total_cycles == 42
        mock_debug.assert_called_with(
            "Skipping dishwasher statistics poll: write operation pending"
        )
    hass.data[DOMAIN][entry.entry_id][DATA_KEY_WRITE_PENDING] = 0

    main_coordinator.last_update_success = True
    main_coordinator.data.machine_state = MachineState.OFF
    cached_off = await dw_stats_coordinator._async_update_data()
    assert cached_off.total_cycles == 42
    main_coordinator.data.machine_state = MachineState.RUNNING

    # 2. coordinator.last_update_success = True, transient total_cycles=0 returns cached
    main_coordinator.last_update_success = True
    with (
        patch.object(
            client,
            "statistics_with_retry",
            new_callable=AsyncMock,
            return_value=DishwasherStatistics(total_cycles=0),
        ),
        patch("custom_components.candy._LOGGER.warning") as mock_warn,
    ):
        res_zero = await dw_stats_coordinator._async_update_data()
        assert res_zero.total_cycles == 42
        mock_warn.assert_called_with(
            "Ignoring transient total_cycles=0 reading; returning last known value (%s).",
            42,
        )

    # 3. exception with cached stats returns cached
    with (
        patch.object(
            client,
            "statistics_with_retry",
            new_callable=AsyncMock,
            side_effect=aiohttp.ClientError("timeout"),
        ),
        patch("custom_components.candy._LOGGER.warning") as mock_warn,
    ):
        res_err = await dw_stats_coordinator._async_update_data()
        assert res_err.total_cycles == 42
        assert "Failed to fetch statistics" in mock_warn.call_args[0][0]


async def test_dw_update_statistics_offline_without_cached_stats(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-dw-stats-nocache",
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_INTERFACE_TYPE: "DW_BRAVA",
        },
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_DISHWASHER.format(entry.entry_id),
        config_entry=entry,
    )
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_DISHWASHER_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )

    status_dw = """{
      "statusDWash": {
        "StatoWiFi": "1", "CodiceErrore": "0", "StatoDWash": "2",
        "Program": "P1", "RemTime": "30", "StartStop": "1"
      }
    }"""
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_dw)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    dw_stats_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_STATS_COORDINATOR]
    main_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    client = hass.data[DOMAIN][entry.entry_id][DATA_KEY_CLIENT]

    # Offline with machine_state == OFF raises UpdateFailed
    main_coordinator.data.machine_state = MachineState.OFF
    with pytest.raises(
        UpdateFailed, match="Dishwasher is offline; statistics unavailable"
    ):
        await dw_stats_coordinator._async_update_data()
    main_coordinator.data.machine_state = MachineState.RUNNING

    # Offline with last_update_success == False raises UpdateFailed
    main_coordinator.last_update_success = False
    with pytest.raises(
        UpdateFailed, match="Dishwasher is offline; statistics unavailable"
    ):
        await dw_stats_coordinator._async_update_data()

    # Exception raises UpdateFailed
    main_coordinator.last_update_success = True
    with (
        patch.object(
            client,
            "statistics_with_retry",
            new_callable=AsyncMock,
            side_effect=aiohttp.ClientError("failed"),
        ),
        pytest.raises(UpdateFailed, match="Error fetching statistics"),
    ):
        await dw_stats_coordinator._async_update_data()


async def test_dw_setup_offline_without_restored_stats_skips_fetch(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-dw-offline-setup",
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_INTERFACE_TYPE: "DW_BRAVA",
            CONF_KEY_MAINTENANCE_ENABLED: True,
        },
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    dw_ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_DISHWASHER.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(dw_ent.entity_id, "off")

    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0",
        exc=aiohttp.ClientError("Offline"),
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json?encrypted=0",
        exc=aiohttp.ClientError("Offline"),
    )

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    stats_coordinator = hass.data[DOMAIN][entry.entry_id].get(
        DATA_KEY_STATS_COORDINATOR
    )
    assert stats_coordinator is not None
    assert stats_coordinator.data is None


async def test_maintenance_notification_hardness_fallback_and_options(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-maint-hardness",
        data={
            CONF_KEY_MAINTENANCE_ENABLED: True,
            CONF_KEY_WATER_HARDNESS: 1,
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: False,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: False,
        },
    )
    entry.add_to_hass(hass)

    status = DishwasherStatus(
        machine_state=MachineState.IDLE,
        program_phase=None,
        program="",
        remaining_minutes=0,
        delayed_start_minutes=None,
        door_open=False,
        door_open_allowed=None,
        eco_mode=False,
        remote_control=False,
        salt_empty=False,
        rinse_aid_empty=False,
        running=False,
        half_load=False,
        extra_dry=False,
        three_in_one=False,
        error_code=None,
        buzzer_level=None,
        water_hardness=None,
        last_cycle_counter=None,
        remember_last_cycle=None,
        auto_clean_warning=False,
        checkup_state=None,
        checkup_result=None,
        r15=0,
        selector_position=None,
    )

    coordinator = MagicMock()
    coordinator.data = status

    stats_coordinator = MagicMock()
    stats_coordinator.data = None
    listener_cb = None

    def _capture(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    stats_coordinator.async_add_listener = _capture

    _register_maintenance_notifications(
        hass, entry, stats_coordinator, coordinator=coordinator
    )
    assert listener_cb is not None
    # stats is None returns early (line 819)
    listener_cb()

    # Test branches of _get_limescale_threshold
    entry_limescale = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-maint-limescale",
        data={
            CONF_KEY_MAINTENANCE_ENABLED: True,
            CONF_KEY_WATER_HARDNESS: 1,
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
        },
    )
    entry_limescale.add_to_hass(hass)

    # 1. status.water_hardness is None (uses config entry hardness 1)
    status_none = copy.copy(status)
    status_none.water_hardness = None
    coordinator.data = status_none
    _register_maintenance_notifications(
        hass, entry_limescale, stats_coordinator, coordinator=coordinator
    )

    # 2. status.water_hardness < 0 (uses config entry hardness 1)
    status_negative = copy.copy(status)
    status_negative.water_hardness = -1
    coordinator.data = status_negative
    _register_maintenance_notifications(
        hass, entry_limescale, stats_coordinator, coordinator=coordinator
    )

    # 3. status.water_hardness >= len(MAINTENANCE_HARDNESS_THRESHOLDS)
    status_too_large = copy.copy(status)
    status_too_large.water_hardness = 999
    coordinator.data = status_too_large
    _register_maintenance_notifications(
        hass, entry_limescale, stats_coordinator, coordinator=coordinator
    )

    # 4. status.water_hardness valid
    status_valid = copy.copy(status)
    status_valid.water_hardness = 3
    coordinator.data = status_valid
    _register_maintenance_notifications(
        hass, entry_limescale, stats_coordinator, coordinator=coordinator
    )

    # 5. coordinator is None
    _register_maintenance_notifications(
        hass, entry_limescale, stats_coordinator, coordinator=None
    )

    # 6. config_entry water_hardness >= len(thresholds) clamped to len - 1
    entry_clamped = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-maint-clamped",
        data={
            CONF_KEY_MAINTENANCE_ENABLED: True,
            CONF_KEY_WATER_HARDNESS: 99,
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
        },
    )
    _register_maintenance_notifications(
        hass, entry_clamped, stats_coordinator, coordinator=None
    )


async def test_dishwasher_maintenance_notifications_inferred_from_coordinator(
    hass: HomeAssistant,
):
    """When CONF_KEY_IS_DISHWASHER is absent, _register_maintenance_notifications
    infers dishwasher from coordinator.data.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-dw-maint-inferred",
        data={
            CONF_KEY_MAINTENANCE_ENABLED: True,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: True,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 0,
        },
    )
    entry.add_to_hass(hass)

    status = DishwasherStatus(
        machine_state=MachineState.IDLE,
        program_phase=None,
        program="P1",
        remaining_minutes=0,
        delayed_start_minutes=None,
        door_open=False,
        door_open_allowed=None,
        eco_mode=False,
        remote_control=True,
        salt_empty=False,
        rinse_aid_empty=False,
        running=False,
        half_load=False,
        extra_dry=False,
        three_in_one=False,
        error_code=None,
        buzzer_level=None,
        water_hardness=None,
        last_cycle_counter=None,
        remember_last_cycle=None,
        auto_clean_warning=False,
        checkup_state=None,
        checkup_result=None,
        r15=0,
        selector_position=None,
    )
    coordinator = MagicMock()
    coordinator.data = status

    stats_coordinator = MagicMock()
    stats_coordinator.data = DishwasherStatistics(total_cycles=30)
    listener_cb = None

    def _capture(cb):
        nonlocal listener_cb
        listener_cb = cb
        return lambda: None

    stats_coordinator.async_add_listener = _capture

    with patch("custom_components.candy.pn_async_create") as mock_pn:
        _register_maintenance_notifications(
            hass, entry, stats_coordinator, coordinator=coordinator
        )
        assert listener_cb is not None
        listener_cb()
        assert mock_pn.call_count == 1
        assert "filter" in mock_pn.call_args[1]["notification_id"]


async def test_dishwasher_warning_listener_lifecycle(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="test-dw-warnings", data={})
    entry.add_to_hass(hass)

    dw_status_empty = DishwasherStatus(
        machine_state=MachineState.RUNNING,
        program_phase=None,
        program="",
        remaining_minutes=0,
        delayed_start_minutes=None,
        door_open=False,
        door_open_allowed=None,
        eco_mode=False,
        remote_control=False,
        salt_empty=True,
        rinse_aid_empty=True,
        running=True,
        half_load=False,
        extra_dry=False,
        three_in_one=False,
        error_code=None,
        buzzer_level=None,
        water_hardness=None,
        last_cycle_counter=None,
        remember_last_cycle=None,
        auto_clean_warning=False,
        checkup_state=None,
        checkup_result=None,
        r15=0,
        selector_position=None,
    )

    coordinator = MagicMock()
    coordinator.data = dw_status_empty
    listener_cb = None

    def _capture(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    coordinator.async_add_listener = _capture

    # 1. Startup with both salt & rinse empty creates notifications
    with patch("custom_components.candy.pn_async_create") as mock_create:
        _register_dishwasher_warning_listener(hass, entry, coordinator)
        assert mock_create.call_count == 2

    assert listener_cb is not None

    # 2. Status is None returns early
    coordinator.data = None
    listener_cb()

    # 3. Dismissal when salt & rinse become full
    dw_status_full = copy.copy(dw_status_empty)
    dw_status_full.salt_empty = False
    dw_status_full.rinse_aid_empty = False
    coordinator.data = dw_status_full

    with patch("custom_components.candy.pn_async_dismiss") as mock_dismiss:
        listener_cb()
        assert mock_dismiss.call_count == 2

    # 4. Transitions back to empty creates notifications
    coordinator.data = dw_status_empty
    with patch("custom_components.candy.pn_async_create") as mock_create:
        listener_cb()
        assert mock_create.call_count == 2


async def test_dishwasher_checkup_completion_and_failure_and_storage_fallback(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-dw-checkup-comp",
        data={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 100,
            CONF_KEY_INTERFACE_TYPE: "DW_BRAVA",
        },
    )
    entry.add_to_hass(hass)

    status_running = DishwasherStatus(
        machine_state=MachineState.RUNNING,
        program_phase=None,
        program="P1",
        remaining_minutes=5,
        delayed_start_minutes=None,
        door_open=False,
        door_open_allowed=None,
        eco_mode=False,
        remote_control=True,
        salt_empty=False,
        rinse_aid_empty=False,
        running=True,
        half_load=False,
        extra_dry=False,
        three_in_one=False,
        error_code=None,
        buzzer_level=None,
        water_hardness=None,
        last_cycle_counter=None,
        remember_last_cycle=None,
        auto_clean_warning=False,
        checkup_state=CheckUpState.RUNNING,
        checkup_result=None,
        r15=0,
        selector_position=None,
    )
    status_completed = copy.copy(status_running)
    status_completed.checkup_state = CheckUpState.COMPLETED
    status_completed.checkup_result = CheckUpResult.OK

    coordinator = MagicMock()
    coordinator.data = status_running
    listener_cb = None

    def _capture(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    coordinator.async_add_listener = _capture

    client = MagicMock()
    client.send_command = AsyncMock(side_effect=RuntimeError("Reset command failed"))

    stats_coordinator = MagicMock()
    stats_coordinator.data = None
    stats_coordinator.async_request_refresh = AsyncMock()

    # Pre-populate registry with 50 cycles so _restore_last_known_statistics finds 50 (< baseline 100)
    registry = er.async_get(hass)
    cycles_ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_DISHWASHER_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(cycles_ent.entity_id, "50")

    _register_dishwasher_checkup_listener(
        hass, entry, coordinator, client, stats_coordinator=stats_coordinator
    )
    assert listener_cb is not None

    # Status None returns early
    coordinator.data = None
    listener_cb()

    # Transition to COMPLETED with client failure and total (50) < baseline (100)
    coordinator.data = status_completed
    with (
        patch("custom_components.candy._LOGGER.warning") as mock_warn,
        patch("custom_components.candy.asyncio.sleep", new_callable=AsyncMock),
    ):
        listener_cb()
        await hass.async_block_till_done()

        warn_messages = [call[0][0] for call in mock_warn.call_args_list]
        assert any(
            "Failed to reset dishwasher check-up state" in m for m in warn_messages
        )
        assert any(
            "Ignoring cycle count %s lower than current baseline %s" in m
            for m in warn_messages
        )

    # 1. remote_control is False and stats_coordinator is None -> neither reset nor stats refresh (1533->exit)
    status_no_rc = copy.copy(status_completed)
    status_no_rc.remote_control = False
    coordinator.data = status_running
    _register_dishwasher_checkup_listener(
        hass, entry, coordinator, client, stats_coordinator=None
    )
    coordinator.data = status_no_rc
    listener_cb()
    await hass.async_block_till_done()

    # 2. remote_control is False and stats_coordinator is not None -> needs_reset is False (1536->1553)
    coordinator.data = status_running
    _register_dishwasher_checkup_listener(
        hass, entry, coordinator, client, stats_coordinator=stats_coordinator
    )
    coordinator.data = status_no_rc
    listener_cb()
    await hass.async_block_till_done()

    # 3. remote_control is True and stats_coordinator is None -> stats_coordinator is None (1553->exit)
    status_rc = copy.copy(status_completed)
    status_rc.remote_control = True
    coordinator.data = status_running
    _register_dishwasher_checkup_listener(
        hass, entry, coordinator, client, stats_coordinator=None
    )
    coordinator.data = status_rc
    with patch("custom_components.candy.asyncio.sleep", new_callable=AsyncMock):
        listener_cb()
        await hass.async_block_till_done()


async def test_dishwasher_error_listener_lifecycle(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="test-dw-error", data={})
    entry.add_to_hass(hass)

    status_idle = DishwasherStatus(
        machine_state=MachineState.OFF,
        program_phase=None,
        program="",
        remaining_minutes=0,
        delayed_start_minutes=None,
        door_open=False,
        door_open_allowed=None,
        eco_mode=False,
        remote_control=False,
        salt_empty=False,
        rinse_aid_empty=False,
        running=False,
        half_load=False,
        extra_dry=False,
        three_in_one=False,
        error_code=None,
        buzzer_level=None,
        water_hardness=None,
        last_cycle_counter=None,
        remember_last_cycle=None,
        auto_clean_warning=False,
        checkup_state=None,
        checkup_result=None,
        r15=0,
        selector_position=None,
    )
    status_error = copy.copy(status_idle)
    status_error.error_code = "E15"

    coordinator = MagicMock()
    coordinator.data = status_idle
    listener_cb = None

    def _capture(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    coordinator.async_add_listener = _capture

    unsub = _register_dishwasher_error_listener(hass, entry, coordinator)
    assert listener_cb is not None

    # Error transition creates notification
    coordinator.data = status_error
    with patch("custom_components.candy.pn_async_create") as mock_create:
        listener_cb()
        assert mock_create.call_count == 1

    unsub()


async def test_full_checkup_completion_dualtech_reset_command(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-fc-dualtech",
        data={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 50,
            CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
        },
    )
    entry.add_to_hass(hass)

    status_running = WashingMachineStatus(
        machine_state=MachineState.RUNNING,
        program_state=WashProgramState.WASH,
        program=1,
        program_code=None,
        temp=0,
        spin_speed=0,
        remaining_minutes=2,
        remote_control=True,
        fill_percent=None,
        error=0,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=CheckUpState.RUNNING,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    status_completed = copy.copy(status_running)
    status_completed.checkup_state = CheckUpState.COMPLETED

    mock_coordinator = MagicMock()
    mock_coordinator.data = status_running
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener

    client = MagicMock()
    client.send_command = AsyncMock()

    stats_coordinator = MagicMock()
    stats_coordinator.data = WashingMachineStatistics(
        total_cycles=60,
        total_drying_cycles=0,
        drying_cotton_cycles=0,
        drying_synthetic_cycles=0,
    )
    stats_coordinator.async_request_refresh = AsyncMock()

    _register_full_checkup_listener(
        hass, entry, mock_coordinator, stats_coordinator, client
    )
    assert listener_cb is not None

    mock_coordinator.data = status_completed
    with patch("custom_components.candy.asyncio.sleep", new_callable=AsyncMock):
        listener_cb()
        await hass.async_block_till_done()

    client.send_command.assert_awaited_once_with("Write=1&StSt=0&PrNm=2")
    assert entry.data[CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP] == 60


async def test_full_checkup_completion_non_dualtech_reset_command(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-fc-standard",
        data={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 50,
            CONF_KEY_INTERFACE_TYPE: "STANDARD_INTERFACE",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
        },
    )
    entry.add_to_hass(hass)

    status_running = WashingMachineStatus(
        machine_state=MachineState.RUNNING,
        program_state=WashProgramState.WASH,
        program=1,
        program_code=None,
        temp=0,
        spin_speed=0,
        remaining_minutes=2,
        remote_control=True,
        fill_percent=None,
        error=0,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=CheckUpState.RUNNING,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    status_completed = copy.copy(status_running)
    status_completed.checkup_state = CheckUpState.COMPLETED

    mock_coordinator = MagicMock()
    mock_coordinator.data = status_running
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener

    client = MagicMock()
    client.send_command = AsyncMock()

    _register_full_checkup_listener(hass, entry, mock_coordinator, None, client)
    assert listener_cb is not None

    mock_coordinator.data = status_completed
    with patch("custom_components.candy.asyncio.sleep", new_callable=AsyncMock):
        listener_cb()
        await hass.async_block_till_done()

    client.send_command.assert_awaited_once_with("Write=1&StSt=0&PrNm=11")


async def test_full_checkup_completion_reset_failure_logs_warning(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-fc-fail",
        data={
            CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
        },
    )
    entry.add_to_hass(hass)

    status_running = WashingMachineStatus(
        machine_state=MachineState.RUNNING,
        program_state=WashProgramState.WASH,
        program=1,
        program_code=None,
        temp=0,
        spin_speed=0,
        remaining_minutes=2,
        remote_control=True,
        fill_percent=None,
        error=0,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=CheckUpState.RUNNING,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    status_completed = copy.copy(status_running)
    status_completed.checkup_state = CheckUpState.COMPLETED

    mock_coordinator = MagicMock()
    mock_coordinator.data = status_running
    mock_coordinator.async_request_refresh = AsyncMock()
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener

    client = MagicMock()
    client.send_command = AsyncMock(side_effect=RuntimeError("Reset failed"))

    _register_full_checkup_listener(hass, entry, mock_coordinator, None, client)

    mock_coordinator.data = status_completed
    with (
        patch("custom_components.candy.asyncio.sleep", new_callable=AsyncMock),
        patch("custom_components.candy._LOGGER.warning") as mock_warn,
    ):
        listener_cb()
        await hass.async_block_till_done()

    assert any(
        "Failed to reset appliance check-up state" in call[0][0]
        for call in mock_warn.call_args_list
    )


async def test_full_checkup_listener_baseline_warning(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-fc-baseline-warn",
        data={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 100,
            CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
        },
    )
    entry.add_to_hass(hass)

    status_running = WashingMachineStatus(
        machine_state=MachineState.RUNNING,
        program_state=WashProgramState.WASH,
        program=1,
        program_code=None,
        temp=0,
        spin_speed=0,
        remaining_minutes=2,
        remote_control=False,
        fill_percent=None,
        error=0,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=CheckUpState.RUNNING,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    status_completed = copy.copy(status_running)
    status_completed.checkup_state = CheckUpState.COMPLETED

    mock_coordinator = MagicMock()
    mock_coordinator.data = status_running
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener

    client = MagicMock()

    stats_coordinator = MagicMock()
    stats_coordinator.data = WashingMachineStatistics(
        total_cycles=50,
        total_drying_cycles=0,
        drying_cotton_cycles=0,
        drying_synthetic_cycles=0,
    )
    stats_coordinator.async_request_refresh = AsyncMock()

    _register_full_checkup_listener(
        hass, entry, mock_coordinator, stats_coordinator, client
    )

    mock_coordinator.data = status_completed
    listener_cb()
    await hass.async_block_till_done()

    assert entry.data[CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP] == 100


async def test_full_checkup_completion_restores_from_storage_when_stats_none(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-fc-restore-storage",
        data={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 50,
            CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
        },
    )
    entry.add_to_hass(hass)

    registry = er.async_get(hass)
    cycles_ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASH_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(cycles_ent.entity_id, "85")

    status_running = WashingMachineStatus(
        machine_state=MachineState.RUNNING,
        program_state=WashProgramState.WASH,
        program=1,
        program_code=None,
        temp=0,
        spin_speed=0,
        remaining_minutes=2,
        remote_control=False,
        fill_percent=None,
        error=0,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=CheckUpState.RUNNING,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    status_completed = copy.copy(status_running)
    status_completed.checkup_state = CheckUpState.COMPLETED

    mock_coordinator = MagicMock()
    mock_coordinator.data = status_running
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener

    client = MagicMock()

    stats_coordinator = MagicMock()
    stats_coordinator.data = None
    stats_coordinator.async_request_refresh = AsyncMock()

    _register_full_checkup_listener(
        hass, entry, mock_coordinator, stats_coordinator, client
    )

    mock_coordinator.data = status_completed
    listener_cb()
    await hass.async_block_till_done()

    assert entry.data[CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP] == 85


async def test_checkup_listener_transitions(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-checkup-transitions",
        data={
            CONF_KEY_CHECKUP_ENABLED: True,
            CONF_KEY_CHECKUP_SCHEDULE: CHECKUP_SCHEDULE_EVERY_CYCLE,
            CONF_KEY_CHECKUP_PENDING: True,
            CONF_KEY_CHECKUP_LAST_RESULT: 0,
        },
    )
    entry.add_to_hass(hass)

    status_running = WashingMachineStatus(
        machine_state=MachineState.RUNNING,
        program_state=WashProgramState.WASH,
        program=1,
        program_code=None,
        temp=0,
        spin_speed=0,
        remaining_minutes=2,
        remote_control=False,
        fill_percent=None,
        error=0,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=CheckUpResult.OK,
        checkup_state=None,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    status_finished = copy.copy(status_running)
    status_finished.machine_state = MachineState.FINISHED1

    mock_coordinator = MagicMock()
    mock_coordinator.data = status_running
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener

    _register_checkup_listener(hass, entry, mock_coordinator)
    assert listener_cb is not None

    # 1. Finished records checkup result
    mock_coordinator.data = status_finished
    listener_cb()
    await hass.async_block_till_done()

    assert entry.data[CONF_KEY_CHECKUP_LAST_RESULT] == CheckUpResult.OK.code
    assert entry.data[CONF_KEY_CHECKUP_PENDING] is False
    assert CONF_KEY_CHECKUP_LAST_DATE in entry.data

    # 2. Running again clears finished_cycle_recorded and when finished records new result
    status_running2 = copy.copy(status_running)
    status_running2.machine_state = MachineState.RUNNING
    status_running2.dis_test_res = CheckUpResult.from_code(2)
    mock_coordinator.data = status_running2
    listener_cb()
    await hass.async_block_till_done()

    status_finished2 = copy.copy(status_running2)
    status_finished2.machine_state = MachineState.FINISHED1
    mock_coordinator.data = status_finished2
    listener_cb()
    await hass.async_block_till_done()

    assert entry.data[CONF_KEY_CHECKUP_LAST_RESULT] == 2

    # 3. Aborted to IDLE
    status_idle = copy.copy(status_running)
    status_idle.machine_state = MachineState.IDLE
    mock_coordinator.data = status_idle
    listener_cb()
    await hass.async_block_till_done()


async def test_limescale_listener_lifecycle_and_baseline_warning(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-limescale-lifecycle",
        data={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 100,
            CONF_KEY_PROGRAMS: [
                {
                    "program": {
                        "position": 1,
                        "name": "AutoClean",
                        "command_parameters": [
                            {
                                "command_parameter": {
                                    "name": "selector_position",
                                    "validation": "15",
                                }
                            },
                            {
                                "command_parameter": {
                                    "name": "pr_code",
                                    "validation": "99",
                                }
                            },
                        ],
                    }
                }
            ],
        },
    )
    entry.add_to_hass(hass)

    status_running = WashingMachineStatus(
        machine_state=MachineState.RUNNING,
        program_state=WashProgramState.WASH,
        program=15,
        program_code=99,
        temp=60,
        spin_speed=1000,
        remaining_minutes=45,
        remote_control=False,
        fill_percent=None,
        error=0,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=None,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    status_finished = copy.copy(status_running)
    status_finished.machine_state = MachineState.FINISHED1

    status_idle = copy.copy(status_running)
    status_idle.machine_state = MachineState.IDLE

    mock_coordinator = MagicMock()
    mock_coordinator.data = status_idle
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener

    stats_coordinator = MagicMock()
    stats_coordinator.data = WashingMachineStatistics(
        total_cycles=40,
        total_drying_cycles=0,
        drying_cotton_cycles=0,
        drying_synthetic_cycles=0,
    )
    stats_coordinator.async_request_refresh = AsyncMock()

    _register_limescale_listener(hass, entry, mock_coordinator, stats_coordinator)

    # 0. Transition to RUNNING sets was_running_autoclean[0] = True
    mock_coordinator.data = status_running
    listener_cb()

    # 1. Status is None returns early
    mock_coordinator.data = None
    listener_cb()

    # 2. Status finished ignores baseline 40 (< current baseline 100)
    mock_coordinator.data = status_finished
    listener_cb()
    await hass.async_block_till_done()

    assert entry.data[CONF_KEY_MAINTENANCE_LAST_LIMESCALE] == 100

    # 3. Transition to IDLE clears was_running_autoclean
    mock_coordinator.data = status_idle
    listener_cb()

    # 4. stats_coordinator is None skips baseline update (1080->exit)
    mock_coord2 = MagicMock()
    mock_coord2.data = status_running
    listener_cb2 = None

    def _capture2(cb):
        nonlocal listener_cb2
        listener_cb2 = cb
        return MagicMock()

    mock_coord2.async_add_listener = _capture2
    _register_limescale_listener(hass, entry, mock_coord2, None)
    listener_cb2()
    mock_coord2.data = status_finished
    listener_cb2()
    await hass.async_block_till_done()


async def test_limescale_completion_restores_from_storage_when_stats_none(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-limescale-storage",
        data={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 50,
            CONF_KEY_PROGRAMS: [
                {
                    "program": {
                        "position": 1,
                        "name": "AutoClean",
                        "command_parameters": [
                            {
                                "command_parameter": {
                                    "name": "selector_position",
                                    "validation": "15",
                                }
                            }
                        ],
                    }
                }
            ],
        },
    )
    entry.add_to_hass(hass)

    registry = er.async_get(hass)
    cycles_ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASH_TOTAL_CYCLES.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(cycles_ent.entity_id, "75")

    status_running = WashingMachineStatus(
        machine_state=MachineState.RUNNING,
        program_state=WashProgramState.WASH,
        program=15,
        program_code=None,
        temp=60,
        spin_speed=1000,
        remaining_minutes=45,
        remote_control=False,
        fill_percent=None,
        error=0,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=None,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    status_finished = copy.copy(status_running)
    status_finished.machine_state = MachineState.FINISHED1

    mock_coordinator = MagicMock()
    mock_coordinator.data = status_running
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener

    stats_coordinator = MagicMock()
    stats_coordinator.data = None
    stats_coordinator.async_request_refresh = AsyncMock()

    _register_limescale_listener(hass, entry, mock_coordinator, stats_coordinator)

    mock_coordinator.data = status_finished
    listener_cb()
    await hass.async_block_till_done()

    assert entry.data[CONF_KEY_MAINTENANCE_LAST_LIMESCALE] == 75

    # Also test when neither stats_coordinator.data nor storage has total (1092->1095 and 1095->exit)
    entry_empty = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-limescale-empty",
        data={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 30,
            CONF_KEY_PROGRAMS: entry.data[CONF_KEY_PROGRAMS],
        },
    )
    entry_empty.add_to_hass(hass)
    _register_limescale_listener(hass, entry_empty, mock_coordinator, stats_coordinator)
    mock_coordinator.data = status_running
    listener_cb()
    mock_coordinator.data = status_finished
    listener_cb()
    await hass.async_block_till_done()
    assert entry_empty.data[CONF_KEY_MAINTENANCE_LAST_LIMESCALE] == 30


async def test_stats_refresh_listener_triggers_refresh_on_finished(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)

    status_running = WashingMachineStatus(
        machine_state=MachineState.RUNNING,
        program_state=WashProgramState.WASH,
        program=1,
        program_code=None,
        temp=40,
        spin_speed=1000,
        remaining_minutes=30,
        remote_control=False,
        fill_percent=None,
        error=0,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=None,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    status_finished = copy.copy(status_running)
    status_finished.machine_state = MachineState.FINISHED2

    mock_coordinator = MagicMock()
    mock_coordinator.data = status_running
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener

    stats_coordinator = MagicMock()
    stats_coordinator.async_request_refresh = AsyncMock()

    _register_stats_refresh_listener(hass, entry, mock_coordinator, stats_coordinator)
    assert listener_cb is not None

    mock_coordinator.data = status_finished
    listener_cb()
    await hass.async_block_till_done()

    stats_coordinator.async_request_refresh.assert_awaited_once()


def test_extract_error_code():
    wm_status = WashingMachineStatus(
        machine_state=MachineState.IDLE,
        program_state=WashProgramState.STOPPED,
        program=0,
        program_code=None,
        temp=0,
        spin_speed=0,
        remaining_minutes=0,
        remote_control=False,
        fill_percent=None,
        error=5,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=None,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    assert _extract_error_code(wm_status) == 5

    td_status = TumbleDryerStatus(
        machine_state=MachineState.IDLE,
        program_state=DryerProgramState.STOPPED,
        cycle_state=DryerCycleState.LEVEL_NONE,
        program=0,
        remaining_minutes=0,
        remote_control=False,
        dry_level=0,
        dry_level_selected=0,
        refresh=False,
        need_clean_filter=False,
        water_tank_full=False,
        door_closed=True,
        error="E03",
        delay_value=0,
        checkup_state=None,
        recipe_id=None,
        time=None,
        rapido=None,
    )
    assert _extract_error_code(td_status) == 3

    dw_status_none = DishwasherStatus(
        machine_state=MachineState.OFF,
        program_phase=None,
        program="",
        remaining_minutes=0,
        delayed_start_minutes=None,
        door_open=False,
        door_open_allowed=None,
        eco_mode=False,
        remote_control=False,
        salt_empty=False,
        rinse_aid_empty=False,
        running=False,
        half_load=False,
        extra_dry=False,
        three_in_one=False,
        error_code=None,
        buzzer_level=None,
        water_hardness=None,
        last_cycle_counter=None,
        remember_last_cycle=None,
        auto_clean_warning=False,
        checkup_state=None,
        checkup_result=None,
        r15=0,
        selector_position=None,
    )
    assert _extract_error_code(dw_status_none) is None

    dw_status_valid = copy.copy(dw_status_none)
    dw_status_valid.error_code = "E15"
    assert _extract_error_code(dw_status_valid) == 15

    dw_status_invalid = copy.copy(dw_status_none)
    dw_status_invalid.error_code = "XYZ"
    assert _extract_error_code(dw_status_invalid) is None

    oven_status = OvenStatus(
        machine_state=OvenState.IDLE,
        program=1,
        selection=2,
        temp=200.0,
        temp_reached=True,
        program_length_minutes=None,
        remote_control=True,
    )
    assert _extract_error_code(oven_status) is None


def test_offline_status_factories():
    wm = _offline_washing_machine()
    assert wm.machine_state == MachineState.OFF
    td = _offline_tumble_dryer()
    assert td.machine_state == MachineState.OFF
    dw = _offline_dishwasher()
    assert dw.machine_state == MachineState.OFF
    oven = _offline_oven()
    assert oven.machine_state == OvenState.IDLE
    wc = _offline_wine_cooler()
    assert wc.machine_state == WineCoolerState.OFF


async def test_legacy_dishwasher_select_entity_pruned(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Legacy select.dishwasher_program_description entity from earlier builds must be pruned on setup."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-prune-legacy-select",
        data={
            CONF_IP_ADDRESS: "192.168.0.50",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_DISHWASHER: True,
        },
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    legacy_uid = UNIQUE_ID_DISHWASHER_PROGRAM_DESCRIPTION.format(entry.entry_id)
    registry.async_get_or_create(
        "select",
        DOMAIN,
        legacy_uid,
        config_entry=entry,
    )
    assert registry.async_get_entity_id("select", DOMAIN, legacy_uid) is not None

    dw_idle = """{
      "statusDWash": {
        "StatoWiFi": "1", "StatoDWash": "0", "CodiceErrore": "0", "Program": "P1",
        "OpzProg": "0", "RemTime": "0", "DelayStart": "0", "OpenDoor": "0",
        "OpenDoorOpt": "0", "Eco": "0", "MissSalt": "0", "MissRinse": "0"
      }
    }"""
    aioclient_mock.get(
        "http://192.168.0.50/http-read.json?encrypted=0",
        text=dw_idle,
    )
    aioclient_mock.get(
        "http://192.168.0.50/http-getStatistics.json?encrypted=0",
        text='{"statusCounters": {"Program1": "10"}}',
    )

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # The legacy select entity must have been automatically pruned
    assert registry.async_get_entity_id("select", DOMAIN, legacy_uid) is None


async def test_client_interface_type_populated_on_setup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Verify CandyClient.interface_type is set from config entry interface_type."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="dw-interface-type-test",
        data={
            CONF_IP_ADDRESS: "192.168.0.51",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
        },
    )
    entry.add_to_hass(hass)

    dw_idle = """{
      "statusDWash": {
        "StatoWiFi": "1", "StatoDWash": "0", "CodiceErrore": "0", "Program": "P1",
        "OpzProg": "0", "RemTime": "0", "DelayStart": "0", "OpenDoor": "0",
        "OpenDoorOpt": "0", "Eco": "0", "MissSalt": "0", "MissRinse": "0"
      }
    }"""
    aioclient_mock.get(
        "http://192.168.0.51/http-read.json?encrypted=0",
        text=dw_idle,
    )

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    client = hass.data[DOMAIN][entry.entry_id]["client"]
    assert client.interface_type == "BRAVA_BI_DIGIT_OD"


async def test_maintenance_notification_options_and_none_stats(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-maint-options",
        data={
            CONF_KEY_MAINTENANCE_ENABLED: True,
            CONF_KEY_WATER_HARDNESS: 2,
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: False,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: False,
        },
    )
    entry.add_to_hass(hass)

    stats_coordinator = MagicMock()
    stats_coordinator.data = None
    listener_cb = None

    def _capture(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    stats_coordinator.async_add_listener = _capture
    _register_maintenance_notifications(hass, entry, stats_coordinator)
    assert listener_cb is not None
    # stats is None returns early
    listener_cb()


async def test_full_checkup_listener_branches_and_baseline_warning(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-fc-branches",
        data={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 100,
            CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
        },
    )
    entry.add_to_hass(hass)

    status_running = WashingMachineStatus(
        machine_state=MachineState.RUNNING,
        program_state=WashProgramState.WASH,
        program=1,
        program_code=None,
        temp=0,
        spin_speed=0,
        remaining_minutes=2,
        remote_control=False,
        fill_percent=None,
        error=0,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=CheckUpState.RUNNING,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    status_completed = copy.copy(status_running)
    status_completed.checkup_state = CheckUpState.COMPLETED

    mock_coordinator = MagicMock()
    mock_coordinator.data = status_running
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener
    client = MagicMock()

    # 1. needs_reset=False (remote_control=False) and stats_coordinator=None (835->exit)
    _register_full_checkup_listener(hass, entry, mock_coordinator, None, client)
    mock_coordinator.data = status_completed
    listener_cb()
    await hass.async_block_till_done()

    # 2. needs_reset=True (remote_control=True) and stats_coordinator=None (857->exit)
    status_rc = copy.copy(status_completed)
    status_rc.remote_control = True
    client.send_command = AsyncMock()
    mock_coordinator.data = status_running
    _register_full_checkup_listener(hass, entry, mock_coordinator, None, client)
    mock_coordinator.data = status_rc
    with patch("custom_components.candy.asyncio.sleep", new_callable=AsyncMock):
        listener_cb()
        await hass.async_block_till_done()
    client.send_command.assert_awaited_once_with("Write=1&StSt=0&PrNm=2")

    # 3. total (50) < current_baseline (100) logs warning (line 884)
    stats_coord = MagicMock()
    stats_coord.data = WashingMachineStatistics(50, 0, 0, 0)
    stats_coord.async_request_refresh = AsyncMock()
    mock_coordinator.data = status_running
    _register_full_checkup_listener(hass, entry, mock_coordinator, stats_coord, client)
    mock_coordinator.data = status_completed
    with patch("custom_components.candy._LOGGER.warning") as mock_warn:
        listener_cb()
        await hass.async_block_till_done()
    assert any(
        "Ignoring cycle count %s lower than current baseline %s" in call[0][0]
        for call in mock_warn.call_args_list
    )


async def test_limescale_listener_branches_and_baseline_warning(
    hass: HomeAssistant,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-limescale-branches",
        data={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 100,
            CONF_KEY_PROGRAMS: [
                {
                    "program": {
                        "position": 1,
                        "name": "AutoClean",
                        "command_parameters": [
                            {
                                "command_parameter": {
                                    "name": "selector_position",
                                    "validation": "15",
                                }
                            }
                        ],
                    }
                }
            ],
        },
    )
    entry.add_to_hass(hass)

    status_running = WashingMachineStatus(
        machine_state=MachineState.RUNNING,
        program_state=WashProgramState.WASH,
        program=15,
        program_code=None,
        temp=60,
        spin_speed=1000,
        remaining_minutes=45,
        remote_control=False,
        fill_percent=None,
        error=0,
        delay_value=0,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=None,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
        detergent_on=None,
        softener_on=None,
        detergent_empty=None,
        softener_empty=None,
        detergent_reserve=None,
        softener_reserve=None,
        detergent_cycles_remaining=None,
        softener_cycles_remaining=None,
        water_hardness=None,
        extra_dose_active=None,
    )
    status_finished = copy.copy(status_running)
    status_finished.machine_state = MachineState.FINISHED1

    mock_coordinator = MagicMock()
    mock_coordinator.data = status_running
    listener_cb = None

    def _capture_listener(cb):
        nonlocal listener_cb
        listener_cb = cb
        return MagicMock()

    mock_coordinator.async_add_listener = _capture_listener

    # 1. stats_coordinator is None (961->exit)
    _register_limescale_listener(hass, entry, mock_coordinator, None)
    mock_coordinator.data = status_finished
    listener_cb()
    await hass.async_block_till_done()

    # 2. stats_coordinator.data is None and no restored total (970->973)
    stats_coord = MagicMock()
    stats_coord.data = None
    stats_coord.async_request_refresh = AsyncMock()
    mock_coordinator.data = status_running
    _register_limescale_listener(hass, entry, mock_coordinator, stats_coord)
    mock_coordinator.data = status_finished
    listener_cb()
    await hass.async_block_till_done()
    assert entry.data[CONF_KEY_MAINTENANCE_LAST_LIMESCALE] == 100

    # 3. total (40) < current_baseline (100) logs warning (lines 987-988)
    stats_coord.data = WashingMachineStatistics(40, 0, 0, 0)
    mock_coordinator.data = status_running
    _register_limescale_listener(hass, entry, mock_coordinator, stats_coord)
    mock_coordinator.data = status_finished
    with patch("custom_components.candy._LOGGER.warning") as mock_warn:
        listener_cb()
        await hass.async_block_till_done()
    assert any(
        "Ignoring cycle count %s lower than current baseline %s" in call[0][0]
        for call in mock_warn.call_args_list
    )


_STATUS_OFF = _STATUS_IDLE.replace('"MachMd": "1"', '"MachMd": "0"')


async def test_update_statistics_transient_reading_with_baseline(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Verify update_statistics handles transient low readings against stored baselines."""
    # Case 1: last_known_statistics is None initially, but stats_coordinator.data has 100 cycles.
    # Reading returns 50 cycles < baseline 80. Returns cached 100 cycles with warning.
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 80,
        },
    )
    entry.add_to_hass(hass)
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=_STATUS_OFF)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    main_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    main_coordinator.data.machine_state = MachineState.RUNNING

    stats_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_STATS_COORDINATOR]
    stats_coordinator.async_set_updated_data(
        WashingMachineStatistics(
            total_cycles=100,
            total_drying_cycles=0,
            drying_cotton_cycles=0,
            drying_synthetic_cycles=0,
        )
    )

    with patch(
        "custom_components.candy.client.CandyClient.statistics_with_retry",
        AsyncMock(
            return_value=WashingMachineStatistics(
                total_cycles=50,
                total_drying_cycles=0,
                drying_cotton_cycles=0,
                drying_synthetic_cycles=0,
            )
        ),
    ):
        await stats_coordinator.async_request_refresh()
        await hass.async_block_till_done()

    assert stats_coordinator.data.total_cycles == 100
    assert stats_coordinator.last_update_success is True

    # Machine OFF with cached statistics returns cached value immediately (lines 504-505)
    main_coordinator.data.machine_state = MachineState.OFF
    await stats_coordinator.async_request_refresh()
    await hass.async_block_till_done()
    assert stats_coordinator.data.total_cycles == 100

    # Case 2: stats_coordinator.data is None, last_known is None, reading 50 < baseline 80.
    # Raises UpdateFailed and marks update failed.
    entry2 = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 80,
        },
    )
    entry2.add_to_hass(hass)
    await hass.config_entries.async_setup(entry2.entry_id)
    await hass.async_block_till_done()

    main_coordinator2 = hass.data[DOMAIN][entry2.entry_id][DATA_KEY_COORDINATOR]
    main_coordinator2.data.machine_state = MachineState.RUNNING

    stats_coordinator2 = hass.data[DOMAIN][entry2.entry_id][DATA_KEY_STATS_COORDINATOR]
    assert stats_coordinator2.data is None

    with (
        patch(
            "custom_components.candy.client.CandyClient.statistics_with_retry",
            AsyncMock(
                return_value=WashingMachineStatistics(
                    total_cycles=50,
                    total_drying_cycles=0,
                    drying_cotton_cycles=0,
                    drying_synthetic_cycles=0,
                )
            ),
        ),
        pytest.raises(UpdateFailed, match="ignoring transient reading"),
    ):
        await stats_coordinator2._async_update_data()

    # Case 3: stats.total_cycles == 0, max_baseline == 0, last_known is None.
    # Lines 540-558 accepts 0 cycles without baseline error.
    entry3 = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
        },
    )
    entry3.add_to_hass(hass)
    await hass.config_entries.async_setup(entry3.entry_id)
    await hass.async_block_till_done()

    main_coordinator3 = hass.data[DOMAIN][entry3.entry_id][DATA_KEY_COORDINATOR]
    main_coordinator3.data.machine_state = MachineState.RUNNING

    stats_coordinator3 = hass.data[DOMAIN][entry3.entry_id][DATA_KEY_STATS_COORDINATOR]
    assert stats_coordinator3.data is None

    with patch(
        "custom_components.candy.client.CandyClient.statistics_with_retry",
        AsyncMock(
            return_value=WashingMachineStatistics(
                total_cycles=0,
                total_drying_cycles=0,
                drying_cotton_cycles=0,
                drying_synthetic_cycles=0,
            )
        ),
    ):
        await stats_coordinator3.async_request_refresh()
        await hass.async_block_till_done()

    assert stats_coordinator3.data.total_cycles == 0
    assert stats_coordinator3.last_update_success is True


@pytest.mark.parametrize(
    ("previous", "current", "has_statistics", "expected_refreshes"),
    [
        (MachineState.OFF, MachineState.IDLE, False, 1),
        (MachineState.OFF, MachineState.RUNNING, False, 1),
        (MachineState.OFF, MachineState.IDLE, True, 0),
        (MachineState.OFF, MachineState.OFF, False, 0),
        (MachineState.IDLE, MachineState.IDLE, False, 0),
        (MachineState.RUNNING, MachineState.RUNNING, False, 0),
        (MachineState.RUNNING, MachineState.FINISHED1, True, 1),
        (MachineState.RUNNING, MachineState.FINISHED2, False, 1),
    ],
)
async def test_stats_refresh_listener_wakeup_and_finished(
    hass: HomeAssistant, previous, current, has_statistics, expected_refreshes
):
    """Fetch missing statistics on wakeup and preserve finish-triggered refreshes."""
    status = _offline_washing_machine()
    status.machine_state = previous
    coordinator = MagicMock()
    coordinator.data = status
    listeners = []
    coordinator.async_add_listener.side_effect = lambda listener: (
        listeners.append(listener) or MagicMock()
    )
    stats_coordinator = MagicMock()
    stats_coordinator.data = (
        WashingMachineStatistics(50, 0, 0, 0) if has_statistics else None
    )
    stats_coordinator.async_request_refresh = AsyncMock()
    entry = MagicMock()
    entry.entry_id = "statistics-wakeup"
    entry.async_create_background_task.side_effect = (
        lambda task_hass, coroutine, **kwargs: task_hass.async_create_task(coroutine)
    )
    _register_stats_refresh_listener(hass, entry, coordinator, stats_coordinator)

    status.machine_state = current
    listeners[0]()
    listeners[0]()
    await hass.async_block_till_done()

    assert stats_coordinator.async_request_refresh.await_count == expected_refreshes


def test_make_off_status_washing_machine_forgets_last_program():
    cleared = {
        "program_state": WashProgramState.STOPPED,
        "program": 0,
        "program_code": None,
        "recipe_id": None,
        "temp": 0,
        "spin_speed": 0,
        "remaining_minutes": 0,
        "remote_control": False,
        "fill_percent": None,
        "delay_value": None,
        "soil_level": None,
        "dry_target": None,
    }
    status = replace(
        _offline_washing_machine(),
        machine_state=MachineState.DELAYED_START_PROGRAMMED,
        program_state=WashProgramState.WASH,
        program=2,
        program_code=135,
        recipe_id="D_33",
        temp=40,
        spin_speed=1000,
        remaining_minutes=75,
        remote_control=True,
        fill_percent=50,
        delay_value=120,
        soil_level=3,
        dry_target=WasherDryerDryTarget.CUPBOARD_DRY,
        dis_test_res=CheckUpResult.OK,
        detergent_cycles_remaining=12,
        softener_cycles_remaining=8,
        water_hardness=2,
    )
    before = asdict(status)
    # Every cleared field has to start with a value that isn't the cleared one
    assert all(before[name] != value for name, value in cleared.items())

    result = _make_off_status(status)

    # Everything else is kept, such as the auto-dose counters and the last check-up
    assert asdict(result) == {**before, **cleared, "machine_state": MachineState.OFF}
    assert asdict(status) == before
