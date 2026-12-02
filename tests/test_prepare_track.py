import json
import tempfile
import unittest
from pathlib import Path

from prepare_track import convert_gcj02_to_wgs84, prepare


class PrepareTrackTests(unittest.TestCase):
    def test_gcj02_to_wgs84_correction_and_outside_china_guard(self):
        longitude, latitude = convert_gcj02_to_wgs84(116.403630, 39.910125)
        self.assertAlmostEqual(longitude, 116.397389, places=5)
        self.assertAlmostEqual(latitude, 39.908722, places=5)
        self.assertEqual(convert_gcj02_to_wgs84(-0.1276, 51.5072), (-0.1276, 51.5072))

    def test_prepare_gpx_track_with_sensor_extensions(self):
        document = """<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="test"
     xmlns="http://www.topografix.com/GPX/1/1"
     xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">
  <metadata><name>Metadata fallback</name></metadata>
  <trk>
    <name>Morning Run</name>
    <trkseg>
      <trkpt lat="31.2304000" lon="121.4737000">
        <ele>12.5</ele><time>2026-11-28T00:00:00Z</time>
        <extensions><gpxtpx:TrackPointExtension><gpxtpx:hr>120</gpxtpx:hr></gpxtpx:TrackPointExtension></extensions>
      </trkpt>
      <trkpt lat="31.2314000" lon="121.4747000">
        <ele>18.5</ele><time>2026-11-28T00:00:10Z</time>
        <extensions><speed>3.25</speed><gpxtpx:TrackPointExtension><gpxtpx:hr>140</gpxtpx:hr></gpxtpx:TrackPointExtension></extensions>
      </trkpt>
    </trkseg>
  </trk>
</gpx>
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "activity.GPX"
            output = root / "track.json"
            source.write_text(document, encoding="utf-8")

            metadata = prepare(source, output, sample_seconds=0, simplify_meters=0)
            payload = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(metadata["name"], "Morning Run")
        self.assertEqual(metadata["source"], "activity.GPX")
        self.assertEqual(metadata["duration_seconds"], 10.0)
        self.assertEqual(metadata["reported_gain_m"], 6.0)
        self.assertEqual(metadata["avg_heart_rate"], 130)
        self.assertEqual(metadata["max_heart_rate"], 140)
        self.assertEqual(payload["points"][0][:4], [121.4737, 31.2304, 12.5, 0.0])
        self.assertEqual(payload["points"][1][:4], [121.4747, 31.2314, 18.5, 10.0])
        self.assertEqual(payload["metrics"][0][1], 120)
        self.assertEqual(payload["metrics"][1][1:], [140, 3.25])
        self.assertEqual(payload["highest_point"], [121.4747, 31.2314, 18.5, 10.0])
        self.assertGreater(metadata["distance_m"], 100)

    def test_highest_point_survives_sampling_and_simplification(self):
        document = """<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">
  <trk><trkseg>
    <trkpt lat="31.20" lon="121.40"><ele>10</ele><time>2026-11-28T00:00:00Z</time></trkpt>
    <trkpt lat="31.21" lon="121.41"><ele>88.8</ele><time>2026-11-28T00:00:01Z</time></trkpt>
    <trkpt lat="31.22" lon="121.42"><ele>20</ele><time>2026-11-28T00:00:10Z</time></trkpt>
  </trkseg></trk>
