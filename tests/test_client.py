from unittest.mock import patch

import aiohttp
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.common import load_fixture

from custom_components.candy.client import (
    DEFAULT_CLIENT_TIMEOUT,
    CandyClient,
    Encryption,
    _xor_encrypt,
    detect_encryption,
    discover_devices,
    is_legacy_dishwasher,
    is_new_statistics_interface,
)
from custom_components.candy.client.decryption import decrypt
from custom_components.candy.client.model import (
    DishwasherStatistics,
    DishwasherStatus,
    MachineState,
    WashingMachineStatus,
    WashProgramState,
    WineCoolerProgram,
    WineCoolerState,
    WineCoolerStatus,
)
from custom_components.candy.helpers import is_modern_dishwasher

from .common import (
    TEST_ENCRYPTED_HEX_RESPONSE,
    TEST_ENCRYPTION_KEY,
    TEST_ENCRYPTION_KEY_EMPTY,
    TEST_IP,
    TEST_UNENCRYPTED_HEX_RESPONSE,
)


@pytest.mark.parametrize("expected_lingering_tasks", [True])
async def test_idle(hass, aioclient_mock):
    """Test parsing the status when turning on the machine and selecting WiFi mode."""

    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json",
        text=load_fixture("washing_machine/idle.json"),
    )

    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    status = await client.status()

    assert isinstance(status, WashingMachineStatus)
    assert status.machine_state is MachineState.IDLE
    assert status.program_state is WashProgramState.STOPPED
    assert status.spin_speed == 800
    assert status.temp == 40
    assert status.recipe_id == "0"


async def test_delayed_start_wait(hass, aioclient_mock):
    """Test parsing the status when machine is waiting for a delayed start wash cycle."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json",
        text=load_fixture("washing_machine/delayed_start_wait.json"),
    )

    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    status = await client.status()

    assert isinstance(status, WashingMachineStatus)
    assert status.machine_state is MachineState.DELAYED_START_PROGRAMMED
    assert status.program_state is WashProgramState.STOPPED
    assert status.remaining_minutes == 50


async def test_no_fillr_property(hass, aioclient_mock):
    """Test parsing the status when response doesn't contain the FillR property."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json",
        text=load_fixture("washing_machine/no_fillr.json"),
    )

    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    status = await client.status()

    assert isinstance(status, WashingMachineStatus)
    assert status.machine_state is MachineState.IDLE
    assert status.fill_percent is None


async def test_detect_no_encryption(hass, aioclient_mock):
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0",
        text=load_fixture("washing_machine/idle.json"),
    )

    encryption_type, key = await detect_encryption(
        async_get_clientsession(hass), TEST_IP
    )

    assert encryption_type is Encryption.NO_ENCRYPTION
    assert key is None


async def test_detect_encryption_key(hass, aioclient_mock):
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0", json={"response": "BAD REQUEST"}
    )

    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=1", text=TEST_ENCRYPTED_HEX_RESPONSE
    )

    encryption_type, key = await detect_encryption(
        async_get_clientsession(hass), TEST_IP
    )

    assert encryption_type is Encryption.ENCRYPTION
    assert key == TEST_ENCRYPTION_KEY


async def test_detect_encryption_without_key(hass, aioclient_mock):
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0", json={"response": "BAD REQUEST"}
    )

    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=1",
        text=TEST_UNENCRYPTED_HEX_RESPONSE,
    )

    encryption_type, key = await detect_encryption(
        async_get_clientsession(hass), TEST_IP
    )

    assert encryption_type is Encryption.ENCRYPTION_WITHOUT_KEY
    assert key is None


