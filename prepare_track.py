#!/usr/bin/env python3
"""Turn FIT, GPX, or Garmin-style timestamped KML tracks into compact Cesium JSON."""

from __future__ import annotations

import argparse
import json
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def child_text(element: ET.Element, name: str) -> Optional[str]:
    for child in element.iter():
        if local_name(child.tag) == name and child.text:
            return child.text.strip()
    return None


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _outside_china(longitude: float, latitude: float) -> bool:
    """Return whether a coordinate is outside GCJ-02's mainland coverage."""

    return not (72.004 <= longitude <= 137.8347 and 0.8293 <= latitude <= 55.8271)


def _gcj02_offset(longitude: float, latitude: float) -> tuple[float, float]:
    x = longitude - 105.0
    y = latitude - 35.0
    latitude_offset = (
        -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y
        + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
        + (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        + (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
        + (160.0 * math.sin(y / 12.0 * math.pi) + 320.0 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    )
    longitude_offset = (
        300.0 + x + 2.0 * y + 0.1 * x * x
        + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
        + (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        + (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
        + (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    )
    return longitude_offset, latitude_offset


def wgs84_to_gcj02(longitude: float, latitude: float) -> tuple[float, float]:
    """Project WGS-84 to GCJ-02, leaving coordinates outside mainland China unchanged."""

    if _outside_china(longitude, latitude):
        return longitude, latitude
    semi_major_axis = 6_378_245.0
    eccentricity_squared = 0.006693421622965943
    longitude_offset, latitude_offset = _gcj02_offset(longitude, latitude)
    latitude_radians = math.radians(latitude)
    magic = 1.0 - eccentricity_squared * math.sin(latitude_radians) ** 2
    sqrt_magic = math.sqrt(magic)
    latitude_offset = (
        latitude_offset * 180.0
        / ((semi_major_axis * (1.0 - eccentricity_squared)) / (magic * sqrt_magic) * math.pi)
    )
    longitude_offset = (
        longitude_offset * 180.0
        / (semi_major_axis / sqrt_magic * math.cos(latitude_radians) * math.pi)
    )
    return longitude + longitude_offset, latitude + latitude_offset


def convert_gcj02_to_wgs84(longitude: float, latitude: float) -> tuple[float, float]:
    """Iteratively invert GCJ-02 to WGS-84 with sub-meter coordinate precision."""

    if _outside_china(longitude, latitude):
        return longitude, latitude
    wgs_longitude, wgs_latitude = longitude, latitude
    for _ in range(10):
        projected_longitude, projected_latitude = wgs84_to_gcj02(wgs_longitude, wgs_latitude)
        longitude_error = projected_longitude - longitude
        latitude_error = projected_latitude - latitude
        wgs_longitude -= longitude_error
        wgs_latitude -= latitude_error
        if max(abs(longitude_error), abs(latitude_error)) < 1e-7:
            break
    return wgs_longitude, wgs_latitude


def haversine_m(a: list[float], b: list[float]) -> float:
    radius = 6_371_008.8
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlon, dlat = lon2 - lon1, lat2 - lat1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * radius * math.asin(min(1.0, math.sqrt(h)))


def simplify_indices(
    points: list[list[float]], tolerance_m: float, *, summit_index: int | None = None
) -> list[int]:
    """Ramer-Douglas-Peucker in a local metric projection, preserving endpoints and the summit."""
    if tolerance_m <= 0 or len(points) <= 2:
        return list(range(len(points)))
    radius = 6_371_008.8
    mean_lat = math.radians(sum(point[1] for point in points) / len(points))
    xy = [
        (math.radians(point[0]) * radius * math.cos(mean_lat), math.radians(point[1]) * radius)
        for point in points
    ]
    keep = {0, len(points) - 1}
    if summit_index is not None:
        keep.add(summit_index)
    anchors = sorted(keep)
    stack = list(zip(anchors, anchors[1:]))
    while stack:
        start, end = stack.pop()
        ax, ay = xy[start]
        bx, by = xy[end]
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        farthest, farthest_distance = None, -1.0
        for index in range(start + 1, end):
            px, py = xy[index]
            if length_sq == 0:
                distance = math.hypot(px - ax, py - ay)
            else:
                fraction = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
                distance = math.hypot(px - (ax + fraction * dx), py - (ay + fraction * dy))
            if distance > farthest_distance:
                farthest, farthest_distance = index, distance
        if farthest is not None and farthest_distance > tolerance_m:
            keep.add(farthest)
            stack.append((start, farthest))
            stack.append((farthest, end))
    return sorted(keep)


def activity_name(kml_path: Path) -> str:
    # The first Folder/name is the human-readable activity title.
    for _event, element in ET.iterparse(kml_path, events=("end",)):
        if local_name(element.tag) == "name" and element.text:
            return element.text.strip()
    return kml_path.stem


def iter_timed_points(kml_path: Path):
    for _event, element in ET.iterparse(kml_path, events=("end",)):
        if local_name(element.tag) != "Placemark":
            continue
        begin = child_text(element, "begin")
        coordinates = child_text(element, "coordinates")
        has_point = any(local_name(child.tag) == "Point" for child in element.iter())
        if begin and coordinates and has_point:
            parts = [part.strip() for part in coordinates.split(",")]
            if len(parts) >= 2:
                try:
                    lon, lat = float(parts[0]), float(parts[1])
                    altitude = float(parts[2]) if len(parts) > 2 and parts[2] else 0.0
                    yield parse_time(begin), lon, lat, altitude
                except ValueError:
                    pass
        element.clear()


def extract_summary(kml_path: Path) -> dict:
    # Garmin puts these values in the activity description; they are useful labels,
    # while computed geometry below remains the source of truth for animation.
    head = kml_path.read_text(encoding="utf-8", errors="replace")[:120_000]
    values = {}
    patterns = {
        "reported_distance_km": r"Distance:&lt;/td&gt;&lt;td&gt;\s*([0-9.]+)\s*Kilometers",
        "reported_duration": r"Time\s*:&lt;/td&gt;&lt;td&gt;\s*([0-9:]+)",
        "reported_gain_m": r"Elevation Gain\s*:&lt;/td&gt;&lt;td&gt;\s*([0-9.]+)\s*Meters",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, head)
        if match:
            value = match.group(1)
            values[key] = float(value) if key != "reported_duration" else value
    return values


def read_gpx(gpx_path: Path) -> tuple[list[dict], list[dict], str]:
    """Read timed samples and map labels in a single pass through the GPX."""
    points = []
    waypoints = {}
    names: dict[str, str] = {}
    ancestors: list[ET.Element] = []
    point_tags = {"wpt", "trkpt", "rtept"}
    for event, element in ET.iterparse(gpx_path, events=("start", "end")):
        if event == "start":
            ancestors.append(element)
            continue
        ancestors.pop()
        tag = local_name(element.tag)
        if tag in point_tags:
            coordinates = gpx_coordinates(element)
            if coordinates is not None:
                longitude, latitude = coordinates
                # Read point text before sampling, and independently of its timestamp.
                label = next((
                    value for field in ("name", "cmt", "desc")
                    if (value := " ".join(element.findtext(f"{{*}}{field}", "").split()))
                ), "")
                if label:
                    waypoints[longitude, latitude, label] = {"lon": longitude, "lat": latitude, "label": label}
                if tag != "wpt":
                    point = gpx_track_point(element, longitude, latitude)
                    if point is not None:
                        points.append(point)
        elif tag == "name" and element.text and len(ancestors) == 2:
            parent = local_name(ancestors[-1].tag)
            if parent in {"trk", "rte", "metadata"} and parent not in names:
                names[parent] = element.text.strip()
        # Keep a point's fields until its closing tag, including sensor extensions.
        if ancestors and not any(local_name(parent.tag) in point_tags for parent in ancestors):
            ancestors[-1].remove(element)
    name = names.get("trk") or names.get("rte") or names.get("metadata") or gpx_path.stem
    return points, list(waypoints.values()), name


def gpx_coordinates(element: ET.Element) -> tuple[float, float] | None:
    try:
        latitude = float(element.attrib["lat"])
        longitude = float(element.attrib["lon"])
    except (KeyError, ValueError):
        return None
    if -180 <= longitude <= 180 and -90 <= latitude <= 90:
        return longitude, latitude
    return None


def gpx_track_point(element: ET.Element, longitude: float, latitude: float) -> dict | None:
    time_text = child_text(element, "time")
    if not time_text:
        return None
    try:
        timestamp = parse_time(time_text)
        elevation_text = child_text(element, "ele")
        altitude = float(elevation_text) if elevation_text is not None else 0.0
    except ValueError:
        return None
    if not math.isfinite(altitude):
        return None

    heart_rate = child_text(element, "hr")
    speed = child_text(element, "speed")
    try:
        parsed_heart_rate = int(float(heart_rate)) if heart_rate is not None else None
    except (OverflowError, ValueError):
        parsed_heart_rate = None
    try:
        parsed_speed = float(speed) if speed is not None else None
        if parsed_speed is not None and not math.isfinite(parsed_speed):
            parsed_speed = None
    except ValueError:
        parsed_speed = None
    return {
        "timestamp": timestamp,
        "lon": longitude,
        "lat": latitude,
        "altitude": altitude,
        "heart_rate": parsed_heart_rate,
        "speed": parsed_speed,
    }


def prepare_gpx(
    gpx_path: Path,
    output_path: Path | None,
    sample_seconds: float = 5.0,
    simplify_meters: float = 2.0,
    name_override: Optional[str] = None,
    gcj02_to_wgs84: bool = False,
) -> dict:
    raw, waypoints, name = read_gpx(gpx_path)
    if len(raw) < 2:
        raise ValueError("GPX 中没有找到至少两个带时间的轨迹点")
    if gcj02_to_wgs84:
        for record in raw:
            record["lon"], record["lat"] = convert_gcj02_to_wgs84(record["lon"], record["lat"])
        for waypoint in waypoints:
            waypoint["lon"], waypoint["lat"] = convert_gcj02_to_wgs84(waypoint["lon"], waypoint["lat"])
    raw.sort(key=lambda item: item["timestamp"])
    start = raw[0]["timestamp"]
    highest_record = max(raw, key=lambda record: record["altitude"])

    sampled = [raw[0]]
    last_time = start
    for record in raw[1:-1]:
        if (record["timestamp"] - last_time).total_seconds() >= sample_seconds:
            sampled.append(record)
            last_time = record["timestamp"]
        elif record is highest_record:
            sampled.append(record)
    sampled.append(raw[-1])

    sampled_points = []
    metrics = []
    cumulative = 0.0
    previous = None
    previous_time = None
    for record in sampled:
        current = [record["lon"], record["lat"], record["altitude"]]
        segment_distance = haversine_m(previous, current) if previous is not None else 0.0
        cumulative += segment_distance
        elapsed = (record["timestamp"] - start).total_seconds()
        speed = record["speed"]
        if speed is None and previous_time is not None:
            segment_seconds = (record["timestamp"] - previous_time).total_seconds()
            speed = segment_distance / segment_seconds if segment_seconds > 0 else None
        sampled_points.append([
            round(record["lon"], 7),
            round(record["lat"], 7),
            round(record["altitude"], 1),
            round(elapsed, 3),
            round(cumulative, 1),
        ])
        metrics.append([
            round(elapsed, 3),
            record["heart_rate"],
            round(speed, 3) if speed is not None else None,
        ])
        previous = current
        previous_time = record["timestamp"]

    summit_index = sampled.index(highest_record)
    retained = simplify_indices(sampled_points, simplify_meters, summit_index=summit_index)
    points = [sampled_points[index] for index in retained]
    lons = [record["lon"] for record in raw]
    lats = [record["lat"] for record in raw]
    alts = [record["altitude"] for record in raw]
    highest_point = sampled_points[summit_index][:4]
    heart_rates = [record["heart_rate"] for record in raw if record["heart_rate"] is not None]
    elevation_gain = sum(max(0.0, current - previous) for previous, current in zip(alts, alts[1:]))
    duration = (raw[-1]["timestamp"] - start).total_seconds()
    metadata = {
        "name": name_override or name,
        "source": gpx_path.name,
        "start": raw[0]["timestamp"].isoformat(),
        "end": raw[-1]["timestamp"].isoformat(),
        "duration_seconds": round(duration, 3),
        "distance_m": round(cumulative, 1),
        "min_altitude_m": round(min(alts), 1),
        "max_altitude_m": round(max(alts), 1),
        "raw_point_count": len(raw),
        "point_count": len(points),
        "sampled_point_count": len(sampled_points),
        "metric_point_count": len(metrics),
        "sample_seconds": sample_seconds,
        "simplify_meters": simplify_meters,
        "gcj02_to_wgs84": gcj02_to_wgs84,
        "center": [round((min(lons) + max(lons)) / 2, 7), round((min(lats) + max(lats)) / 2, 7)],
        "bounds": [round(min(lons), 7), round(min(lats), 7), round(max(lons), 7), round(max(lats), 7)],
        "reported_distance_km": round(cumulative / 1000, 3),
        "reported_duration": format_duration(duration),
        "reported_duration_seconds": duration,
        "reported_gain_m": round(elevation_gain, 1),
        "avg_heart_rate": round(sum(heart_rates) / len(heart_rates)) if heart_rates else None,
        "max_heart_rate": max(heart_rates) if heart_rates else None,
    }
    payload = {
        "metadata": metadata,
        "points": points,
        "metrics": metrics,
        "waypoints": waypoints,
        "highest_point": highest_point,
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return metadata


def prepare_kml(
    kml_path: Path,
    output_path: Path | None,
    sample_seconds: float = 5.0,
    simplify_meters: float = 2.0,
    name_override: Optional[str] = None,
    gcj02_to_wgs84: bool = False,
) -> dict:
    raw = list(iter_timed_points(kml_path))
    if len(raw) < 2:
        raise ValueError("KML 中没有找到至少两个带 TimeSpan 的 Point 轨迹点")
    if gcj02_to_wgs84:
        raw = [
            (timestamp, *convert_gcj02_to_wgs84(longitude, latitude), altitude)
            for timestamp, longitude, latitude, altitude in raw
        ]
    raw.sort(key=lambda item: item[0])
    start = raw[0][0]
    highest_record = max(raw, key=lambda point: point[3])

    sampled = [raw[0]]
    last_time = raw[0][0]
    for point in raw[1:-1]:
        if (point[0] - last_time).total_seconds() >= sample_seconds:
            sampled.append(point)
            last_time = point[0]
        elif point is highest_record:
            sampled.append(point)
    sampled.append(raw[-1])

    sampled_points = []
    cumulative = 0.0
    previous = None
    for timestamp, lon, lat, altitude in sampled:
        current = [lon, lat, altitude]
        if previous is not None:
            cumulative += haversine_m(previous, current)
        elapsed = (timestamp - start).total_seconds()
        sampled_points.append([round(lon, 7), round(lat, 7), round(altitude, 1), round(elapsed, 3), round(cumulative, 1)])
        previous = current

    summit_index = sampled.index(highest_record)
    retained = simplify_indices(sampled_points, simplify_meters, summit_index=summit_index)
    points = [sampled_points[index] for index in retained]

    lons = [point[1] for point in raw]
    lats = [point[2] for point in raw]
    alts = [point[3] for point in raw]
    highest_point = sampled_points[summit_index][:4]
    metadata = {
        "name": name_override or activity_name(kml_path),
        "source": kml_path.name,
        "start": raw[0][0].isoformat(),
        "end": raw[-1][0].isoformat(),
        "duration_seconds": round((raw[-1][0] - start).total_seconds(), 3),
        "distance_m": round(cumulative, 1),
        "min_altitude_m": round(min(alts), 1),
        "max_altitude_m": round(max(alts), 1),
        "raw_point_count": len(raw),
        "point_count": len(points),
        "sampled_point_count": len(sampled_points),
        "sample_seconds": sample_seconds,
        "simplify_meters": simplify_meters,
        "gcj02_to_wgs84": gcj02_to_wgs84,
        "center": [round((min(lons) + max(lons)) / 2, 7), round((min(lats) + max(lats)) / 2, 7)],
        "bounds": [round(min(lons), 7), round(min(lats), 7), round(max(lons), 7), round(max(lats), 7)],
        **extract_summary(kml_path),
    }
    payload = {"metadata": metadata, "points": points, "highest_point": highest_point}
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return metadata


def format_duration(seconds: float) -> str:
    value = max(0, round(seconds))
    hours, remainder = divmod(value, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}"


def fit_values(message) -> dict:
    return {field.name: field.value for field in message.fields}


def prepare_fit(
    fit_path: Path,
    output_path: Path | None,
    sample_seconds: float = 5.0,
    simplify_meters: float = 2.0,
    name_override: Optional[str] = None,
    gcj02_to_wgs84: bool = False,
) -> dict:
    try:
        import fitdecode
    except ImportError as exc:
        raise RuntimeError("解析 FIT 需要 fitdecode，请先运行: python3 -m pip install fitdecode") from exc

    raw = []
    session = {}
    with fitdecode.FitReader(fit_path, check_crc=fitdecode.CrcCheck.WARN) as reader:
        for frame in reader:
            if not isinstance(frame, fitdecode.FitDataMessage):
                continue
            values = fit_values(frame)
            if frame.name == "session":
                session = values
                continue
            if frame.name != "record":
                continue
            timestamp = values.get("timestamp")
            latitude = values.get("position_lat")
            longitude = values.get("position_long")
            altitude = values.get("enhanced_altitude", values.get("altitude"))
            if timestamp is None or latitude is None or longitude is None or altitude is None:
                continue
            raw.append({
                "timestamp": timestamp,
                "lon": float(longitude) * 180.0 / 2**31,
                "lat": float(latitude) * 180.0 / 2**31,
                "altitude": float(altitude),
                "distance": values.get("distance"),
                "heart_rate": values.get("heart_rate"),
                "speed": values.get("enhanced_speed", values.get("speed")),
            })
    if len(raw) < 2:
        raise ValueError("FIT 中没有找到至少两个带 GPS、时间和海拔的 record")
    if gcj02_to_wgs84:
        for record in raw:
            record["lon"], record["lat"] = convert_gcj02_to_wgs84(record["lon"], record["lat"])
    raw.sort(key=lambda item: item["timestamp"])
    start = raw[0]["timestamp"]
    highest_record = max(raw, key=lambda record: record["altitude"])

    sampled = [raw[0]]
    last_time = start
    for record in raw[1:-1]:
        if (record["timestamp"] - last_time).total_seconds() >= sample_seconds:
            sampled.append(record)
            last_time = record["timestamp"]
        elif record is highest_record:
            sampled.append(record)
    sampled.append(raw[-1])

    sampled_points = []
    metrics = []
    cumulative = 0.0
    previous = None
    last_device_distance = None
    for record in sampled:
        current = [record["lon"], record["lat"], record["altitude"]]
        device_distance = record["distance"]
        if device_distance is not None and (last_device_distance is None or float(device_distance) >= last_device_distance):
            cumulative = float(device_distance)
            last_device_distance = cumulative
        elif previous is not None:
            cumulative += haversine_m(previous, current)
        elapsed = (record["timestamp"] - start).total_seconds()
        sampled_points.append([
            round(record["lon"], 7),
            round(record["lat"], 7),
            round(record["altitude"], 1),
            round(elapsed, 3),
            round(cumulative, 1),
        ])
        metrics.append([
            round(elapsed, 3),
            int(record["heart_rate"]) if record["heart_rate"] is not None else None,
            round(float(record["speed"]), 3) if record["speed"] is not None else None,
        ])
        previous = current

    summit_index = sampled.index(highest_record)
    retained = simplify_indices(sampled_points, simplify_meters, summit_index=summit_index)
    points = [sampled_points[index] for index in retained]
    lons = [record["lon"] for record in raw]
    lats = [record["lat"] for record in raw]
    alts = [record["altitude"] for record in raw]
    highest_point = sampled_points[summit_index][:4]
    local_zone = ZoneInfo("Asia/Shanghai")
    start_local = raw[0]["timestamp"].astimezone(local_zone)
    end_local = raw[-1]["timestamp"].astimezone(local_zone)
    session_distance = session.get("total_distance")
    session_duration = session.get("total_timer_time")
    if session_duration is None:
        session_duration = session.get("total_elapsed_time")
    reported_duration_seconds = (
        float(session_duration) if session_duration is not None else (raw[-1]["timestamp"] - start).total_seconds()
    )
    metadata = {
        "name": name_override or session.get("sport_profile_name") or fit_path.stem,
        "source": fit_path.name,
        "start": start_local.isoformat(),
        "end": end_local.isoformat(),
        "duration_seconds": round((raw[-1]["timestamp"] - start).total_seconds(), 3),
        "distance_m": round(float(session_distance) if session_distance is not None else cumulative, 1),
        "min_altitude_m": round(min(alts), 1),
        "max_altitude_m": round(max(alts), 1),
        "raw_point_count": len(raw),
        "point_count": len(points),
        "sampled_point_count": len(sampled_points),
        "metric_point_count": len(metrics),
        "sample_seconds": sample_seconds,
        "simplify_meters": simplify_meters,
        "gcj02_to_wgs84": gcj02_to_wgs84,
        "center": [round((min(lons) + max(lons)) / 2, 7), round((min(lats) + max(lats)) / 2, 7)],
        "bounds": [round(min(lons), 7), round(min(lats), 7), round(max(lons), 7), round(max(lats), 7)],
        "reported_distance_km": round(float(session_distance) / 1000, 3) if session_distance is not None else round(cumulative / 1000, 3),
        "reported_duration": format_duration(reported_duration_seconds),
        "reported_duration_seconds": reported_duration_seconds,
        "reported_gain_m": float(session["total_ascent"]) if session.get("total_ascent") is not None else None,
        "avg_heart_rate": session.get("avg_heart_rate"),
        "max_heart_rate": session.get("max_heart_rate"),
    }
    payload = {
        "metadata": metadata,
        "points": points,
        "metrics": metrics,
        "highest_point": highest_point,
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return metadata


def prepare(
    source_path: Path,
    output_path: Path | None,
    sample_seconds: float = 5.0,
    simplify_meters: float = 2.0,
    name_override: Optional[str] = None,
    gcj02_to_wgs84: bool = False,
) -> dict:
    if source_path.suffix.lower() == ".fit":
        return prepare_fit(source_path, output_path, sample_seconds, simplify_meters, name_override, gcj02_to_wgs84)
    if source_path.suffix.lower() == ".kml":
        return prepare_kml(source_path, output_path, sample_seconds, simplify_meters, name_override, gcj02_to_wgs84)
    if source_path.suffix.lower() == ".gpx":
        return prepare_gpx(source_path, output_path, sample_seconds, simplify_meters, name_override, gcj02_to_wgs84)
    raise ValueError(f"不支持的轨迹格式: {source_path.suffix}；请使用 .fit、.gpx 或 .kml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("track", type=Path, help="FIT、GPX 或 KML 轨迹文件")
    parser.add_argument("-o", "--output", type=Path, default=Path("web/track.json"))
    parser.add_argument("--sample-seconds", type=float, default=5.0)
    parser.add_argument("--simplify-meters", type=float, default=2.0)
    parser.add_argument("--name", help="覆盖活动名称")
    parser.add_argument("--gcj02-to-wgs84", action="store_true", help="将中国大陆 GCJ-02 坐标纠偏为 WGS-84")
    args = parser.parse_args()
    metadata = prepare(
        args.track, args.output, args.sample_seconds, args.simplify_meters,
        args.name, args.gcj02_to_wgs84,
    )
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
