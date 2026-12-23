"""Property layout, geofence zones, authorized schedules, and spatial lookup utilities."""

from __future__ import annotations

import math

from backend.schemas import ZoneDefinition

# 100m x 100m synthetic industrial/residential estate monitored by docked drone DOCK-01.
# Coordinate origin (0, 0) is bottom-left (South-West); (100, 100) is top-right (North-East).
PROPERTY_BOUNDS = {"width_m": 100.0, "height_m": 100.0}
DOCK_POSITION = (50.0, 50.0)

ZONES: dict[str, ZoneDefinition] = {
    "main_gate": ZoneDefinition(
        zone_id="main_gate",
        name="Main Gate",
        zone_type="entry",
        x_min=36.0,
        y_min=4.0,
        x_max=64.0,
        y_max=20.0,
        restricted=True,
        restricted_hours=(22, 6),
        loiter_threshold_sec=90,
        description="Primary vehicular and pedestrian entry gate with automated barrier.",
        color="#f59e0b",
    ),
    "east_road": ZoneDefinition(
        zone_id="east_road",
        name="East Road (Exterior)",
        zone_type="exterior",
        x_min=86.0,
        y_min=0.0,
        x_max=100.0,
        y_max=100.0,
        restricted=False,
        restricted_hours=(0, 0),
        loiter_threshold_sec=300,
        description="Public access road outside the property perimeter fence.",
        color="#64748b",
    ),
    "garage": ZoneDefinition(
        zone_id="garage",
        name="Garage",
        zone_type="building",
        x_min=10.0,
        y_min=26.0,
        x_max=34.0,
        y_max=48.0,
        restricted=True,
        restricted_hours=(21, 6),
        loiter_threshold_sec=120,
        description="Private fleet & equipment garage adjacent to driveway.",
        color="#38bdf8",
    ),
    "driveway": ZoneDefinition(
        zone_id="driveway",
        name="Driveway",
        zone_type="entry",
        x_min=36.0,
        y_min=20.0,
        x_max=64.0,
        y_max=48.0,
        restricted=False,
        restricted_hours=(22, 6),
        loiter_threshold_sec=150,
        description="Central paved connector from Main Gate to Garage and Loading Dock.",
        color="#818cf8",
    ),
    "drone_dock": ZoneDefinition(
        zone_id="drone_dock",
        name="Drone Dock",
        zone_type="dock",
        x_min=44.0,
        y_min=44.0,
        x_max=56.0,
        y_max=56.0,
        restricted=True,
        restricted_hours=(0, 24),
        loiter_threshold_sec=45,
        description="Autonomous FlytBase-style charging dock & landing pad.",
        color="#22c55e",
    ),
    "loading_dock": ZoneDefinition(
        zone_id="loading_dock",
        name="Loading Dock",
        zone_type="building",
        x_min=62.0,
        y_min=52.0,
        x_max=84.0,
        y_max=76.0,
        restricted=True,
        restricted_hours=(20, 6),
        loiter_threshold_sec=180,
        description="Commercial delivery bay for authorized morning/daytime shipments.",
        color="#06b6d4",
    ),
    "warehouse_yard": ZoneDefinition(
        zone_id="warehouse_yard",
        name="Warehouse Yard",
        zone_type="building",
        x_min=24.0,
        y_min=58.0,
        x_max=60.0,
        y_max=82.0,
        restricted=True,
        restricted_hours=(20, 6),
        loiter_threshold_sec=120,
        description="Main storage apron and inventory staging yard.",
        color="#a855f7",
    ),
    "fuel_shed": ZoneDefinition(
        zone_id="fuel_shed",
        name="Fuel Shed",
        zone_type="hazard_sensitive",
        x_min=66.0,
        y_min=22.0,
        x_max=84.0,
        y_max=40.0,
        restricted=True,
        restricted_hours=(0, 24),
        loiter_threshold_sec=45,
        description="Generator & flammable fuel storage — zero tolerance for smoke, heat, or loitering.",
        color="#ef4444",
    ),
    "north_fence": ZoneDefinition(
        zone_id="north_fence",
        name="North Fence",
        zone_type="perimeter",
        x_min=4.0,
        y_min=83.0,
        x_max=85.0,
        y_max=96.0,
        restricted=True,
        restricted_hours=(20, 6),
        loiter_threshold_sec=60,
        description="Northern perimeter fence buffer with motion-trigger corridor.",
        color="#f97316",
    ),
    "west_fence": ZoneDefinition(
        zone_id="west_fence",
        name="West Fence",
        zone_type="perimeter",
        x_min=2.0,
        y_min=16.0,
        x_max=15.0,
        y_max=82.0,
        restricted=True,
        restricted_hours=(20, 6),
        loiter_threshold_sec=45,
        description="Western wooded boundary — historically prone to perimeter breach attempts.",
        color="#fb7185",
    ),
    "south_lawn": ZoneDefinition(
        zone_id="south_lawn",
        name="South Lawn",
        zone_type="public",
        x_min=8.0,
        y_min=4.0,
        x_max=35.0,
        y_max=22.0,
        restricted=False,
        restricted_hours=(23, 5),
        loiter_threshold_sec=180,
        description="Open green buffer inside south perimeter wall.",
        color="#10b981",
    ),
}

