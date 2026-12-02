import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication, QDialog

from app_config import Segment, build_editor_project, read_editor_project, write_editor_project
from gui_app import AdvancedRenderDialog, MainWindow, OptionalDateTimeEdit
from render_options import OPTIONS_BY_KEY
from ui_theme import apply_desktop_theme


class ProjectInterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_open_project_button_restores_saved_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project_path = root / "saved-project.3dtrack"
            track_path = root / "activity.fit"
            track_path.touch()
            (root / "photos").mkdir()
            document = build_editor_project(
                project_path=project_path,
                track_file=track_path,
                activity_name="Saved activity",
                orientation="portrait",
                quality="720p",
                seconds=45,
                camera_height_percent=65,
                output_directory=root / "output",
                media_directory=root / "videos",
                segments=[Segment("clip.mp4", 1.5, 4.0, "2026-08-23T08:12:35")],
                photo_directory=root / "photos",
                photo_events=[{
                    "file": "summit.jpg",
                    "enabled": True,
                    "capture_time": "2026-08-23 09:00:00",
                    "duration": 5.0,
                    "framing": "fit",
                    "placement": "end",
                }],
                music_file=root / "music.mp3",
                music_start_offset_seconds=3.5,
                gcj02_to_wgs84=True,
            )
            write_editor_project(project_path, document)

            window = MainWindow()
            self.addCleanup(window.close)
            window.show()
            self.app.processEvents()

            self.assertTrue(window.open_project_button.isVisible())
            self.assertEqual(window.open_project_button.objectName(), "openProjectButton")
            with patch(
                "gui_app.QFileDialog.getOpenFileName",
                return_value=(str(project_path), "3D Track projects (*.3dtrack)"),
            ):
                window.open_project_button.click()

            self.assertEqual(window.project_path, project_path.resolve())
            self.assertEqual(window.track_edit.text(), str((root / "activity.fit").resolve()))
            self.assertTrue(window.gcj02_checkbox.isChecked())
            self.assertEqual(window.name_edit.text(), "Saved activity")
            self.assertEqual(window.orientation.value(), "portrait")
            self.assertEqual(window.quality.value(), "720p")
            self.assertIn("45", window.duration_combo.currentText())
            self.assertEqual(window.camera_height_slider.value(), 65)
            self.assertEqual(window.segments, [
                Segment("clip.mp4", 1.5, 4.0, "2026-08-23T08:12:35")
            ])
            self.assertEqual(window.photo_events[0].file, "summit.jpg")
            self.assertEqual(window.photo_events[0].placement, "end")
            self.assertEqual(window.music_start_offset.value(), 3.5)
            self.assertIn("saved-project", window.windowTitle())
            window._toggle_language()
            self.assertEqual(window.camera_height_slider.value(), 65)
            window.camera_height_slider.setValue(50)
            self.assertEqual(window._project_document(project_path)["movie"]["camera_height_percent"], 50)
            for preview in (False, True):
                with self.subTest(preview=preview):
                    config, _, _ = window._build_config(preview=preview)
                    self.assertTrue(config["render"]["auto_camera_range"])
                    self.assertEqual(config["render"]["camera_follow_scale"], 0.5)
                    self.assertEqual(config["render"]["camera_follow_min_range_m"], 500.0)
            window._clear_form()
            self.assertEqual(window.camera_height_slider.value(), 100)

    def test_advanced_parameters_round_trip_and_reach_the_renderer(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            track = root / "test.gpx"
            track.touch()
            project = root / "advanced.3dtrack"
            window = MainWindow()
            self.addCleanup(window.close)

            def fill_and_apply(dialog):
                self.assertEqual(set(dialog.fields), set(OPTIONS_BY_KEY))
                values = {
                    "output_filename": "Custom movie.mp4", "width": "1080", "height": "1920",
                    "fps": "24", "sample_seconds": "2.5", "terrain_max_level": "15",
                    "imagery_max_level": "18", "camera_follow_scale": "0.5",
                    "camera_smoothing_seconds": "600", "outro_ratio": "0.05",
                }
                dialog.track.setText(str(track))
                dialog.name.setText("Advanced activity")
                dialog.seconds.setText("30.5")
                dialog.output.setText(str(root))
                for key, value in values.items():
                    dialog.fields[key].setText(value)
                for key, value in {"no_terrain": True, "no_imagery": True, "auto_camera_range": False}.items():
                    field = dialog.fields[key]
                    field.setCurrentIndex(field.findData(value))
                dialog.accept()
                self.assertEqual(dialog.result(), QDialog.Accepted)
                return dialog.result()

            with patch.object(AdvancedRenderDialog, "exec", new=fill_and_apply):
                window.advanced_button.click()
            self.assertFalse(window.camera_height_slider.isEnabled())
            self.assertEqual(window.camera_height_value.text(), "50%")
            write_editor_project(project, window._project_document(project))
            saved = read_editor_project(project)["movie"]
            self.assertEqual(saved["seconds"], 30.5)
            self.assertEqual(saved["advanced"], window.advanced)

            window._clear_form()
            self.assertTrue(window.camera_height_slider.isEnabled())
            with patch("gui_app.QFileDialog.getOpenFileName", return_value=(str(project), "")):
                window.open_project_button.click()
            self.assertEqual(window.advanced, saved["advanced"])
            config, config_path, output = window._build_config(preview=False)
            self.assertEqual(output, root.resolve() / "Custom movie.mp4")
            self.assertEqual(config["render"]["output"], str(output))
            pipeline = Path(__file__).resolve().parents[1] / "generate_from_config.py"
            command = shlex.split(subprocess.check_output(
                [sys.executable, "-B", str(pipeline), str(config_path), "--render-only", "--dry-run"],
                text=True,
            ))
            for key, option in OPTIONS_BY_KEY.items():
                flag = "--no-auto-camera-range" if key == "auto_camera_range" else option.flag
                self.assertIn(flag, command)
            for flag, value in {
                "--fps": "24", "--sample-seconds": "2.5", "--camera-follow-scale": "0.5",
                "--camera-smoothing-seconds": "600.0", "-o": str(output),
            }.items():
                self.assertEqual(command[command.index(flag) + 1], value)

    def test_open_controls_get_light_text_in_dark_mode(self):
        old_style = self.app.styleSheet()
        old_palette = self.app.palette()
        self.addCleanup(self.app.setStyleSheet, old_style)
        self.addCleanup(self.app.setPalette, old_palette)
        picker = OptionalDateTimeEdit()
        self.addCleanup(picker.close)
        for scheme, is_dark in ((Qt.ColorScheme.Dark, True), (Qt.ColorScheme.Light, False)):
            with self.subTest(scheme=scheme):
                apply_desktop_theme(self.app, scheme)
                self.app.processEvents()
                self.assertEqual(picker.palette().color(QPalette.Text).lightness() > 128, is_dark)
                self.assertEqual(picker.palette().color(QPalette.Base).lightness() < 128, is_dark)
                weekend = picker.calendarWidget().weekdayTextFormat(Qt.Saturday).foreground().color()
                self.assertEqual(weekend.lightness() > 128, is_dark)


if __name__ == "__main__":
    unittest.main()
