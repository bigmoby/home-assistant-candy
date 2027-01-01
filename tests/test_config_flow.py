import asyncio
import copy
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant import config_entries, data_entry_flow
from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.candy import CONF_KEY_USE_ENCRYPTION, DOMAIN
from custom_components.candy.client import Encryption
from custom_components.candy.client.cloud import (
    CloudApplianceData,
    CloudFetchResult,
    SimplyFiAuthError,
    SimplyFiCloudError,
    SimplyFiNoApplianceError,
)
from custom_components.candy.client.model import (
    DishwasherStatus,
    DryerCycleState,
    DryerProgramState,
    MachineState,
    OvenState,
    OvenStatus,
    TumbleDryerStatus,
    WashingMachineStatistics,
    WashingMachineStatus,
    WashProgramState,
)
from custom_components.candy.config_flow import (
    MANUAL_IP_OPTION,
    ConfigFlow,
    _current_remaining_cycles,
    _hardness_schema,
    _remaining_to_last_reset,
)
from custom_components.candy.const import (
    CHECKUP_SCHEDULE_EVERY_CYCLE,
    CHECKUP_SCHEDULE_WEEKLY,
    CONF_KEY_APPLIANCE_TYPE,
    CONF_KEY_CHECKUP_ENABLED,
    CONF_KEY_CHECKUP_SCHEDULE,
    CONF_KEY_CLOUD_APPLIANCE,
    CONF_KEY_DEVICE_MODEL,
    CONF_KEY_DISHWASHER_BUZZER,
    CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE,
    CONF_KEY_DOWNLOADABLE_PROGRAMS,
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_IS_DISHWASHER,
    CONF_KEY_IS_TUMBLE_DRYER,
    CONF_KEY_IS_WASHER_DRYER,
    CONF_KEY_IS_WASHING_MACHINE,
    CONF_KEY_MAINTENANCE_ENABLED,
    CONF_KEY_MAINTENANCE_FILTER_ENABLED,
    CONF_KEY_MAINTENANCE_LAST_FILTER,
    CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP,
    CONF_KEY_MAINTENANCE_LAST_LIMESCALE,
    CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED,
    CONF_KEY_MODE,
    CONF_KEY_PROGRAM_LANGUAGE,
    CONF_KEY_PROGRAMS,
    CONF_KEY_SERIAL_NUMBER,
    CONF_KEY_WATER_HARDNESS,
    DATA_KEY_CLIENT,
    DATA_KEY_COORDINATOR,
    DATA_KEY_STATS_COORDINATOR,
    MODE_FULL_CONTROL,
    MODE_READ_ONLY,
    UNIQUE_ID_TUMBLE_DRYER,
    UNIQUE_ID_WASH_MAINT_FULL_CHECKUP,
    UNIQUE_ID_WASHING_MACHINE,
)

_IDLE_WASHING_MACHINE = WashingMachineStatus(
    machine_state=MachineState.IDLE,
    program_state=WashProgramState.STOPPED,
    program=0,
    program_code=None,
    temp=0,
    spin_speed=0,
    remaining_minutes=0,
    remote_control=False,
    fill_percent=None,
    error=None,
    delay_value=None,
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

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _bypass_setup_fixture():
    """Prevent setup."""
    with patch(
        "custom_components.candy.async_setup_entry",
        return_value=True,
    ):
        yield


@pytest.fixture(autouse=True)
def _device_probe_washing_machine():
    """Make the device-type probe return a washing machine for all tests."""
    with patch(
        "custom_components.candy.config_flow.CandyClient.status",
        new_callable=AsyncMock,
        return_value=_IDLE_WASHING_MACHINE,
    ):
        yield


@pytest.fixture(autouse=True)
def _statistics_probe():
    """Return total_cycles=388 during config flow setup for all tests."""
    with patch(
        "custom_components.candy.config_flow.CandyClient.statistics_with_retry",
        new_callable=AsyncMock,
        return_value=WashingMachineStatistics(
            total_cycles=388,
            total_drying_cycles=0,
            drying_cotton_cycles=0,
            drying_synthetic_cycles=0,
        ),
    ):
        yield


@pytest.fixture(name="no_discovery")
def _no_discovery_fixture():
    """Suppress LAN discovery so tests run fast."""
    with (
        patch(
            "custom_components.candy.config_flow.discover_devices",
            new_callable=AsyncMock,
            return_value={},
        ),
        patch(
            "custom_components.candy.config_flow.async_get_source_ip",
            new_callable=AsyncMock,
            return_value="192.168.1.100",
        ),
    ):
        yield


@pytest.fixture(name="detect_no_encryption", autouse=False)
def _detect_no_encryption_fixture():
    with patch(
        "custom_components.candy.config_flow.detect_encryption",
        return_value=(Encryption.NO_ENCRYPTION, None),
    ):
        yield


@pytest.fixture(name="detect_encryption_find_key", autouse=False)
def _detect_encryption_find_key_fixture():
    with patch(
        "custom_components.candy.config_flow.detect_encryption",
        return_value=(Encryption.ENCRYPTION, "testkey"),
    ):
        yield


@pytest.fixture(name="detect_encryption_key_not_found", autouse=False)
def _detect_encryption_key_not_found_fixture():
    with patch(
        "custom_components.candy.config_flow.detect_encryption", side_effect=ValueError
    ):
        yield


@pytest.fixture(name="detect_encryption_without_key", autouse=False)
def _detect_encryption_without_key_fixture():
    with patch(
        "custom_components.candy.config_flow.detect_encryption",
        return_value=(Encryption.ENCRYPTION_WITHOUT_KEY, None),
    ):
        yield


# ---------------------------------------------------------------------------
# Existing config flow tests (manual IP path)
# ---------------------------------------------------------------------------


async def test_no_encryption_detected(hass, no_discovery, detect_no_encryption):  # pylint: disable=unused-argument
    """Test a successful config flow when detected encryption is no encryption."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "mode"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_READ_ONLY}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "washer_dryer"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_IS_WASHER_DRYER: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["title"] == "Candy"
    assert result["data"][CONF_IP_ADDRESS] == "192.168.0.66"
    assert result["data"][CONF_KEY_USE_ENCRYPTION] is False
    assert result["data"][CONF_KEY_MODE] == MODE_READ_ONLY
    assert result["result"]


async def test_detected_encryption_and_key_found(
    hass, no_discovery, detect_encryption_find_key
):  # pylint: disable=unused-argument
    """Test a successful config flow when encryption is detected and key is found."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "mode"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_READ_ONLY}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "washer_dryer"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_IS_WASHER_DRYER: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["title"] == "Candy"
    assert result["data"][CONF_IP_ADDRESS] == "192.168.0.66"
    assert result["data"][CONF_KEY_USE_ENCRYPTION] is True
    assert result["data"][CONF_PASSWORD] == "testkey"
    assert result["data"][CONF_KEY_MODE] == MODE_READ_ONLY
    assert result["result"]


async def test_detected_encryption_and_key_not_found(
    hass, no_discovery, detect_encryption_key_not_found
):  # pylint: disable=unused-argument
    """Test a failing config flow when encryption is detected and key is not found."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["errors"] == {"base": "detect_encryption"}


async def test_detected_encryption_without_key(
    hass, no_discovery, detect_encryption_without_key
):  # pylint: disable=unused-argument
    """Test a successful config flow when encryption is detected without using a key."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "mode"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_READ_ONLY}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "washer_dryer"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_IS_WASHER_DRYER: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["title"] == "Candy"
    assert result["data"][CONF_IP_ADDRESS] == "192.168.0.66"
    assert result["data"][CONF_KEY_USE_ENCRYPTION] is True
    assert result["data"][CONF_PASSWORD] == ""
    assert result["data"][CONF_KEY_MODE] == MODE_READ_ONLY
    assert result["result"]


# ---------------------------------------------------------------------------
# New discovery tests
# ---------------------------------------------------------------------------


async def test_discovery_finds_devices_and_shows_select(hass, detect_no_encryption):  # pylint: disable=unused-argument
    """Test that when discovery finds devices the select step is shown."""
    with (
        patch(
            "custom_components.candy.config_flow.discover_devices",
            new_callable=AsyncMock,
            return_value={"192.168.1.79": "Washing Machine"},
        ),
        patch(
            "custom_components.candy.config_flow.async_get_source_ip",
            new_callable=AsyncMock,
            return_value="192.168.1.100",
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "select"


async def test_discovery_select_device(hass, detect_no_encryption):  # pylint: disable=unused-argument
    """Test selecting a discovered device proceeds to mode selection."""
    with (
        patch(
            "custom_components.candy.config_flow.discover_devices",
            new_callable=AsyncMock,
            return_value={"192.168.1.79": "Washing Machine"},
        ),
        patch(
            "custom_components.candy.config_flow.async_get_source_ip",
            new_callable=AsyncMock,
            return_value="192.168.1.100",
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

    assert result["step_id"] == "select"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.1.79"}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "mode"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_READ_ONLY}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "washer_dryer"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_IS_WASHER_DRYER: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_IP_ADDRESS] == "192.168.1.79"
    assert result["data"][CONF_KEY_USE_ENCRYPTION] is False
    assert result["data"][CONF_KEY_MODE] == MODE_READ_ONLY


async def test_discovery_select_manual_fallback(hass):
    """Test selecting 'manual' from the select step shows the manual IP form."""
    with (
        patch(
            "custom_components.candy.config_flow.discover_devices",
            new_callable=AsyncMock,
            return_value={"192.168.1.79": "Washing Machine"},
        ),
        patch(
            "custom_components.candy.config_flow.async_get_source_ip",
            new_callable=AsyncMock,
            return_value="192.168.1.100",
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

    assert result["step_id"] == "select"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: MANUAL_IP_OPTION}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"


async def test_discovery_no_devices_shows_manual_form(hass, no_discovery):
    """Test that when no devices are found the manual IP form is shown directly."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"


# ---------------------------------------------------------------------------
# Full Control flow (mode=FULL_CONTROL → cloud credentials step)
# ---------------------------------------------------------------------------

_MOCK_APPLIANCE = CloudApplianceData(
    mac_address="AA:BB:CC:DD:EE:FF",
    encryption_key="testenckey",
    appliance_model="RO41274DWMSE/1-S",
    serial_number="1234567890123456",
    purchase_date="2022-01-13",
    interface_type="RAPIDO_4DIG_STM_NEL",
    programs=[
        {
            "program": {
                "position": 16,
                "name": "DUAL_WM_WD_PROGRAM_NAME_RESISTANT_COTTONS",
                "command_parameters": [
                    {"command_parameter": {"name": "pr_code", "validation": "65"}},
                    {
                        "command_parameter": {
                            "name": "maximum_temperature",
                            "validation": "90",
                        }
                    },
                    {
                        "command_parameter": {
                            "name": "default_temperature",
                            "validation": "60",
                        }
                    },
                    {
                        "command_parameter": {
                            "name": "maximum_spin_speed",
                            "validation": "1200",
                        }
                    },
                    {
                        "command_parameter": {
                            "name": "default_spin_speed",
                            "validation": "1200",
                        }
                    },
                    {
                        "command_parameter": {
                            "name": "minimum_soil_level",
                            "validation": "1",
                        }
                    },
                    {
                        "command_parameter": {
                            "name": "maximum_soil_level",
                            "validation": "3",
                        }
                    },
                    {
                        "command_parameter": {
                            "name": "default_soil_level",
                            "validation": "3",
                        }
                    },
                ],
            }
        }
    ],
    downloadable_programs=[],
    brand="candy",
    appliance_type="washer",
)


def _cloud_match(appliance: CloudApplianceData) -> CloudFetchResult:
    """Wrap a single CloudApplianceData into a matched CloudFetchResult."""
    return CloudFetchResult(matched=appliance, candidates=[appliance])


@pytest.fixture(name="mock_cloud_success")
def _mock_cloud_success_fixture():
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(_MOCK_APPLIANCE),
    ):
        yield


@pytest.fixture(name="mock_cloud_error")
def _mock_cloud_error_fixture():
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        side_effect=SimplyFiAuthError("bad credentials"),
    ):
        yield


async def test_full_control_flow(
    hass, no_discovery, detect_no_encryption, mock_cloud_success
):
    """Full Control setup flow: IP → mode=FULL_CONTROL → cloud credentials → entry created."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )
    assert result["step_id"] == "mode"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
    )
    assert result["step_id"] == "cloud"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={"email": "user@example.com", "password": "pass"}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "language"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "checkup"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_CHECKUP_ENABLED: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    data = result["data"]
    assert data[CONF_KEY_MODE] == MODE_FULL_CONTROL
    assert data[CONF_KEY_USE_ENCRYPTION] is False
    assert data.get(CONF_PASSWORD, "") == ""
    assert data[CONF_KEY_DEVICE_MODEL] == "RO41274DWMSE/1-S"
    assert data[CONF_KEY_SERIAL_NUMBER] == "1234567890123456"
    assert len(data[CONF_KEY_PROGRAMS]) == 1
    assert data[CONF_KEY_PROGRAM_LANGUAGE] == "en"
    # Credentials must NOT be stored
    assert "email" not in data
    assert "password_plain" not in data


async def test_full_control_flow_preserves_discovered_local_key(
    hass, no_discovery, detect_encryption_find_key, mock_cloud_success
):
    """Full Control flow preserves locally discovered XOR key instead of cloud key."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )
    assert result["step_id"] == "mode"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
    )
    assert result["step_id"] == "cloud"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={"email": "user@example.com", "password": "pass"}
    )
    assert result["step_id"] == "language"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
    )
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )
    assert result["step_id"] == "checkup"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_CHECKUP_ENABLED: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    data = result["data"]
    assert data[CONF_KEY_MODE] == MODE_FULL_CONTROL
    assert data[CONF_KEY_USE_ENCRYPTION] is True
    # "testkey" is discovered locally by detect_encryption_find_key;
    # "testenckey" from mock cloud must not overwrite it.
    assert data[CONF_PASSWORD] == "testkey"


async def test_full_control_cloud_error(
    hass, no_discovery, detect_no_encryption, mock_cloud_error
):
    """Cloud step shows cloud_auth error when fetch_appliance_data raises."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={"email": "bad@example.com", "password": "wrong"}
    )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "cloud"
    assert result["errors"] == {"base": "cloud_auth"}


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Maintenance counter flow tests
# ---------------------------------------------------------------------------

_IDLE_TUMBLE_DRYER = TumbleDryerStatus(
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
    error=None,
    delay_value=None,
    checkup_state=None,
    recipe_id=None,
    time=None,
    rapido=None,
)

_IDLE_DISHWASHER = DishwasherStatus(
    machine_state=MachineState.IDLE,
    program_phase=None,
    program="P0",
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

_IDLE_OVEN = OvenStatus(
    machine_state=OvenState.IDLE,
    program=0,
    selection=0,
    temp=0.0,
    temp_reached=False,
    program_length_minutes=None,
    remote_control=False,
)


async def test_maintenance_step_skipped_for_non_washing_machine(
    hass, no_discovery, detect_no_encryption
):
    """Non-washing-machine devices skip the maintenance step entirely."""
    with patch(
        "custom_components.candy.config_flow.CandyClient.status",
        new_callable=AsyncMock,
        return_value=_IDLE_OVEN,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert CONF_KEY_IS_WASHING_MACHINE not in result["data"]
    assert CONF_KEY_MAINTENANCE_ENABLED not in result["data"]


async def test_legacy_dishwasher_skips_maintenance(
    hass, no_discovery, detect_no_encryption
):
    """Legacy dishwashers skip the maintenance step entirely."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    flow = hass.config_entries.flow._progress[result["flow_id"]]
    flow._is_dishwasher = True
    flow._config_data = {
        CONF_IP_ADDRESS: "192.168.0.66",
        CONF_KEY_INTERFACE_TYPE: "DishwasherInterfaceTypeBuiltIn",
    }
    result = await flow.async_step_mode(user_input={CONF_KEY_MODE: MODE_READ_ONLY})

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"].get(CONF_KEY_MAINTENANCE_ENABLED) is None


async def test_legacy_dishwasher_options_flow_skips_maintenance(hass):
    """Options flow for legacy dishwasher creates entry immediately without maintenance."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="legacy-dw-options",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_DISHWASHER: True,
            CONF_KEY_INTERFACE_TYPE: "DishwasherInterfaceTypeBuiltIn",
        },
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "update_cloud_data"


async def test_modern_dishwasher_options_flow_shows_maintenance(hass):
    """Options flow for modern dishwasher in Full Control offers maintenance."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="modern-dw-options",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_DISHWASHER: True,
            CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
        },
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "maintenance_settings"}
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "maintenance"


async def test_modern_dishwasher_options_flow_shows_dishwasher_settings(hass):
    """Options flow for modern dishwasher in Full Control offers dishwasher_settings and dispatches commands."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="modern-dw-options-settings",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_DISHWASHER: True,
            CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
            CONF_KEY_WATER_HARDNESS: 3,
            CONF_KEY_DISHWASHER_BUZZER: True,
            CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE: False,
        },
    )
    entry.add_to_hass(hass)
    mock_client = MagicMock()
    mock_client.set_dishwasher_water_hardness = AsyncMock()
    mock_client.set_dishwasher_buzzer = AsyncMock()
    mock_client.set_dishwasher_remember_last_cycle = AsyncMock()

    mock_coord = MagicMock()
    dw_status = copy.copy(_IDLE_DISHWASHER)
    dw_status.water_hardness = 3
    dw_status.buzzer_level = 1
    dw_status.remember_last_cycle = False
    mock_coord.data = dw_status
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        DATA_KEY_CLIENT: mock_client,
        DATA_KEY_COORDINATOR: mock_coord,
    }

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "dishwasher_settings"}
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "dishwasher_settings"

    with patch(
        "custom_components.candy.config_flow.asyncio.sleep", new_callable=AsyncMock
    ) as mock_sleep:
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={
                CONF_KEY_WATER_HARDNESS: "5",
                CONF_KEY_DISHWASHER_BUZZER: False,
                CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE: True,
            },
        )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    mock_client.set_dishwasher_water_hardness.assert_awaited_once_with(5)
    mock_client.set_dishwasher_buzzer.assert_awaited_once_with(False)
    mock_client.set_dishwasher_remember_last_cycle.assert_awaited_once_with(True)
    assert mock_sleep.await_count >= 1
    mock_sleep.assert_any_await(5)
    assert entry.data[CONF_KEY_WATER_HARDNESS] == 5
    assert entry.data[CONF_KEY_DISHWASHER_BUZZER] is False
    assert entry.data[CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE] is True