async def test_detect_encryption_retries_after_disconnect(
    hass, aioclient_mock, monkeypatch
):
    """Retry the encrypted status request after the appliance disconnects."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0", json={"response": "BAD REQUEST"}
    )
    encrypted_url = f"http://{TEST_IP}/http-read.json?encrypted=1"
    aioclient_mock.get(
        encrypted_url,
        text=TEST_UNENCRYPTED_HEX_RESPONSE,
    )
    session = async_get_clientsession(hass)
    original_request = session._request
    attempts = 0
    seen_headers = []
    seen_timeouts = []

    async def disconnect_once(method, url, **kwargs):
        nonlocal attempts
        if url == encrypted_url:
            attempts += 1
            seen_headers.append(kwargs.get("headers"))
            seen_timeouts.append(kwargs.get("timeout"))
            if attempts == 1:
                raise aiohttp.ServerDisconnectedError
        return await original_request(method, url, **kwargs)

    monkeypatch.setattr(session, "_request", disconnect_once)

    encryption_type, key = await detect_encryption(session, TEST_IP)

    assert encryption_type is Encryption.ENCRYPTION_WITHOUT_KEY
    assert key is None
    assert attempts == 2
    assert aioclient_mock.call_count == 2
    assert seen_headers == [{"Connection": "close"}, {"Connection": "close"}]
    assert seen_timeouts == [DEFAULT_CLIENT_TIMEOUT, DEFAULT_CLIENT_TIMEOUT]


async def test_status_encryption_with_key(hass, aioclient_mock):
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json",
        text="2F7C6B441B390C094C3C42093A023429764B1A403343714A6B3D503902342E073D535B6F086854653240386F2E0C23283714243F4B250A0D1A7313085D416B4C5E78686F6A3E191C570D662C1E0B657B76434361344071611A0454390C2026333D120E6F0368484A14443B44644114353503151E4D25084A026B016F416E4D485D53353F5C23163D562613774F53656D597B68441B0F1B071A73137D4F4F4A4B5D78431D4B251F1A592413774F337263787C6B4430683D104C3B50091F1A657B76414361344071611A0641280327282E263E11391B705A581A653C47646A6505311D00346A3E191A4C6B0B6F5D416B4C5E78686F6B2F153C5124546F5741767364534D403343714A7520423E3E022B35764B437C1B66756231401300041034133D1F12281B705A581A653C47646A650E24140F0956250A4A026B016F416E4D485D5333284A2F0C4A026B016F416E4D485D5322255C29133D486B0B6F5D416B4C5E78686F4B7B5A521A7B136160694E487603536F0368484A14443B4464413572764B437F1B6675623140133F59417D6365534D403343714A4A7C13774F53656D597B68441B384E4A026B016F416E4D485D53137A1B705A5B1A653C47646A65336C535B6F086854653240386F1F5A657B763F3401756854653240386F1F5272636E53506F3440711535434C",  # pylint: disable=line-too-long
    )

    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key="TqaM9Jxh8I1MmcGA",
        use_encryption=True,
        interface_type="",
    )
    status = await client.status()

    assert isinstance(status, DishwasherStatus)


async def test_status_encryption_without_key(hass, aioclient_mock):
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json",
        text="7B0D0A20202020227374617475734C6176617472696365223A7B0D0A2020202020202020202020202257694669537461747573223A2230222C0D0A20202020202020202020202022457272223A22323535222C0D0A202020202020202020202020224D6163684D64223A2232222C0D0A202020202020202020202020225072223A223133222C0D0A2020202020202020202020202250725068223A2235222C0D0A20202020202020202020202022534C6576656C223A22323535222C0D0A2020202020202020202020202254656D70223A2230222C0D0A202020202020202020202020225370696E5370223A2230222C0D0A202020202020202020202020224F707431223A2230222C0D0A202020202020202020202020224F707432223A2230222C0D0A202020202020202020202020224F707433223A2230222C0D0A202020202020202020202020224F707434223A2230222C0D0A202020202020202020202020224F707435223A2230222C0D0A202020202020202020202020224F707436223A2230222C0D0A202020202020202020202020224F707437223A2230222C0D0A202020202020202020202020224F707438223A2230222C0D0A20202020202020202020202022537465616D223A2230222C0D0A2020202020202020202020202244727954223A2230222C0D0A2020202020202020202020202244656C56616C223A22323535222C0D0A2020202020202020202020202252656D54696D65223A223130222C0D0A202020202020202020202020225265636970654964223A2230222C0D0A20202020202020202020202022436865636B55705374617465223A2230220D0A202020207D0D0A7D",  # pylint: disable=line-too-long
    )

    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key="",
        use_encryption=True,
        interface_type="",
    )
    status = await client.status()

    assert isinstance(status, WashingMachineStatus)


async def test_status_unknown_device_type(hass, aioclient_mock):
    """status() raises when JSON has no known root key."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json",
        json={"unknownKey": {"WiFiStatus": "1"}},
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    with pytest.raises(Exception, match="Unable to detect machine type"):
        await client.status()


