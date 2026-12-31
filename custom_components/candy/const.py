"""Constants for the Candy integration."""

from typing import Any

DOMAIN = "candy"
PLATFORMS = ["sensor", "binary_sensor", "select", "number", "button", "switch", "light"]

DATA_KEY_COORDINATOR = "coordinator"
DATA_KEY_STATS_COORDINATOR = "stats_coordinator"
DATA_KEY_CLIENT = "client"
DATA_KEY_WRITE_PENDING = "write_pending"
DATA_KEY_MAINT_UNSUB = "maint_unsub"
DATA_KEY_CHECKUP_UNSUB = "checkup_unsub"
DATA_KEY_FULL_CHECKUP_UNSUB = "full_checkup_unsub"
DATA_KEY_STATS_REFRESH_UNSUB = "stats_refresh_unsub"
DATA_KEY_LIMESCALE_UNSUB = "limescale_unsub"
DATA_KEY_WASH_ERROR_UNSUB = "wash_error_unsub"
DATA_KEY_DRYER_ERROR_UNSUB = "dryer_error_unsub"
DATA_KEY_DISHWASHER_ERROR_UNSUB = "dishwasher_error_unsub"
DATA_KEY_DRYER_WARNING_UNSUB = "dryer_warning_unsub"
DATA_KEY_DRYER_CHECKUP_UNSUB = "dryer_checkup_unsub"
DATA_KEY_DISHWASHER_CHECKUP_UNSUB = "dishwasher_checkup_unsub"
DATA_KEY_DISHWASHER_WARNING_UNSUB = "dishwasher_warning_unsub"
DATA_KEY_DISHWASHER_STATS_REFRESH_UNSUB = "dishwasher_stats_refresh_unsub"
DATA_KEY_DISHWASHER_MAINT_UNSUB = "dishwasher_maint_unsub"
DATA_KEY_DISHWASHER_STATS_COORDINATOR = "dishwasher_stats_coordinator"

CONF_INTEGRATION_TITLE = "Candy"
CONF_KEY_USE_ENCRYPTION = "use_encryption"

# Integration mode stored in config entry
CONF_KEY_MODE = "mode"
MODE_READ_ONLY = "read_only"
MODE_FULL_CONTROL = "full_control"

# Config entry fields populated from Simply-Fi cloud in Full Control mode
CONF_KEY_MAC_ADDRESS = "mac_address"
CONF_KEY_PROGRAMS = "simply_fi_programs"
CONF_KEY_DOWNLOADABLE_PROGRAMS = "simply_fi_downloadable_programs"
CONF_KEY_DEVICE_MODEL = "device_model"
CONF_KEY_SERIAL_NUMBER = "serial_number"
CONF_KEY_PURCHASE_DATE = "purchase_date"
CONF_KEY_PROGRAM_LANGUAGE = "program_language"
CONF_KEY_BRAND = "brand"
CONF_KEY_APPLIANCE_TYPE = "appliance_type"

PROGRAM_LANGUAGES: dict[str, str] = {
    "bg": "Български",
    "cs": "Čeština",
    "de": "Deutsch",
    "el": "Ελληνικά",
    "en": "English",
    "es": "Español",
    "fr": "Français",
    "hr": "Hrvatski",
    "it": "Italiano",
    "nl": "Nederlands",
    "pl": "Polski",
    "pt": "Português",
    "ro": "Română",
    "ru": "Русский",
    "sk": "Slovenčina",
    "sl": "Slovenščina",
    "sr": "Српски",
    "tr": "Türkçe",
}

UNIQUE_ID_WASHING_MACHINE = "{0}-washing_machine"
UNIQUE_ID_WASHER_DRYER = "{0}-washer_dryer"
UNIQUE_ID_WASH_PROGRAM = "{0}-wash_program"
UNIQUE_ID_WASH_CYCLE_STATUS = "{0}-wash_cycle_status"
UNIQUE_ID_WASH_REMAINING_TIME = "{0}-wash_remaining_time"
UNIQUE_ID_WASH_TEMPERATURE = "{0}-wash_temperature"
UNIQUE_ID_WASH_SPIN_SPEED = "{0}-wash_spin_speed"
UNIQUE_ID_WASH_FILL_PERCENT = "{0}-wash_fill_percent"
UNIQUE_ID_WASH_ERROR = "{0}-wash_error"
UNIQUE_ID_WASH_DELAY = "{0}-wash_delay"
UNIQUE_ID_WASH_NTC_WATER = "{0}-wash_ntc_water"
UNIQUE_ID_WASH_NTC_DRUM = "{0}-wash_ntc_drum"
UNIQUE_ID_WASH_MOTOR_FREQ = "{0}-wash_motor_freq"
UNIQUE_ID_WASH_TOTAL_CYCLES = "{0}-wash_total_cycles"
UNIQUE_ID_WASH_DRY_TOTAL_CYCLES = "{0}-wash_dry_total_cycles"
UNIQUE_ID_WASH_SOIL_LEVEL = "{0}-wash_soil_level"
UNIQUE_ID_WASH_CHECKUP_RESULT = "{0}-wash_checkup_result"
UNIQUE_ID_WASH_LAST_CHECKUP = "{0}-wash_last_checkup"
UNIQUE_ID_WASH_REMOTE_CONTROL = "{0}-wash_remote_control"