</gpx>"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "summit.gpx"
            output = root / "track.json"
            source.write_text(document, encoding="utf-8")
            prepare(source, output, sample_seconds=5, simplify_meters=1_000)
            payload = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(len(payload["points"]), 3)
        self.assertEqual(payload["highest_point"], [121.41, 31.21, 88.8, 1.0])
        self.assertEqual(payload["points"][1][:4], payload["highest_point"])

    def test_prepare_gpx_route_allows_missing_elevation(self):
        document = """<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">
  <metadata><name>Fallback Route</name></metadata>
  <rte>
    <name>City Route</name>
    <rtept lat="31.20" lon="121.40"><time>2026-11-28T08:00:00+08:00</time></rtept>
    <rtept lat="31.21" lon="121.41"><time>2026-11-28T08:01:00+08:00</time></rtept>
  </rte>
</gpx>"""
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "route.gpx"
            source.write_text(document, encoding="utf-8")
            metadata = prepare(source, None, sample_seconds=0, simplify_meters=0)

        self.assertEqual(metadata["name"], "City Route")
        self.assertEqual(metadata["min_altitude_m"], 0.0)
        self.assertEqual(metadata["max_altitude_m"], 0.0)

    def test_prepare_gpx_requires_timestamped_points(self):
        document = """<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">
  <trk><trkseg>
    <trkpt lat="31.20" lon="121.40"/><trkpt lat="31.21" lon="121.41"/>
  </trkseg></trk>
</gpx>"""
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "untimed.gpx"
            source.write_text(document, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "至少两个带时间"):
                prepare(source, None)

    def test_prepare_gpx_preserves_named_points_independently_of_sampling(self):
        document = """<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">
  <wpt lat="31.20" lon="121.40"><name> 起点 &amp; 签到 </name><desc>Long description</desc></wpt>
  <wpt lat="31.21" lon="121.41"><cmt>补给站</cmt></wpt>
  <wpt lat="91" lon="121.42"><name>Invalid coordinate</name></wpt>
  <wpt lat="31.22" lon="121.42"><name> </name></wpt>
  <rte><rtept lat="31.23" lon="121.43"><desc>观景台</desc></rtept></rte>
  <trk><trkseg>
    <trkpt lat="31.20" lon="121.40"><time>2026-11-28T00:00:00Z</time><name>起点 &amp; 签到</name></trkpt>
    <trkpt lat="31.24" lon="121.44"><time>2026-11-28T00:00:01Z</time><name>山顶</name></trkpt>
    <trkpt lat="31.25" lon="121.45"><time>2026-11-28T00:00:10Z</time></trkpt>
  </trkseg></trk>
</gpx>"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "labels.gpx"
            output = root / "track.json"
            source.write_text(document, encoding="utf-8")
            metadata = prepare(source, output)
            payload = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(metadata["raw_point_count"], 3)
        self.assertEqual(metadata["point_count"], 2)
        self.assertEqual(payload["waypoints"], [
            {"lon": 121.40, "lat": 31.20, "label": "起点 & 签到"},
            {"lon": 121.41, "lat": 31.21, "label": "补给站"},
            {"lon": 121.43, "lat": 31.23, "label": "观景台"},
            {"lon": 121.44, "lat": 31.24, "label": "山顶"},
        ])

    def test_prepare_gpx_corrects_track_points_and_waypoints(self):
        document = """<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">
  <wpt lat="39.910125" lon="116.403630"><name>天安门</name></wpt>
  <trk><trkseg>
    <trkpt lat="39.910125" lon="116.403630"><time>2026-11-28T00:00:00Z</time></trkpt>
    <trkpt lat="39.911125" lon="116.404630"><time>2026-11-28T00:00:10Z</time></trkpt>
  </trkseg></trk>
</gpx>"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "gcj-track.gpx"
            output = root / "track.json"
            source.write_text(document, encoding="utf-8")
            metadata = prepare(
                source, output, sample_seconds=0, simplify_meters=0,
                gcj02_to_wgs84=True,
            )
            payload = json.loads(output.read_text(encoding="utf-8"))

        self.assertTrue(metadata["gcj02_to_wgs84"])
        self.assertAlmostEqual(payload["points"][0][0], 116.397389, places=5)
        self.assertAlmostEqual(payload["points"][0][1], 39.908722, places=5)
        self.assertAlmostEqual(payload["waypoints"][0]["lon"], 116.397389, places=5)
        self.assertAlmostEqual(payload["waypoints"][0]["lat"], 39.908722, places=5)


if __name__ == "__main__":
    unittest.main()
