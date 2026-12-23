"""Simulated docked-drone missions with realistic telemetry, detections, and ground truth.

Every mission is designed to mirror real FlytBase autonomous dock operations:
  1. daily_perimeter_24h — Full 24h cycle including the blue Ford F150 returning twice,
     authorized guard patrol, tree shadow noise, exterior road traffic, stray animal,
     midnight main-gate loitering escalation, and low-battery return-to-dock.
  2. emergency_drill — Tailgating at Main Gate, coordinated multi-actor West Fence breach,
     Fuel Shed smoke-to-fire escalation, and high-wind flight advisory.
  3. weather_stress — Dense fog & low-light night patrol with ambiguous shadow/glare traps,
     temporally confirmed perimeter vehicle, and thermal-fusion hidden intruder.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.schemas import (
    Detection,
    FrameInput,
    ObjectClass,
    Telemetry,
    WeatherCondition,
)


@dataclass
class MissionSpec:
    mission_id: str
    name: str
    description: str
    date_label: str
    focus_tags: list[str]
    frames: list[FrameInput]
    # Frame-level binary ground truth for genuine benchmark evaluation:
    # True = frame genuinely warrants an active security/safety/contextual/telemetry alert.
    alert_ground_truth: dict[str, bool] = field(default_factory=dict)
    # Expected repeat-visitor entity labels (for Re-ID evaluation)
    expected_repeat_labels: list[str] = field(default_factory=list)


def _tel(
    timestamp: str,
    epoch_sec: int,
    clock_time: str,
    x: float,
    y: float,
    alt: float = 28.0,
    heading: float = 180.0,
    battery: float = 95.0,
    speed: float = 4.2,
    wind: float = 2.5,
    gps_hdop: float = 0.8,
    lux: float = 6500.0,
    visibility: float = 0.98,
    weather: WeatherCondition = WeatherCondition.CLEAR,
    sensor_mode: str = "rgb",
    dock_status: str = "airborne",
    gate_open: bool = False,
    zone_focus: str | None = None,
) -> Telemetry:
    # Convert local meters into realistic Pune/FlytBase-style GPS coordinates
    lat = round(18.5200 + (y / 111320.0), 6)
    lon = round(73.8560 + (x / 105400.0), 6)
    return Telemetry(
        timestamp=timestamp,
        epoch_sec=epoch_sec,
        clock_time=clock_time,
        drone_id="DOCK-01-DRONE",
        lat=lat,
        lon=lon,
        pos_x=x,
        pos_y=y,
        altitude_m=alt,
        heading_deg=heading,
        gimbal_pitch_deg=-42.0 if dock_status == "airborne" else -15.0,
        speed_mps=speed,
        battery_pct=battery,
        wind_mps=wind,
        gps_hdop=gps_hdop,
        lux=lux,
        visibility=visibility,
        weather=weather,
        sensor_mode=sensor_mode,  # type: ignore[arg-type]
        dock_status=dock_status,  # type: ignore[arg-type]
        gate_open=gate_open,
        zone_focus=zone_focus,
    )


def _build_daily_perimeter_24h() -> MissionSpec:
    mid = "daily_perimeter_24h"
    frames: list[FrameInput] = []
    gt: dict[str, bool] = {}

    def add(idx: int, clock: str, epoch: int, caption: str, tel: Telemetry, dets: list[Detection], should_alert: bool):
        fid = f"F-{idx:03d}"
        frames.append(
            FrameInput(
                frame_id=fid,
                frame_index=idx,
                mission_id=mid,
                raw_caption=caption,
                telemetry=tel,
                detections=dets,
            )
        )
        gt[fid] = should_alert

    # 1–2: Morning launch & clear patrol
    add(1, "06:15", 0, "Drone docked on charging pad at sunrise, perimeter clear.",
        _tel("2026-12-23T06:15:00", 0, "06:15", 50, 50, alt=0, speed=0, battery=100, lux=1800, dock_status="docked", zone_focus="drone_dock"),
        [], False)
    add(2, "06:20", 300, "Drone launched and sweeping South Lawn; clear visibility, no objects.",
        _tel("2026-12-23T06:20:00", 300, "06:20", 24, 16, alt=30, heading=210, battery=98, lux=2600, zone_focus="south_lawn"),
        [], False)
    add(3, "06:35", 1200, "North Fence inspection complete; fence integrity nominal.",
        _tel("2026-12-23T06:35:00", 1200, "06:35", 42, 86, alt=32, heading=90, battery=94, lux=4200, zone_focus="north_fence"),
        [], False)

    # 4–6: First visit of Blue Ford F150 (authorized morning entry)
    add(4, "08:12", 7020, "Blue Ford F150 entering Main Gate; automated barrier open.",
        _tel("2026-12-23T08:12:00", 7020, "08:12", 50, 18, alt=26, heading=180, battery=89, lux=8500, gate_open=True, zone_focus="main_gate"),
        [Detection(det_id="D-4-1", obj_class=ObjectClass.VEHICLE, label="Blue Ford F150", color="blue", make_model="Ford F150", subtype="truck", confidence=0.94, x=50, y=13, w=8, h=5, heading_deg=0, motion_state="entering", authorized=True, plate_hint="MH12-FB-402", appearance_tag="blue_ford_f150_402")],
        False)
    add(5, "08:14", 7140, "Blue Ford F150 moving up central Driveway toward Garage.",
        _tel("2026-12-23T08:14:00", 7140, "08:14", 46, 32, alt=26, heading=195, battery=88, lux=8800, zone_focus="driveway"),
        [Detection(det_id="D-5-1", obj_class=ObjectClass.VEHICLE, label="Blue Ford F150", color="blue", make_model="Ford F150", subtype="truck", confidence=0.95, x=46, y=31, w=8, h=5, heading_deg=330, motion_state="moving", authorized=True, plate_hint="MH12-FB-402", appearance_tag="blue_ford_f150_402")],
        False)
    add(6, "08:18", 7380, "Blue Ford F150 paused outside Garage bay for morning drop-off.",
        _tel("2026-12-23T08:18:00", 7380, "08:18", 28, 38, alt=25, heading=250, battery=86, lux=9200, zone_focus="garage"),
        [Detection(det_id="D-6-1", obj_class=ObjectClass.VEHICLE, label="Blue Ford F150", color="blue", make_model="Ford F150", subtype="truck", confidence=0.93, x=24, y=36, w=8, h=5, heading_deg=270, motion_state="stationary", authorized=True, plate_hint="MH12-FB-402", appearance_tag="blue_ford_f150_402")],
        False)

    # 7: Scheduled daytime security guard patrol (should be suppressed!)
    add(7, "09:30", 11700, "Security guard in high-vis vest patrolling North Fence during daytime shift.",
        _tel("2026-12-23T09:30:00", 11700, "09:30", 52, 85, alt=28, heading=0, battery=84, lux=11000, zone_focus="north_fence"),
        [Detection(det_id="D-7-1", obj_class=ObjectClass.PERSON, label="Security Guard (high-vis vest)", color="neon-yellow", subtype="guard", confidence=0.91, x=48, y=88, w=3, h=3, motion_state="moving", authorized=True, appearance_tag="guard_shift_a")],
        False)

    # 8: Shadow / bird motion noise trap (should be suppressed!)
    add(8, "10:45", 16200, "Transient tree shadow motion across Warehouse Yard apron.",
        _tel("2026-12-23T10:45:00", 16200, "10:45", 42, 68, alt=30, heading=15, battery=81, wind=6.5, lux=12500, zone_focus="warehouse_yard"),
        [Detection(det_id="D-8-1", obj_class=ObjectClass.NOISE, label="Tree shadow motion", color="dark", subtype="shadow", confidence=0.34, x=41, y=70, w=6, h=4, motion_state="moving", authorized=False)],
        False)

    # 9: Clear midday check around Fuel Shed
    add(9, "11:20", 18300, "Fuel Shed thermal check nominal; no heat anomalies.",
        _tel("2026-12-23T11:20:00", 18300, "11:20", 72, 34, alt=26, heading=130, battery=78, lux=13000, zone_focus="fuel_shed"),
        [], False)

    # 10–11: SECOND VISIT of Blue Ford F150 (>3.5h later!) -> Repeat vehicle alert!
    add(10, "12:00", 20700, "Blue Ford F150 spotted returning at Garage for a second visit today.",
        _tel("2026-12-23T12:00:00", 20700, "12:00", 26, 39, alt=25, heading=260, battery=76, lux=13500, zone_focus="garage"),
        [Detection(det_id="D-10-1", obj_class=ObjectClass.VEHICLE, label="Blue Ford F150", color="blue", make_model="Ford F150", subtype="truck", confidence=0.95, x=23, y=37, w=8, h=5, heading_deg=270, motion_state="stationary", authorized=True, plate_hint="MH12-FB-402", appearance_tag="blue_ford_f150_402")],
        True)
    add(11, "12:04", 20940, "Blue Ford F150 remains parked beside Garage door.",
        _tel("2026-12-23T12:04:00", 20940, "12:04", 27, 40, alt=24, heading=255, battery=75, lux=13400, zone_focus="garage"),
        [Detection(det_id="D-11-1", obj_class=ObjectClass.VEHICLE, label="Blue Ford F150", color="blue", make_model="Ford F150", subtype="truck", confidence=0.94, x=23, y=37, w=8, h=5, heading_deg=270, motion_state="stationary", authorized=True, plate_hint="MH12-FB-402", appearance_tag="blue_ford_f150_402")],
        False)

    # 12–13: Daytime authorized White Delivery Van at Loading Dock (benign)
    add(12, "14:15", 28800, "White Delivery Van backed into Loading Dock bay during business hours.",
        _tel("2026-12-23T14:15:00", 28800, "14:15", 70, 62, alt=27, heading=45, battery=72, lux=10200, zone_focus="loading_dock"),
        [Detection(det_id="D-12-1", obj_class=ObjectClass.VEHICLE, label="White Delivery Van", color="white", make_model="Sprinter Van", subtype="van", confidence=0.92, x=72, y=64, w=9, h=5, heading_deg=90, motion_state="stationary", authorized=True, plate_hint="MH14-DL-881", appearance_tag="white_sprinter_881")],
        False)
    add(13, "14:22", 29220, "White Delivery Van exiting Driveway toward Main Gate.",
        _tel("2026-12-23T14:22:00", 29220, "14:22", 52, 32, alt=27, heading=180, battery=70, lux=9800, gate_open=True, zone_focus="driveway"),
        [Detection(det_id="D-13-1", obj_class=ObjectClass.VEHICLE, label="White Delivery Van", color="white", make_model="Sprinter Van", subtype="van", confidence=0.91, x=52, y=28, w=9, h=5, heading_deg=180, motion_state="exiting", authorized=True, plate_hint="MH14-DL-881", appearance_tag="white_sprinter_881")],
        False)

    # 14: Scheduled recharge stop at dock
    add(14, "16:00", 35100, "Scheduled mid-afternoon recharge at Drone Dock complete.",
        _tel("2026-12-23T16:00:00", 35100, "16:00", 50, 50, alt=0, speed=0, battery=100, lux=6200, dock_status="docked", zone_focus="drone_dock"),
        [], False)

    # 15: Guard afternoon check (suppressed)
    add(15, "17:10", 39300, "Security guard checking Main Gate barrier lock on afternoon round.",
        _tel("2026-12-23T17:10:00", 39300, "17:10", 49, 19, alt=26, heading=180, battery=95, lux=3100, zone_focus="main_gate"),
        [Detection(det_id="D-15-1", obj_class=ObjectClass.PERSON, label="Security Guard (high-vis vest)", color="neon-yellow", subtype="guard", confidence=0.90, x=48, y=14, w=3, h=3, motion_state="stationary", authorized=True, appearance_tag="guard_shift_a")],
        False)

    # 16: Dusk exterior public road car (outside geofence -> suppressed!)
    add(16, "18:45", 45000, "Red Sedan driving along exterior East Road outside perimeter fence.",
        _tel("2026-12-23T18:45:00", 45000, "18:45", 80, 48, alt=30, heading=90, battery=90, lux=420, weather=WeatherCondition.DUSK, sensor_mode="low_light", zone_focus="east_road"),
        [Detection(det_id="D-16-1", obj_class=ObjectClass.VEHICLE, label="Red Sedan", color="red", make_model="Sedan", subtype="sedan", confidence=0.88, x=93, y=50, w=7, h=4, heading_deg=0, motion_state="passing", authorized=False)],
        False)

    # 17: Quiet evening perimeter sweep
    add(17, "20:05", 49800, "Evening low-light sweep of West Fence; no intrusions.",
        _tel("2026-12-23T20:05:00", 49800, "20:05", 14, 52, alt=28, heading=270, battery=84, lux=45, weather=WeatherCondition.NIGHT, sensor_mode="low_light", zone_focus="west_fence"),
        [], False)

    # 18: Stray dog at South Lawn (animal -> suppressed!)
    add(18, "21:10", 53700, "Stray dog wandering near South Lawn hedge.",
        _tel("2026-12-23T21:10:00", 53700, "21:10", 24, 15, alt=26, heading=200, battery=78, lux=28, weather=WeatherCondition.NIGHT, sensor_mode="low_light", zone_focus="south_lawn"),
        [Detection(det_id="D-18-1", obj_class=ObjectClass.ANIMAL, label="Stray Dog", color="brown", subtype="dog", confidence=0.79, x=22, y=12, w=3, h=2, motion_state="moving", authorized=False)],
        False)

    # 19: Low-confidence moth/glare near Garage lamp (suppressed!)
    add(19, "22:30", 58500, "Faint lens glare near Garage floodlight.",
        _tel("2026-12-23T22:30:00", 58500, "22:30", 28, 36, alt=26, heading=250, battery=70, lux=18, weather=WeatherCondition.NIGHT, sensor_mode="low_light", zone_focus="garage"),
        [Detection(det_id="D-19-1", obj_class=ObjectClass.NOISE, label="Floodlight glare artifact", color="white", subtype="glare", confidence=0.31, x=20, y=32, w=4, h=4, motion_state="stationary", authorized=False)],
        False)

    # 20: Quiet pre-midnight watch
    add(20, "23:40", 62700, "Pre-midnight watch over Warehouse Yard; all doors secured.",
        _tel("2026-12-23T23:40:00", 62700, "23:40", 42, 68, alt=30, heading=0, battery=54, lux=12, weather=WeatherCondition.NIGHT, sensor_mode="low_light", zone_focus="warehouse_yard"),
        [], False)

    # 21–25: MIDNIGHT MAIN GATE LOITERING ESCALATION!
    add(21, "00:00", 63900, "Unknown person in dark hoodie approaches Main Gate perimeter at midnight.",
        _tel("2026-12-24T00:00:00", 63900, "00:00", 50, 18, alt=24, heading=180, battery=42, lux=10, weather=WeatherCondition.NIGHT, sensor_mode="low_light", zone_focus="main_gate"),
        [Detection(det_id="D-21-1", obj_class=ObjectClass.PERSON, label="Person (dark hoodie)", color="black", subtype="person", confidence=0.86, x=49, y=10, w=3, h=3, motion_state="moving", authorized=False, appearance_tag="hoodie_midnight_01")],
        True)
    add(22, "00:01", 63960, "Same person in dark hoodie pacing back and forth at Main Gate.",
        _tel("2026-12-24T00:01:00", 63960, "00:01", 50, 16, alt=22, heading=185, battery=39, lux=10, weather=WeatherCondition.NIGHT, sensor_mode="low_light", zone_focus="main_gate"),
        [Detection(det_id="D-22-1", obj_class=ObjectClass.PERSON, label="Person (dark hoodie)", color="black", subtype="person", confidence=0.90, x=52, y=11, w=3, h=3, motion_state="pacing", authorized=False, appearance_tag="hoodie_midnight_01")],
        True)
    add(23, "00:02", 64020, "Person in dark hoodie still loitering beside Main Gate keypad.",
        _tel("2026-12-24T00:02:00", 64020, "00:02", 51, 15, alt=20, heading=180, battery=35, lux=10, weather=WeatherCondition.NIGHT, sensor_mode="thermal_fusion", zone_focus="main_gate"),
        [Detection(det_id="D-23-1", obj_class=ObjectClass.PERSON, label="Person (dark hoodie)", color="black", subtype="person", confidence=0.93, x=51, y=12, w=3, h=3, motion_state="pacing", authorized=False, thermal_signature="warm", appearance_tag="hoodie_midnight_01")],
        True)
    add(24, "00:04", 64140, "Person loitering at Main Gate for over 4 minutes; checking gate hinge.",
        _tel("2026-12-24T00:04:00", 64140, "00:04", 50, 15, alt=20, heading=178, battery=29, lux=10, weather=WeatherCondition.NIGHT, sensor_mode="thermal_fusion", zone_focus="main_gate"),
        [Detection(det_id="D-24-1", obj_class=ObjectClass.PERSON, label="Person (dark hoodie)", color="black", subtype="person", confidence=0.94, x=50, y=11, w=3, h=3, motion_state="pacing", authorized=False, thermal_signature="warm", appearance_tag="hoodie_midnight_01")],
        True)

    # 25: Low battery safety alert while tracking midnight intruder!
    add(25, "00:06", 64260, "Drone battery falls to 16% while holding station above Main Gate intruder.",
        _tel("2026-12-24T00:06:00", 64260, "00:06", 50, 22, alt=24, heading=180, battery=16, lux=10, weather=WeatherCondition.NIGHT, sensor_mode="thermal_fusion", dock_status="airborne", zone_focus="main_gate"),
        [Detection(det_id="D-25-1", obj_class=ObjectClass.PERSON, label="Person (dark hoodie)", color="black", subtype="person", confidence=0.92, x=50, y=11, w=3, h=3, motion_state="stationary", authorized=False, thermal_signature="warm", appearance_tag="hoodie_midnight_01")],
        True)

    # 26: Safe Return-to-Dock
    add(26, "00:09", 64440, "Autonomous Return-to-Dock complete; drone recharging, fixed gate cam holding watch.",
        _tel("2026-12-24T00:09:00", 64440, "00:09", 50, 50, alt=0, speed=0, battery=14, lux=10, weather=WeatherCondition.NIGHT, sensor_mode="low_light", dock_status="docked", zone_focus="drone_dock"),
        [], False)

    return MissionSpec(
        mission_id=mid,
        name="24h Perimeter Watch",
        description="Full day-to-midnight autonomous dock watch featuring repeat Blue Ford F150 visits, authorized guard suppression, exterior traffic & glare noise filtering, midnight Main Gate loitering, and low-battery RTD.",
        date_label="2026-12-23 → 12-24",
        focus_tags=["repeat-vehicle", "loitering", "suppression", "low-battery"],
        frames=frames,
        alert_ground_truth=gt,
        expected_repeat_labels=["Blue Ford F150"],
    )


def _build_emergency_drill() -> MissionSpec:
    mid = "emergency_drill"
    frames: list[FrameInput] = []
    gt: dict[str, bool] = {}

    def add(idx: int, clock: str, epoch: int, caption: str, tel: Telemetry, dets: list[Detection], should_alert: bool):
        fid = f"E-{idx:03d}"
        frames.append(FrameInput(frame_id=fid, frame_index=idx, mission_id=mid, raw_caption=caption, telemetry=tel, detections=dets))
        gt[fid] = should_alert

    add(1, "02:05", 0, "Night patrol launched from dock; winds light, perimeter clear.",
        _tel("2026-12-24T02:05:00", 0, "02:05", 50, 48, alt=28, battery=92, wind=4.2, lux=10, weather=WeatherCondition.NIGHT, sensor_mode="low_light", zone_focus="driveway"),
        [], False)
    add(2, "02:08", 180, "Routine scan over Loading Dock; shutters locked.",
        _tel("2026-12-24T02:08:00", 180, "02:08", 72, 62, alt=28, battery=90, wind=5.1, lux=10, weather=WeatherCondition.NIGHT, sensor_mode="low_light", zone_focus="loading_dock"),
        [], False)

    # Tailgating scenario
    add(3, "02:10", 300, "Authorized White SUV enters Main Gate; barrier opens.",
        _tel("2026-12-24T02:10:00", 300, "02:10", 50, 20, alt=24, battery=88, wind=5.4, lux=14, weather=WeatherCondition.NIGHT, sensor_mode="low_light", gate_open=True, zone_focus="main_gate"),
        [Detection(det_id="ED-3-1", obj_class=ObjectClass.VEHICLE, label="White Fleet SUV", color="white", make_model="SUV", subtype="suv", confidence=0.93, x=50, y=16, w=8, h=5, motion_state="entering", authorized=True, appearance_tag="white_fleet_suv")],
        False)
    add(4, "02:10:08", 308, "Unregistered Black Pickup closely follows authorized SUV through open Main Gate barrier!",
        _tel("2026-12-24T02:10:08", 308, "02:10:08", 50, 19, alt=22, battery=87, wind=5.6, lux=14, weather=WeatherCondition.NIGHT, sensor_mode="low_light", gate_open=True, zone_focus="main_gate"),
        [Detection(det_id="ED-4-1", obj_class=ObjectClass.VEHICLE, label="Unregistered Black Pickup", color="black", make_model="Pickup", subtype="truck", confidence=0.92, x=50, y=11, w=8, h=5, motion_state="entering", authorized=False, appearance_tag="black_pickup_unreg")],
        True)
    add(5, "02:11", 360, "Unregistered Black Pickup speeding up Driveway toward Warehouse Yard.",
        _tel("2026-12-24T02:11:00", 360, "02:11", 48, 36, alt=24, battery=85, wind=6.2, lux=12, weather=WeatherCondition.NIGHT, sensor_mode="low_light", zone_focus="driveway"),
        [Detection(det_id="ED-5-1", obj_class=ObjectClass.VEHICLE, label="Unregistered Black Pickup", color="black", make_model="Pickup", subtype="truck", confidence=0.90, x=48, y=38, w=8, h=5, motion_state="moving", authorized=False, appearance_tag="black_pickup_unreg")],
        False)

    # Multi-actor West Fence breach
    add(6, "02:14", 540, "Two unauthorized persons climb over West Fence into restricted buffer.",
        _tel("2026-12-24T02:14:00", 540, "02:14", 16, 48, alt=24, battery=81, wind=8.1, lux=9, weather=WeatherCondition.NIGHT, sensor_mode="thermal_fusion", zone_focus="west_fence"),
        [
            Detection(det_id="ED-6-1", obj_class=ObjectClass.PERSON, label="Intruder A (dark jacket)", color="dark-gray", subtype="person", confidence=0.89, x=9, y=46, w=3, h=3, motion_state="entering", authorized=False, thermal_signature="warm", appearance_tag="intruder_a"),
            Detection(det_id="ED-6-2", obj_class=ObjectClass.PERSON, label="Intruder B (backpack)", color="black", subtype="person", confidence=0.87, x=11, y=52, w=3, h=3, motion_state="entering", authorized=False, thermal_signature="warm", appearance_tag="intruder_b"),
        ],
        True)
    add(7, "02:15", 600, "Both intruders moving across West Fence margin toward Warehouse Yard.",
        _tel("2026-12-24T02:15:00", 600, "02:15", 20, 54, alt=25, battery=79, wind=9.0, lux=9, weather=WeatherCondition.NIGHT, sensor_mode="thermal_fusion", zone_focus="west_fence"),
        [
            Detection(det_id="ED-7-1", obj_class=ObjectClass.PERSON, label="Intruder A (dark jacket)", color="dark-gray", subtype="person", confidence=0.91, x=12, y=56, w=3, h=3, motion_state="moving", authorized=False, thermal_signature="warm", appearance_tag="intruder_a"),
            Detection(det_id="ED-7-2", obj_class=ObjectClass.PERSON, label="Intruder B (backpack)", color="black", subtype="person", confidence=0.88, x=13, y=60, w=3, h=3, motion_state="moving", authorized=False, thermal_signature="warm", appearance_tag="intruder_b"),
        ],
        True)

    # Smoke -> Fire safety hazard near Fuel Shed
    add(8, "02:18", 780, "Dense gray smoke plume rising beside Fuel Shed wall.",
        _tel("2026-12-24T02:18:00", 780, "02:18", 74, 34, alt=28, battery=73, wind=10.5, lux=11, weather=WeatherCondition.NIGHT, sensor_mode="thermal_fusion", zone_focus="fuel_shed"),
        [Detection(det_id="ED-8-1", obj_class=ObjectClass.HAZARD, label="Smoke Plume", color="gray", subtype="smoke", confidence=0.88, x=75, y=31, w=10, h=9, motion_state="expanding", authorized=False, thermal_signature="hot", appearance_tag="fuel_smoke_01")],
        True)
    add(9, "02:19", 840, "Smoke thickening with intense thermal hotspot and open flame at Fuel Shed!",
        _tel("2026-12-24T02:19:00", 840, "02:19", 74, 36, alt=34, battery=71, wind=11.4, lux=48, weather=WeatherCondition.NIGHT, sensor_mode="thermal_fusion", zone_focus="fuel_shed"),
        [Detection(det_id="ED-9-1", obj_class=ObjectClass.HAZARD, label="Fire / Flame Ignition", color="orange", subtype="fire", confidence=0.96, x=75, y=31, w=11, h=10, motion_state="expanding", authorized=False, thermal_signature="extreme", appearance_tag="fuel_fire_01")],
        True)

    # High wind safety advisory
    add(10, "02:21", 960, "Strong wind gust hits 14.8 m/s above Fuel Shed; drone stabilizing altitude.",
        _tel("2026-12-24T02:21:00", 960, "02:21", 70, 38, alt=32, battery=65, wind=14.8, gps_hdop=1.9, lux=45, weather=WeatherCondition.NIGHT, sensor_mode="thermal_fusion", zone_focus="fuel_shed"),
        [Detection(det_id="ED-10-1", obj_class=ObjectClass.HAZARD, label="Fire / Flame Ignition", color="orange", subtype="fire", confidence=0.95, x=75, y=31, w=12, h=11, motion_state="expanding", authorized=False, thermal_signature="extreme", appearance_tag="fuel_fire_01")],
        True)

    # Post-incident wind settles + fire suppressed info frame
    add(11, "02:28", 1380, "On-site suppression crew arriving via Driveway; glare from emergency beacons.",
        _tel("2026-12-24T02:28:00", 1380, "02:28", 56, 34, alt=36, battery=56, wind=7.4, lux=120, weather=WeatherCondition.NIGHT, sensor_mode="rgb", gate_open=True, zone_focus="driveway"),
        [Detection(det_id="ED-11-1", obj_class=ObjectClass.VEHICLE, label="Emergency Response Truck", color="red", make_model="Fire Truck", subtype="truck", confidence=0.95, x=52, y=32, w=10, h=6, motion_state="entering", authorized=True, appearance_tag="fire_truck_01")],
        False)
    add(12, "02:35", 1800, "Drone returning to safe orbit above Drone Dock; wind nominal.",
        _tel("2026-12-24T02:35:00", 1800, "02:35", 50, 50, alt=25, battery=48, wind=5.0, lux=35, weather=WeatherCondition.NIGHT, sensor_mode="low_light", dock_status="returning", zone_focus="drone_dock"),
        [], False)

    return MissionSpec(
        mission_id=mid,
        name="Emergency Response Drill",
        description="High-stress multi-incident night drill covering gate tailgating, coordinated two-person perimeter breach, Fuel Shed smoke-to-fire escalation, and high-wind flight safety advisory.",
        date_label="2026-12-24",
        focus_tags=["tailgating", "fire-safety", "multi-actor", "high-wind"],
        frames=frames,
        alert_ground_truth=gt,
        expected_repeat_labels=[],
    )


def _build_weather_stress() -> MissionSpec:
    mid = "weather_stress"
    frames: list[FrameInput] = []
    gt: dict[str, bool] = {}

    def add(idx: int, clock: str, epoch: int, caption: str, tel: Telemetry, dets: list[Detection], should_alert: bool):
        fid = f"W-{idx:03d}"
        frames.append(FrameInput(frame_id=fid, frame_index=idx, mission_id=mid, raw_caption=caption, telemetry=tel, detections=dets))
        gt[fid] = should_alert

    add(1, "04:00", 0, "Pre-dawn dense fog bank rolls across property; visibility drops to 0.30.",
        _tel("2026-12-24T04:00:00", 0, "04:00", 48, 30, alt=22, battery=91, wind=2.1, lux=8, visibility=0.30, weather=WeatherCondition.FOG, sensor_mode="low_light", zone_focus="driveway"),
        [], False)
    add(2, "04:02", 120, "Ambiguous fog swirl near Main Gate lamp; low-confidence blob.",
        _tel("2026-12-24T04:02:00", 120, "04:02", 50, 16, alt=20, battery=89, lux=8, visibility=0.28, weather=WeatherCondition.FOG, sensor_mode="low_light", zone_focus="main_gate"),
        [Detection(det_id="WS-2-1", obj_class=ObjectClass.NOISE, label="Fog reflection blob", color="gray", subtype="fog_blob", confidence=0.29, x=49, y=12, w=5, h=5, motion_state="moving")],
        False)
    add(3, "04:04", 240, "Headlight glare halo bouncing off fog along East Road exterior.",
        _tel("2026-12-24T04:04:00", 240, "04:04", 82, 48, alt=24, battery=87, lux=20, visibility=0.32, weather=WeatherCondition.FOG, sensor_mode="low_light", zone_focus="east_road"),
        [Detection(det_id="WS-3-1", obj_class=ObjectClass.NOISE, label="Headlight glare", color="white", subtype="glare", confidence=0.38, x=91, y=46, w=7, h=5, motion_state="passing")],
        False)
    add(4, "04:06", 360, "Uncertain dark shape near South Lawn (conf 0.41) — held for temporal check.",
        _tel("2026-12-24T04:06:00", 360, "04:06", 26, 16, alt=22, battery=85, lux=7, visibility=0.29, weather=WeatherCondition.FOG, sensor_mode="low_light", zone_focus="south_lawn"),
        [Detection(det_id="WS-4-1", obj_class=ObjectClass.PERSON, label="Uncertain silhouette", color="gray", subtype="person", confidence=0.41, x=23, y=14, w=3, h=3, motion_state="stationary", authorized=False)],
        False)
    add(5, "04:08", 480, "Shape resolves as stray deer moving away from South Lawn.",
        _tel("2026-12-24T04:08:00", 480, "04:08", 24, 15, alt=22, battery=83, lux=8, visibility=0.31, weather=WeatherCondition.FOG, sensor_mode="low_light", zone_focus="south_lawn"),
        [Detection(det_id="WS-5-1", obj_class=ObjectClass.ANIMAL, label="Stray Deer", color="brown", subtype="deer", confidence=0.76, x=20, y=11, w=4, h=3, motion_state="exiting")],
        False)

    # Temporally confirmed Black SUV creeping along North Fence in fog
    add(6, "04:12", 720, "Dark SUV slowly creeping along North Fence inside fog corridor.",
        _tel("2026-12-24T04:12:00", 720, "04:12", 40, 86, alt=22, battery=79, lux=8, visibility=0.28, weather=WeatherCondition.FOG, sensor_mode="low_light", zone_focus="north_fence"),
        [Detection(det_id="WS-6-1", obj_class=ObjectClass.VEHICLE, label="Black SUV", color="black", make_model="SUV", subtype="suv", confidence=0.68, x=38, y=89, w=8, h=5, motion_state="moving", authorized=False, appearance_tag="fog_black_suv")],
        True)
    add(7, "04:14", 840, "Same Black SUV confirmed on North Fence buffer moving east.",
        _tel("2026-12-24T04:14:00", 840, "04:14", 46, 86, alt=20, battery=77, lux=8, visibility=0.30, weather=WeatherCondition.FOG, sensor_mode="thermal_fusion", zone_focus="north_fence"),
        [Detection(det_id="WS-7-1", obj_class=ObjectClass.VEHICLE, label="Black SUV", color="black", make_model="SUV", subtype="suv", confidence=0.84, x=48, y=89, w=8, h=5, motion_state="moving", authorized=False, thermal_signature="warm", appearance_tag="fog_black_suv")],
        True)

    # Thermal-fusion catches hidden person behind Garage invisible to RGB
    add(8, "04:18", 1080, "Thermal fusion reveals warm human silhouette crouching behind Garage corner in fog.",
        _tel("2026-12-24T04:18:00", 1080, "04:18", 28, 36, alt=21, battery=72, lux=6, visibility=0.25, weather=WeatherCondition.FOG, sensor_mode="thermal_fusion", zone_focus="garage"),
        [Detection(det_id="WS-8-1", obj_class=ObjectClass.PERSON, label="Concealed Person (thermal)", color="black", subtype="person", confidence=0.62, x=15, y=38, w=3, h=3, motion_state="stationary", authorized=False, thermal_signature="warm", appearance_tag="garage_thermal_person")],
        True)
    add(9, "04:20", 1200, "Drone spotlight holds on Garage corner; person moves toward West Fence exit.",
        _tel("2026-12-24T04:20:00", 1200, "04:20", 22, 40, alt=22, battery=69, lux=15, visibility=0.34, weather=WeatherCondition.FOG, sensor_mode="thermal_fusion", zone_focus="west_fence"),
        [Detection(det_id="WS-9-1", obj_class=ObjectClass.PERSON, label="Concealed Person (thermal)", color="black", subtype="person", confidence=0.87, x=11, y=42, w=3, h=3, motion_state="exiting", authorized=False, thermal_signature="warm", appearance_tag="garage_thermal_person")],
        True)
    add(10, "04:25", 1500, "Fog thinning slightly; final Warehouse Yard sweep clear.",
        _tel("2026-12-24T04:25:00", 1500, "04:25", 44, 68, alt=26, battery=64, lux=18, visibility=0.52, weather=WeatherCondition.FOG, sensor_mode="low_light", zone_focus="warehouse_yard"),
        [], False)

    return MissionSpec(
        mission_id=mid,
        name="Low-Light & Fog Stress Test",
        description="Sensor degradation benchmark testing confidence gating on fog/glare noise, temporal confirmation of a creeping Black SUV, and thermal-fusion detection of a concealed person.",
        date_label="2026-12-24",
        focus_tags=["fog", "confidence-gating", "thermal-fusion", "false-positives"],
        frames=frames,
        alert_ground_truth=gt,
        expected_repeat_labels=[],
    )


def get_mission_specs() -> dict[str, MissionSpec]:
    specs = [
        _build_daily_perimeter_24h(),
        _build_emergency_drill(),
        _build_weather_stress(),
    ]
    return {s.mission_id: s for s in specs}
