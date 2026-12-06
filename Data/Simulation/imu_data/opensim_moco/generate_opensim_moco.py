"""Generate synthetic chest IMU data with OpenSim + Moco.

This is deliberately a separate pipeline from ``generate_monthly_imu.mjs``.
The existing generator remains available as a dependency-free Markov/Gaussian
comparison model. This script uses an OpenSim musculoskeletal model, adds an
IMU frame to the upper torso, runs a Moco predictive optimisation, and derives
accelerometer and gyroscope signals from the solved trajectory. By default,
the input model is converted to a torque-driven Moco model by removing its
existing force set before adding bounded coordinate actuators. This matches
the official IMUTracking example and keeps the predictive problem explicit.

The script produces two files:

* a 100 Hz Moco sensor cycle directly derived from OpenSim outputs; and
* dashboard-compatible one-minute windows for a full synthetic month. The
    latter repeats and perturbs the solved movement cycle according to an
    older-adult daily schedule. It adds sensor white noise, per-day bias,
    slowly varying random-walk drift, placement offsets, and 2--10 degree
    wearing-angle variation while retaining ``data_source=SYNTHETIC``.

OpenSim is intentionally imported inside ``load_opensim()``. This keeps the
project's normal Vite/Node workflow working when OpenSim is not installed and
gives a clear error when this specific pipeline is requested.
"""

from __future__ import annotations

import argparse
import csv
import math
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable


MODEL_NAME = "opensim_moco_predictive_v3_activity_events"
SOURCE_METHOD = "OpenSim + Moco transfer simulation + activity/event/sensor observation model"
CLEAN_MODEL_NAME = "opensim_moco_predictive_clean_v1"
CLEAN_SOURCE_METHOD = "OpenSim + Moco predictive simulation (clean solved cycle)"
SENSOR_POSITION = "CHEST"
DEFAULT_SAMPLE_RATE = 100
WINDOW_SECONDS = 60
NUMERIC_FIELDS = ("acc_x", "acc_y", "acc_z", "gyro_x", "gyro_y", "gyro_z")
NOISE_PROFILE = "white_noise+bias+random_walk_drift+placement_variation"
DEFAULT_PLACEMENT_ANGLE_MIN_DEG = 2.0
DEFAULT_PLACEMENT_ANGLE_MAX_DEG = 10.0
DEFAULT_POSITION_OFFSET_MAX_M = 0.03
DEFAULT_ACC_BIAS_STD = 0.06
DEFAULT_GYRO_BIAS_STD = 0.004
DEFAULT_ACC_DRIFT_STEP_STD = 0.0015
DEFAULT_GYRO_DRIFT_STEP_STD = 0.00008
DEFAULT_COORDINATES = ("hip_flexion_r", "knee_angle_r", "ankle_angle_r")
DEFAULT_OPTIMAL_FORCES = {
    "hip_flexion_r": 150.0,
    "knee_angle_r": 300.0,
    "ankle_angle_r": 150.0,
}
DEFAULT_ENDPOINTS = {
    # These are the squat-to-stand endpoint values used by the official
    # OpenSim/Moco IMU example. They are only applied when those coordinates
    # exist in the supplied model; custom models can pass --endpoint.
    "hip_flexion_r": (-2.0, 0.0),
    "knee_angle_r": (-2.0, 0.0),
    "ankle_angle_r": (-0.5, 0.0),
}
DEFAULT_TRAJECTORY_BOUNDS = {
    "hip_flexion_r": (-2.0, 0.5),
    "knee_angle_r": (-2.0, 0.0),
    "ankle_angle_r": (-0.5, 0.7),
}


def load_opensim() -> Any:
    try:
        import opensim as osim  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "OpenSim Python bindings are not installed. Install OpenSim 4.x "
            "with the Moco Python bindings, then run this script with the "
            "Python interpreter configured by that OpenSim installation."
        ) from exc
    return osim


def parse_vec3(value: str, argument: str) -> tuple[float, float, float]:
    try:
        values = tuple(float(part.strip()) for part in value.split(","))
    except ValueError as exc:
        raise ValueError(f"{argument} must be three comma-separated numbers") from exc
    if len(values) != 3:
        raise ValueError(f"{argument} must be three comma-separated numbers")
    return values  # type: ignore[return-value]


def parse_endpoints(values: Iterable[str]) -> dict[str, tuple[float, float]]:
    endpoints: dict[str, tuple[float, float]] = {}
    for value in values:
        if "=" not in value or ":" not in value:
            raise ValueError("--endpoint must look like coordinate=start:end")
        coordinate, bounds = value.split("=", 1)
        start, finish = bounds.split(":", 1)
        endpoints[coordinate.strip()] = (float(start), float(finish))
    return endpoints


