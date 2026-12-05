"""Event-stream severity washes stay distinct and readable. No database."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = ROOT / "apps/web/app/globals.css"

WASHES = {
    "critical": "#ff3333",
    "major": "#f08a3c",
    "warning": "#f0c400",
    "minor": "#f8b56a",
}
FOREGROUND = "#122033"


def _channel(hex_color: str) -> tuple[float, float, float]:
    value = hex_color.lstrip("#")
    channels = []
    for index in range(0, 6, 2):
        unit = int(value[index : index + 2], 16) / 255
        if unit <= 0.04045:
            channels.append(unit / 12.92)
        else:
            channels.append(((unit + 0.055) / 1.055) ** 2.4)
    return channels[0], channels[1], channels[2]


def _contrast(left: str, right: str) -> float:
    def luminance(hex_color: str) -> float:
        red, green, blue = _channel(hex_color)
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    lighter = max(luminance(left), luminance(right))
    darker = min(luminance(left), luminance(right))
    return (lighter + 0.05) / (darker + 0.05)


def test_event_rows_use_distinct_severity_washes() -> None:
    css = CSS.read_text(encoding="utf-8")
    for severity, color in WASHES.items():
        rule = css.split(f'[data-severity="{severity}"]', 1)[1].split("}", 1)[0]
        assert color in rule
        if severity == "critical":
            assert "color: #ffffff" in rule
            continue
        assert _contrast(FOREGROUND, color) >= 4.5
    critical_links = css.split('tr[data-severity="critical"] a', 1)[1].split("}", 1)[0]
    assert "color: #ffffff" in critical_links
    assert len(set(WASHES.values())) == 4
    assert "Execute" not in css