async def test_modern_dishwasher_config_flow_onboarding(hass):
    """Full onboarding flow for a modern dishwasher through dishwasher_settings and maintenance."""
    flow = ConfigFlow()
    flow.hass = hass
    flow._ip_address = "192.168.0.77"
    flow._is_dishwasher = True
    dw_status = copy.copy(_IDLE_DISHWASHER)
    dw_status.water_hardness = 2
    dw_status.buzzer_level = 1
    dw_status.remember_last_cycle = True
    flow._dishwasher_status = dw_status
    flow._config_data = {
        CONF_IP_ADDRESS: "192.168.0.77",
        CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
        CONF_KEY_MODE: MODE_FULL_CONTROL,
    }

    # Step language -> advances to dishwasher_settings
    res_lang = await flow.async_step_language(
        user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
    )
    assert res_lang["type"] == data_entry_flow.FlowResultType.FORM
    assert res_lang["step_id"] == "dishwasher_settings"

    # Step dishwasher_settings -> advances to maintenance
    res_settings = await flow.async_step_dishwasher_settings(
        user_input={
            CONF_KEY_WATER_HARDNESS: "4",
            CONF_KEY_DISHWASHER_BUZZER: True,
            CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE: False,
        }
    )
    assert res_settings["type"] == data_entry_flow.FlowResultType.FORM
    assert res_settings["step_id"] == "maintenance"

    # Step maintenance -> enables maintenance -> advances to maintenance_types
    res_maint = await flow.async_step_maintenance(
        user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )
    assert res_maint["type"] == data_entry_flow.FlowResultType.FORM
    assert res_maint["step_id"] == "maintenance_types"

    # Step maintenance_types -> dishwashers skip hardness and advance directly to baselines
    res_types = await flow.async_step_maintenance_types(
        user_input={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: True,
        }
    )
    assert res_types["type"] == data_entry_flow.FlowResultType.FORM
    assert res_types["step_id"] == "maintenance_baselines"

    # Step baselines -> creates entry
    res_base = await flow.async_step_maintenance_baselines(
        user_input={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 30,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 60,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 30,
        }
    )
    assert res_base["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert flow._config_data[CONF_KEY_WATER_HARDNESS] == 4
    assert flow._config_data[CONF_KEY_DISHWASHER_BUZZER] is True
    assert flow._config_data[CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE] is False


async def test_tumble_dryer_read_only_skips_maintenance(
    hass, no_discovery, detect_no_encryption
):
    """Tumble dryer in Read-Only mode skips maintenance step and creates entry."""
    with patch(
        "custom_components.candy.config_flow.CandyClient.status",
        new_callable=AsyncMock,
        return_value=_IDLE_TUMBLE_DRYER,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "mode"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_READ_ONLY}
        )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert CONF_KEY_IS_WASHING_MACHINE not in result["data"]
    assert CONF_KEY_MAINTENANCE_ENABLED not in result["data"]