def parse_args() -> argparse.Namespace:
    # This generator lives in imu_data/opensim_moco/, so parents[2] is the
    # project root (parents[1] is only the imu_data directory).
    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True, help="Input OpenSim .osim model")
    parser.add_argument(
        "--output",
        type=Path,
        default=root / "Data" / "legacy_frontend_exports" / "generated_imu_opensim_moco_august_2026.csv",
        help="Dashboard-compatible one-minute output CSV",
    )
    parser.add_argument(
        "--cycle-output",
        type=Path,
        default=root / "imu_data" / "opensim_moco" / "opensim_moco_chest_imu_cycle.csv",
        help="Direct 100 Hz output from the solved Moco movement",
    )
    parser.add_argument(
        "--solution",
        type=Path,
        default=root / "imu_data" / "opensim_moco" / "opensim_moco_predict_solution.sto",
        help="Moco trajectory output",
    )
    parser.add_argument("--subject-id", default="SYN-OPENSIM-001")
    parser.add_argument("--start-date", default="2026-08-01")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--sample-rate", type=int, default=DEFAULT_SAMPLE_RATE)
    parser.add_argument("--body", default="torso", help="Body receiving the chest IMU frame")
    parser.add_argument("--translation", default="0.08,0.30,0.00", help="IMU offset in metres")
    parser.add_argument(
        "--orientation",
        default="0.00,1.5707963268,1.5707963268",
        help="IMU offset rotation in radians",
    )
    parser.add_argument("--duration", type=float, default=1.0, help="Moco movement duration in seconds")
    parser.add_argument("--mesh-intervals", type=int, default=25)
    parser.add_argument(
        "--coordinate",
        dest="coordinates",
        action="append",
        help="Coordinate to actuate; repeat for a custom model (defaults to the official squat-to-stand coordinates)",
    )
    parser.add_argument(
        "--preserve-model-forces",
        action="store_true",
        help="Keep muscles/contact forces instead of using the default torque-driven setup",
    )
    parser.add_argument(
        "--endpoint",
        action="append",
        default=[],
        metavar="COORDINATE=START:END",
        help="Optional coordinate endpoint; repeatable, e.g. hip_flexion_r=-2:0",
    )
    parser.add_argument("--seed", type=int, default=3888)
    parser.add_argument("--acc-noise", type=float, default=0.015, help="Daily-window acceleration noise")
    parser.add_argument("--gyro-noise", type=float, default=0.006, help="Daily-window gyro noise")
    parser.add_argument(
        "--placement-angle-min-deg",
        type=float,
        default=DEFAULT_PLACEMENT_ANGLE_MIN_DEG,
        help="Minimum daily chest-IMU placement angle variation",
    )
    parser.add_argument(
        "--placement-angle-max-deg",
        type=float,
        default=DEFAULT_PLACEMENT_ANGLE_MAX_DEG,
        help="Maximum daily chest-IMU placement angle variation",
    )
    parser.add_argument(
        "--position-offset-max-m",
        type=float,
        default=DEFAULT_POSITION_OFFSET_MAX_M,
        help="Maximum absolute daily chest-IMU position offset in metres",
    )
    args = parser.parse_args()
    if args.days <= 0:
        parser.error("--days must be greater than zero")
    if args.sample_rate <= 0:
        parser.error("--sample-rate must be greater than zero")
    if args.duration <= 0:
        parser.error("--duration must be greater than zero")
    if args.mesh_intervals <= 0:
        parser.error("--mesh-intervals must be greater than zero")
    if args.acc_noise < 0 or args.gyro_noise < 0:
        parser.error("--acc-noise and --gyro-noise must be non-negative")
    if args.placement_angle_min_deg < 0 or args.placement_angle_max_deg < args.placement_angle_min_deg:
        parser.error("placement angle bounds are invalid")
    if args.position_offset_max_m < 0:
        parser.error("--position-offset-max-m must be non-negative")
    return args


def vector_length(vector: Any) -> int:
    try:
        return int(vector.size())
    except AttributeError:
        return len(vector)


def vector_at(vector: Any, index: int) -> Any:
    try:
        return vector.get(index)
    except AttributeError:
        return vector[index]


def vec3_component(vector: Any, index: int) -> float:
    try:
        return float(vector[index])
    except (IndexError, TypeError):
        return float(vector.get(index))


def add_chest_imu(
    osim: Any,
    model: Any,
    body_name: str,
    translation: tuple[float, float, float],
    orientation: tuple[float, float, float],
) -> str:
    """Attach an OpenSim PhysicalOffsetFrame and IMU to the requested body."""

    body = model.updBodySet().get(body_name)
    transform = osim.Transform()
    frame_name = f"{body_name}_imu_offset"
    frame = osim.PhysicalOffsetFrame(frame_name, body, transform)
    frame.set_translation(osim.Vec3(*translation))
    frame.set_orientation(osim.Vec3(*orientation))
    body.addComponent(frame)
    model.finalizeConnections()

    frame_path = f"/bodyset/{body_name}/{frame_name}"
    frame_paths = osim.StdVectorString()
    frame_paths.append(frame_path)
    osim.OpenSenseUtilities().addModelIMUs(model, frame_paths)
    return frame_path


def coordinate_items(model: Any) -> list[Any]:
    coordinates = model.updCoordinateSet()
    return [coordinates.get(index) for index in range(coordinates.getSize())]


