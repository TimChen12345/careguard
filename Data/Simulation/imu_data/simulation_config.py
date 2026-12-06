"""Configuration for the elderly daily IMU simulation pipeline.

This module keeps the simulation parameters in one place so that the
synthetic-data generator is reproducible and easy to tune later when
real-device specifications become available.
"""

# ---------------------------------------------------------------------------
# Simulation period
# ---------------------------------------------------------------------------

SIMULATION_DAYS = 30
DEFAULT_SEED = 3888

# The current generator works with one-minute windows.
# This keeps the generated month small enough for the dashboard while still
# representing a continuous 24-hour activity profile.
WINDOW_MINUTES = 1


# ---------------------------------------------------------------------------
# Virtual IMU placement
# ---------------------------------------------------------------------------

PRIMARY_SENSOR_POSITION = "chest"

SUPPORTED_SENSOR_POSITIONS = (
    "chest_center",
    "chest_left",
    "chest_right",
    "chest_high",
    "chest_low",
)

# Small placement offsets in metres relative to the nominal chest position.
POSITION_VARIATION_M = 0.02

# Real devices are not worn at exactly the same angle every day.
ORIENTATION_VARIATION_DEG = 8.0


# ---------------------------------------------------------------------------
# Sensor realism
# ---------------------------------------------------------------------------

# Gaussian measurement noise.
ACC_NOISE_STD = 0.015
GYRO_NOISE_STD = 0.008

# Per-day initial zero bias.
ACC_BIAS_STD = 0.01
GYRO_BIAS_STD = 0.004

# Slow random-walk bias change.
ACC_DRIFT_STD_PER_MINUTE = 0.00005
GYRO_DRIFT_STD_PER_MINUTE = 0.00002


# ---------------------------------------------------------------------------
# Activity labels
# ---------------------------------------------------------------------------

ACTIVITY_LABELS = (
    "SLEEP",
    "LYING",
    "SITTING",
    "STANDING",
    "SIT_TO_STAND",
    "STAND_TO_SIT",
    "WALKING",
    "SLOW_WALKING",
    "FAST_WALKING",
    "TURNING",
    "BENDING",
    "HOUSEHOLD_ACTIVITY",
    "OUTDOOR_WALKING",
    "GETTING_OUT_OF_BED",
    "GOING_TO_BED",
)


# Activities considered active for daily summary statistics.
ACTIVE_ACTIVITIES = {
    "STANDING",
    "SIT_TO_STAND",
    "STAND_TO_SIT",
    "WALKING",
    "SLOW_WALKING",
    "FAST_WALKING",
    "TURNING",
    "BENDING",
    "HOUSEHOLD_ACTIVITY",
    "OUTDOOR_WALKING",
    "GETTING_OUT_OF_BED",
}


WALKING_ACTIVITIES = {
    "WALKING",
    "SLOW_WALKING",
    "FAST_WALKING",
    "OUTDOOR_WALKING",
}


INACTIVE_ACTIVITIES = {
    "SLEEP",
    "LYING",
    "SITTING",
}


# ---------------------------------------------------------------------------
# Approximate walking characteristics
# ---------------------------------------------------------------------------

CADENCE_STEPS_PER_MIN = {
    "SLOW_WALKING": 80,
    "WALKING": 100,
    "FAST_WALKING": 115,
    "OUTDOOR_WALKING": 105,
}

WALKING_SPEED_M_PER_S = {
    "SLOW_WALKING": 0.65,
    "WALKING": 0.90,
    "FAST_WALKING": 1.15,
    "OUTDOOR_WALKING": 0.95,
}


# ---------------------------------------------------------------------------
# Day-to-day variability
# ---------------------------------------------------------------------------

# All 30 days describe the SAME simulated elderly resident.
# These ranges control normal variation rather than creating 30 people.

DAILY_ACTIVITY_SCALE_RANGE = (0.85, 1.15)
DAILY_WALKING_SPEED_SCALE_RANGE = (0.90, 1.10)
DAILY_CADENCE_SCALE_RANGE = (0.92, 1.08)
DAILY_SLEEP_VARIATION_MINUTES = 35


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------

SUBJECT_ID = "ELDERLY_001"
SIMULATION_MODEL = "elderly_daily_imu_v3"

RAW_IMU_FIELDS = (
    "ax",
    "ay",
    "az",
    "gx",
    "gy",
    "gz",
)