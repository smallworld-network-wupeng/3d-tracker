"""Editable render parameter metadata shared by the desktop form and project model."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class RenderOption:
    key: str
    zh: str
    en: str
    kind: type = float
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[str, ...] = ()

    @property
    def flag(self) -> str:
        return "-o" if self.key == "output_filename" else "--" + self.key.replace("_", "-")


OPTIONS = (
    ("输出与轨迹", "Output & Track", (
        RenderOption("output_filename", "自定义文件名（.mp4）", "Custom filename (.mp4)", str),
        RenderOption("width", "宽度（像素）", "Width (px)", int, 2),
        RenderOption("height", "高度（像素）", "Height (px)", int, 2),
        RenderOption("fps", "帧率（帧/秒）", "Frame rate (fps)", int, 1),
        RenderOption("sample_seconds", "轨迹采样间隔（秒）", "Track sample interval (s)", float, 0),
        RenderOption("simplify_meters", "路线简化容差（米）", "Route simplification (m)", float, 0),
        RenderOption("jpeg_quality", "JPEG 截帧质量", "JPEG frame quality", int, 0, 100),
        RenderOption("crf", "H.264 CRF", "H.264 CRF", int, 0, 51),
        RenderOption("preset", "编码速度预设", "Encoding preset", str, choices=(
            "ultrafast", "superfast", "veryfast", "faster", "fast",
            "medium", "slow", "slower", "veryslow", "placebo",
        )),
    )),
    ("地形与影像", "Terrain & Imagery", (
        RenderOption("terrain_max_level", "地形最高层级", "Maximum terrain level", int, 0, 15),
        RenderOption("terrain_exaggeration", "地形高度倍率", "Terrain height scale", float, 0),
        RenderOption("no_terrain", "跳过地形瓦片下载", "Skip terrain downloads", bool),
        RenderOption("imagery_max_level", "影像最高层级", "Maximum imagery level", int, 0, 23),
        RenderOption("imagery_margin_deg", "影像边距（°）", "Imagery margin (°)", float, 0),
        RenderOption("no_imagery", "跳过影像瓦片下载", "Skip imagery downloads", bool),
    )),
    ("跟随与构图", "Follow & Framing", (
        RenderOption("auto_camera_range", "相机距离自动调整", "Automatic camera range", bool),
        RenderOption("camera_pitch_deg", "基础俯仰角（°）", "Base pitch (°)", float, -90, 90),
        RenderOption("camera_close_pitch_deg", "近景俯仰角（°）", "Close-up pitch (°)", float, -90, 90),
        RenderOption("camera_range_m", "固定跟随距离（米）", "Fixed follow range (m)", float, 1),
        RenderOption("camera_follow_scale", "跟随距离倍率", "Follow range scale", float, 0.5, 1.5),
        RenderOption("camera_follow_min_range_m", "最小跟随距离（米）", "Minimum follow range (m)", float, 1),
        RenderOption("camera_min_range_m", "最小全景距离（米）", "Minimum overview range (m)", float, 1),
        RenderOption("camera_max_range_m", "最大自动距离（米）", "Maximum automatic range (m)", float, 1),
        RenderOption("camera_fit_horizontal", "横向构图比例", "Horizontal framing fraction", float, 0.1, 0.95),
        RenderOption("camera_fit_vertical", "纵向构图比例", "Vertical framing fraction", float, 0.1, 0.95),
        RenderOption("camera_fit_padding", "取景留白倍率", "Framing padding scale", float, 0.01),
        RenderOption("camera_screen_y", "路线向下偏移比例", "Downward route offset", float, -0.5, 0.5),
        RenderOption("camera_look_ahead_m", "沿路线预看距离（米）", "Look-ahead distance (m)", float, 0),
        RenderOption("camera_target_lead", "瞄准点前移比例", "Target lead fraction", float, 0, 1),
        RenderOption("camera_smoothing_seconds", "瞄准点平滑窗口（轨迹秒）", "Target smoothing window (track seconds)", float, 0),
        RenderOption("camera_smoothing_samples", "平滑采样数", "Smoothing samples", int, 1),
        RenderOption("camera_outlier_meters", "异常点距离阈值（米）", "Outlier threshold (m)", float, 0),
        RenderOption("camera_transition_seconds", "切入跟随的时间（成片秒）", "Follow transition (movie seconds)", float, 0),
        RenderOption("orbit_start_deg", "跟随起始航向（°）", "Initial follow heading (°)"),
        RenderOption("orbit_degrees", "跟随旋转角度（°）", "Follow orbit (°)"),
    )),
    ("开场与结尾", "Intro & Outro", (
        RenderOption("intro_ratio", "开场时长占比", "Intro duration fraction", float, 0, 1),
        RenderOption("outro_ratio", "结尾时长占比", "Outro duration fraction", float, 0, 1),
        RenderOption("overview_heading_deg", "开场全景航向（°）", "Overview heading (°)"),
        RenderOption("overview_pitch_deg", "开场全景俯角（°）", "Overview pitch (°)", float, -90, 90),
        RenderOption("overview_min_range_m", "固定模式全景最小距离（米）", "Fixed-mode overview minimum (m)", float, 1),
        RenderOption("overview_range_scale", "固定模式全景范围倍率", "Fixed-mode overview range scale", float, 0.01),
        RenderOption("overview_start_scale", "开场初始距离倍率", "Opening range scale", float, 0.01),
        RenderOption("overview_end_scale", "开场结束距离倍率", "Opening end range scale", float, 0.01),
        RenderOption("overview_distance_scale", "固定模式全景附加倍率", "Fixed-mode overview distance scale", float, 0.01),
        RenderOption("final_orbit_degrees", "结尾旋转角度（°）", "Final orbit (°)"),
        RenderOption("final_pitch_deg", "结尾俯仰角（°）", "Final pitch (°)", float, -90, 90),
        RenderOption("final_range_scale", "固定模式结尾距离倍率", "Fixed-mode final range scale", float, 0.01),
    )),
    ("影片版面", "Movie Layout", (
        RenderOption("metric_scale", "指标大小倍率", "Metric size scale", float, 0.01),
        RenderOption("portrait_profile_width", "竖屏左栏宽度（参考像素）", "Portrait left column (reference px)", float, 1),
        RenderOption("landscape_title_width", "横屏标题宽度（参考像素）", "Landscape title width (reference px)", float, 1),
    )),
)

OPTIONS_BY_KEY = {option.key: option for _, _, options in OPTIONS for option in options}
TRACK_KEYS = ("sample_seconds", "simplify_meters")


def validate_overrides(values: dict | None) -> dict:
    """Validate sparse per-project overrides without replacing preset defaults."""
    if values is None:
        return {}
    if not isinstance(values, dict):
        raise ValueError("Advanced parameters must be a JSON object.")
    for key, value in values.items():
        option = OPTIONS_BY_KEY.get(key)
        if option is None:
            raise ValueError(f"Unknown advanced parameter: {key}")
        valid_type = type(value) is option.kind or (option.kind is float and type(value) is int)
        if not valid_type:
            raise ValueError(f"{option.flag}: expected {option.kind.__name__}.")
        if option.kind in (int, float):
            if (option.kind is float and not math.isfinite(value)
                    or option.minimum is not None and value < option.minimum
                    or option.maximum is not None and value > option.maximum):
                raise ValueError(f"{option.flag}: value outside the permitted range.")
        if option.choices and value not in option.choices:
            raise ValueError(f"{option.flag}: unknown preset.")
        if key in ("width", "height") and value % 2:
            raise ValueError(f"{option.flag}: H.264 requires an even number of pixels.")
        if key == "output_filename" and (
            not value.lower().endswith(".mp4") or not value[:-4].strip()
            or any(char in value for char in '/\\:*?"<>|')
            or any(ord(char) < 32 for char in value)
        ):
            raise ValueError("-o: enter an MP4 filename; choose its folder separately.")
    return dict(values)


def validate_framing(values: dict) -> None:
    if values["intro_ratio"] + values["outro_ratio"] >= 1:
        raise ValueError("--intro-ratio + --outro-ratio must be less than 1.")
    if values["auto_camera_range"] and values["camera_max_range_m"] < max(
        values["camera_min_range_m"], values["camera_follow_min_range_m"]
    ):
        raise ValueError("--camera-max-range-m must be at least the minimum camera ranges.")