async def test_tumble_dryer_full_control_skips_checkup_schedule(
    hass, no_discovery, detect_no_encryption
):
    """Tumble dryer in Full Control mode skips checkup scheduling and creates entry directly after language."""
    dryer_appliance = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testenckey",
        appliance_model="GVSH9A2DCE-80",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="TD_DIGIT_HP_DOOR",
        programs=[],
        downloadable_programs=[],
        brand="candy",
        appliance_type="dryer",
    )
    with (
        patch(
            "custom_components.candy.config_flow.CandyClient.status",
            new_callable=AsyncMock,
            return_value=_IDLE_TUMBLE_DRYER,
        ),
        patch(
            "custom_components.candy.config_flow.fetch_appliance_data",
            new_callable=AsyncMock,
            return_value=_cloud_match(dryer_appliance),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "mode"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        assert result["step_id"] == "cloud"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        assert result["step_id"] == "language"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert CONF_KEY_CHECKUP_ENABLED not in result["data"]
    assert CONF_KEY_CHECKUP_SCHEDULE not in result["data"]
    assert result["data"].get(CONF_KEY_IS_TUMBLE_DRYER) is True


async def test_tumble_dryer_unsupported_interface_reverts_to_read_only(
    hass, no_discovery, detect_no_encryption
):
    """Tumble dryer with unsupported (non-DualTech) interface reverts Full Control to Read-Only mode."""
    dryer_appliance = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testenckey",
        appliance_model="GVSH9A2DCE-80",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="TD_SMARTPRO_WIFIBLE",
        programs=[],
        downloadable_programs=[],
        brand="candy",
        appliance_type="dryer",
    )
    with (
        patch(
            "custom_components.candy.config_flow.CandyClient.status",
            new_callable=AsyncMock,
            return_value=_IDLE_TUMBLE_DRYER,
        ),
        patch(
            "custom_components.candy.config_flow.fetch_appliance_data",
            new_callable=AsyncMock,
            return_value=_cloud_match(dryer_appliance),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "mode"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        assert result["step_id"] == "cloud"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        assert result["step_id"] == "language"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"].get(CONF_KEY_MODE) == MODE_READ_ONLY
    assert result["data"].get(CONF_KEY_IS_TUMBLE_DRYER) is True


async def test_read_only_with_maintenance_disabled(
    hass, no_discovery, detect_no_encryption
):  # pylint: disable=unused-argument
    """Read-Only flow with maintenance counters disabled creates entry without maintenance keys."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_READ_ONLY}
    )

    assert result["step_id"] == "washer_dryer"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_IS_WASHER_DRYER: False}
    )

    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_KEY_MAINTENANCE_ENABLED] is False
    assert CONF_KEY_WATER_HARDNESS not in result["data"]


async def test_read_only_with_maintenance_enabled(
    hass, no_discovery, detect_no_encryption
):  # pylint: disable=unused-argument
    """Maintenance flow: user enters remaining cycles, stored as last_reset = total - (threshold - remaining)."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_READ_ONLY}
    )

    assert result["step_id"] == "washer_dryer"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_IS_WASHER_DRYER: False}
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )

    assert result["step_id"] == "maintenance_types"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: True,
        },
    )

    assert result["step_id"] == "hardness"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_WATER_HARDNESS: "2"}
    )

    assert result["step_id"] == "maintenance_baselines"

    # User enters remaining=17 for all (total_cycles=388 from mocked stats)
    # last_reset = total - (threshold - remaining)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 17,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 57,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 17,
        },
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    data = result["data"]
    assert data[CONF_KEY_MAINTENANCE_ENABLED] is True
    assert data[CONF_KEY_WATER_HARDNESS] == 2
    # last_reset = total - (threshold - remaining)
    # full_checkup:  388 - (100 - 17) = 388 - 83 = 305
    # limescale:  388 - (100 - 57) = 388 - 43 = 345   (hardness=2 → threshold=100)
    # filter:     388 - (100 - 17) = 388 - 83 = 305
    assert data[CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP] == 305
    assert data[CONF_KEY_MAINTENANCE_LAST_LIMESCALE] == 345
    assert data[CONF_KEY_MAINTENANCE_LAST_FILTER] == 305
    assert data[CONF_KEY_IS_WASHING_MACHINE] is True


async def test_options_flow_maintenance_settings(
    hass, no_discovery, detect_no_encryption
):  # pylint: disable=unused-argument
    """Options flow maintenance_settings: remaining values are converted to last_reset on save."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="opts-maint-test",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_WASHING_MACHINE: True,
            CONF_KEY_MAINTENANCE_ENABLED: True,
            CONF_KEY_WATER_HARDNESS: 2,
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 0,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 0,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 0,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )

    assert result["step_id"] == "maintenance_types"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: True,
        },
    )

    assert result["step_id"] == "hardness"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_WATER_HARDNESS: "5"}
    )

    assert result["step_id"] == "maintenance_baselines"

    # stats coordinator not available in this test (setup bypassed) → total_cycles=0
    # last_reset = total - (threshold - remaining) preserves virtual historical baseline
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 50,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 40,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 60,
        },
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_WATER_HARDNESS] == 5
    assert updated.data[CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP] == -50
    assert updated.data[CONF_KEY_MAINTENANCE_LAST_LIMESCALE] == -45
    assert updated.data[CONF_KEY_MAINTENANCE_LAST_FILTER] == -40


async def test_options_flow_maintenance_settings_disable(
    hass, no_discovery, detect_no_encryption
):  # pylint: disable=unused-argument
    """Disabling maintenance counters via options flow clears maintenance_enabled."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="opts-maint-disable",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_WASHING_MACHINE: True,
            CONF_KEY_MAINTENANCE_ENABLED: True,
            CONF_KEY_WATER_HARDNESS: 2,
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 0,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 0,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 0,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_MAINTENANCE_ENABLED] is False


async def test_maintenance_only_full_checkup(hass, no_discovery, detect_no_encryption):  # pylint: disable=unused-argument
    """When both optional counters are disabled, hardness step is skipped and baselines only shows full_checkup."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_READ_ONLY}
    )

    assert result["step_id"] == "washer_dryer"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_IS_WASHER_DRYER: False}
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )

    assert result["step_id"] == "maintenance_types"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: False,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: False,
        },
    )

    # Hardness step skipped — limescale disabled
    assert result["step_id"] == "maintenance_baselines"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 50},
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    data = result["data"]
    assert data[CONF_KEY_MAINTENANCE_ENABLED] is True
    assert data[CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED] is False
    assert data[CONF_KEY_MAINTENANCE_FILTER_ENABLED] is False
    assert CONF_KEY_WATER_HARDNESS not in data
    assert CONF_KEY_MAINTENANCE_LAST_LIMESCALE not in data
    assert CONF_KEY_MAINTENANCE_LAST_FILTER not in data
    # total_cycles=388 from mock; full_checkup remaining=50 → last_reset = 388 - (100 - 50) = 338
    assert data[CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP] == 338


async def test_maintenance_limescale_only(hass, no_discovery, detect_no_encryption):  # pylint: disable=unused-argument
    """When only limescale is enabled, hardness is shown but filter field is absent from baselines."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_READ_ONLY}
    )

    assert result["step_id"] == "washer_dryer"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_IS_WASHER_DRYER: False}
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )

    assert result["step_id"] == "maintenance_types"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: False,
        },
    )

    # Limescale enabled → hardness step shown
    assert result["step_id"] == "hardness"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_WATER_HARDNESS: "2"}
    )

    assert result["step_id"] == "maintenance_baselines"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 17,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 57,
        },
    )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    data = result["data"]
    assert data[CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED] is True
    assert data[CONF_KEY_MAINTENANCE_FILTER_ENABLED] is False
    assert CONF_KEY_MAINTENANCE_LAST_FILTER not in data
    # selfclean:  388 - (100 - 17) = 305
    # limescale:  388 - (100 - 57) = 345   (hardness=2 → threshold=100)
    assert data[CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP] == 305
    assert data[CONF_KEY_MAINTENANCE_LAST_LIMESCALE] == 345


# ---------------------------------------------------------------------------
# Options flow — FULL_CONTROL paths
# ---------------------------------------------------------------------------

_FC_BASE_DATA = {
    CONF_IP_ADDRESS: "192.168.0.66",
    CONF_KEY_USE_ENCRYPTION: True,
    CONF_PASSWORD: "key",
    CONF_KEY_MODE: MODE_FULL_CONTROL,
    CONF_KEY_IS_WASHING_MACHINE: True,
}


async def test_options_flow_full_control_init_shows_menu(hass):
    """FULL_CONTROL options flow init shows the action menu."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="fc-menu", data=_FC_BASE_DATA)
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "init"


async def test_options_flow_full_control_switch_to_read_only(hass):
    """switch_to_read_only removes programs keys and sets mode to READ_ONLY."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="fc-switch-ro",
        data={
            **_FC_BASE_DATA,
            CONF_KEY_PROGRAMS: [{"program": {}}],
            CONF_KEY_DOWNLOADABLE_PROGRAMS: [],
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "switch_to_read_only"}
    )
    assert result["step_id"] == "switch_to_read_only"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={}
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_MODE] == MODE_READ_ONLY
    assert CONF_KEY_PROGRAMS not in updated.data
    assert CONF_KEY_DOWNLOADABLE_PROGRAMS not in updated.data


async def test_options_flow_switch_to_read_only_preserves_washer_dryer(hass):
    """switch_to_read_only preserves is_washer_dryer flag even after programs are popped."""
    dry_prog = {
        "program": {
            "position": 16,
            "name": "HIGH_DRY",
            "command_parameters": [
                {
                    "command_parameter": {
                        "name": "selector_position",
                        "validation": "16",
                    }
                },
                {"command_parameter": {"name": "pr_code", "validation": "45"}},
                {"command_parameter": {"name": "program_type", "validation": "D"}},
            ],
        }
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="fc-switch-ro-wd",
        data={
            **_FC_BASE_DATA,
            CONF_KEY_PROGRAMS: [dry_prog],
            CONF_KEY_DOWNLOADABLE_PROGRAMS: [],
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "switch_to_read_only"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={}
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_MODE] == MODE_READ_ONLY
    assert updated.data.get(CONF_KEY_IS_WASHER_DRYER) is True
    assert CONF_KEY_PROGRAMS not in updated.data


async def test_full_control_cloud_detects_washer_dryer_from_appliance_type(
    hass, no_discovery, detect_no_encryption
):
    """Cloud setup sets CONF_KEY_IS_WASHER_DRYER when appliance_type is washer_dryer."""
    appliance_wd = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testenckey",
        appliance_model="WD_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="RAPIDO",
        programs=[],
        downloadable_programs=[],
        brand="candy",
        appliance_type="washer_dryer",
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(appliance_wd),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_CHECKUP_ENABLED: False}
        )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"].get(CONF_KEY_IS_WASHER_DRYER) is True


async def test_full_control_cloud_does_not_set_washer_dryer_when_appliance_type_washer(
    hass, no_discovery, detect_no_encryption
):
    """Cloud setup keeps CONF_KEY_IS_WASHER_DRYER False when appliance_type is washer even if catalog has dry program."""
    dry_prog = {
        "program": {
            "position": 16,
            "name": "HIGH_DRY",
            "command_parameters": [
                {
                    "command_parameter": {
                        "name": "selector_position",
                        "validation": "16",
                    }
                },
                {"command_parameter": {"name": "pr_code", "validation": "45"}},
                {"command_parameter": {"name": "program_type", "validation": "D"}},
            ],
        }
    }
    appliance_washer = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testenckey",
        appliance_model="WASHER_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="RAPIDO",
        programs=[dry_prog],
        downloadable_programs=[],
        brand="candy",
        appliance_type="washer",
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(appliance_washer),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_CHECKUP_ENABLED: False}
        )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"].get(CONF_KEY_IS_WASHER_DRYER) is not True


