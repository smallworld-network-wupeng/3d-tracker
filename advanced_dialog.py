"""Project-specific controls for the track video renderer."""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
    QTabWidget, QVBoxLayout, QWidget,
)

from app_config import movie_render_defaults, movie_render_settings
from render_options import OPTIONS, OPTIONS_BY_KEY, validate_overrides


class AdvancedRenderDialog(QDialog):
    def __init__(self, standard: dict, overrides: dict, parent=None, *, language="zh"):
        super().__init__(parent)
        self.standard = dict(standard)
        self.overrides = dict(overrides)
        self.language = language
        self.fields = {}
        self.field_pages = {}
        self.setWindowTitle(self.t("高级参数", "Advanced Parameters"))
        self.resize(800, 650)

        root = QVBoxLayout(self)
        hint = QLabel(self.t(
            "留空或选「按预设」可继续使用主界面的画质和取景预设。自定义参数随项目保存。",
            "Leave fields blank or choose Preset to keep the main window's defaults. Overrides are saved with the project.",
        ))
        hint.setObjectName("helpText")
        hint.setWordWrap(True)
        root.addWidget(hint)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        defaults = movie_render_defaults(*self._preset())
        for index, (zh, en, options) in enumerate(OPTIONS):
            scroll = QScrollArea()
            scroll.setObjectName("advancedScroll")
            scroll.setWidgetResizable(True)
            page = QWidget()
            page.setObjectName("advancedPage")
            scroll.setWidget(page)
            form = QFormLayout(page)
            form.setContentsMargins(16, 14, 16, 14)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            if index == 0:
                self._add_standard_fields(form)
            for option in options:
                default = defaults.get(option.key)
                if option.kind is bool or option.choices:
                    field = QComboBox()
                    if option.kind is bool:
                        enabled, disabled = self.t("启用", "On"), self.t("关闭", "Off")
                        field.addItem(self.t("按预设", "Preset") + f" ({enabled if default else disabled})", None)
                        field.addItem(enabled, True)
                        field.addItem(disabled, False)
                    else:
                        field.addItem(self.t("按预设", "Preset") + f" ({default})", None)
                        for choice in option.choices:
                            field.addItem(choice, choice)
                    if option.key in overrides:
                        field.setCurrentIndex(field.findData(overrides[option.key]))
                else:
                    field = QLineEdit()
                    field.setClearButtonEnabled(True)
                    if option.key in overrides:
                        field.setText(str(overrides[option.key]))
                    field.setPlaceholderText(
                        self.t("按活动名称生成", "Use the activity name")
                        if default is None else
                        self.t("预设", "Preset") + f"  {default:g}"
                    )
                label = self.t(option.zh, option.en)
                flag = (
                    "--auto-camera-range / --no-auto-camera-range"
                    if option.key == "auto_camera_range" else option.flag
                )
                self._add_parameter_row(form, label, flag, field)
                self.fields[option.key] = field
                self.field_pages[option.key] = index
            self.tabs.addTab(scroll, self.t(zh, en).replace("&", "&&"))

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Reset)
        buttons.button(QDialogButtonBox.Ok).setText(self.t("应用", "Apply"))
        buttons.button(QDialogButtonBox.Cancel).setText(self.t("取消", "Cancel"))
        buttons.button(QDialogButtonBox.Reset).setText(self.t("恢复高级默认值", "Reset Overrides"))
        buttons.button(QDialogButtonBox.Reset).clicked.connect(self._reset_overrides)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def t(self, chinese, english):
        return chinese if self.language == "zh" else english

    def _preset(self):
        return self.standard["orientation"], self.standard["quality"], self.standard["camera_height"]

    def _add_parameter_row(self, form, label, flag, field, field_layout=None):
        caption = QWidget()
        lines = QVBoxLayout(caption)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(2)
        name = QLabel(label)
        name.setBuddy(field)
        lines.addWidget(name)
        command = QLabel(flag)
        command.setObjectName("parameterFlag")
        command.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lines.addWidget(command)
        field.setAccessibleName(label)
        field.setToolTip(flag)
        form.addRow(caption, field if field_layout is None else field_layout)

    def _add_standard_fields(self, form):
        self.track = QLineEdit(self.standard["track"])
        self.name = QLineEdit(self.standard["name"])
        self.seconds = QLineEdit(self.standard["duration"])
        self.output = QLineEdit(self.standard["output"])
        self.gcj02 = QCheckBox(self.t("启用", "Enable"))
        self.gcj02.setChecked(self.standard["gcj02_to_wgs84"])
        track_row = QHBoxLayout()
        track_row.addWidget(self.track, 1)
        pick_track = QPushButton(self.t("选择文件", "Choose File"))
        pick_track.clicked.connect(self._choose_track)
        track_row.addWidget(pick_track)
        output_row = QHBoxLayout()
        output_row.addWidget(self.output, 1)
        pick_output = QPushButton(self.t("选择位置", "Choose Location"))
        pick_output.clicked.connect(self._choose_output)
        output_row.addWidget(pick_output)
        self._add_parameter_row(form, self.t("轨迹文件", "Track file"), "track", self.track, track_row)
        self._add_parameter_row(form, self.t("活动名称", "Activity name"), "--name", self.name)
        self._add_parameter_row(form, self.t("影片时长（秒）", "Movie duration (s)"), "--seconds", self.seconds)
        self._add_parameter_row(form, self.t("输出位置", "Output folder"), "-o / --output", self.output, output_row)
        self._add_parameter_row(
            form, self.t("将 GCJ-02 坐标转为 WGS-84", "Convert GCJ-02 coordinates to WGS-84"),
            "--gcj02-to-wgs84", self.gcj02,
        )

    def _choose_track(self):
        file, _ = QFileDialog.getOpenFileName(
            self, self.t("选择轨迹文件", "Choose Track File"), self.track.text(),
            self.t("轨迹文件", "Track Files") + " (*.fit *.FIT *.gpx *.GPX *.kml *.KML)",
        )
        if file:
            self.track.setText(file)
            if not self.name.text().strip():
                self.name.setText(Path(file).stem.replace("_", " "))

    def _choose_output(self):
        directory = QFileDialog.getExistingDirectory(
            self, self.t("选择输出位置", "Choose Output Folder"), self.output.text(),
        )
        if directory:
            self.output.setText(directory)

    def _reset_overrides(self):
        for field in self.fields.values():
            if isinstance(field, QComboBox):
                field.setCurrentIndex(0)
            else:
                field.clear()

    def _read_overrides(self):
        result = {}
        for key, field in self.fields.items():
            option = OPTIONS_BY_KEY[key]
            if isinstance(field, QComboBox):
                value = field.currentData()
                if value is not None:
                    result[key] = value
                continue
            value = field.text().strip()
            if not value:
                continue
            try:
                result[key] = option.kind(value)
                validate_overrides({key: result[key]})
            except (ValueError, OverflowError) as exc:
                self.tabs.setCurrentIndex(self.field_pages[key])
                field.setFocus()
                label = self.t(option.zh, option.en)
                raise ValueError(self.t(f"请检查「{label}」的值。", f"Check the value for {label}.")) from exc
        return result

    def accept(self):
        try:
            try:
                duration = float(self.seconds.text().strip())
            except ValueError:
                duration = 0
            if not math.isfinite(duration) or duration <= 0:
                self.tabs.setCurrentIndex(0)
                self.seconds.setFocus()
                raise ValueError(self.t("影片时长必须是大于 0 的数字。", "Movie duration must be a positive number."))
            overrides = self._read_overrides()
            movie_render_settings(*self._preset(), overrides)
        except ValueError as exc:
            QMessageBox.warning(self, self.t("请检查参数", "Check Parameters"), str(exc))
            return
        self.overrides = overrides
        self.standard.update(
            track=self.track.text().strip(), name=self.name.text().strip(), duration=duration,
            output=self.output.text().strip(), gcj02_to_wgs84=self.gcj02.isChecked(),
        )
        super().accept()