SOIL_LABELS: dict[int, str] = {1: "low", 2: "normal", 3: "high"}
SOIL_LABELS_REVERSE: dict[str, int] = {v: k for k, v in SOIL_LABELS.items()}

# Additive minutes when steam (steam=5) is enabled, keyed by program steam_type.
# Source: APK assets/assisted/full_remaining_time_value_v11.json, programType "Wash + Steam".
STEAM_DURATION_OFFSETS: dict[str, int] = {"C": 37, "S": 29, "R": 35}

# Additive minutes for extra wash options keyed by option uid_suffix.
# Source: APK assets/assisted/full_remaining_time_value_v11.json.
# Standard: Cottons / default (prewash +20, extra dose +20, rinse 1/2/3 +10/+20/+30).
WASH_OPTION_DURATION_DELTAS_STANDARD: dict[str, int] = {
    "wash_option_prewash": 20,
    "wash_option_extra_dose": 20,
    "wash_option_rinse_1": 10,
    "wash_option_rinse_2": 20,
    "wash_option_rinse_3": 30,
}
# Reduced: Synthetics / Delicates / Wool (steam_type in {"S", "R"}, dry_type in {"S", "W"}, pr_code == 4).
WASH_OPTION_DURATION_DELTAS_REDUCED: dict[str, int] = {
    "wash_option_prewash": 15,
    "wash_option_extra_dose": 15,
    "wash_option_rinse_1": 6,
    "wash_option_rinse_2": 12,
    "wash_option_rinse_3": 18,
}
UNIQUE_ID_WASH_ESTIMATED_DURATION = "{0}-wash_estimated_duration"
UNIQUE_ID_WASH_SCHEDULED_START = "{0}-wash_scheduled_start"
UNIQUE_ID_WASH_SCHEDULED_FINISH = "{0}-wash_scheduled_finish"
UNIQUE_ID_WASH_LIQUID_DETERGENT = "{0}-wash_liquid_detergent"
UNIQUE_ID_WASH_POWDER_DETERGENT = "{0}-wash_powder_detergent"
UNIQUE_ID_WASH_CYCLE_CAPACITY = "{0}-wash_cycle_capacity"
UNIQUE_ID_WASH_PURCHASE_DATE = "{0}-wash_purchase_date"
UNIQUE_ID_WASH_DRY_TARGET = "{0}-wash_dry_target"

PROGRAM_TYPE_WASHING = "washing"
PROGRAM_TYPE_DRYING = "drying"
PROGRAM_TYPE_WASH_AND_DRY = "wash_and_dry"
PROGRAM_TYPES: list[str] = [
    PROGRAM_TYPE_WASHING,
    PROGRAM_TYPE_DRYING,
    PROGRAM_TYPE_WASH_AND_DRY,
]

DRY_TARGET_NO_DRY = "no_dry"
DRY_TARGET_EXTRA_DRY = "extra_dry"
DRY_TARGET_IRON_DRY = "iron_dry"
DRY_TARGET_CUPBOARD_DRY = "cupboard_dry"
DRY_TARGET_120_MIN = "120_minutes"
DRY_TARGET_90_MIN = "90_minutes"
DRY_TARGET_60_MIN = "60_minutes"
DRY_TARGET_30_MIN = "30_minutes"
DRY_TARGET_WOOL_DRY = "wool_dry"
# Reported by the appliance during the cool-down phase, never sent as a target
DRY_TARGET_COOLDOWN = "cooldown"

DRY_TARGET_OPTIONS_FULL: list[str] = [
    DRY_TARGET_NO_DRY,
    DRY_TARGET_EXTRA_DRY,
    DRY_TARGET_CUPBOARD_DRY,
    DRY_TARGET_IRON_DRY,
    DRY_TARGET_120_MIN,
    DRY_TARGET_90_MIN,
    DRY_TARGET_60_MIN,
    DRY_TARGET_30_MIN,
]

DRY_TARGET_OPTIONS_ONLY_DRY: list[str] = [
    DRY_TARGET_EXTRA_DRY,
    DRY_TARGET_CUPBOARD_DRY,
    DRY_TARGET_IRON_DRY,
    DRY_TARGET_120_MIN,
    DRY_TARGET_90_MIN,
    DRY_TARGET_60_MIN,
    DRY_TARGET_30_MIN,
]

# Standard washer-dryer register mapping (Bianca, RapidÓ, Smart Pro, AXI, etc.)
# Confirmed via Simply-Fi APK CNYWasherDryerType (classes4.dex), AIDryerType.java, and live wire DryT:
# 0 = none, 1 = extra, 2 = pronto stiro (iron), 3 = pronto armadio (cupboard), 4 = cooldown, 9 = wool dry
DRY_TARGET_TO_VALUE: dict[str, int] = {
    DRY_TARGET_NO_DRY: 0,
    DRY_TARGET_EXTRA_DRY: 1,
    DRY_TARGET_IRON_DRY: 2,
    DRY_TARGET_CUPBOARD_DRY: 3,
    DRY_TARGET_120_MIN: 5,
    DRY_TARGET_90_MIN: 6,
    DRY_TARGET_60_MIN: 7,
    DRY_TARGET_30_MIN: 8,
    DRY_TARGET_WOOL_DRY: 9,
}