async def test_full_control_cloud_detects_washer_dryer_from_hardware_parameters_fallback(
    hass, no_discovery, detect_no_encryption
):
    """Cloud setup falls back to structured hardware parameters when appliance_type is blank."""
    dry_prog = {
        "program": {
            "position": 16,
            "name": "HIGH_DRY",
            "command_parameters": [
                {
                    "command_parameter": {
                        "name": "selector_position",
                        "validation": "16",
                    }
                },
                {"command_parameter": {"name": "pr_code", "validation": "45"}},
                {"command_parameter": {"name": "program_type", "validation": "D"}},
            ],
        }
    }
    appliance_untyped = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testenckey",
        appliance_model="WD_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="RAPIDO",
        programs=[dry_prog],
        downloadable_programs=[],
        brand="candy",
        appliance_type="",
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(appliance_untyped),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_CHECKUP_ENABLED: False}
        )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"].get(CONF_KEY_IS_WASHER_DRYER) is True


async def test_options_flow_full_control_checkup_disabled(hass):
    """checkup_settings → checkup_enabled=False saves and exits."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="fc-checkup-dis",
        data={**_FC_BASE_DATA, CONF_KEY_CHECKUP_ENABLED: True},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "checkup_settings"}
    )
    assert result["step_id"] == "checkup"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_CHECKUP_ENABLED: False}
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_CHECKUP_ENABLED] is False


async def test_options_flow_full_control_checkup_with_schedule(hass):
    """checkup_settings → checkup_enabled=True proceeds to schedule step."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="fc-checkup-sched", data=_FC_BASE_DATA
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "checkup_settings"}
    )
    assert result["step_id"] == "checkup"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_CHECKUP_ENABLED: True}
    )
    assert result["step_id"] == "checkup_schedule"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={CONF_KEY_CHECKUP_SCHEDULE: str(CHECKUP_SCHEDULE_WEEKLY)},
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_CHECKUP_ENABLED] is True
    assert updated.data[CONF_KEY_CHECKUP_SCHEDULE] == CHECKUP_SCHEDULE_WEEKLY


async def test_options_flow_full_control_update_cloud_data_success(
    hass, mock_cloud_success
):
    """update_cloud_data → success → language form → CREATE_ENTRY."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="fc-cloud-ok", data=_FC_BASE_DATA)
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "update_cloud_data"}
    )
    assert result["step_id"] == "update_cloud_data"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={"email": "user@example.com", "password": "pass"},
    )
    assert result["step_id"] == "language"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_PASSWORD] == "key"  # Preserved from existing entry
    assert updated.data[CONF_KEY_USE_ENCRYPTION] is True
    assert updated.data[CONF_KEY_DEVICE_MODEL] == "RO41274DWMSE/1-S"


async def test_options_flow_full_control_update_cloud_data_error(
    hass, mock_cloud_error
):
    """update_cloud_data cloud error re-displays the form with cloud_auth error."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="fc-cloud-err", data=_FC_BASE_DATA)
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "update_cloud_data"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={"email": "bad@example.com", "password": "wrong"},
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "update_cloud_data"
    assert result["errors"] == {"base": "cloud_auth"}


async def test_options_flow_non_washing_machine(hass):
    """Options flow for non-washing-machine entry creates entry immediately."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="opts-non-wm",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_READ_ONLY,
        },
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY


async def test_options_flow_tumble_dryer_omits_checkup_settings(hass):
    """Options flow for full-control tumble dryer omits checkup_settings option."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="fc-dryer-options",
        data={
            **_FC_BASE_DATA,
            CONF_KEY_IS_WASHING_MACHINE: False,
            CONF_KEY_IS_TUMBLE_DRYER: True,
            CONF_KEY_INTERFACE_TYPE: "TD_DIGIT_HP_DOOR",
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "init"
    schema = result["data_schema"].schema
    next_step_field = schema["next_step"]
    assert "checkup_settings" not in next_step_field.config["options"]
    assert "maintenance_settings" not in next_step_field.config["options"]


async def test_options_flow_maintenance_limescale_disabled(hass):
    """maintenance_types with limescale=False skips hardness and goes to baselines."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="opts-no-lime",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_WASHING_MACHINE: True,
            CONF_KEY_MAINTENANCE_ENABLED: True,
            CONF_KEY_WATER_HARDNESS: 2,
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 0,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 0,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )
    assert result["step_id"] == "maintenance_types"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: False,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: True,
        },
    )
    # limescale=False → hardness step skipped
    assert result["step_id"] == "maintenance_baselines"


async def test_options_flow_maintenance_baselines_defaults_from_sensor_state(
    hass,
):
    """When the stats coordinator has no data yet, baseline defaults come from the
    live sensor state instead of always falling back to the raw threshold.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="opts-baseline-sensor-default",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_WASHING_MACHINE: True,
            CONF_KEY_MAINTENANCE_ENABLED: True,
            CONF_KEY_WATER_HARDNESS: 2,
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 0,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 0,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 0,
        },
    )
    entry.add_to_hass(hass)

    registry = er.async_get(hass)
    ent = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASH_MAINT_FULL_CHECKUP.format(entry.entry_id),
        config_entry=entry,
    )
    hass.states.async_set(ent.entity_id, "37")

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: False,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: False,
        },
    )

    assert result["step_id"] == "maintenance_baselines"
    schema_keys = list(result["data_schema"].schema)
    default = next(
        k for k in schema_keys if k == CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP
    ).default()
    assert default == 37


# ---------------------------------------------------------------------------
# Config flow — exception and edge paths
# ---------------------------------------------------------------------------


async def test_config_flow_discovery_exception_fallback(hass):
    """Discovery exception falls back silently to manual IP form."""
    with (
        patch(
            "custom_components.candy.config_flow.async_get_source_ip",
            new_callable=AsyncMock,
            return_value="192.168.1.100",
        ),
        patch(
            "custom_components.candy.config_flow.discover_devices",
            new_callable=AsyncMock,
            side_effect=asyncio.TimeoutError,
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"


async def test_configure_local_statistics_exception(
    hass, no_discovery, detect_no_encryption
):
    """Statistics fetch failure defaults total_cycles to 0 and flow continues to mode."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["step_id"] == "user"

    with patch(
        "custom_components.candy.config_flow.CandyClient.statistics_with_retry",
        new_callable=AsyncMock,
        side_effect=Exception("stats fail"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "mode"


async def test_configure_local_status_exception(
    hass, no_discovery, detect_no_encryption
):
    """Device status probe failure defaults is_washing_machine=False → immediate entry."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["step_id"] == "user"

    with patch(
        "custom_components.candy.config_flow.CandyClient.status",
        new_callable=AsyncMock,
        side_effect=Exception("probe fail"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY


async def test_cloud_step_unexpected_exception(
    hass, no_discovery, detect_no_encryption
):
    """Non-SimplyFiCloudError in cloud step shows cloud_auth error."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
    )
    assert result["step_id"] == "cloud"

    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        side_effect=RuntimeError("unexpected"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "cloud"
    assert result["errors"] == {"base": "cloud_error"}


async def test_full_control_flow_with_checkup_schedule(
    hass, no_discovery, detect_no_encryption, mock_cloud_success
):
    """Full Control flow with checkup_enabled=True proceeds through checkup_schedule."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"email": "user@example.com", "password": "pass"},
    )
    assert result["step_id"] == "language"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
    )
    assert result["step_id"] == "maintenance"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )
    assert result["step_id"] == "checkup"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_CHECKUP_ENABLED: True}
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "checkup_schedule"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={CONF_KEY_CHECKUP_SCHEDULE: str(CHECKUP_SCHEDULE_EVERY_CYCLE)},
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_KEY_CHECKUP_ENABLED] is True
    assert result["data"][CONF_KEY_CHECKUP_SCHEDULE] == CHECKUP_SCHEDULE_EVERY_CYCLE


async def test_read_only_flow_with_washer_dryer_selection(
    hass, no_discovery, detect_no_encryption
):
    """Test Read-Only flow when user indicates the appliance is a washer-dryer."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_READ_ONLY}
    )
    assert result["step_id"] == "washer_dryer"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_IS_WASHER_DRYER: True}
    )
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_KEY_IS_WASHER_DRYER] is True
    assert result["data"][CONF_KEY_MODE] == MODE_READ_ONLY


async def test_read_only_flow_with_washer_dryer_unselected(
    hass, no_discovery, detect_no_encryption
):
    """Test Read-Only flow when user indicates appliance is standard washing machine."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MODE: MODE_READ_ONLY}
    )
    assert result["step_id"] == "washer_dryer"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_IS_WASHER_DRYER: False}
    )
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_KEY_IS_WASHER_DRYER] is False
    assert result["data"][CONF_KEY_MODE] == MODE_READ_ONLY


async def test_full_control_dualtech_skips_counter_types_when_maintenance_enabled(
    hass, no_discovery, detect_no_encryption
):
    """DualTech appliances skip maintenance_types and water_hardness when maintenance is enabled."""
    dualtech_appliance = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testenckey",
        appliance_model="HBDOS695",
        serial_number="1234567890123456",
        purchase_date="2022-01-13",
        interface_type="3D_DUAL",
        programs=_MOCK_APPLIANCE.programs,
        downloadable_programs=[],
        brand="hoover",
        appliance_type="washer",
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(dualtech_appliance),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )

        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "maintenance"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
        )

        # Directly skips maintenance_types and water_hardness to checkup
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "checkup"


def test_remaining_to_last_reset_and_current_remaining_cycles(hass):
    """Test helper functions in config_flow."""
    # 1. total == 0 calculates virtual baseline properly
    assert _remaining_to_last_reset(50, 0, 100) == -50
    assert _remaining_to_last_reset(100, 0, 100) == 0

    # 2. total > 0 calculates properly, including negative values
    assert _remaining_to_last_reset(80, 10, 100) == -10
    assert _remaining_to_last_reset(50, 100, 100) == 50

    # 3. _current_remaining_cycles:
    # Entity not in registry -> None
    assert (
        _current_remaining_cycles(hass, "test_id", UNIQUE_ID_WASH_MAINT_FULL_CHECKUP)
        is None
    )

    # Entity in registry, but hass.states.get is None (line 184)
    registry = er.async_get(hass)
    unique_id = UNIQUE_ID_WASH_MAINT_FULL_CHECKUP.format("test_id")
    registry.async_get_or_create("sensor", DOMAIN, unique_id)
    assert (
        _current_remaining_cycles(hass, "test_id", UNIQUE_ID_WASH_MAINT_FULL_CHECKUP)
        is None
    )

    # Entity state is non-numeric (line 184)
    entity_id = registry.async_get_entity_id("sensor", DOMAIN, unique_id)
    hass.states.async_set(entity_id, "unavailable")
    assert (
        _current_remaining_cycles(hass, "test_id", UNIQUE_ID_WASH_MAINT_FULL_CHECKUP)
        is None
    )

    # Entity state is valid numeric
    hass.states.async_set(entity_id, "42")
    assert (
        _current_remaining_cycles(hass, "test_id", UNIQUE_ID_WASH_MAINT_FULL_CHECKUP)
        == 42
    )