async def test_send_command_encrypted(hass, aioclient_mock):
    """send_command uses the encrypted URL path when key is set."""
    aioclient_mock.get(f"http://{TEST_IP}/http-write.json", status=200, text="")
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY,
        use_encryption=True,
        interface_type="",
    )
    await client.send_command("Write=1&StSt=0")


async def test_send_command_error_response(hass, aioclient_mock):
    """send_command raises ValueError when device returns non-200."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json", status=400, text="BAD REQUEST"
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    with pytest.raises(ValueError, match="Write command failed"):
        await client.send_command("Write=1")


async def test_fetch_statistics_encrypted_empty_key(hass, aioclient_mock):
    """fetch_statistics handles encrypted=1 response with empty key (hex-only)."""
    stats_hex = b'{"statusCounters": {"Temp0to30": "318", "Temp40": "70", "Temp60to90": "0"}}'.hex()
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json", text='{"response":"OK"}'
    )
    aioclient_mock.get(f"http://{TEST_IP}/http-getStatistics.json", text=stats_hex)
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=True,
        interface_type="",
    )
    stats = await client.fetch_statistics()
    assert stats.total_cycles == 388


async def test_fetch_statistics_encrypted_with_key(hass, aioclient_mock):
    """fetch_statistics decrypts the response when a key is set."""
    stats_json = (
        b'{"statusCounters": {"Temp0to30": "318", "Temp40": "70", "Temp60to90": "0"}}'
    )
    key = TEST_ENCRYPTION_KEY.encode()
    encrypted_hex = decrypt(key, stats_json).hex()
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json", text='{"response":"OK"}'
    )
    aioclient_mock.get(f"http://{TEST_IP}/http-getStatistics.json", text=encrypted_hex)
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY,
        use_encryption=True,
        interface_type="",
    )
    stats = await client.fetch_statistics()
    assert stats.total_cycles == 388


async def test_fetch_statistics_missing_status_counters(hass, aioclient_mock):
    """fetch_statistics raises when statusCounters key is absent in response."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json", text='{"response":"OK"}'
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json",
        json={"someOtherKey": {}},
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    with pytest.raises(Exception, match="Unable to parse statistics"):
        await client.fetch_statistics()


async def test_detect_encryption_brute_force_fails(hass, aioclient_mock):
    """detect_encryption raises when brute-force key search finds nothing."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0", json={"response": "BAD REQUEST"}
    )
    # 32 bytes of 'a' (0x61): valid UTF-8, triggers JSONDecodeError, not decodable by find_key
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=1", text="61" * 32)
    with pytest.raises(ValueError, match="Couldn't brute force key"):
        await detect_encryption(async_get_clientsession(hass), TEST_IP)


@pytest.mark.parametrize("expected_lingering_tasks", [True])
async def test_discover_devices_finds_washing_machine(hass, aioclient_mock):
    """discover_devices returns matched IPs with device-type labels."""
    aioclient_mock.get(
        "http://192.168.0.1/http-read.json",
        json={"statusLavatrice": {"WiFiStatus": "1"}},
    )
    result = await discover_devices(async_get_clientsession(hass), "192.168.0.0")
    assert "192.168.0.1" in result
    assert result["192.168.0.1"] == "Washing Machine"


async def test_status_wine_cooler(hass, aioclient_mock):
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json",
        text='{"statusWCool":{"r1":"1","r2":"E0","r3":"1","r4":"16","r5":"2","r6":"0","r7":"0","r8":"0","r9":"0","r10":"1"}}',
    )

    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key="",
        use_encryption=False,
        interface_type="",
    )
    status = await client.status()

    assert isinstance(status, WineCoolerStatus)
    assert status.machine_state == WineCoolerState.ON
    assert status.program == WineCoolerProgram.RED_WINE
    assert status.temp == 16
    assert status.light is True
    assert status.remote_control is True
    assert status.error is None


async def test_detect_encryption_with_trailing_null_bytes(hass, aioclient_mock):
    """Test detect_encryption when device appends trailing null bytes."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0",
        text='{"statusWCool":{"r1":"1","r2":"E0","r3":"1","r4":"16","r5":"2","r6":"0","r7":"0","r8":"0","r9":"0","r10":"0"}}\x00',
    )

    encryption_type, key = await detect_encryption(
        async_get_clientsession(hass), device_ip=TEST_IP
    )
    assert encryption_type is Encryption.NO_ENCRYPTION
    assert key is None