VALUE_TO_DRY_TARGET: dict[int, str] = {
    0: DRY_TARGET_NO_DRY,
    1: DRY_TARGET_EXTRA_DRY,
    2: DRY_TARGET_IRON_DRY,
    3: DRY_TARGET_CUPBOARD_DRY,
    4: DRY_TARGET_COOLDOWN,
    5: DRY_TARGET_120_MIN,
    6: DRY_TARGET_90_MIN,
    7: DRY_TARGET_60_MIN,
    8: DRY_TARGET_30_MIN,
    9: DRY_TARGET_WOOL_DRY,
}

# DualTech washer-dryer register mapping (3D_DUAL, DUALTECH)
# Confirmed via Simply-Fi APK CandyWasherDryerDualTech.dryWithValue (classes4.dex):
# 0 = none, 1 = extra, 2 = pronto armadio (cupboard), 3 = pronto stiro (iron), 4 = cooldown, 9 = wool dry
DUALTECH_DRY_TARGET_TO_VALUE: dict[str, int] = {
    DRY_TARGET_NO_DRY: 0,
    DRY_TARGET_EXTRA_DRY: 1,
    DRY_TARGET_CUPBOARD_DRY: 2,
    DRY_TARGET_IRON_DRY: 3,
    DRY_TARGET_120_MIN: 5,
    DRY_TARGET_90_MIN: 6,
    DRY_TARGET_60_MIN: 7,
    DRY_TARGET_30_MIN: 8,
    DRY_TARGET_WOOL_DRY: 9,
}

DUALTECH_VALUE_TO_DRY_TARGET: dict[int, str] = {
    0: DRY_TARGET_NO_DRY,
    1: DRY_TARGET_EXTRA_DRY,
    2: DRY_TARGET_CUPBOARD_DRY,
    3: DRY_TARGET_IRON_DRY,
    4: DRY_TARGET_COOLDOWN,
    5: DRY_TARGET_120_MIN,
    6: DRY_TARGET_90_MIN,
    7: DRY_TARGET_60_MIN,
    8: DRY_TARGET_30_MIN,
    9: DRY_TARGET_WOOL_DRY,
}

# Programs on DualTech dial bezel representing maintenance/parking slots, hidden from UI selection
# Confirmed via Simply-Fi APK CandyWasherDualTech.FLANGIA_PROGRAMS_TO_HIDE (classes4.dex)
FLANGIA_PROGRAMS_TO_HIDE: frozenset[str] = frozenset(
    {"MAINTENANCE", "SMART_FI_PLUS", "ONE_FI_EXTRA", "TUMBLING"}
)

DRY_TARGET_DURATIONS: dict[str, int] = {
    DRY_TARGET_NO_DRY: 0,
    DRY_TARGET_IRON_DRY: 90,
    DRY_TARGET_CUPBOARD_DRY: 120,
    DRY_TARGET_EXTRA_DRY: 150,
    DRY_TARGET_120_MIN: 120,
    DRY_TARGET_90_MIN: 90,
    DRY_TARGET_60_MIN: 60,
    DRY_TARGET_30_MIN: 30,
}

CONF_KEY_IS_WASHING_MACHINE = "is_washing_machine"
CONF_KEY_IS_WASHER_DRYER = "is_washer_dryer"
CONF_KEY_IS_TUMBLE_DRYER = "is_tumble_dryer"
CONF_KEY_IS_DISHWASHER = "is_dishwasher"
CONF_KEY_DISHWASHER_BUZZER = "dishwasher_buzzer"
CONF_KEY_DISHWASHER_REMEMBER_LAST_CYCLE = "dishwasher_remember_last_cycle"
CONF_KEY_INTERFACE_TYPE = "interface_type"

CONF_KEY_MAINTENANCE_ENABLED = "maintenance_enabled"
CONF_KEY_MAINTENANCE_LIMESCALE_ENABLED = "maintenance_limescale_enabled"
CONF_KEY_MAINTENANCE_FILTER_ENABLED = "maintenance_filter_enabled"
CONF_KEY_WATER_HARDNESS = "water_hardness"
CONF_KEY_MAINTENANCE_LAST_FULL_CHECKUP = "maintenance_last_full_checkup"
CONF_KEY_MAINTENANCE_LAST_LIMESCALE = "maintenance_last_limescale"
CONF_KEY_MAINTENANCE_LAST_FILTER = "maintenance_last_filter"

CONF_KEY_CHECKUP_ENABLED = "checkup_enabled"
CONF_KEY_CHECKUP_SCHEDULE = "checkup_schedule"
CONF_KEY_CHECKUP_LAST_DATE = "checkup_last_date"
CONF_KEY_CHECKUP_LAST_RESULT = "checkup_last_result"
CONF_KEY_CHECKUP_PENDING = "checkup_pending"