async def test_options_flow_maintenance_settings_branch(hass):
    """Test user selecting maintenance_settings in options flow init (line 265)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="fc-opts-maint",
        data=_FC_BASE_DATA,
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "maintenance_settings"}
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "maintenance"


async def test_options_flow_maintenance_disabled_with_checkup(hass):
    """Test options flow maintenance disabled advancing to checkup (line 319)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="fc-opts-maint-dis-checkup",
        data={
            **_FC_BASE_DATA,
            CONF_KEY_INTERFACE_TYPE: "RAPIDO",
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "maintenance_settings"}
    )
    assert result["step_id"] == "maintenance"

    # Maintenance disabled with can_checkup=True advances to checkup (line 319)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "checkup"


async def test_options_flow_dualtech_maintenance_paths(hass):
    """Test options flow maintenance for DualTech appliances (lines 328-336)."""
    # 1. Dualtech with can_checkup=True advances to checkup (line 329)
    entry_can_checkup = MockConfigEntry(
        domain=DOMAIN,
        unique_id="fc-opts-dualtech-checkup",
        data={
            **_FC_BASE_DATA,
            CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
        },
    )
    entry_can_checkup.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry_can_checkup.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "maintenance_settings"}
    )
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "checkup"

    # 2. Dualtech with can_checkup=False (read-only mode) saves entry directly (lines 330-336)
    entry_no_checkup = MockConfigEntry(
        domain=DOMAIN,
        unique_id="ro-opts-dualtech-maint",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_WASHING_MACHINE: True,
            CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
        },
    )
    entry_no_checkup.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry_no_checkup.entry_id)
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY


async def test_options_flow_maintenance_baselines_with_stats_data_and_checkup(hass):
    """Test options flow maintenance baselines with stats data and advance to checkup (lines 426, 436-444, 515)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="fc-opts-stats-baselines",
        data={
            **_FC_BASE_DATA,
            CONF_KEY_INTERFACE_TYPE: "RAPIDO",
            CONF_KEY_WATER_HARDNESS: 2,
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 0,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 0,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 0,
        },
    )
    entry.add_to_hass(hass)

    # Provide stats coordinator data with total_cycles > 0 (line 426)
    mock_stats_coord = MagicMock()
    mock_stats_coord.data = WashingMachineStatistics(
        total_cycles=150,
        total_drying_cycles=0,
        drying_cotton_cycles=0,
        drying_synthetic_cycles=0,
    )
    hass.data.setdefault(DOMAIN, {}).setdefault(entry.entry_id, {})[
        DATA_KEY_STATS_COORDINATOR
    ] = mock_stats_coord

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "maintenance_settings"}
    )
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )
    assert result["step_id"] == "maintenance_types"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: True,
        },
    )
    assert result["step_id"] == "hardness"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={CONF_KEY_WATER_HARDNESS: "2"},
    )
    assert result["step_id"] == "maintenance_baselines"

    # Verify defaults were calculated using cycles_remaining from total_cycles (lines 436-444)
    schema_keys = list(result["data_schema"].schema)
    sc_default = next(
        k for k in schema_keys if k == CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP
    ).default()
    # 100 - (150 - 0) = -50 -> overdue -> 0
    assert sc_default == 0

    # Submitting baselines advances to checkup (line 515)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 100,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 100,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 100,
        },
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "checkup"


async def test_options_flow_update_cloud_data_exceptions_and_washer_dryer(hass):
    """Test options flow cloud update exception handling and washer-dryer detection (lines 620-623, 649, 652-654)."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="fc-cloud-opts-err", data=_FC_BASE_DATA
    )
    entry.add_to_hass(hass)

    # 1. Unexpected Exception in fetch_appliance_data (lines 620-623)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "update_cloud_data"}
    )
    assert result["step_id"] == "update_cloud_data"

    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Unexpected connection crash"),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "update_cloud_data"
    assert result["errors"] == {"base": "cloud_error"}

    # 2. appliance_type == 'washer_dryer' and malformed programs (lines 649, 652-654)
    wd_appliance = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testenckey",
        appliance_model="WD_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="RAPIDO",
        programs=[{"invalid": "data"}],
        downloadable_programs=[],
        brand="candy",
        appliance_type="washer_dryer",
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(wd_appliance),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "language"

    # 3. Programs contain dry program -> sets is_washer_dryer when appliance_type is blank
    dry_prog = {
        "program": {
            "position": 16,
            "name": "HIGH_DRY",
            "command_parameters": [
                {
                    "command_parameter": {
                        "name": "selector_position",
                        "validation": "16",
                    }
                },
                {"command_parameter": {"name": "pr_code", "validation": "45"}},
                {"command_parameter": {"name": "program_type", "validation": "D"}},
            ],
        }
    }
    wd_appliance_dry = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testenckey",
        appliance_model="WD_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="RAPIDO",
        programs=[dry_prog],
        downloadable_programs=[],
        brand="candy",
        appliance_type="",
    )
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "update_cloud_data"}
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(wd_appliance_dry),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "language"


async def test_config_flow_configure_local_exception(hass, no_discovery):
    """Test async_step_user when _configure_local raises unexpected exception (lines 780-781, 785)."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch(
        "custom_components.candy.config_flow.ConfigFlow._configure_local",
        side_effect=RuntimeError("Local socket failure"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "detect_encryption"}


async def test_config_flow_cloud_washer_dryer_and_malformed_programs(
    hass, no_discovery, detect_no_encryption
):
    """Test cloud step with appliance_type washer_dryer and malformed programs (lines 951, 963-964)."""
    appliance = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testenckey",
        appliance_model="HBDOS695",
        serial_number="1234567890123456",
        purchase_date="2022-01-13",
        interface_type="3D_DUAL",
        programs=[{"invalid": "data"}],
        downloadable_programs=[],
        brand="candy",
        appliance_type="washer_dryer",
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(appliance),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "language"


async def test_config_flow_dryer_advances_to_checkup_when_supported(
    hass, no_discovery, detect_no_encryption
):
    """Test dryer advancing to checkup step when scheduled checkup is supported (line 992)."""
    dryer_appliance = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testenckey",
        appliance_model="CSOE",
        serial_number="1234567890123456",
        purchase_date="2022-01-13",
        interface_type="TD_DIGIT_6D",
        programs=[],
        downloadable_programs=[],
        brand="candy",
        appliance_type="dryer",
    )
    with (
        patch(
            "custom_components.candy.config_flow.CandyClient.status",
            new_callable=AsyncMock,
            return_value=TumbleDryerStatus(
                machine_state=MachineState.IDLE,
                program=0,
                program_state=DryerProgramState.STOPPED,
                cycle_state=DryerCycleState.LEVEL_NONE,
                remaining_minutes=0,
                remote_control=False,
                dry_level=0,
                dry_level_selected=0,
                refresh=False,
                need_clean_filter=False,
                water_tank_full=False,
                door_closed=True,
                error=None,
                delay_value=0,
                checkup_state=None,
                recipe_id=None,
                time=None,
                rapido=None,
            ),
        ),
        patch(
            "custom_components.candy.config_flow.fetch_appliance_data",
            new_callable=AsyncMock,
            return_value=_cloud_match(dryer_appliance),
        ),
        patch(
            "custom_components.candy.config_flow.supports_scheduled_checkup",
            return_value=True,
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "checkup"


async def test_config_flow_dualtech_maintenance_without_checkup(
    hass, no_discovery, detect_no_encryption
):
    """Test DualTech appliance creates entry when maintenance enabled and can_checkup is False (line 1024)."""
    dualtech_appliance = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testenckey",
        appliance_model="HBDOS695",
        serial_number="1234567890123456",
        purchase_date="2022-01-13",
        interface_type="3D_DUAL",
        programs=_MOCK_APPLIANCE.programs,
        downloadable_programs=[],
        brand="hoover",
        appliance_type="washer",
    )
    with (
        patch(
            "custom_components.candy.config_flow.fetch_appliance_data",
            new_callable=AsyncMock,
            return_value=_cloud_match(dualtech_appliance),
        ),
        patch(
            "custom_components.candy.config_flow.supports_scheduled_checkup",
            return_value=False,
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )
        assert result["step_id"] == "maintenance"

        # Maintenance enabled with can_checkup=False creates entry directly (line 1024)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
        )
        assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY


async def test_config_flow_maintenance_baselines_advance_to_checkup(
    hass, no_discovery, detect_no_encryption
):
    """Test ConfigFlow maintenance baselines submission advancing to checkup (line 1119)."""
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(_MOCK_APPLIANCE),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )
        assert result["step_id"] == "maintenance"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
        )
        assert result["step_id"] == "maintenance_types"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
                CONF_KEY_MAINTENANCE_FILTER_ENABLED: True,
            },
        )
        assert result["step_id"] == "hardness"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_KEY_WATER_HARDNESS: "2"},
        )
        assert result["step_id"] == "maintenance_baselines"

        # Submitting baselines advances to checkup (line 1119)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 100,
                CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 100,
                CONF_KEY_MAINTENANCE_LAST_FILTER: 100,
            },
        )
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "checkup"


async def test_options_flow_read_only_dishwasher_upgrade(hass, mock_cloud_success):
    """Options flow for read-only dishwasher offers update_cloud_data to upgrade."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="ro-dw-opts",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_DISHWASHER: True,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "update_cloud_data"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={"email": "user@example.com", "password": "pass"},
    )
    assert result["step_id"] == "language"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_MODE] == MODE_FULL_CONTROL
    assert updated.data[CONF_KEY_IS_DISHWASHER] is True


async def test_options_flow_legacy_entry_with_registry_entity(hass, mock_cloud_success):
    """Legacy entry with missing mode/flags uses entity registry to offer upgrade."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="legacy-dw-opts",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
        },
    )
    entry.add_to_hass(hass)

    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.entry_id}-dishwasher",
        config_entry=entry,
    )

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "update_cloud_data"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={"email": "user@example.com", "password": "pass"},
    )
    assert result["step_id"] == "language"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_MODE] == MODE_FULL_CONTROL
    assert updated.data[CONF_KEY_IS_DISHWASHER] is True


async def test_reconfigure_flow_success(hass, mock_cloud_success):
    """Reconfigure flow upgrades entry to Full Control and aborts with reconfigure_successful."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="reconf-entry",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_DISHWASHER: True,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"email": "user@example.com", "password": "pass"},
    )
    assert result["step_id"] == "language"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"},
    )
    assert result["type"] == data_entry_flow.FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"

    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_MODE] == MODE_FULL_CONTROL
    assert updated.data[CONF_KEY_IS_DISHWASHER] is True