async def test_set_wine_cooler_light_encrypted(hass, aioclient_mock):
    """Test sending encrypted light control command."""
    key = "NHCm1edvvWJdVMIb"
    query = "Write=1&w1=1&w2=16&w7=1"
    encrypted_data = _xor_encrypt(query, key)

    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=1&data={encrypted_data}",
        text='{"response":"OK"}',
    )

    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=key,
        use_encryption=True,
        interface_type="",
    )

    status = WineCoolerStatus(
        machine_state=WineCoolerState.ON,
        program=WineCoolerProgram.RED_WINE,
        temp=16,
        light=False,
        error=None,
        remote_control=True,
    )

    await client.set_wine_cooler_light(True, status)
    assert aioclient_mock.call_count == 1


async def test_special_program_recipe_id(hass, aioclient_mock):
    """Test parsing RecipeId for a special/downloadable program."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json",
        text=load_fixture("washing_machine/idle.json").replace(
            '"RecipeId": "0"', '"RecipeId": "D_33"'
        ),
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    status = await client.status()
    assert isinstance(status, WashingMachineStatus)
    assert status.recipe_id == "D_33"


async def test_fetch_raw_status(hass, aioclient_mock):
    """Test fetch_raw_status returns raw unparsed telemetry dictionary."""
    raw_payload = {"statusLavatrice": {"MachMd": "1", "PrPh": "0"}}
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json",
        json=raw_payload,
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    data = await client.fetch_raw_status()
    assert data == raw_payload


async def test_fetch_raw_statistics(hass, aioclient_mock):
    """Test fetch_raw_statistics returns raw statusCounters dictionary."""
    stats_payload = {"statusCounters": {"Program1": "10", "Temp40": "20"}}
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json", text='{"response":"OK"}'
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json",
        json=stats_payload,
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    data = await client.fetch_raw_statistics()
    assert data == stats_payload


async def test_fetch_all_endpoints_success(hass, aioclient_mock):
    """Test fetch_all_endpoints aggregates telemetry and statistics."""
    telemetry = {"statusLavatrice": {"MachMd": "2"}}
    stats = {"statusCounters": {"Program1": "5"}}

    aioclient_mock.get(f"http://{TEST_IP}/http-read.json", json=telemetry)
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json", text='{"response":"OK"}'
    )
    aioclient_mock.get(f"http://{TEST_IP}/http-getStatistics.json", json=stats)

    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    endpoints = await client.fetch_all_endpoints()
    assert endpoints["http-read.json"] == telemetry
    assert "http-config.json" not in endpoints
    assert endpoints["http-getStatistics.json"] == stats


async def test_fetch_all_endpoints_read_error(hass, aioclient_mock):
    """Test fetch_all_endpoints handles unreachable device on initial read."""
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json", status=500)

    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    endpoints = await client.fetch_all_endpoints()
    assert "error" in endpoints["http-read.json"]
    assert "http-config.json" not in endpoints
    assert endpoints["http-getStatistics.json"] == {
        "status": "Skipped: device is unreachable"
    }


async def test_client_plaintext_json_fallback_when_encrypted(hass, aioclient_mock):
    """Test that when encryption is enabled, unencrypted JSON payload is handled cleanly."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json",
        text='{"statusLavatrice": {"WiFiStatus": "1", "MachMd": "1"}}',
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY,
        use_encryption=True,
        interface_type="",
    )
    data = await client.fetch_raw_status()
    assert "statusLavatrice" in data