CHECKUP_SCHEDULE_EVERY_CYCLE = 0
CHECKUP_SCHEDULE_WEEKLY = 1
CHECKUP_SCHEDULE_MONTHLY = 2

MAINTENANCE_FULL_CHECKUP_THRESHOLD = 100
MAINTENANCE_FILTER_THRESHOLD = 100
MAINTENANCE_HARDNESS_THRESHOLDS: list[int] = [110, 105, 100, 95, 90, 85]
DISHWASHER_MAINTENANCE_FILTER_THRESHOLD = 30
DISHWASHER_HARDNESS_THRESHOLDS_LED: list[int] = [150, 120, 100, 80, 60, 40]
DISHWASHER_HARDNESS_THRESHOLDS_SMOOTH: list[int] = [180, 150, 120, 100, 80, 60, 40, 20]
MAINTENANCE_HARDNESS_LABELS: list[str] = [
    "very_soft",
    "soft",
    "medium",
    "moderately_hard",
    "hard",
    "very_hard",
]

UNIQUE_ID_WASH_MAINT_FULL_CHECKUP = "{0}-wash_maint_full_checkup"
UNIQUE_ID_WASH_MAINT_LIMESCALE = "{0}-wash_maint_limescale"
UNIQUE_ID_WASH_MAINT_FILTER = "{0}-wash_maint_filter"
UNIQUE_ID_WASH_MAINT_FULL_CHECKUP_BUTTON = "{0}-wash_maint_full_checkup_reset"
UNIQUE_ID_WASH_MAINT_LIMESCALE_BUTTON = "{0}-wash_maint_limescale_reset"
UNIQUE_ID_WASH_MAINT_FILTER_BUTTON = "{0}-wash_maint_filter_reset"

NOTIF_ID_MAINT_FULL_CHECKUP = "candy_{0}_maint_full_checkup"
NOTIF_ID_MAINT_LIMESCALE = "candy_{0}_maint_limescale"
NOTIF_ID_MAINT_FILTER = "candy_{0}_maint_filter"

UNIQUE_ID_WASH_FULL_CHECKUP_BUTTON = "{0}-wash_full_checkup_button"
NOTIF_ID_FULL_CHECKUP = "candy_{0}_full_checkup"

UNIQUE_ID_WASH_LIMESCALE_BUTTON = "{0}-wash_limescale_button"
NOTIF_ID_LIMESCALE = "candy_{0}_limescale"
NOTIF_ID_WASH_ERROR = "candy_{0}_wash_error"
NOTIF_ID_DRYER_ERROR = "candy_{0}_dryer_error"
NOTIF_ID_DISHWASHER_ERROR = "candy_{0}_dishwasher_error"
NOTIF_ID_DISHWASHER_SALT = "candy_{0}_dishwasher_salt"
NOTIF_ID_DISHWASHER_RINSE = "candy_{0}_dishwasher_rinse"
NOTIF_ID_DRYER_FILTER = "candy_{0}_dryer_filter"
NOTIF_ID_DRYER_WATER_TANK = "candy_{0}_dryer_water_tank"

UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT = "{0}-wash_program_type_select"
UNIQUE_ID_WASH_PROGRAM_SELECT = "{0}-wash_program_select"
UNIQUE_ID_WASH_PROGRAM_DESCRIPTION = "{0}-wash_program_description"
UNIQUE_ID_WASH_TEMP_SELECT = "{0}-wash_temp_select"
UNIQUE_ID_WASH_SPIN_SELECT = "{0}-wash_spin_select"
UNIQUE_ID_WASH_SOIL_SELECT = "{0}-wash_soil_select"
UNIQUE_ID_WASH_DRY_SELECT = "{0}-wash_dry_select"
UNIQUE_ID_WASH_DELAY_NUMBER = "{0}-wash_delay_number"
UNIQUE_ID_WASH_START_BUTTON = "{0}-wash_start_button"
UNIQUE_ID_WASH_PAUSE_BUTTON = "{0}-wash_pause_button"
UNIQUE_ID_WASH_RESUME_BUTTON = "{0}-wash_resume_button"
UNIQUE_ID_WASH_STOP_BUTTON = "{0}-wash_stop_button"
UNIQUE_ID_WASH_STEAM_SWITCH = "{0}-wash_steam_switch"
UNIQUE_ID_WASH_NFC_SWITCH = "{0}-wash_nfc_switch"
UNIQUE_ID_WASH_OPTION_PREWASH = "{0}-wash_option_prewash"
UNIQUE_ID_WASH_OPTION_HYGIENE = "{0}-wash_option_hygiene"
UNIQUE_ID_WASH_OPTION_ANTICREASE = "{0}-wash_option_anticrease"
UNIQUE_ID_WASH_OPTION_GOODNIGHT = "{0}-wash_option_goodnight"
UNIQUE_ID_WASH_OPTION_RINSE_1 = "{0}-wash_option_rinse_1"
UNIQUE_ID_WASH_OPTION_RINSE_2 = "{0}-wash_option_rinse_2"
UNIQUE_ID_WASH_OPTION_RINSE_3 = "{0}-wash_option_rinse_3"
UNIQUE_ID_WASH_OPTION_ACQUAPLUS = "{0}-wash_option_acquaplus"
UNIQUE_ID_WASH_RESUME_GOOD_NIGHT = "{0}-wash_resume_good_night"
UNIQUE_ID_WASH_DETERGENT_EMPTY = "{0}-wash_detergent_empty"
UNIQUE_ID_WASH_SOFTENER_EMPTY = "{0}-wash_softener_empty"
UNIQUE_ID_WASH_DETERGENT_RESERVE = "{0}-wash_detergent_reserve"
UNIQUE_ID_WASH_SOFTENER_RESERVE = "{0}-wash_softener_reserve"
UNIQUE_ID_WASH_DETERGENT_CYCLES = "{0}-wash_detergent_cycles"
UNIQUE_ID_WASH_SOFTENER_CYCLES = "{0}-wash_softener_cycles"
UNIQUE_ID_WASH_DETERGENT_AUTODOSE = "{0}-wash_detergent_autodose"
UNIQUE_ID_WASH_SOFTENER_AUTODOSE = "{0}-wash_softener_autodose"
UNIQUE_ID_WASH_WATER_HARDNESS = "{0}-wash_water_hardness"
UNIQUE_ID_WASH_EXTRA_DOSE_SWITCH = "{0}-wash_extra_dose_switch"