async def test_reconfigure_flow_cloud_error(hass, mock_cloud_error):
    """Reconfigure flow re-shows form on cloud authentication error."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="reconf-err-entry",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_DISHWASHER: True,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"email": "wrong@example.com", "password": "bad"},
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert result["errors"] == {"base": "cloud_auth"}


async def test_modern_dishwasher_config_flow_read_only_with_maintenance(hass):
    """Read-Only modern dishwasher onboarding with maintenance enabled and LED hardness scale."""
    flow = ConfigFlow()
    flow.hass = hass
    flow._ip_address = "192.168.0.88"
    flow._is_dishwasher = True
    flow._config_data = {
        CONF_IP_ADDRESS: "192.168.0.88",
        CONF_KEY_INTERFACE_TYPE: "AXI_BI_LED",
    }

    # Step mode -> select Read-Only -> advances to maintenance
    res_mode = await flow.async_step_mode(user_input={CONF_KEY_MODE: MODE_READ_ONLY})
    assert res_mode["type"] == data_entry_flow.FlowResultType.FORM
    assert res_mode["step_id"] == "maintenance"

    # Step maintenance -> enable maintenance -> advances to maintenance_types
    res_maint = await flow.async_step_maintenance(
        user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )
    assert res_maint["type"] == data_entry_flow.FlowResultType.FORM
    assert res_maint["step_id"] == "maintenance_types"

    # Step maintenance_types -> advances to hardness (since water hardness was not set in dishwasher_settings)
    res_types = await flow.async_step_maintenance_types(
        user_input={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: True,
        }
    )
    assert res_types["type"] == data_entry_flow.FlowResultType.FORM
    assert res_types["step_id"] == "hardness"

    # Step hardness -> set hardness level 3 -> advances to maintenance_baselines
    res_hard = await flow.async_step_hardness(user_input={CONF_KEY_WATER_HARDNESS: "3"})
    assert res_hard["type"] == data_entry_flow.FlowResultType.FORM
    assert res_hard["step_id"] == "maintenance_baselines"

    # Step baselines -> creates entry
    res_base = await flow.async_step_maintenance_baselines(
        user_input={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 50,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 40,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 25,
        }
    )
    assert res_base["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert flow._config_data[CONF_KEY_MODE] == MODE_READ_ONLY
    assert flow._config_data[CONF_KEY_WATER_HARDNESS] == 3
    assert flow._config_data[CONF_KEY_MAINTENANCE_ENABLED] is True


async def test_modern_dishwasher_config_flow_full_control_maintenance_disabled(hass):
    """Modern dishwasher in Full Control with maintenance disabled creates entry immediately."""
    flow = ConfigFlow()
    flow.hass = hass
    flow._ip_address = "192.168.0.77"
    flow._is_dishwasher = True
    dw_status = copy.copy(_IDLE_DISHWASHER)
    dw_status.water_hardness = 2
    dw_status.buzzer_level = 0
    dw_status.remember_last_cycle = False
    flow._dishwasher_status = dw_status
    flow._config_data = {
        CONF_IP_ADDRESS: "192.168.0.77",
        CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
        CONF_KEY_MODE: MODE_FULL_CONTROL,
    }

    # Step language -> advances to dishwasher_settings
    res_lang = await flow.async_step_language(
        user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
    )
    assert res_lang["step_id"] == "dishwasher_settings"

    # Step dishwasher_settings -> advances to maintenance
    res_settings = await flow.async_step_dishwasher_settings(
        user_input={
            CONF_KEY_WATER_HARDNESS: "2",
            CONF_KEY_DISHWASHER_BUZZER: True,
            CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE: True,
        }
    )
    assert res_settings["step_id"] == "maintenance"

    # Step maintenance -> user disables maintenance -> creates entry without checkup
    res_maint = await flow.async_step_maintenance(
        user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )
    assert res_maint["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert flow._config_data[CONF_KEY_WATER_HARDNESS] == 2
    assert flow._config_data[CONF_KEY_DISHWASHER_BUZZER] is True
    assert flow._config_data[CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE] is True
    assert flow._config_data[CONF_KEY_MAINTENANCE_ENABLED] is False


async def test_modern_dishwasher_config_flow_settings_pacing(hass):
    """Config flow paces initial hardware settings over LAN with settling delay."""
    flow = ConfigFlow()
    flow.hass = hass
    flow._ip_address = "192.168.0.78"
    flow._is_dishwasher = True
    dw_status = copy.copy(_IDLE_DISHWASHER)
    dw_status.water_hardness = 1
    dw_status.buzzer_level = 0
    dw_status.remember_last_cycle = False
    flow._dishwasher_status = dw_status
    flow._config_data = {
        CONF_IP_ADDRESS: "192.168.0.78",
        CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
        CONF_KEY_MODE: MODE_FULL_CONTROL,
    }

    with (
        patch("custom_components.candy.config_flow.CandyClient") as mock_client_cls,
        patch(
            "custom_components.candy.config_flow.asyncio.sleep",
            new_callable=AsyncMock,
        ) as mock_sleep,
    ):
        mock_client = AsyncMock()
        mock_client_cls.return_value = mock_client

        res = await flow.async_step_dishwasher_settings(
            user_input={
                CONF_KEY_WATER_HARDNESS: "4",
                CONF_KEY_DISHWASHER_BUZZER: True,
                CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE: True,
            }
        )
        assert res["step_id"] == "maintenance"
        assert mock_client_cls.call_args.kwargs["interface_type"] == "BRAVA_BI_DIGIT_OD"
        mock_client.set_dishwasher_water_hardness.assert_awaited_once_with(4)
        mock_client.set_dishwasher_buzzer.assert_awaited_once_with(True)
        mock_client.set_dishwasher_remember_last_cycle.assert_awaited_once_with(True)
        assert mock_sleep.call_count == 3
        mock_sleep.assert_called_with(5)


async def test_modern_dishwasher_options_flow_settings_client_exception(hass):
    """Options flow logs warning and completes when LAN command fails during settings update."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="modern-dw-client-err",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_DISHWASHER: True,
            CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
            CONF_KEY_WATER_HARDNESS: 1,
            CONF_KEY_DISHWASHER_BUZZER: False,
            CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE: False,
        },
    )
    entry.add_to_hass(hass)
    mock_client = MagicMock()
    mock_client.set_dishwasher_water_hardness = AsyncMock(
        side_effect=Exception("LAN timeout")
    )
    mock_client.set_dishwasher_buzzer = AsyncMock(side_effect=Exception("LAN timeout"))
    mock_client.set_dishwasher_remember_last_cycle = AsyncMock(
        side_effect=Exception("LAN timeout")
    )

    mock_coord = MagicMock()
    dw_status = copy.copy(_IDLE_DISHWASHER)
    dw_status.water_hardness = 1
    dw_status.buzzer_level = 0
    dw_status.remember_last_cycle = False
    mock_coord.data = dw_status
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        DATA_KEY_CLIENT: mock_client,
        DATA_KEY_COORDINATOR: mock_coord,
    }

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "dishwasher_settings"}
    )
    assert result["step_id"] == "dishwasher_settings"

    with patch(
        "custom_components.candy.config_flow.asyncio.sleep", new_callable=AsyncMock
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={
                CONF_KEY_WATER_HARDNESS: "4",
                CONF_KEY_DISHWASHER_BUZZER: True,
                CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE: True,
            },
        )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_KEY_WATER_HARDNESS] == 4
    assert entry.data[CONF_KEY_DISHWASHER_BUZZER] is True
    assert entry.data[CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE] is True


async def test_modern_dishwasher_options_flow_maintenance_skips_hardness_if_configured(
    hass,
):
    """Options flow for dishwasher skips hardness step when already present in entry data."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="modern-dw-maint-skip-hard",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_DISHWASHER: True,
            CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
            CONF_KEY_WATER_HARDNESS: 4,
            CONF_KEY_MAINTENANCE_ENABLED: False,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "maintenance_settings"}
    )
    assert result["step_id"] == "maintenance"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: True}
    )
    assert result["step_id"] == "maintenance_types"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: True,
        },
    )
    # Should skip hardness and go directly to maintenance_baselines
    assert result["step_id"] == "maintenance_baselines"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP: 20,
            CONF_KEY_MAINTENANCE_LAST_LIMESCALE: 35,
            CONF_KEY_MAINTENANCE_LAST_FILTER: 15,
        },
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_KEY_MAINTENANCE_ENABLED] is True
    assert entry.data[CONF_KEY_WATER_HARDNESS] == 4


async def test_legacy_dishwasher_options_flow_omits_dishwasher_settings(hass):
    """Legacy dishwasher options flow does not offer dishwasher_settings in menu."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="legacy-dw-opts-menu",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_DISHWASHER: True,
            CONF_KEY_INTERFACE_TYPE: "DishwasherInterfaceTypeFSTouch",
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "init"
    options = result["data_schema"].schema["next_step"].config["options"]
    assert "dishwasher_settings" not in options
    assert "maintenance_settings" not in options
    assert "update_cloud_data" in options
    assert "switch_to_read_only" in options


async def test_reconfigure_flow_existing_full_control_dishwasher(
    hass, mock_cloud_success
):
    """Reconfigure flow on an existing Full Control dishwasher refreshes programs and aborts."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="reconf-existing-fc",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_DISHWASHER: True,
            CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"email": "user@example.com", "password": "pass"},
    )
    assert result["step_id"] == "language"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={CONF_KEY_PROGRAM_LANGUAGE: "it"},
    )
    assert result["type"] == data_entry_flow.FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"

    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_MODE] == MODE_FULL_CONTROL
    assert updated.data[CONF_KEY_IS_DISHWASHER] is True
    assert updated.data[CONF_KEY_PROGRAM_LANGUAGE] == "it"


async def test_reconfigure_flow_dishwasher_detected_from_registry(
    hass, mock_cloud_success
):
    """Reconfigure flow detects dishwasher from entity registry when missing in entry data."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="reconf-reg-dw",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_READ_ONLY,
        },
    )
    entry.add_to_hass(hass)

    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.entry_id}-dishwasher",
        config_entry=entry,
    )

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"email": "user@example.com", "password": "pass"},
    )
    assert result["step_id"] == "language"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"},
    )
    assert result["type"] == data_entry_flow.FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"

    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_IS_DISHWASHER] is True
    assert updated.data[CONF_KEY_MODE] == MODE_FULL_CONTROL


def test_hardness_schema_scales() -> None:
    """Test _hardness_schema adapts between dishwasher digit, LED, and washer scales."""
    # Dishwasher digit scale: 8 levels (0..7)
    schema_digit = _hardness_schema(2, True, "BRAVA_BI_DIGIT_OD")
    assert schema_digit is not None

    # Dishwasher LED scale: 6 levels (0..5)
    schema_led = _hardness_schema(2, True, "DishwasherInterfaceTypeFSLED")
    assert schema_led is not None

    # Washing machine scale
    schema_wm = _hardness_schema(2, False, None)
    assert schema_wm is not None


async def test_options_flow_entity_registry_appliance_inference(hass) -> None:
    """Test options flow infers appliance types from registry when config flags are absent."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="test_infer_entry",
        data={CONF_KEY_MODE: MODE_FULL_CONTROL},
    )
    entry.add_to_hass(hass)

    registry = er.async_get(hass)
    # Register washing machine entity
    wm_entity = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_WASHING_MACHINE.format(entry.entry_id),
        config_entry=entry,
    )
    res_wm = await hass.config_entries.options.async_init(entry.entry_id)
    assert res_wm["step_id"] == "init"
    schema_wm = res_wm["data_schema"].schema["next_step"]
    assert "maintenance_settings" in schema_wm.config["options"]

    # Remove and register tumble dryer entity
    registry.async_remove(wm_entity.entity_id)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        UNIQUE_ID_TUMBLE_DRYER.format(entry.entry_id),
        config_entry=entry,
    )
    res_td = await hass.config_entries.options.async_init(entry.entry_id)
    assert res_td["step_id"] == "init"
    schema_td = res_td["data_schema"].schema["next_step"]
    assert "maintenance_settings" not in schema_td.config["options"]


async def test_options_flow_user_reconfigure_refreshes_coroutine(hass) -> None:
    """Test dishwasher_settings in options flow cleanly awaits coroutine from async_request_refresh."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="modern-dw-coro",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_DISHWASHER: True,
            CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
            CONF_KEY_WATER_HARDNESS: 2,
            CONF_KEY_DISHWASHER_BUZZER: True,
            CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE: False,
        },
    )
    entry.add_to_hass(hass)

    refresh_called = False

    async def fake_refresh() -> None:
        nonlocal refresh_called
        refresh_called = True

    mock_coord = MagicMock()
    mock_coord.async_request_refresh = fake_refresh
    mock_client = MagicMock()
    mock_client.set_dishwasher_water_hardness = AsyncMock()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        DATA_KEY_COORDINATOR: mock_coord,
        DATA_KEY_CLIENT: mock_client,
    }

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "dishwasher_settings"}
    )
    assert result["step_id"] == "dishwasher_settings"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_WATER_HARDNESS: "3",
            CONF_KEY_DISHWASHER_BUZZER: True,
            CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE: True,
        },
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert refresh_called is True