async def test_fetch_all_endpoints_stats_error(hass, aioclient_mock):
    """Test fetch_all_endpoints records errors when statistics fetch fails."""
    telemetry = {"statusLavatrice": {"MachMd": "2"}}
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json", json=telemetry)
    aioclient_mock.get(f"http://{TEST_IP}/http-prepareStatistics.json", status=500)

    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    endpoints = await client.fetch_all_endpoints()
    assert endpoints["http-read.json"] == telemetry
    assert "http-config.json" not in endpoints
    assert "error" in endpoints["http-getStatistics.json"]


async def test_fetch_all_endpoints_non_stats_appliance(hass, aioclient_mock):
    """Test fetch_all_endpoints handles appliances that do not support statistics."""
    telemetry = {"statusForno": {"StatoWiFi": "1"}}
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json", json=telemetry)

    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    endpoints = await client.fetch_all_endpoints()
    assert endpoints["http-read.json"] == telemetry
    assert "http-config.json" not in endpoints
    assert "not supported" in endpoints["http-getStatistics.json"]["status"]


async def test_set_water_hardness_invalid(hass):
    """Test set_water_hardness raises ValueError for invalid hardness levels."""
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    with pytest.raises(ValueError, match="Invalid water hardness level: 0"):
        await client.set_water_hardness(0)
    with pytest.raises(ValueError, match="Invalid water hardness level: 4"):
        await client.set_water_hardness(4)


async def test_resume_good_night(hass, aioclient_mock):
    """Test resume_good_night sends RestartGN command."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=0&Write=1&RestartGN=1",
        text='{"response":"OK"}',
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    await client.resume_good_night()
    assert aioclient_mock.call_count == 1


async def test_set_wine_cooler_light_dual_zone(hass, aioclient_mock):
    """Test sending light command for dual zone wine cooler."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=0&Write=1&w1=1&w2=16&w4=2&w5=12&w7=1",
        text='{"response":"OK"}',
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key="",
        use_encryption=False,
        interface_type="",
    )
    status = WineCoolerStatus(
        machine_state=WineCoolerState.ON,
        program=WineCoolerProgram.RED_WINE,
        temp=16,
        light=False,
        error=None,
        remote_control=True,
        program_down=WineCoolerProgram.WHITE_WINE,
        temp_down=12,
    )
    await client.set_wine_cooler_light(True, status)
    assert aioclient_mock.call_count == 1


@pytest.mark.parametrize("expected_lingering_tasks", [True])
async def test_discover_devices_non_200_probe(hass, aioclient_mock):
    """Test discover_devices ignores non-200 probe responses."""
    aioclient_mock.get("http://192.168.0.1/http-read.json?encrypted=0", status=404)
    result = await discover_devices(async_get_clientsession(hass), "192.168.0.0")
    assert "192.168.0.1" not in result


def test_dishwasher_statistics_from_json():
    """Test DishwasherStatistics parses program counters and temperature fallback."""
    # Program counters s1..s21
    data = {f"s{i}": str(i) for i in range(1, 22)}
    data["s22"] = (
        "100"  # temp bucket, should not be double-counted when s1..s21 present
    )
    stats = DishwasherStatistics.from_json(data)
    # Sum of 1..21 = 21 * 22 / 2 = 231
    assert stats.total_cycles == 231

    # Non-digit values ignored
    partial_data = {"s1": "5", "s2": "invalid", "s3": "10"}
    assert DishwasherStatistics.from_json(partial_data).total_cycles == 15

    # Fallback to temperature buckets when s1..s21 are absent
    temp_only = {"s22": "10", "s23": "20", "s24": "30"}
    assert DishwasherStatistics.from_json(temp_only).total_cycles == 60