WATER_HARDNESS_SOFT = "soft"
WATER_HARDNESS_MEDIUM = "medium"
WATER_HARDNESS_HARD = "hard"
WATER_HARDNESS_OPTIONS = [
    WATER_HARDNESS_SOFT,
    WATER_HARDNESS_MEDIUM,
    WATER_HARDNESS_HARD,
]
WATER_HARDNESS_FROM_VALUE: dict[int, str] = {
    1: WATER_HARDNESS_SOFT,
    2: WATER_HARDNESS_MEDIUM,
    3: WATER_HARDNESS_HARD,
}
WATER_HARDNESS_TO_VALUE: dict[str, int] = {
    WATER_HARDNESS_SOFT: 1,
    WATER_HARDNESS_MEDIUM: 2,
    WATER_HARDNESS_HARD: 3,
}

# (bitmask, translation_key, unique_id_suffix, english_name)
WASH_OPTIONS: list[tuple[int, str, str, str]] = [
    (1, "wash_option_prewash", "wash_option_prewash", "Prewash"),
    (2, "wash_option_hygiene", "wash_option_hygiene", "Hygiene"),
    (4, "wash_option_anticrease", "wash_option_anticrease", "Anti-crease"),
    (8, "wash_option_goodnight", "wash_option_goodnight", "Good Night"),
    (16, "wash_option_rinse_1", "wash_option_rinse_1", "Extra rinse +1"),
    (32, "wash_option_rinse_2", "wash_option_rinse_2", "Extra rinse +2"),
    (64, "wash_option_rinse_3", "wash_option_rinse_3", "Extra rinse +3"),
    (128, "wash_option_acquaplus", "wash_option_acquaplus", "AquaPlus"),
]

UNIQUE_ID_TUMBLE_DRYER = "{0}-tumble_dryer"
UNIQUE_ID_TUMBLE_PROGRAM = "{0}-tumble_program"
UNIQUE_ID_TUMBLE_CYCLE_STATUS = "{0}-tumble_cycle_status"
UNIQUE_ID_TUMBLE_REMAINING_TIME = "{0}-tumble_remaining_time"
UNIQUE_ID_TUMBLE_DRY_LEVEL = "{0}-tumble_dry_level"
UNIQUE_ID_TUMBLE_ERROR = "{0}-tumble_error"
UNIQUE_ID_TUMBLE_CHECKUP_STATE = "{0}-tumble_checkup_state"
UNIQUE_ID_TUMBLE_DELAY = "{0}-tumble_delay"

UNIQUE_ID_TUMBLE_REMOTE_CONTROL = "{0}-tumble_remote_control"
UNIQUE_ID_TUMBLE_DOOR = "{0}-tumble_door"
UNIQUE_ID_TUMBLE_CLEAN_FILTER = "{0}-tumble_clean_filter"
UNIQUE_ID_TUMBLE_WATER_TANK = "{0}-tumble_water_tank"

UNIQUE_ID_TUMBLE_PROGRAM_SELECT = "{0}-tumble_program_select"
UNIQUE_ID_TUMBLE_DRY_LEVEL_SELECT = "{0}-tumble_dry_level_select"
UNIQUE_ID_TUMBLE_TIME_SELECT = "{0}-tumble_time_select"
UNIQUE_ID_TUMBLE_RAPID_SELECT = "{0}-tumble_rapid_select"
UNIQUE_ID_TUMBLE_DELAY_NUMBER = "{0}-tumble_delay_number"
UNIQUE_ID_TUMBLE_START_BUTTON = "{0}-tumble_start_button"
UNIQUE_ID_TUMBLE_STOP_BUTTON = "{0}-tumble_stop_button"
UNIQUE_ID_TUMBLE_PAUSE_BUTTON = "{0}-tumble_pause_button"
UNIQUE_ID_TUMBLE_RESUME_BUTTON = "{0}-tumble_resume_button"
UNIQUE_ID_TUMBLE_ANTI_CREASE_BUTTON = "{0}-tumble_anti_crease_button"
UNIQUE_ID_TUMBLE_CHECKUP_BUTTON = "{0}-tumble_checkup_button"
UNIQUE_ID_TUMBLE_RESET_WARNINGS_BUTTON = "{0}-tumble_reset_warnings_button"