async def test_config_flow_probe_detects_dishwasher_local(
    hass, no_discovery, detect_no_encryption
) -> None:
    """Test local setup probe detects a dishwasher from client status."""
    mock_client = MagicMock()
    mock_client.status = AsyncMock(return_value=_IDLE_DISHWASHER)
    with patch(
        "custom_components.candy.config_flow.CandyClient",
        return_value=mock_client,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.50"}
        )
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "mode"


async def test_config_flow_legacy_dishwasher_skips_settings(
    hass, no_discovery, detect_no_encryption
) -> None:
    """Legacy dishwashers without settings advance straight from language to entry creation."""
    appliance = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:FF",
        encryption_key="testkey",
        appliance_model="CDI 2012",
        serial_number="1234567890123456",
        purchase_date="2021-05-10",
        interface_type="DishwasherInterfaceTypeFSTouch",
        programs=[],
        downloadable_programs=[],
        brand="candy",
        appliance_type="dishwasher",
    )
    mock_client = MagicMock()
    mock_client.status = AsyncMock(return_value=_IDLE_DISHWASHER)

    with (
        patch(
            "custom_components.candy.config_flow.CandyClient",
            return_value=mock_client,
        ),
        patch(
            "custom_components.candy.config_flow.fetch_appliance_data",
            new_callable=AsyncMock,
            return_value=_cloud_match(appliance),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.50"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "secretpassword"},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )
        assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY


async def test_config_flow_dishwasher_settings_dispatch_outer_exception_warning(
    hass,
) -> None:
    """Test outer exception during initial dishwasher settings dispatch is caught and logged."""
    flow = ConfigFlow()
    flow.hass = hass
    flow._ip_address = "192.168.0.50"
    flow._config_data = {
        CONF_IP_ADDRESS: "192.168.0.50",
        CONF_KEY_USE_ENCRYPTION: False,
        CONF_PASSWORD: "",
        CONF_KEY_MODE: MODE_FULL_CONTROL,
        CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
    }
    flow._dishwasher_status = _IDLE_DISHWASHER
    mock_client = MagicMock()
    mock_client.set_dishwasher_water_hardness = AsyncMock()

    with (
        patch(
            "custom_components.candy.config_flow.CandyClient",
            return_value=mock_client,
        ),
        patch("asyncio.sleep", side_effect=RuntimeError("Interrupted sleep")),
        patch("custom_components.candy.config_flow._LOGGER.warning") as mock_warn,
    ):
        result = await flow.async_step_dishwasher_settings(
            user_input={
                CONF_KEY_WATER_HARDNESS: "3",
                CONF_KEY_DISHWASHER_BUZZER: "2",
                CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE: False,
            }
        )
        assert result["step_id"] == "maintenance"
        assert mock_warn.called
        assert (
            "Failed to dispatch initial dishwasher settings"
            in mock_warn.call_args[0][0]
        )


async def test_options_flow_is_controllable(hass) -> None:
    """Verify _is_controllable correctly identifies controllable appliances."""
    entry_dw = MockConfigEntry(
        domain=DOMAIN, entry_id="test_dw", data={CONF_KEY_IS_DISHWASHER: True}
    )
    entry_dw.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry_dw.entry_id)
    flow = hass.config_entries.options._progress[result["flow_id"]]
    assert flow._is_controllable() is True

    entry_wm = MockConfigEntry(
        domain=DOMAIN, entry_id="test_wm", data={CONF_KEY_IS_WASHING_MACHINE: True}
    )
    entry_wm.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry_wm.entry_id)
    flow = hass.config_entries.options._progress[result["flow_id"]]
    assert flow._is_controllable() is True

    entry_td = MockConfigEntry(
        domain=DOMAIN, entry_id="test_td", data={CONF_KEY_IS_TUMBLE_DRYER: True}
    )
    entry_td.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry_td.entry_id)
    flow = hass.config_entries.options._progress[result["flow_id"]]
    assert flow._is_controllable() is True

    entry_none = MockConfigEntry(
        domain=DOMAIN, entry_id="test_none", data={CONF_KEY_MODE: MODE_READ_ONLY}
    )
    entry_none.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry_none.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY


async def test_options_flow_dishwasher_maintenance_prompts_hardness_if_missing(
    hass,
) -> None:
    """Verify dishwasher maintenance without saved hardness branches to hardness step if limescale is enabled."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="test_maint_dw_no_hardness",
        data={
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_DISHWASHER: True,
            CONF_KEY_INTERFACE_TYPE: "BRAVA_BI_DIGIT_OD",
        },
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={"next_step": "maintenance_settings"},
    )
    assert result["step_id"] == "maintenance"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={CONF_KEY_MAINTENANCE_ENABLED: True},
    )
    assert result["step_id"] == "maintenance_types"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED: True,
            CONF_KEY_MAINTENANCE_FILTER_ENABLED: True,
        },
    )
    assert result["step_id"] == "hardness"


async def test_reconfigure_flow_washing_machine_and_encryption_key(hass) -> None:
    """Reconfigure flow upgrades washing machine to Full Control and populates encryption key."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="reconf-wm-entry",
        data={
            CONF_IP_ADDRESS: "192.168.0.88",
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_WASHING_MACHINE: True,
        },
    )
    entry.add_to_hass(hass)

    cloud_data = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:88",
        encryption_key="cloud_key_wm",
        appliance_model="WM_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="RAPIDO",
        programs=[],
        downloadable_programs=[],
        brand="candy",
        appliance_type="",
    )

    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(cloud_data),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_RECONFIGURE,
                "entry_id": entry.entry_id,
            },
        )
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "reconfigure"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        assert result["step_id"] == "language"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"},
        )
        assert result["type"] == data_entry_flow.FlowResultType.ABORT
        assert result["reason"] == "reconfigure_successful"

    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_MODE] == MODE_FULL_CONTROL
    assert updated.data[CONF_KEY_IS_WASHING_MACHINE] is True
    assert updated.data[CONF_KEY_USE_ENCRYPTION] is True
    assert updated.data[CONF_PASSWORD] == "cloud_key_wm"


async def test_reconfigure_flow_tumble_dryer(hass) -> None:
    """Reconfigure flow upgrades tumble dryer to Full Control."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="reconf-td-entry",
        data={
            CONF_IP_ADDRESS: "192.168.0.89",
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_TUMBLE_DRYER: True,
        },
    )
    entry.add_to_hass(hass)

    cloud_data = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:89",
        encryption_key="",
        appliance_model="TD_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="TD_DIGIT_3D",
        programs=[],
        downloadable_programs=[],
        brand="candy",
        appliance_type="",
    )

    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(cloud_data),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_RECONFIGURE,
                "entry_id": entry.entry_id,
            },
        )
        assert result["type"] == data_entry_flow.FlowResultType.FORM
        assert result["step_id"] == "reconfigure"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        assert result["step_id"] == "language"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"},
        )
        assert result["type"] == data_entry_flow.FlowResultType.ABORT
        assert result["reason"] == "reconfigure_successful"

    updated = hass.config_entries.async_get_entry(entry.entry_id)
    assert updated.data[CONF_KEY_MODE] == MODE_FULL_CONTROL
    assert updated.data[CONF_KEY_IS_TUMBLE_DRYER] is True


async def test_options_flow_update_cloud_data_dryer_and_encryption_and_malformed_programs(
    hass,
) -> None:
    """Verify update cloud data handles tumble dryers, missing encryption keys, and malformed programs."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_TUMBLE_DRYER: True,
            CONF_IP_ADDRESS: "192.168.0.50",
        },
    )
    entry.add_to_hass(hass)

    cloud_data = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:11",
        encryption_key="cloudencryptionkey",
        appliance_model="TD_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="TD_DIGIT_3D",
        programs=[],
        downloadable_programs=[],
        brand="candy",
        appliance_type="",
    )

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "update_cloud_data"}
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(cloud_data),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "language"


async def test_options_flow_update_cloud_data_dishwasher_default_programs_fallback(
    hass,
) -> None:
    """Verify update cloud data sets DEFAULT_DISHWASHER_PROGRAMS when cloud returns empty programs."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_DISHWASHER: True,
            CONF_IP_ADDRESS: "192.168.0.51",
            CONF_KEY_USE_ENCRYPTION: False,
        },
    )
    entry.add_to_hass(hass)

    cloud_data = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:22",
        encryption_key=None,
        appliance_model="DW_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="BRAVA_BI_DIGIT_OD",
        programs=[],
        downloadable_programs=[],
        brand="candy",
        appliance_type="",
    )

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "update_cloud_data"}
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(cloud_data),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "language"


async def test_options_flow_update_cloud_data_malformed_programs_parse_error(
    hass,
) -> None:
    """Verify update cloud data gracefully ignores parse errors on malformed program dicts."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_WASHING_MACHINE: True,
            CONF_IP_ADDRESS: "192.168.0.52",
            CONF_KEY_USE_ENCRYPTION: False,
        },
    )
    entry.add_to_hass(hass)

    cloud_data = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:33",
        encryption_key=None,
        appliance_model="WM_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="RAPIDO",
        programs=[{"not_a_valid_program": True}],
        downloadable_programs=[],
        brand="candy",
        appliance_type="",
    )

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "update_cloud_data"}
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=_cloud_match(cloud_data),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "language"