def test_is_legacy_and_modern_dishwasher():
    """Test interface family classification helpers for dishwashers."""
    # Family 1 (Legacy)
    for iface in (
        "DishwasherInterfaceTypeBuiltIn",
        "DishwasherInterfaceTypeFSTouch",
        "DW_NFC_DIGIT_FS",
    ):
        assert is_legacy_dishwasher(iface) is True
        assert is_modern_dishwasher(iface) is False

    # Family 2 (Brava / Nautilus)
    for iface in (
        "BRAVA_BI_DIGIT_OD",
        "DW_WIFI_FS_OD",
        "DW_WIFI_FS",
        "DW_WIFI_BI_OD",
        "DW_WIFI_BI",
        "DW_WIFI_HI_OD",
        "DW_WIFI_HI",
    ):
        assert is_legacy_dishwasher(iface) is False
        assert is_modern_dishwasher(iface) is True

    # Family 3 (AXI / Smooth)
    for iface in ("AXI_FS_SMOOTH_OD", "AXI_FS_SMOOTH", "AXI_HI_DIGIT"):
        assert is_legacy_dishwasher(iface) is False
        assert is_modern_dishwasher(iface) is True

    # Edge cases
    assert is_legacy_dishwasher(None) is False
    assert is_legacy_dishwasher("") is False
    assert is_modern_dishwasher(None) is False
    assert is_modern_dishwasher("") is False


async def test_fetch_statistics_dishwasher(hass, aioclient_mock):
    """Test fetch_statistics parses DishwasherStatistics when statusCounters uses s1..s21."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json?encrypted=0",
        json={"response": "SUCCESS"},
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json?encrypted=0",
        json={"statusCounters": {"s1": "12", "s2": "8", "s3": "5"}},
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    stats = await client.fetch_statistics()
    assert isinstance(stats, DishwasherStatistics)
    assert stats.total_cycles == 25


async def test_fetch_statistics_modern_dishwasher_empty_counters(hass, aioclient_mock):
    """Test fetch_statistics parses DishwasherStatistics when modern dishwasher returns empty counters."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json?encrypted=0",
        json={"response": "SUCCESS"},
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json?encrypted=0",
        json={"statusCounters": {}},
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="BRAVA_BI_DIGIT_OD",
    )
    stats = await client.fetch_statistics()
    assert isinstance(stats, DishwasherStatistics)
    assert stats.total_cycles == 0


async def test_fetch_all_endpoints_modern_vs_legacy_dishwasher(hass, aioclient_mock):
    """Test fetch_all_endpoints probes statistics for modern dishwashers but skips legacy."""
    telemetry = {"statusDWash": {"StatoWiFi": "1", "StatoDWash": "2"}}
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json", json=telemetry)
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json",
        json={"response": "SUCCESS"},
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json",
        json={"statusCounters": {"s1": "14"}},
    )

    # Modern Brava (Family 2) -> fetches statistics
    modern_client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="BRAVA_BI_DIGIT_OD",
    )
    endpoints = await modern_client.fetch_all_endpoints()
    assert endpoints["http-read.json"] == telemetry
    assert endpoints["http-getStatistics.json"] == {"statusCounters": {"s1": "14"}}

    # Legacy Built-in (Family 1) -> skips statistics
    legacy_client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="DishwasherInterfaceTypeBuiltIn",
    )
    endpoints_legacy = await legacy_client.fetch_all_endpoints()
    assert endpoints_legacy["http-read.json"] == telemetry
    assert (
        "not supported for legacy"
        in endpoints_legacy["http-getStatistics.json"]["status"]
    )

    # Unsupported statistics interface (AXI_BI_LED) -> skips statistics
    axi_led_client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="AXI_BI_LED",
    )
    endpoints_axi_led = await axi_led_client.fetch_all_endpoints()
    assert endpoints_axi_led["http-read.json"] == telemetry
    assert (
        "not supported for this dishwasher interface"
        in endpoints_axi_led["http-getStatistics.json"]["status"]
    )


async def test_set_dishwasher_water_hardness(hass, aioclient_mock):
    """Test set_dishwasher_water_hardness sends HL command."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=0&HL=3",
        text='{"response":"OK"}',
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    await client.set_dishwasher_water_hardness(3)
    assert aioclient_mock.call_count == 1


async def test_set_dishwasher_water_hardness_invalid(hass):
    """Test set_dishwasher_water_hardness validates range 0..7."""
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    with pytest.raises(ValueError, match="Invalid dishwasher water hardness"):
        await client.set_dishwasher_water_hardness(-1)
    with pytest.raises(ValueError, match="Invalid dishwasher water hardness"):
        await client.set_dishwasher_water_hardness(8)


async def test_set_dishwasher_buzzer(hass, aioclient_mock):
    """Test set_dishwasher_buzzer sends BM command."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=0&BM=1",
        text='{"response":"OK"}',
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=0&BM=0",
        text='{"response":"OK"}',
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    await client.set_dishwasher_buzzer(True)
    await client.set_dishwasher_buzzer(False)
    assert aioclient_mock.call_count == 2