DRY_LEVEL_IRON = "iron_dry"
DRY_LEVEL_HANG = "hang_dry"
DRY_LEVEL_STORE = "store_dry"
DRY_LEVEL_BONE = "bone_dry"

DRY_LEVEL_OPTIONS: list[str] = [
    DRY_LEVEL_IRON,
    DRY_LEVEL_HANG,
    DRY_LEVEL_STORE,
    DRY_LEVEL_BONE,
]

# Rapid dry levels confirmed via CandyTumbleDryerCommand.java (classes4.dex): 1=30m, 2=45m, 3=59m
RAPID_LEVEL_TO_VALUE: dict[str, int] = {
    "off": 0,
    "30": 1,
    "45": 2,
    "59": 3,
}
RAPID_LEVEL_FROM_VALUE: dict[int, str] = {v: k for k, v in RAPID_LEVEL_TO_VALUE.items()}

DRY_LEVEL_TO_VALUE: dict[str, int] = {
    DRY_LEVEL_IRON: 1,
    DRY_LEVEL_HANG: 2,
    DRY_LEVEL_STORE: 3,
    DRY_LEVEL_BONE: 4,
}

DRY_LEVEL_FROM_VALUE: dict[int, str] = {
    1: DRY_LEVEL_IRON,
    2: DRY_LEVEL_HANG,
    3: DRY_LEVEL_STORE,
    4: DRY_LEVEL_BONE,
}

UNIQUE_ID_OVEN = "{0}-oven"
UNIQUE_ID_OVEN_PROGRAM = "{0}-oven_program"
UNIQUE_ID_OVEN_TEMP = "{0}-oven-temp"
UNIQUE_ID_DISHWASHER = "{0}-dishwasher"
UNIQUE_ID_DISHWASHER_PROGRAM = "{0}-dishwasher_program"
UNIQUE_ID_DISHWASHER_PROGRAM_DESCRIPTION = "{0}-dishwasher_program_description"
UNIQUE_ID_DISHWASHER_REMAINING_TIME = "{0}-dishwasher_remaining_time"
UNIQUE_ID_DISHWASHER_CYCLE_STATUS = "{0}-dishwasher_cycle_status"
UNIQUE_ID_DISHWASHER_START_BUTTON = "{0}-dishwasher_start_button"
UNIQUE_ID_DISHWASHER_STOP_BUTTON = "{0}-dishwasher_stop_button"
UNIQUE_ID_DISHWASHER_PAUSE_BUTTON = "{0}-dishwasher_pause_button"
UNIQUE_ID_DISHWASHER_RESUME_BUTTON = "{0}-dishwasher_resume_button"
UNIQUE_ID_DISHWASHER_OPEN_DOOR_BUTTON = "{0}-dishwasher_open_door_button"
UNIQUE_ID_DISHWASHER_CHECKUP_BUTTON = "{0}-dishwasher_checkup_button"
UNIQUE_ID_DISHWASHER_PROGRAM_SELECT = "{0}-dishwasher_program_select"
UNIQUE_ID_DISHWASHER_ECO_SWITCH = "{0}-dishwasher_eco_switch"
UNIQUE_ID_DISHWASHER_THREE_IN_ONE_SWITCH = "{0}-dishwasher_three_in_one_switch"
UNIQUE_ID_DISHWASHER_HALF_LOAD_SWITCH = "{0}-dishwasher_half_load_switch"
UNIQUE_ID_DISHWASHER_EXTRA_DRY_SWITCH = "{0}-dishwasher_extra_dry_switch"
UNIQUE_ID_DISHWASHER_AUTO_DOOR_SWITCH = "{0}-dishwasher_auto_door_switch"
UNIQUE_ID_DISHWASHER_DELAY_NUMBER = "{0}-dishwasher_delay_number"
UNIQUE_ID_DISHWASHER_SALT_EMPTY = "{0}-dishwasher_salt_empty"
UNIQUE_ID_DISHWASHER_RINSE_AID_EMPTY = "{0}-dishwasher_rinse_aid_empty"
UNIQUE_ID_DISHWASHER_DOOR = "{0}-dishwasher_door"
UNIQUE_ID_DISHWASHER_REMOTE_CONTROL = "{0}-dishwasher_remote_control"
UNIQUE_ID_DISHWASHER_ERROR = "{0}-dishwasher_error"
UNIQUE_ID_DISHWASHER_WATER_HARDNESS = "{0}-dishwasher_water_hardness"
UNIQUE_ID_DISHWASHER_BUZZER = "{0}-dishwasher_buzzer"
UNIQUE_ID_DISHWASHER_REMEMBER_LAST_CYCLE = "{0}-dishwasher_remember_last_cycle"
UNIQUE_ID_DISHWASHER_LIFETIME_CYCLES = "{0}-dishwasher_lifetime_cycles"
UNIQUE_ID_DISHWASHER_MAINT_CLEAN = "{0}-dishwasher_maint_clean"
UNIQUE_ID_DISHWASHER_TOTAL_CYCLES = "{0}-dishwasher_total_cycles"
UNIQUE_ID_DISHWASHER_MAINT_FILTER = "{0}-dishwasher_maint_filter"
UNIQUE_ID_DISHWASHER_MAINT_LIMESCALE = "{0}-dishwasher_maint_limescale"
UNIQUE_ID_DISHWASHER_MAINT_FULL_CHECKUP = "{0}-dishwasher_maint_full_checkup"
UNIQUE_ID_DISHWASHER_MAINT_FILTER_BUTTON = "{0}-dishwasher_maint_filter_reset"
UNIQUE_ID_DISHWASHER_MAINT_LIMESCALE_BUTTON = "{0}-dishwasher_maint_limescale_reset"
UNIQUE_ID_DISHWASHER_MAINT_FULL_CHECKUP_BUTTON = (
    "{0}-dishwasher_maint_full_checkup_reset"
)