def add_coordinate_actuators(osim: Any, model: Any, coordinate_names: Iterable[str]) -> list[Any]:
    """Add bounded coordinate torque actuators for the Moco problem."""

    coordinates_by_name = {str(coordinate.getName()): coordinate for coordinate in coordinate_items(model)}
    unlocked = []
    for coordinate_name in coordinate_names:
        coordinate = coordinates_by_name.get(coordinate_name)
        if coordinate is None:
            raise RuntimeError(f"Coordinate not found in model: {coordinate_name}")
        if coordinate.get_locked():
            raise RuntimeError(f"Coordinate is locked and cannot be actuated: {coordinate_name}")
        actuator = osim.CoordinateActuator()
        actuator.setName(f"tau_{coordinate.getName()}")
        actuator.setCoordinate(coordinate)
        actuator.setOptimalForce(DEFAULT_OPTIMAL_FORCES.get(coordinate_name, 150.0))
        actuator.setMinControl(-1.0)
        actuator.setMaxControl(1.0)
        # CoordinateActuator is a ForceSet member. Using addForce() mirrors
        # the official OpenSim Moco example and keeps it visible to Moco.
        model.addForce(actuator)
        unlocked.append(coordinate)
    if not unlocked:
        raise RuntimeError("The supplied model has no unlocked coordinates to actuate with Moco")
    return unlocked


def state_path(coordinate: Any) -> str:
    return f"{coordinate.getAbsolutePathString()}/value"


def configure_moco_problem(
    osim: Any,
    model: Any,
    duration: float,
    mesh_intervals: int,
    endpoints: dict[str, tuple[float, float]],
) -> Any:
    study = osim.MocoStudy()
    problem = study.updProblem()
    problem.setModel(model)
    problem.setTimeBounds(0.0, duration)
    # Match the official OpenSim IMU/Moco example: all coordinate speeds are
    # constrained to start and finish at rest, while their trajectory bounds
    # remain the model's defaults.
    problem.setStateInfoPattern("/jointset/.*/speed", [], 0.0, 0.0)

    matched_endpoints = 0
    for coordinate in coordinate_items(model):
        if coordinate.get_locked():
            continue
        coordinate_name = str(coordinate.getName())
        endpoint = endpoints.get(coordinate_name)
        if endpoint is None:
            endpoint = endpoints.get(state_path(coordinate))
        if endpoint is None:
            continue
        trajectory_bounds = DEFAULT_TRAJECTORY_BOUNDS.get(coordinate_name, ())
        problem.setStateInfo(
            state_path(coordinate),
            list(trajectory_bounds),
            endpoint[0],
            endpoint[1],
        )
        matched_endpoints += 1

    if not matched_endpoints:
        print(
            "Warning: no coordinate endpoints matched the model; Moco will "
            "produce an effort-minimising trajectory near the default pose. "
            "Pass --endpoint coordinate=start:end for a gait or transfer task.",
            file=sys.stderr,
        )

    problem.addGoal(osim.MocoControlGoal("effort"))
    solver = study.initCasADiSolver()
    solver.set_num_mesh_intervals(mesh_intervals)
    solver.set_optim_constraint_tolerance(1e-4)
    solver.set_optim_convergence_tolerance(1e-4)
    return study


def table_time_values(table: Any) -> list[float]:
    column = table.getIndependentColumn()
    return [float(vector_at(column, index)) for index in range(vector_length(column))]


def extract_single_signal(table: Any, label_hint: str) -> tuple[list[float], list[tuple[float, float, float]]]:
    times = table_time_values(table)
    labels = table.getColumnLabels()
    label_values = [str(vector_at(labels, index)) for index in range(vector_length(labels))]
    if not label_values:
        raise RuntimeError("OpenSim returned no IMU signal columns")
    label = label_hint if label_hint in label_values else label_values[0]
    column = table.getDependentColumn(label)
    values = []
    for index in range(vector_length(column)):
        value = vector_at(column, index)
        values.append(tuple(vec3_component(value, component) for component in range(3)))
    if len(times) != len(values):
        raise RuntimeError("OpenSim IMU signal has mismatched time and value lengths")
    return times, values


def matrix_transpose(matrix: tuple[tuple[float, float, float], ...]) -> tuple[tuple[float, float, float], ...]:
    return tuple(tuple(matrix[row][column] for row in range(3)) for column in range(3))


def matrix_vector_product(
    matrix: tuple[tuple[float, float, float], ...],
    vector: tuple[float, float, float],
) -> tuple[float, float, float]:
    return tuple(
        sum(matrix[row][column] * vector[column] for column in range(3))
        for row in range(3)
    )  # type: ignore[return-value]


def matrix_product(
    left: tuple[tuple[float, float, float], ...],
    right: tuple[tuple[float, float, float], ...],
) -> tuple[tuple[float, float, float], ...]:
    return tuple(
        tuple(sum(left[row][index] * right[index][column] for index in range(3)) for column in range(3))
        for row in range(3)
    )


def rotation_log(rotation: tuple[tuple[float, float, float], ...]) -> tuple[float, float, float]:
    """Return the rotation-vector logarithm of a 3x3 rotation matrix."""

    cosine = max(-1.0, min(1.0, (rotation[0][0] + rotation[1][1] + rotation[2][2] - 1.0) / 2.0))
    angle = math.acos(cosine)
    skew = (
        rotation[2][1] - rotation[1][2],
        rotation[0][2] - rotation[2][0],
        rotation[1][0] - rotation[0][1],
    )
    if angle < 1e-8:
        return tuple(0.5 * value for value in skew)  # type: ignore[return-value]
    scale = angle / (2.0 * math.sin(angle))
    return tuple(scale * value for value in skew)  # type: ignore[return-value]