async def test_set_dishwasher_remember_last_cycle(hass, aioclient_mock):
    """Test set_dishwasher_remember_last_cycle sends LC command."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=0&LC=1",
        text='{"response":"OK"}',
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=0&LC=0",
        text='{"response":"OK"}',
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    await client.set_dishwasher_remember_last_cycle(True)
    await client.set_dishwasher_remember_last_cycle(False)
    assert aioclient_mock.call_count == 2


async def test_set_water_hardness_routes_to_dishwasher_hl(hass, aioclient_mock):
    """Test set_water_hardness sends HL rather than SetHard for modern dishwashers."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=0&HL=2",
        text='{"response":"OK"}',
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="AXI_BI_LED",
    )
    await client.set_water_hardness(2)
    assert aioclient_mock.call_count == 1
    for call in aioclient_mock.mock_calls:
        assert "SetHard" not in str(call[1])


async def test_client_mutex_and_connection_headers(hass, aioclient_mock):
    """Test client has mutual exclusion lock and sends Connection: close headers."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0",
        text=load_fixture("washing_machine/idle.json"),
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=0&HL=2",
        text='{"response":"OK"}',
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    assert hasattr(client, "_lock")
    assert not client._lock.locked()

    # Test status fetch sends Connection: close
    await client.status()
    assert not client._lock.locked()

    # Test send_command sends Connection: close
    await client.send_command("HL=2")
    assert not client._lock.locked()

    assert aioclient_mock.call_count == 2
    for call in aioclient_mock.mock_calls:
        # call is a tuple of (method, url, data, headers)
        headers = call[3] if len(call) > 3 else {}
        assert headers.get("Connection") == "close"


async def test_client_statistics_settling_delay(hass, aioclient_mock):
    """Test fetch_raw_statistics enforces 15-second settling delay between prepare and get."""
    stats_payload = {"statusCounters": {"Program1": "10"}}
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json", text='{"response":"OK"}'
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json",
        json=stats_payload,
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    with (
        patch("custom_components.candy.client.STATISTICS_PREPARATION_DELAY", 15.0),
        patch("custom_components.candy.client.asyncio.sleep") as mock_sleep,
    ):
        data = await client.fetch_raw_statistics()
        assert data == stats_payload
        assert mock_sleep.call_count == 1
        mock_sleep.assert_called_once_with(15.0)


async def test_client_default_timeout_constants():
    """Verify DEFAULT_CLIENT_TIMEOUT parameters for Espressif socket safety."""
    assert DEFAULT_CLIENT_TIMEOUT.total == 5.0
    assert DEFAULT_CLIENT_TIMEOUT.connect == 2.0
    assert DEFAULT_CLIENT_TIMEOUT.sock_read == 3.0


async def test_fetch_all_endpoints_statistics_with_settling_delay(hass, aioclient_mock):
    """Test fetch_all_endpoints succeeds when statistics settling delay is active."""
    telemetry = {"statusDWash": {"StatoWiFi": "1", "StatoDWash": "2"}}
    stats_payload = {"statusCounters": {"s1": 5}}
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json", json=telemetry)
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json", text='{"response":"OK"}'
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json",
        json=stats_payload,
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="BRAVA_BI_DIGIT_OD",
    )
    with (
        patch("custom_components.candy.client.STATISTICS_PREPARATION_DELAY", 15.0),
        patch("custom_components.candy.client.asyncio.sleep") as mock_sleep,
    ):
        endpoints = await client.fetch_all_endpoints()
        assert endpoints["http-read.json"] == telemetry
        assert endpoints["http-getStatistics.json"] == stats_payload
        assert mock_sleep.call_count == 1
        mock_sleep.assert_called_once_with(15.0)


async def test_fetch_statistics_empty_counters_on_dishwasher_without_interface_type(
    hass, aioclient_mock
):
    """Verify fetch_statistics returns DishwasherStatistics when status() identified a dishwasher."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json",
        json={"statusDWash": {"StatoWiFi": "1", "StatoDWash": "2"}},
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json", text='{"response":"OK"}'
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json",
        json={"statusCounters": {}},
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    await client.status()
    with patch("custom_components.candy.client.STATISTICS_PREPARATION_DELAY", 0):
        stats = await client.fetch_statistics()
    assert isinstance(stats, DishwasherStatistics)
    assert stats.total_cycles == 0