# Repair issue ID and legacy v1.7.0 dishwasher control entities that were created
# without requiring Full Control mode.
ISSUE_ID_DISHWASHER_FULL_CONTROL = "dishwasher_full_control_{0}"
ISSUE_ID_DISHWASHER_STATS_DISABLED = "dishwasher_stats_disabled_{0}"
LEGACY_DISHWASHER_CONTROL_ENTITIES: tuple[tuple[str, str], ...] = (
    ("button", UNIQUE_ID_DISHWASHER_START_BUTTON),
    ("button", UNIQUE_ID_DISHWASHER_STOP_BUTTON),
    ("select", UNIQUE_ID_DISHWASHER_PROGRAM_SELECT),
    ("number", UNIQUE_ID_DISHWASHER_DELAY_NUMBER),
    ("switch", UNIQUE_ID_DISHWASHER_ECO_SWITCH),
    ("switch", UNIQUE_ID_DISHWASHER_THREE_IN_ONE_SWITCH),
)

# Select option that keeps the program chosen on the machine panel
DISHWASHER_PROGRAM_PANEL = "panel"
# Select option -> program code used by the local API, in panel order.
# Mapped on a Candy CDIN 1D360PB (panel P1..P9); the codes differ from the
# numbers printed on the panel. P2/P5/P8/P12 match reports for Hoover models.
DISHWASHER_PROGRAMS: dict[str, str] = {
    "eco_45": "P8",
    "intensive_75": "P2",
    "night_55": "P17",
    "universal_60": "P5",
    "auto": "P16",
    "glass_45": "P9",
    "zoom_39": "P19",
    "rapid_24": "P20",
    "prewash": "P12",
}

DEFAULT_DISHWASHER_PROGRAMS: list[dict[str, Any]] = [
    {
        "position": 1,
        "name": "DW_WIFI_PROG_NAME_ECO",
        "cycle_name": 8,
        "selector_position": 1,
        "duration_timing": 180,
        "temp": 55,
        "available_options": 31,
    },
    {
        "position": 2,
        "name": "DW_WIFI_PROG_NAME_INTENSIVO",
        "cycle_name": 2,
        "selector_position": 2,
        "duration_timing": 130,
        "temp": 75,
        "available_options": 31,
    },
    {
        "position": 3,
        "name": "DW_WIFI_PROG_NAME_NOTTE",
        "cycle_name": 17,
        "selector_position": 3,
        "duration_timing": 240,
        "temp": 55,
        "available_options": 31,
    },
    {
        "position": 4,
        "name": "DW_WIFI_PROG_NAME_UNIVERSALE",
        "cycle_name": 5,
        "selector_position": 4,
        "duration_timing": 120,
        "temp": 60,
        "available_options": 31,
    },
    {
        "position": 5,
        "name": "DW_WIFI_PROG_NAME_AUTO_GIORNALIERO_NO_TORBI",
        "cycle_name": 16,
        "selector_position": 5,
        "duration_timing": 95,
        "temp": 60,
        "available_options": 31,
    },
    {
        "position": 6,
        "name": "DW_WIFI_PROG_NAME_DELICATO",
        "cycle_name": 9,
        "selector_position": 6,
        "duration_timing": 85,
        "temp": 45,
        "available_options": 31,
    },
    {
        "position": 7,
        "name": "DW_WIFI_PROG_NAME_ZOOM_39",
        "cycle_name": 19,
        "selector_position": 7,
        "duration_timing": 39,
        "temp": 60,
        "available_options": 31,
    },
    {
        "position": 8,
        "name": "DW_WIFI_PROG_NAME_RAPIDO_24",
        "cycle_name": 20,
        "selector_position": 8,
        "duration_timing": 24,
        "temp": 50,
        "available_options": 31,
    },
    {
        "position": 9,
        "name": "DW_WIFI_PROG_NAME_PRELAVAGGIO",
        "cycle_name": 12,
        "selector_position": 9,
        "duration_timing": 5,
        "temp": 0,
        "available_options": 31,
    },
]

