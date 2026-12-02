"""Palette and widget styles that follow the operating system's appearance."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette


def apply_desktop_theme(app, scheme):
    dark = scheme == Qt.ColorScheme.Dark
    colors = {
        "window": "#202124" if dark else "#f4f5f4",
        "panel": "#292b2f" if dark else "#ffffff",
        "field": "#1d1f23" if dark else "#fbfcfc",
        "alternate": "#303237" if dark else "#f5f7f8",
        "raised": "#34363b" if dark else "#edf0f2",
        "button": "#373a40" if dark else "#f7f8f8",
        "hover": "#474a51" if dark else "#ffffff",
        "pressed": "#2a2c31" if dark else "#e8ebed",
        "border": "#575b63" if dark else "#bfc5ca",
        "foreground": "#f3f4f6" if dark else "#20262d",
        "muted": "#b3bdc9" if dark else "#606a74",
        "disabled": "#959ca6" if dark else "#626b74",
        "success": "#8edc9a" if dark else "#226b2d",
        "summary": "#27382d" if dark else "#f0f7e8",
        "accent": "#f5b82e",
        "accent_hover": "#ffc84a",
        "on_accent": "#20262d",
    }
    palette = app.style().standardPalette()
    roles = {
        QPalette.Window: "window", QPalette.WindowText: "foreground",
        QPalette.Base: "field", QPalette.AlternateBase: "alternate",
        QPalette.Text: "foreground", QPalette.PlaceholderText: "muted",
        QPalette.Button: "button", QPalette.ButtonText: "foreground",
        QPalette.Highlight: "accent", QPalette.HighlightedText: "on_accent",
        QPalette.Accent: "accent", QPalette.ToolTipBase: "raised", QPalette.ToolTipText: "foreground",
        QPalette.Light: "hover", QPalette.Midlight: "raised", QPalette.Mid: "border",
        QPalette.Dark: "field", QPalette.Shadow: "window",
        QPalette.Link: "foreground", QPalette.LinkVisited: "muted",
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(colors[color]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText, QPalette.PlaceholderText):
        palette.setColor(QPalette.Disabled, role, QColor(colors["disabled"]))
    app.setPalette(palette)
    app.setStyleSheet(STYLE % colors)


def install_desktop_theme(app):
    hints = app.styleHints()

    def update(scheme):
        if scheme == Qt.ColorScheme.Unknown:
            color = app.palette().color(QPalette.Window)
            scheme = Qt.ColorScheme.Dark if color.lightness() < 128 else Qt.ColorScheme.Light
        apply_desktop_theme(app, scheme)

    update(hints.colorScheme())
    hints.colorSchemeChanged.connect(update)


STYLE = """
QMainWindow, QDialog { background: %(window)s; }
QWidget { font-size: 14px; }
QGroupBox {
  font-size: 17px; font-weight: 700; border: 1px solid %(border)s;
  border-radius: 6px; margin-top: 12px; padding: 15px 12px 10px 12px; background: %(panel)s;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 7px; }
QLineEdit, QComboBox, QAbstractSpinBox {
  min-height: 34px; border: 1px solid %(border)s; border-radius: 5px;
  padding: 0 9px; background: %(field)s;
  selection-background-color: %(accent)s; selection-color: %(on_accent)s;
}
QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus { border-color: %(accent)s; }
QComboBox QAbstractItemView, QMenu, QToolTip {
  background: %(panel)s; color: %(foreground)s; border: 1px solid %(border)s;
}
QComboBox QAbstractItemView, QMenu {
  selection-background-color: %(accent)s; selection-color: %(on_accent)s;
}
QMenu::item:selected { background: %(accent)s; color: %(on_accent)s; }
QPushButton {
  min-height: 34px; padding: 0 15px; border: 1px solid %(border)s;
  border-radius: 5px; background: %(button)s;
}
QPushButton:hover { background: %(hover)s; }
QPushButton:pressed { background: %(pressed)s; }
QPushButton:focus { border-color: %(accent)s; }
QPushButton#openProjectButton, QPushButton#saveProjectButton {
  min-height: 44px; min-width: 130px; font-size: 17px; font-weight: 700;
}
QPushButton#primaryButton {
  min-height: 44px; min-width: 175px; font-size: 17px; font-weight: 700;
}
QPushButton#primaryButton, QPushButton#choiceButton:checked {
  background: %(accent)s; border-color: %(accent)s; color: %(on_accent)s; font-weight: 700;
}
QPushButton#primaryButton:hover, QPushButton#choiceButton:checked:hover { background: %(accent_hover)s; }
QPushButton#choiceButton { min-width: 120px; }
QPushButton:disabled, QPushButton#primaryButton:disabled, QPushButton#choiceButton:disabled,
QComboBox:disabled, QLineEdit:disabled, QAbstractSpinBox:disabled {
  background: %(raised)s; border-color: %(border)s; color: %(disabled)s;
}
QLabel#title { font-size: 28px; font-weight: 800; }
QLabel#brandMark { color: %(accent)s; font-size: 42px; font-weight: 900; }
QLabel#subtitle, QLabel#helpText, QLabel#clipIntro, QLabel#clipTimeStatus { color: %(muted)s; }
QLabel#parameterFlag { color: %(muted)s; font-size: 12px; }
QLabel#clipIntro { padding: 3px 0 7px 0; }
QLabel#clipTimeStatus { padding-bottom: 3px; }
QLabel#success { color: %(success)s; font-weight: 650; }
QLabel#summary { background: %(summary)s; border-radius: 5px; padding: 8px 11px; }
QLabel#mediaPreview { background: #191e22; color: #f4f5f6; }
QWidget#videoPreview { background: #111111; border: 1px solid %(border)s; }
QTableWidget, QListWidget, QPlainTextEdit {
  border: 1px solid %(border)s; background: %(field)s; alternate-background-color: %(alternate)s;
  selection-background-color: %(accent)s; selection-color: %(on_accent)s;
}
QHeaderView::section {
  background: %(raised)s; color: %(foreground)s; padding: 7px; border: none;
  border-right: 1px solid %(border)s;
}
QCalendarWidget { background: %(panel)s; }
QCalendarWidget QWidget#qt_calendar_navigationbar {
  background: %(raised)s; border-bottom: 1px solid %(border)s;
}
QCalendarWidget QToolButton { color: %(foreground)s; background: transparent; border: none; font-weight: 700; }
QCalendarWidget QToolButton:hover { background: %(hover)s; }
QCalendarWidget QToolButton:disabled { color: %(disabled)s; }
QCalendarWidget QAbstractItemView:enabled {
  background: %(panel)s; alternate-background-color: %(raised)s;
  selection-background-color: %(accent)s; selection-color: %(on_accent)s; outline: none;
}
QCalendarWidget QAbstractItemView:disabled { color: %(disabled)s; }
QProgressBar { border: 1px solid %(border)s; border-radius: 5px; text-align: center; background: %(field)s; }
QProgressBar::chunk { background: %(accent)s; border-radius: 4px; }
QTabWidget::pane { border: 1px solid %(border)s; background: %(panel)s; }
QTabBar::tab {
  min-height: 30px; padding: 2px 10px; background: %(raised)s; color: %(foreground)s;
  border: 1px solid %(border)s; border-bottom: 2px solid %(border)s;
}
QTabBar::tab:selected { background: %(panel)s; border-bottom-color: %(accent)s; }
QTabBar::tab:hover { background: %(hover)s; }
QScrollArea#advancedScroll { border: 0; }
QWidget#advancedPage { background: %(panel)s; }
"""