def second_derivative(
    left_time: float,
    middle_time: float,
    right_time: float,
    left: tuple[float, float, float],
    middle: tuple[float, float, float],
    right: tuple[float, float, float],
) -> tuple[float, float, float]:
    """Second derivative of a quadratic through three possibly uneven samples."""

    left_weight = 2.0 / ((left_time - middle_time) * (left_time - right_time))
    middle_weight = 2.0 / ((middle_time - left_time) * (middle_time - right_time))
    right_weight = 2.0 / ((right_time - left_time) * (right_time - middle_time))
    return tuple(
        left_weight * left[axis]
        + middle_weight * middle[axis]
        + right_weight * right[axis]
        for axis in range(3)
    )  # type: ignore[return-value]


def numerical_imu_from_moco_poses(
    osim: Any,
    model: Any,
    solution: Any,
    frame_path: str,
) -> tuple[list[float], list[tuple[float, float, float]], list[tuple[float, float, float]]]:
    """Evaluate OpenSim frame poses and differentiate them into IMU signals.

    OpenSim 4.4.1's Windows Python package can fail inside analyzeVec3() when
    Simbody calls the bundled oneMKL LAPACK routine. Position-level frame
    evaluation remains valid, so this fallback uses the exact Moco state
    trajectory, differentiates the IMU frame position, and computes the
    frame-relative angular velocity from adjacent rotations. It is retained
    as a transparent compatibility path rather than a statistical generator.
    """

    states = solution.exportToStatesTable()
    time_column = states.getIndependentColumn()
    times = [float(vector_at(time_column, index)) for index in range(vector_length(time_column))]
    if len(times) < 3:
        raise RuntimeError("At least three Moco state samples are required for numerical IMU export")

    frame = model.getComponent(frame_path)
    state = model.initSystem()
    positions: list[tuple[float, float, float]] = []
    rotations: list[tuple[tuple[float, float, float], ...]] = []
    for index, time in enumerate(times):
        row = states.getRowAtIndex(index)
        state.setTime(time)
        model.setStateVariableValues(
            state,
            osim.Vector([float(row[column]) for column in range(row.size())]),
        )
        model.realizePosition(state)
        transform = frame.getTransformInGround(state)
        position = transform.p()
        rotation = transform.R()
        positions.append(tuple(vec3_component(position, axis) for axis in range(3)))
        rotations.append(
            tuple(
                tuple(float(rotation.get(row_index, column)) for column in range(3))
                for row_index in range(3)
            )
        )

    gravity = (0.0, -9.81, 0.0)
    accelerations: list[tuple[float, float, float]] = []
    gyros: list[tuple[float, float, float]] = []
    for index, time in enumerate(times):
        if index == 0:
            left_index, middle_index, right_index = 0, 1, 2
        elif index == len(times) - 1:
            left_index, middle_index, right_index = len(times) - 3, len(times) - 2, len(times) - 1
        else:
            left_index, middle_index, right_index = index - 1, index, index + 1
        acceleration_ground = second_derivative(
            times[left_index],
            times[middle_index],
            times[right_index],
            positions[left_index],
            positions[middle_index],
            positions[right_index],
        )
        specific_force_ground = tuple(
            acceleration_ground[axis] - gravity[axis] for axis in range(3)
        )
        frame_rotation = rotations[index]
        accelerations.append(matrix_vector_product(matrix_transpose(frame_rotation), specific_force_ground))

        if index == 0:
            from_index, to_index = 0, 1
        elif index == len(times) - 1:
            from_index, to_index = len(times) - 2, len(times) - 1
        else:
            from_index, to_index = index - 1, index + 1
        relative_rotation = matrix_product(
            rotations[to_index],
            matrix_transpose(rotations[from_index]),
        )
        time_delta = times[to_index] - times[from_index]
        angular_velocity_ground = tuple(value / time_delta for value in rotation_log(relative_rotation))
        gyros.append(matrix_vector_product(matrix_transpose(frame_rotation), angular_velocity_ground))

    return times, accelerations, gyros


def analyse_imu_signals(
    osim: Any,
    model: Any,
    solution: Any,
    frame_path: str,
) -> tuple[list[float], list[tuple[float, float, float]], list[tuple[float, float, float]]]:
    states = solution.exportToStatesTable()
    controls = solution.exportToControlsTable()

    acceleration_paths = osim.StdVectorString()
    acceleration_paths.append(".*accelerometer_signal")
    gyro_paths = osim.StdVectorString()
    gyro_paths.append(".*gyroscope_signal")
    try:
        acceleration_table = osim.analyzeVec3(model, states, controls, acceleration_paths)
        gyro_table = osim.analyzeVec3(model, states, controls, gyro_paths)
        times, accelerations = extract_single_signal(acceleration_table, frame_path)
        gyro_times, gyros = extract_single_signal(gyro_table, frame_path)
        if times != gyro_times:
            raise RuntimeError("OpenSim returned different time grids for acceleration and gyroscope")
        return times, accelerations, gyros
    except RuntimeError as error:
        print(
            "Warning: OpenSim analyzeVec3() failed; using OpenSim frame-kinematics fallback: "
            f"{error}",
            file=sys.stderr,
        )
        return numerical_imu_from_moco_poses(osim, model, solution, frame_path)