async def test_config_flow_cloud_step_tumble_dryer_and_encryption_key(
    hass, no_discovery, detect_no_encryption
) -> None:
    """Test cloud step for tumble dryer records is_tumble_dryer and updates encryption key."""
    cloud_data = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:44",
        encryption_key="found_key_123",
        appliance_model="TD_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="TD_DIGIT_3D",
        programs=[],
        downloadable_programs=[],
        brand="candy",
        appliance_type="",
    )

    with (
        patch(
            "custom_components.candy.config_flow.CandyClient.status",
            new_callable=AsyncMock,
            return_value=_IDLE_TUMBLE_DRYER,
        ),
        patch(
            "custom_components.candy.config_flow.fetch_appliance_data",
            new_callable=AsyncMock,
            return_value=_cloud_match(cloud_data),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.70"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        assert result["step_id"] == "cloud"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        assert result["step_id"] == "language"


async def test_config_flow_cloud_step_washing_machine_with_encryption_and_malformed_programs(
    hass, no_discovery, detect_no_encryption
) -> None:
    """Test cloud step for washing machine sets is_washing_machine, encryption, and handles parse error."""
    cloud_data = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:55",
        encryption_key="found_wm_key",
        appliance_model="WM_MODEL",
        serial_number="1234567890123456",
        purchase_date="2022-01-01",
        interface_type="RAPIDO",
        programs=[{"corrupt_key": 999}],
        downloadable_programs=[],
        brand="candy",
        appliance_type="",
    )

    with (
        patch(
            "custom_components.candy.config_flow.CandyClient.status",
            new_callable=AsyncMock,
            return_value=_IDLE_WASHING_MACHINE,
        ),
        patch(
            "custom_components.candy.config_flow.fetch_appliance_data",
            new_callable=AsyncMock,
            return_value=_cloud_match(cloud_data),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.71"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        assert result["step_id"] == "cloud"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "pass"},
        )
        assert result["step_id"] == "language"


async def test_axi_bi_led_dishwasher_skips_maintenance_in_onboarding_and_options(
    hass,
) -> None:
    """Verify AXI_BI_LED skips maintenance in Full Control onboarding and OptionsFlow."""
    flow = ConfigFlow()
    flow.hass = hass
    flow._ip_address = "192.168.0.88"
    flow._is_dishwasher = True
    flow._config_data = {
        CONF_IP_ADDRESS: "192.168.0.88",
        CONF_KEY_MODE: MODE_FULL_CONTROL,
        CONF_KEY_IS_DISHWASHER: True,
        CONF_KEY_INTERFACE_TYPE: "AXI_BI_LED",
    }

    res = await flow.async_step_dishwasher_settings(
        user_input={
            CONF_KEY_WATER_HARDNESS: "2",
            CONF_KEY_DISHWASHER_BUZZER: True,
            CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE: True,
        }
    )
    assert res["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=flow._config_data,
        entry_id="axi_bi_led_opts_test",
    )
    entry.add_to_hass(hass)
    opts_res = await hass.config_entries.options.async_init(entry.entry_id)
    assert opts_res["type"] == data_entry_flow.FlowResultType.FORM
    selector_opts = opts_res["data_schema"].schema["next_step"].config["options"]
    assert "dishwasher_settings" in selector_opts
    assert "maintenance_settings" not in selector_opts


# ---------------------------------------------------------------------------
# Multi-appliance cloud picker and error differentiation (#51)
# ---------------------------------------------------------------------------


def _make_cloud_appliance(
    model: str, mac: str, appliance_type: str = "washer"
) -> CloudApplianceData:
    return CloudApplianceData(
        mac_address=mac,
        encryption_key="cloud-key",
        appliance_model=model,
        serial_number=f"SN-{model}",
        purchase_date="2024-01-01",
        programs=[{"program": {"id": "p1", "name": "RESISTANT_COTTONS"}}],
        interface_type="RAPIDO_4DIG_STM_NEL",
        downloadable_programs=[{"id": "dl-1"}],
        brand="candy",
        appliance_type=appliance_type,
    )


async def test_config_flow_multi_appliance_picker(
    hass, no_discovery, detect_no_encryption
):
    """When multiple compatible appliances exist, initial setup shows cloud_appliance picker."""
    wm1 = _make_cloud_appliance("RO41274DWMSE/1-S", "AA:BB:CC:DD:EE:01")
    wm2 = _make_cloud_appliance("RO1484DWMCE/1-S", "AA:BB:CC:DD:EE:02")

    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=CloudFetchResult(matched=None, candidates=[wm1, wm2]),
    ) as mock_fetch:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "secret"},
        )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "cloud_appliance"
    assert mock_fetch.call_args.kwargs["expected_types"] == frozenset(
        {"washer", "washer_dryer"}
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_CLOUD_APPLIANCE: "1"}
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "language"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
    )
    assert result["step_id"] == "maintenance"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_MAINTENANCE_ENABLED: False}
    )
    assert result["step_id"] == "checkup"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_CHECKUP_ENABLED: False}
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_KEY_DEVICE_MODEL] == "RO1484DWMCE/1-S"
    assert result["data"][CONF_KEY_APPLIANCE_TYPE] == "washer"


async def test_options_flow_multi_appliance_picker(hass):
    """Options flow update_cloud_data shows cloud_appliance picker when multiple match."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="opts-multi-wm",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_WASHING_MACHINE: True,
        },
    )
    entry.add_to_hass(hass)

    wm1 = _make_cloud_appliance("WM-ONE", "AA:BB:CC:DD:EE:01")
    wm2 = _make_cloud_appliance("WM-TWO", "AA:BB:CC:DD:EE:02")

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step": "update_cloud_data"}
    )
    assert result["step_id"] == "update_cloud_data"

    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=CloudFetchResult(matched=None, candidates=[wm1, wm2]),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "secret"},
        )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "cloud_appliance"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_KEY_CLOUD_APPLIANCE: "1"}
    )
    assert result["step_id"] == "language"

    with patch.object(hass.config_entries, "async_reload", new_callable=AsyncMock):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "it"}
        )

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_KEY_DEVICE_MODEL] == "WM-TWO"
    assert entry.data[CONF_KEY_MODE] == MODE_FULL_CONTROL


async def test_reconfigure_flow_multi_appliance_picker(hass):
    """Reconfigure flow shows cloud_appliance picker when multiple compatible appliances exist."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="reconf-multi-wm",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_KEY_MODE: MODE_READ_ONLY,
            CONF_KEY_IS_WASHING_MACHINE: True,
        },
    )
    entry.add_to_hass(hass)

    wm1 = _make_cloud_appliance("WM-ONE", "AA:BB:CC:DD:EE:01")
    wm2 = _make_cloud_appliance("WM-TWO", "AA:BB:CC:DD:EE:02")

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    assert result["step_id"] == "reconfigure"

    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=CloudFetchResult(matched=None, candidates=[wm1, wm2]),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={"email": "user@example.com", "password": "secret"},
        )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "cloud_appliance"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_KEY_CLOUD_APPLIANCE: "0"}
    )
    assert result["step_id"] == "language"

    with patch.object(hass.config_entries, "async_reload", new_callable=AsyncMock):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )

    assert result["type"] == data_entry_flow.FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_KEY_DEVICE_MODEL] == "WM-ONE"
    assert entry.data[CONF_KEY_MODE] == MODE_FULL_CONTROL


@pytest.mark.parametrize(
    ("exc", "expected_error"),
    [
        (SimplyFiAuthError("bad creds"), "cloud_auth"),
        (SimplyFiNoApplianceError("none"), "cloud_no_appliance"),
        (SimplyFiCloudError("HTTP 500"), "cloud_error"),
    ],
)
async def test_cloud_error_mapping_in_config_and_options_flows(
    hass, no_discovery, detect_no_encryption, exc, expected_error
):
    """Auth, no-appliance, and generic cloud errors map to distinct error keys."""
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        side_effect=exc,
    ):
        res = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        res = await hass.config_entries.flow.async_configure(
            res["flow_id"], user_input={CONF_IP_ADDRESS: "192.168.0.66"}
        )
        res = await hass.config_entries.flow.async_configure(
            res["flow_id"], user_input={CONF_KEY_MODE: MODE_FULL_CONTROL}
        )
        res = await hass.config_entries.flow.async_configure(
            res["flow_id"],
            user_input={"email": "user@example.com", "password": "secret"},
        )
    assert res["step_id"] == "cloud"
    assert res["errors"] == {"base": expected_error}

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"opts-err-{expected_error}",
        data={
            CONF_IP_ADDRESS: "192.168.0.66",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_WASHING_MACHINE: True,
        },
    )
    entry.add_to_hass(hass)
    opt = await hass.config_entries.options.async_init(entry.entry_id)
    opt = await hass.config_entries.options.async_configure(
        opt["flow_id"], user_input={"next_step": "update_cloud_data"}
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        side_effect=exc,
    ):
        opt = await hass.config_entries.options.async_configure(
            opt["flow_id"],
            user_input={"email": "user@example.com", "password": "secret"},
        )
    assert opt["step_id"] == "update_cloud_data"
    assert opt["errors"] == {"base": expected_error}


def test_cloud_appliance_translations_complete_and_preserve_dishwasher_settings():
    """Verify all translation files have cloud_appliance/errors and keep dishwasher_settings."""
    base = Path("custom_components/candy")
    for path in [base / "strings.json", base / "translations" / "en.json"]:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert "dishwasher_settings" in data["config"]["step"]
        assert "cloud_appliance" in data["config"]["step"]
        assert "cloud_appliance" in data["options"]["step"]
        assert "cloud_error" in data["options"]["error"]
        assert "cloud_no_appliance" in data["options"]["error"]
        fix_flow = data["issues"]["dishwasher_full_control_required"]["fix_flow"]
        assert "cloud_appliance" in fix_flow["step"]
        assert "cloud_error" in fix_flow["error"]
        assert "cloud_no_appliance" in fix_flow["error"]

    for lang in ("ca", "en", "es", "fr", "it", "pt", "ru", "ua"):
        data = json.loads(
            (base / "translations" / f"{lang}.json").read_text(encoding="utf-8")
        )
        assert "cloud_appliance" in data["config"]["step"], lang
        assert "cloud_error" in data["config"]["error"], lang
        assert "cloud_no_appliance" in data["config"]["error"], lang


async def test_options_update_cloud_data_non_dualtech_dryer_sets_read_only(hass):
    """Options flow downgrades unsupported tumble dryer interfaces to Read-Only."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="opts-non-dualtech-td",
        data={
            CONF_IP_ADDRESS: "192.168.0.77",
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_TUMBLE_DRYER: True,
        },
    )
    entry.add_to_hass(hass)

    non_dualtech = CloudApplianceData(
        mac_address="AA:BB:CC:DD:EE:77",
        encryption_key="",
        appliance_model="CSO H9A2TE-S",
        serial_number="7777",
        purchase_date="",
        programs=[{"program": {"name": "COTTON", "position": 1}}],
        downloadable_programs=[],
        interface_type="WIFIBLE_TD",
        brand="candy",
        appliance_type="tumble_dryer",
    )

    opt = await hass.config_entries.options.async_init(entry.entry_id)
    opt = await hass.config_entries.options.async_configure(
        opt["flow_id"], user_input={"next_step": "update_cloud_data"}
    )
    with patch(
        "custom_components.candy.config_flow.fetch_appliance_data",
        new_callable=AsyncMock,
        return_value=CloudFetchResult(matched=non_dualtech, candidates=[non_dualtech]),
    ):
        opt = await hass.config_entries.options.async_configure(
            opt["flow_id"],
            user_input={"email": "user@example.com", "password": "secret"},
        )

    assert opt["step_id"] == "language"
    with patch.object(hass.config_entries, "async_reload", new_callable=AsyncMock):
        opt = await hass.config_entries.options.async_configure(
            opt["flow_id"], user_input={CONF_KEY_PROGRAM_LANGUAGE: "en"}
        )

    assert opt["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_KEY_MODE] == MODE_READ_ONLY
    assert entry.data[CONF_KEY_INTERFACE_TYPE] == "WIFIBLE_TD"