def test_is_new_statistics_interface():
    """Test detection of interfaces using the modern GetStat write command."""
    assert is_new_statistics_interface("SMARTPRO_5DIG_STM_NEL") is True
    assert is_new_statistics_interface("smartpro_digit") is True
    assert is_new_statistics_interface("HWASH300_4DIG") is True
    assert is_new_statistics_interface("HWASH_300_TOP") is True
    assert is_new_statistics_interface("XCARE_5DIG") is True
    assert is_new_statistics_interface("RAPIDO_4DIG_STM_NEL") is False
    assert is_new_statistics_interface("BIANCA") is False
    assert is_new_statistics_interface("3D_DUAL") is False
    assert is_new_statistics_interface("") is False


async def test_fetch_statistics_smartpro_plaintext(hass, aioclient_mock):
    """Test Smart Pro fetch_statistics queries /http-write.json with GetStat=1 in plaintext."""
    stats_payload = {"statusCounters": {"Temp40": "15"}}
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=0&GetStat=1",
        json=stats_payload,
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="SMARTPRO_5DIG_STM_NEL",
    )
    stats = await client.fetch_statistics()
    assert stats.total_cycles == 15
    # Confirm prepareStatistics and getStatistics were never called
    assert aioclient_mock.call_count == 1


async def test_fetch_statistics_smartpro_encrypted(hass, aioclient_mock):
    """Test Smart Pro fetch_statistics queries /http-write.json with encrypted GetStat=1."""
    stats_json = b'{"statusCounters": {"Temp40": "25"}}'
    key = TEST_ENCRYPTION_KEY.encode()
    encrypted_hex = decrypt(key, stats_json).hex()
    cmd_hex = _xor_encrypt("GetStat=1", TEST_ENCRYPTION_KEY)

    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=1&data={cmd_hex}",
        text=encrypted_hex,
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY,
        use_encryption=True,
        interface_type="SMARTPRO_5DIG_STM_NEL",
    )
    stats = await client.fetch_statistics()
    assert stats.total_cycles == 25
    assert aioclient_mock.call_count == 1


async def test_fetch_statistics_unknown_interface_disconnect_probes_getstat(
    hass, aioclient_mock
):
    """Test unknown interface probing GetStat=1 when legacy prepareStatistics disconnects."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json?encrypted=0",
        exc=aiohttp.ServerDisconnectedError("Server disconnected"),
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json?encrypted=0",
        exc=aiohttp.ServerDisconnectedError("Server disconnected"),
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-write.json?encrypted=0&GetStat=1",
        json={"statusCounters": {"Temp40": "42"}},
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="",
    )
    stats = await client.fetch_statistics()
    assert stats.total_cycles == 42
    assert client.interface_type == "SMARTPRO_AUTODETECTED"


async def test_fetch_statistics_known_legacy_interface_does_not_probe_getstat(
    hass, aioclient_mock
):
    """Test known legacy interface raises immediately on disconnect without probing GetStat."""
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json?encrypted=0",
        exc=aiohttp.ServerDisconnectedError("Server disconnected"),
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json?encrypted=0",
        exc=aiohttp.ServerDisconnectedError("Server disconnected"),
    )
    client = CandyClient(
        async_get_clientsession(hass),
        device_ip=TEST_IP,
        encryption_key=TEST_ENCRYPTION_KEY_EMPTY,
        use_encryption=False,
        interface_type="RAPIDO_4DIG_STM_NEL",
    )
    with pytest.raises(aiohttp.ServerDisconnectedError):
        await client.fetch_statistics()