def interpolate(
    times: list[float],
    values: list[tuple[float, float, float]],
    target: float,
) -> tuple[float, float, float]:
    if target <= times[0]:
        return values[0]
    if target >= times[-1]:
        return values[-1]
    for index in range(1, len(times)):
        if target <= times[index]:
            left_time, right_time = times[index - 1], times[index]
            weight = (target - left_time) / max(right_time - left_time, 1e-12)
            left, right = values[index - 1], values[index]
            return tuple(
                left[axis] + (right[axis] - left[axis]) * weight
                for axis in range(3)
            )  # type: ignore[return-value]
    return values[-1]


def resample_cycle(
    times: list[float],
    accelerations: list[tuple[float, float, float]],
    gyros: list[tuple[float, float, float]],
    rate: int,
    duration: float,
) -> list[dict[str, float]]:
    sample_count = max(2, int(round(duration * rate)) + 1)
    rows = []
    for index in range(sample_count):
        target = min(index / rate, duration)
        acceleration = interpolate(times, accelerations, target)
        gyro = interpolate(times, gyros, target)
        rows.append(
            {
                "timestamp_seconds": round(target, 6),
                "acc_x": acceleration[0],
                "acc_y": acceleration[1],
                "acc_z": acceleration[2],
                "gyro_x": gyro[0],
                "gyro_y": gyro[1],
                "gyro_z": gyro[2],
            }
        )
    return rows


def write_cycle(path: Path, rows: list[dict[str, float]], subject_id: str, rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    output = []
    for row in rows:
        output.append(
            {
                "timestamp_seconds": f"{row['timestamp_seconds']:.6f}",
                "subject_id": subject_id,
                "sensor_position": SENSOR_POSITION,
                "sample_rate_hz": rate,
                "data_source": "SYNTHETIC",
                "generation_model": CLEAN_MODEL_NAME,
                "source_method": CLEAN_SOURCE_METHOD,
                **{field: f"{row[field]:.8f}" for field in NUMERIC_FIELDS},
            }
        )
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)


def matrix_product_3x3(
    left: tuple[tuple[float, float, float], ...],
    right: tuple[tuple[float, float, float], ...],
) -> tuple[tuple[float, float, float], ...]:
    return tuple(
        tuple(sum(left[row][index] * right[index][column] for index in range(3)) for column in range(3))
        for row in range(3)
    )


def rotation_matrix_from_euler(
    roll: float,
    pitch: float,
    yaw: float,
) -> tuple[tuple[float, float, float], ...]:
    """Return a Z-Y-X rotation matrix for a wearing-angle perturbation."""

    cx, sx = math.cos(roll), math.sin(roll)
    cy, sy = math.cos(pitch), math.sin(pitch)
    cz, sz = math.cos(yaw), math.sin(yaw)
    rotation_x = ((1.0, 0.0, 0.0), (0.0, cx, -sx), (0.0, sx, cx))
    rotation_y = ((cy, 0.0, sy), (0.0, 1.0, 0.0), (-sy, 0.0, cy))
    rotation_z = ((cz, -sz, 0.0), (sz, cz, 0.0), (0.0, 0.0, 1.0))
    return matrix_product_3x3(rotation_z, matrix_product_3x3(rotation_y, rotation_x))


def vector_add(left: tuple[float, float, float], right: tuple[float, float, float]) -> tuple[float, float, float]:
    return tuple(left[index] + right[index] for index in range(3))  # type: ignore[return-value]


def vector_scale(vector: tuple[float, float, float], scale: float) -> tuple[float, float, float]:
    return tuple(value * scale for value in vector)  # type: ignore[return-value]