# Maps select options to authentic Simply-Fi APK program resource keys (DW_*)
DISHWASHER_PROGRAM_NAME_KEYS: dict[str, str] = {
    "eco_45": "DW_ECO",
    "intensive_75": "DW_INTENSIVO",
    "night_55": "DW_NOTTE",
    "universal_60": "DW_UNIVERSALE",
    "auto": "DW_AUTO_GIORNALIERO",
    "glass_45": "DW_CRISTALLI",
    "zoom_39": "DW_ZOOM_39",
    "rapid_24": "DW_RAPIDO_24",
    "prewash": "DW_PRELAVAGGIO",
}

# Maps hardware telemetry registers (e.g. P8, P2, P1+) to (APK_name_key, APK_desc_key)
DISHWASHER_TELEMETRY_TO_KEYS: dict[str, tuple[str, str]] = {
    "P1": ("DW_P_1", "DW_P_1_DESCRIPTION"),
    "P1+": ("DW_P_1_PLUS", "DW_P_1_PLUS_DESCRIPTION"),
    "P1-": ("DW_P_1_MINUS", "DW_P_1_MINUS_DESCRIPTION"),
    "P2": ("DW_INTENSIVO", "DW_INTENSIVO_DESCRIPTION"),
    "P2+": ("DW_P_2_PLUS", "DW_P_2_PLUS_DESCRIPTION"),
    "P2-": ("DW_P_2_MINUS", "DW_P_2_MINUS_DESCRIPTION"),
    "P3": ("DW_P_3", "DW_P_3_DESCRIPTION"),
    "P3+": ("DW_P_3_PLUS", "DW_P_3_PLUS_DESCRIPTION"),
    "P3-": ("DW_P_3_MINUS", "DW_P_3_MINUS_DESCRIPTION"),
    "P4": ("DW_P_4", "DW_P_4_DESCRIPTION"),
    "P4+": ("DW_P_4_PLUS", "DW_P_4_PLUS_DESCRIPTION"),
    "P4-": ("DW_P_4_MINUS", "DW_P_4_MINUS_DESCRIPTION"),
    "P5": ("DW_UNIVERSALE", "DW_UNIVERSALE_DESCRIPTION"),
    "P8": ("DW_ECO", "DW_ECO_DESCRIPTION"),
    "P9": ("DW_CRISTALLI", "DW_CRISTALLI_DESCRIPTION"),
    "P12": ("DW_PRELAVAGGIO", "DW_PRELAVAGGIO_DESCRIPTION"),
    "P16": ("DW_AUTO_GIORNALIERO", "DW_AUTO_GIORNALIERO_DESCRIPTION"),
    "P17": ("DW_NOTTE", "DW_NOTTE_DESCRIPTION"),
    "P19": ("DW_ZOOM_39", "DW_ZOOM_39_DESCRIPTION"),
    "P20": ("DW_RAPIDO_24", "DW_RAPIDO_24_DESCRIPTION"),
    "11": ("DW_AUTOCLEAN", "DW_AUTOCLEAN_DESCRIPTION"),
    "Checkup": ("DW_AUTOCLEAN", "DW_AUTOCLEAN_DESCRIPTION"),
}

UNIQUE_ID_WINE_COOLER = "{0}-wine_cooler"
UNIQUE_ID_WINE_COOLER_PROGRAM = "{0}-wine_cooler_program"
UNIQUE_ID_WINE_COOLER_TEMP = "{0}-wine_cooler_temp"
UNIQUE_ID_WINE_COOLER_LIGHT = "{0}-wine_cooler_light"
UNIQUE_ID_WINE_COOLER_LIGHT_ENTITY = "{0}-wine_cooler_light_control"
UNIQUE_ID_WINE_COOLER_ERROR = "{0}-wine_cooler_error"
UNIQUE_ID_WINE_COOLER_TEMP_DOWN = "{0}-wine_cooler_temp_down"
UNIQUE_ID_WINE_COOLER_PROGRAM_DOWN = "{0}-wine_cooler_program_down"

DEVICE_NAME_WASHING_MACHINE = "Washing machine"
DEVICE_NAME_WASHER_DRYER = "Washer dryer"
DEVICE_NAME_TUMBLE_DRYER = "Tumble dryer"
DEVICE_NAME_OVEN = "Oven"
DEVICE_NAME_DISHWASHER = "Dishwasher"
DEVICE_NAME_WINE_COOLER = "Wine cooler"

# Translation keys for device names (translations: "device" section)
DEVICE_TRANSLATION_KEYS = {
    DEVICE_NAME_WASHING_MACHINE: "washing_machine",
    DEVICE_NAME_WASHER_DRYER: "washer_dryer",
    DEVICE_NAME_TUMBLE_DRYER: "tumble_dryer",
    DEVICE_NAME_OVEN: "oven",
    DEVICE_NAME_DISHWASHER: "dishwasher",
    DEVICE_NAME_WINE_COOLER: "wine_cooler",
}

SUGGESTED_AREA_BATHROOM = "Bathroom"
SUGGESTED_AREA_KITCHEN = "Kitchen"
SUGGESTED_AREA_CELLAR = "Cellar"