# Explicit ordering so overlapping inner zones (like drone_dock) win over broader ones.
ZONE_PRIORITY = [
    "drone_dock",
    "fuel_shed",
    "main_gate",
    "garage",
    "loading_dock",
    "warehouse_yard",
    "west_fence",
    "north_fence",
    "south_lawn",
    "driveway",
    "east_road",
]

# Authorized recurring schedules used by Tier-2 contextual suppression
AUTHORIZED_SCHEDULES = {
    "security_guard_shift": {"label": "guard", "start_hour": 6, "end_hour": 22, "allowed_zones": {"north_fence", "west_fence", "main_gate", "warehouse_yard", "loading_dock", "driveway", "south_lawn"}},
    "daytime_deliveries": {"obj_class": "vehicle", "start_hour": 7, "end_hour": 18, "allowed_zones": {"main_gate", "driveway", "loading_dock", "garage"}},
}


def get_zone_for_point(x: float, y: float) -> ZoneDefinition:
    """Resolve local property coordinates (x, y) to the highest-priority enclosing geofence zone."""
    for zid in ZONE_PRIORITY:
        z = ZONES[zid]
        if z.x_min <= x <= z.x_max and z.y_min <= y <= z.y_max:
            return z
    # Fallback to nearest zone center
    best = min(
        ZONES.values(),
        key=lambda z: math.hypot(x - (z.x_min + z.x_max) / 2, y - (z.y_min + z.y_max) / 2),
    )
    return best


def get_zone_center(zone_id: str) -> tuple[float, float]:
    z = ZONES.get(zone_id) or ZONES["main_gate"]
    return ((z.x_min + z.x_max) / 2.0, (z.y_min + z.y_max) / 2.0)


def parse_hour(clock_time: str) -> int:
    """Parse HH from 'HH:MM' or 'HH:MM:SS' safely."""
    try:
        return int(clock_time.split(":")[0]) % 24
    except Exception:
        return 12


def clock_to_minutes(clock_time: str) -> int:
    """Convert 'HH:MM' or 'HH:MM:SS' to minutes from midnight."""
    parts = clock_time.split(":")
    try:
        h = int(parts[0]) % 24
        m = int(parts[1]) if len(parts) > 1 else 0
        return h * 60 + m
    except Exception:
        return 0


def is_restricted_hour(zone: ZoneDefinition, clock_time: str) -> bool:
    """Check whether clock_time falls inside the zone's restricted hour window."""
    if not zone.restricted:
        return False
    start_h, end_h = zone.restricted_hours
    if start_h == 0 and end_h == 24:
        return True
    if start_h == end_h:
        return False
    hour = parse_hour(clock_time)
    if start_h > end_h:  # wraps midnight, e.g. 22 -> 6
        return hour >= start_h or hour < end_h
    return start_h <= hour < end_h


def is_night_hour(clock_time: str) -> bool:
    hour = parse_hour(clock_time)
    return hour >= 20 or hour < 6


def serialize_property_map() -> dict:
    return {
        "bounds": PROPERTY_BOUNDS,
        "dock_position": {"x": DOCK_POSITION[0], "y": DOCK_POSITION[1]},
        "zones": [z.model_dump() for z in ZONES.values()],
        "authorized_schedules": {
            k: {**v, "allowed_zones": sorted(v["allowed_zones"])} if "allowed_zones" in v else v
            for k, v in AUTHORIZED_SCHEDULES.items()
        },
    }