def vector_cross(left: tuple[float, float, float], right: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def random_unit_vector(rng: random.Random) -> tuple[float, float, float]:
    values = [rng.gauss(0.0, 1.0) for _ in range(3)]
    length = math.sqrt(sum(value * value for value in values)) or 1.0
    return tuple(value / length for value in values)  # type: ignore[return-value]


def build_daily_habit(day_index: int, rng: random.Random) -> dict[str, Any]:
    """Create varied, short activity bouts instead of a fixed active day."""

    schedule_shift = rng.randint(-35, 35)
    wake_minute = 390 + schedule_shift
    bed_minute = 1320 + rng.randint(-45, 45)
    walk_bouts = [
        (wake_minute + rng.randint(55, 90), rng.randint(8, 18), "slow_walking"),
        (rng.randint(690, 810), rng.randint(15, 35), "outdoor_walking" if rng.random() < 0.6 else "walking"),
        (rng.randint(960, 1080), rng.randint(8, 22), "walking"),
    ]
    sit_to_stand_count = rng.randint(8, 18)
    event_pool = list(range(wake_minute + 45, bed_minute - 30))
    sit_to_stand_minutes = set(rng.sample(event_pool, min(sit_to_stand_count, len(event_pool))))
    turn_pool = [minute for minute in event_pool if minute not in sit_to_stand_minutes]
    turn_minutes = set(rng.sample(turn_pool, min(rng.randint(18, 42), len(turn_pool))))
    return {
        "schedule_shift_min": float(schedule_shift),
        "wake_minute": wake_minute,
        "bed_minute": bed_minute,
        "walk_bouts": walk_bouts,
        "sit_to_stand_minutes": sit_to_stand_minutes,
        "turn_minutes": turn_minutes,
        "motion_scale": max(0.72, min(1.28, rng.gauss(1.0, 0.11))),
        "cadence_scale": max(0.88, min(1.12, rng.gauss(1.0, 0.06))),
    }


def daily_activity(day_index: int, minute: int, habit: dict[str, Any] | None = None) -> str:
    """Return one activity label for a realistic one-minute activity window."""

    del day_index
    habit = habit or build_daily_habit(0, random.Random(0))
    wake_minute = int(habit["wake_minute"])
    bed_minute = int(habit["bed_minute"])
    if minute < wake_minute or minute > bed_minute:
        return "sleep"
    if minute == wake_minute:
        return "getting_out_of_bed"
    if minute == bed_minute:
        return "going_to_bed"
    if minute in habit["sit_to_stand_minutes"]:
        return "sit_to_stand"
    if minute in habit["turn_minutes"]:
        return "turning"
    for start, duration, activity in habit["walk_bouts"]:
        if start <= minute < start + duration:
            return activity
    if wake_minute < minute < wake_minute + 55:
        return "household_activity"
    if 720 <= minute < 780 or 1060 <= minute < 1100:
        return "household_activity"
    if wake_minute + 55 <= minute < wake_minute + 85:
        return "standing"
    if 900 <= minute < 930:
        return "standing"
    if minute >= bed_minute - 45:
        return "lying"
    return "sitting"


def is_walking(activity: str) -> bool:
    return activity in {"walking", "slow_walking", "fast_walking", "outdoor_walking"}


def daily_windows(cycle: list[dict[str, float]], args: argparse.Namespace) -> list[dict[str, object]]:
    """Create noisy, placement-aware one-minute sensor observations.

    The solved Moco cycle is the clean physical signal. This layer models the
    measurement process: white noise on each window, a fixed bias for each
    wearing day, a bounded random-walk drift, a small chest position offset,
    and a slowly changing 2--10 degree wearing-angle offset. Daily routine and
    motion amplitude are sampled from a seeded older-adult activity prior.
    """

    rng = random.Random(args.seed)
    start = date.fromisoformat(args.start_date)
    rows = []
    previous_activity = "sleep"
    daily_habit: dict[str, float | bool | str] | None = None
    daily_acc_bias = (0.0, 0.0, 0.0)
    daily_gyro_bias = (0.0, 0.0, 0.0)
    acc_drift = (0.0, 0.0, 0.0)
    gyro_drift = (0.0, 0.0, 0.0)
    daily_position_offset = (0.0, 0.0, 0.0)
    daily_angle_offset_deg = (0.0, 0.0, 0.0)
    angle_drift_deg = (0.0, 0.0, 0.0)

    def bounded(value: float, minimum: float, maximum: float) -> float:
        return max(minimum, min(maximum, value))

    def serialise_vector(values: tuple[float, float, float], digits: int = 5) -> str:
        return ";".join(f"{value:.{digits}f}" for value in values)

    for minute_index in range(args.days * 24 * 60):
        day_index, minute = divmod(minute_index, 24 * 60)
        if minute == 0:
            daily_habit = build_daily_habit(day_index, rng)
            # A random direction and a magnitude in the requested 2--10
            # degree range model how the chest unit is fastened each day.
            daily_angle_offset_deg = vector_scale(
                random_unit_vector(rng),
                rng.uniform(args.placement_angle_min_deg, args.placement_angle_max_deg),
            )
            angle_drift_deg = (0.0, 0.0, 0.0)
            daily_position_offset = tuple(
                rng.uniform(-args.position_offset_max_m, args.position_offset_max_m)
                for _ in range(3)
            )  # type: ignore[assignment]
            daily_acc_bias = tuple(rng.gauss(0.0, DEFAULT_ACC_BIAS_STD) for _ in range(3))  # type: ignore[assignment]
            daily_gyro_bias = tuple(rng.gauss(0.0, DEFAULT_GYRO_BIAS_STD) for _ in range(3))  # type: ignore[assignment]
            # Bias does not disappear at midnight; it relaxes slowly as a
            # wearable is refitted, while drift continues over the month.
            acc_drift = vector_scale(acc_drift, 0.85)
            gyro_drift = vector_scale(gyro_drift, 0.85)

        assert daily_habit is not None
        angle_drift_deg = tuple(
            bounded(angle_drift_deg[axis] + rng.gauss(0.0, 0.03), -0.5, 0.5)
            for axis in range(3)
        )  # type: ignore[assignment]
        acc_drift = tuple(
            bounded(acc_drift[axis] + rng.gauss(0.0, DEFAULT_ACC_DRIFT_STEP_STD), -0.08, 0.08)
            for axis in range(3)
        )  # type: ignore[assignment]
        gyro_drift = tuple(
            bounded(gyro_drift[axis] + rng.gauss(0.0, DEFAULT_GYRO_DRIFT_STEP_STD), -0.004, 0.004)
            for axis in range(3)
        )  # type: ignore[assignment]
        effective_angles_deg = tuple(
            daily_angle_offset_deg[axis] + angle_drift_deg[axis] for axis in range(3)
        )
        placement_rotation = rotation_matrix_from_euler(
            *(math.radians(value) for value in effective_angles_deg)
        )
        activity = daily_activity(day_index, minute, daily_habit)
        timestamp = datetime.combine(
            start + timedelta(days=day_index),
            datetime.min.time(),
            tzinfo=timezone.utc,
        ) + timedelta(minutes=minute)
        cycle_row = cycle[(minute_index * 7 + day_index * 13) % len(cycle)]
        active_activity = is_walking(activity) or activity in {
            "household_activity",
            "sit_to_stand",
            "getting_out_of_bed",
            "going_to_bed",
            "turning",
        }
        if active_activity:
            scale = float(daily_habit["motion_scale"]) * (1.0 + rng.gauss(0.0, 0.08))
            # The validated Moco trajectory is a squat-to-stand transfer,
            # not a gait cycle. Use it as a bounded movement template for
            # activity-conditioned observations instead of copying its large
            # numerical derivatives into every walking minute.
            activity_gain = {
                "slow_walking": 0.045,
                "walking": 0.055,
                "outdoor_walking": 0.065,
                "fast_walking": 0.075,
                "sit_to_stand": 0.14,
                "getting_out_of_bed": 0.12,
                "going_to_bed": 0.10,
                "turning": 0.035,
                "household_activity": 0.028,
            }.get(activity, 0.03)
            gain = activity_gain * scale
            base_acc = (
                cycle_row["acc_x"] * gain,
                cycle_row["acc_y"] * gain,
                9.81 + (cycle_row["acc_z"] - 9.81) * gain,
            )
            base_gyro = tuple(cycle_row[f"gyro_{axis}"] * gain for axis in "xyz")
        else:
            base_acc = (0.0, 0.0, 9.81)
            base_gyro = (0.0, 0.0, 0.0)

        # A position offset changes the centripetal component measured by a
        # rigidly attached IMU. It is small, but it makes placement variation
        # affect the actual signal rather than metadata only.
        position_acc = vector_cross(
            base_gyro,
            vector_cross(base_gyro, daily_position_offset),
        )
        measured_acc = matrix_vector_product(
            placement_rotation,
            vector_add(base_acc, position_acc),
        )
        measured_gyro = matrix_vector_product(placement_rotation, base_gyro)
        values = {
            "acc_x": measured_acc[0] + daily_acc_bias[0] + acc_drift[0] + rng.gauss(0.0, args.acc_noise),
            "acc_y": measured_acc[1] + daily_acc_bias[1] + acc_drift[1] + rng.gauss(0.0, args.acc_noise),
            "acc_z": measured_acc[2] + daily_acc_bias[2] + acc_drift[2] + rng.gauss(0.0, args.acc_noise),
            "gyro_x": measured_gyro[0] + daily_gyro_bias[0] + gyro_drift[0] + rng.gauss(0.0, args.gyro_noise),
            "gyro_y": measured_gyro[1] + daily_gyro_bias[1] + gyro_drift[1] + rng.gauss(0.0, args.gyro_noise),
            "gyro_z": measured_gyro[2] + daily_gyro_bias[2] + gyro_drift[2] + rng.gauss(0.0, args.gyro_noise),
        }
        end_timestamp = timestamp + timedelta(seconds=WINDOW_SECONDS)
        cadence_base = {
            "slow_walking": 76,
            "walking": 91,
            "fast_walking": 108,
            "outdoor_walking": 96,
        }.get(activity, 0)
        cadence = (
            max(0.0, cadence_base * float(daily_habit["cadence_scale"]) + rng.gauss(0.0, 3.0))
            if cadence_base
            else 0.0
        )
        intensity_base = {
            "sleep": 0.03,
            "lying": 0.06,
            "sitting": 0.12,
            "standing": 0.24,
            "sit_to_stand": 0.52,
            "getting_out_of_bed": 0.48,
            "going_to_bed": 0.34,
            "walking": 0.62,
            "slow_walking": 0.45,
            "fast_walking": 0.82,
            "outdoor_walking": 0.68,
            "household_activity": 0.50,
            "turning": 0.35,
        }.get(activity, 0.1)
        event_count = 1 if activity in {
            "sit_to_stand",
            "getting_out_of_bed",
            "going_to_bed",
            "turning",
        } else 0
        iso_timestamp = timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        row = {
            "timestamp": iso_timestamp,
            "day": day_index + 1,
            "subject_id": args.subject_id,
            "activity": activity,
            "activity_start": iso_timestamp,
            "activity_end": end_timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "sensor_position": SENSOR_POSITION,
            "sensor_orientation": (
                "Chest centre; Moco frame; "
                f"roll={effective_angles_deg[0]:.2f}deg; "
                f"pitch={effective_angles_deg[1]:.2f}deg; "
                f"yaw={effective_angles_deg[2]:.2f}deg"
            ),
            **{field: f"{values[field]:.8f}" for field in NUMERIC_FIELDS},
            "ax": f"{values['acc_x']:.8f}",
            "ay": f"{values['acc_y']:.8f}",
            "az": f"{values['acc_z']:.8f}",
            "gx": f"{values['gyro_x']:.8f}",
            "gy": f"{values['gyro_y']:.8f}",
            "gz": f"{values['gyro_z']:.8f}",
            "sample_rate_hz": args.sample_rate,
            "window_seconds": WINDOW_SECONDS,
            "window_minutes": 1,
            "sample_count": args.sample_rate * WINDOW_SECONDS,
            "battery_level": max(74, 96 - int(minute_index / max(args.days * 24 * 60, 1) * 22)),
            "wear_status": "WORN",
            "noise_profile": NOISE_PROFILE,
            "random_noise_acc_std_mps2": f"{args.acc_noise:.5f}",
            "random_noise_gyro_std_rads": f"{args.gyro_noise:.5f}",
            "bias_acc_x_mps2": f"{daily_acc_bias[0]:.5f}",
            "bias_acc_y_mps2": f"{daily_acc_bias[1]:.5f}",
            "bias_acc_z_mps2": f"{daily_acc_bias[2]:.5f}",
            "bias_gyro_x_rads": f"{daily_gyro_bias[0]:.5f}",
            "bias_gyro_y_rads": f"{daily_gyro_bias[1]:.5f}",
            "bias_gyro_z_rads": f"{daily_gyro_bias[2]:.5f}",
            "drift_acc_x_mps2": f"{acc_drift[0]:.5f}",
            "drift_acc_y_mps2": f"{acc_drift[1]:.5f}",
            "drift_acc_z_mps2": f"{acc_drift[2]:.5f}",
            "drift_gyro_x_rads": f"{gyro_drift[0]:.5f}",
            "drift_gyro_y_rads": f"{gyro_drift[1]:.5f}",
            "drift_gyro_z_rads": f"{gyro_drift[2]:.5f}",
            "wearing_position_offset_m": serialise_vector(daily_position_offset, 4),
            "wearing_angle_roll_deg": f"{effective_angles_deg[0]:.3f}",
            "wearing_angle_pitch_deg": f"{effective_angles_deg[1]:.3f}",
            "wearing_angle_yaw_deg": f"{effective_angles_deg[2]:.3f}",
            "daily_motion_amplitude_scale": f"{float(daily_habit['motion_scale']):.3f}",
            "daily_cadence_scale": f"{float(daily_habit['cadence_scale']):.3f}",
            "daily_schedule_shift_min": f"{float(daily_habit['schedule_shift_min']):.0f}",
            "label": activity.upper(),
            "cadence_spm": f"{cadence:.2f}",
            "step_count": int(round(cadence)) if is_walking(activity) else 0,
            "movement_intensity": f"{max(0.0, min(1.0, intensity_base + rng.gauss(0.0, 0.04))):.3f}",
            "event_count": event_count,
            "signal_quality": f"{max(0.90, min(0.99, rng.gauss(0.97, 0.012))):.3f}",
            "data_source": "SYNTHETIC",
            "generation_model": MODEL_NAME,
            "source_method": SOURCE_METHOD,
        }
        rows.append(row)
        previous_activity = activity
    return rows


def write_rows(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    args = parse_args()
    model_path = args.model.expanduser().resolve()
    if model_path.suffix.lower() != ".osim":
        raise ValueError("--model must point to an OpenSim .osim file")
    if not model_path.is_file():
        raise FileNotFoundError(f"OpenSim model not found: {model_path}")

    translation = parse_vec3(args.translation, "--translation")
    orientation = parse_vec3(args.orientation, "--orientation")
    custom_endpoints = parse_endpoints(args.endpoint)
    endpoints = {**DEFAULT_ENDPOINTS, **custom_endpoints}
    osim = load_opensim()

    model = osim.Model(str(model_path))
    if not args.preserve_model_forces:
        model.updForceSet().clearAndDestroy()
        # OpenSim's official torque-driven Moco example reinitializes the
        # model after removing the original muscles before adding actuators.
        # This also keeps the model's internal system topology valid for the
        # later analyzeVec3() IMU export.
        model.initSystem()
    add_coordinate_actuators(osim, model, args.coordinates or DEFAULT_COORDINATES)
    frame_path = add_chest_imu(osim, model, args.body, translation, orientation)
    model.finalizeConnections()
    model.initSystem()
    study = configure_moco_problem(osim, model, args.duration, args.mesh_intervals, endpoints)
    solution = study.solve()
    args.solution.parent.mkdir(parents=True, exist_ok=True)
    solution.write(str(args.solution))

    times, accelerations, gyros = analyse_imu_signals(osim, model, solution, frame_path)
    cycle = resample_cycle(times, accelerations, gyros, args.sample_rate, args.duration)
    write_cycle(args.cycle_output, cycle, args.subject_id, args.sample_rate)
    rows = daily_windows(cycle, args)
    write_rows(args.output, rows)

    end_date = date.fromisoformat(args.start_date) + timedelta(days=args.days - 1)
    print(f"Generated {len(cycle):,} direct OpenSim/Moco IMU samples")
    print(f"Generated {len(rows):,} dashboard-compatible one-minute windows")
    print(f"Date range: {args.start_date} to {end_date.isoformat()}")
    print(f"Method: {SOURCE_METHOD}; model={model_path.name}; sample_rate={args.sample_rate}Hz")
    print(f"Cycle: {args.cycle_output}")
    print(f"Monthly output: {args.output}")
    print(f"Moco solution: {args.solution}")


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        print(f"OpenSim/Moco generation failed: {error}", file=sys.stderr)
        raise SystemExit(2) from error
