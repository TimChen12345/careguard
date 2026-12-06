"""Render a self-contained SVG review page for candidate turning intervals."""

from __future__ import annotations

import csv
import html
from pathlib import Path


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def number(value: str | None) -> float:
    return float(value or 0.0)


def path_for(values: list[tuple[float, float]], x_map, y_map) -> str:
    if not values:
        return ""
    commands = []
    for index, (x_value, y_value) in enumerate(values):
        command = "M" if index == 0 else "L"
        commands.append(f"{command} {x_map(x_value):.2f} {y_map(y_value):.2f}")
    return " ".join(commands)


def render_panel(
    trial_id: str,
    label: str,
    interval: dict[str, str],
    rows: list[dict[str, str]],
    left: int,
    top: int,
    width: int = 650,
    height: int = 220,
) -> str:
    margin_left, margin_right, margin_top, margin_bottom = 58, 18, 34, 34
    plot_left = left + margin_left
    plot_top = top + margin_top
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    times = [number(row.get("time_s")) for row in rows]
    signal = [number(row.get("g_mag_dps")) for row in rows]
    max_time = max(times, default=1.0)
    max_signal = max(signal, default=1.0)
    min_signal = min(signal, default=0.0)
    signal_span = max(max_signal - min_signal, 1.0)
    y_min = max(0.0, min_signal - signal_span * 0.08)
    y_max = max_signal + signal_span * 0.08

    def x_map(value: float) -> float:
        return plot_left + (value / max_time if max_time else 0.0) * plot_width

    def y_map(value: float) -> float:
        return plot_top + plot_height - ((value - y_min) / (y_max - y_min)) * plot_height

    interval_start = number(interval.get("start_s"))
    interval_end = number(interval.get("end_s"))
    threshold = number(interval.get("threshold_dps"))
    status = interval.get("interval_status", "")
    title = html.escape(f"{trial_id} · {label}")
    source_note = html.escape(f"{status} · candidate {interval_start:.3f}–{interval_end:.3f} s")
    shade_x = x_map(interval_start)
    shade_width = max(0.0, x_map(interval_end) - shade_x)
    line = path_for(list(zip(times, signal)), x_map, y_map)

    x_ticks = []
    for fraction in (0.0, 0.5, 1.0):
        value = max_time * fraction
        x = x_map(value)
        x_ticks.append(
            f'<line x1="{x:.2f}" y1="{plot_top + plot_height}" x2="{x:.2f}" y2="{plot_top + plot_height + 4}" class="axis"/>'
            f'<text x="{x:.2f}" y="{plot_top + plot_height + 19}" text-anchor="middle" class="tick">{value:.1f}s</text>'
        )

    return f"""
    <g>
      <text x="{left + 12}" y="{top + 17}" class="title">{title}</text>
      <text x="{left + width - 12}" y="{top + 17}" text-anchor="end" class="note">{source_note}</text>
      <rect x="{plot_left}" y="{plot_top}" width="{plot_width}" height="{plot_height}" class="plot-bg"/>
      <rect x="{shade_x:.2f}" y="{plot_top}" width="{shade_width:.2f}" height="{plot_height}" class="interval"/>
      <line x1="{plot_left}" y1="{y_map(threshold):.2f}" x2="{plot_left + plot_width}" y2="{y_map(threshold):.2f}" class="threshold"/>
      <path d="{line}" class="signal"/>
      <line x1="{plot_left}" y1="{plot_top + plot_height}" x2="{plot_left + plot_width}" y2="{plot_top + plot_height}" class="axis"/>
      <line x1="{plot_left}" y1="{plot_top}" x2="{plot_left}" y2="{plot_top + plot_height}" class="axis"/>
      {''.join(x_ticks)}
      <text x="{plot_left + 4}" y="{plot_top + 14}" class="tick">gyro magnitude (dps)</text>
      <text x="{plot_left + plot_width - 4}" y="{plot_top + 14}" text-anchor="end" class="tick">threshold {threshold:.1f}</text>
    </g>
    """


def main() -> None:
    root = Path(__file__).resolve().parent
    audit_root = root.parent / "data_audit"
    output_path = root / "turning_interval_review.html"
    intervals = {row["trial_id"]: row for row in read_csv(root / "turning_intervals_review.csv")}
    panels = []
    for index, interval in enumerate(intervals.values()):
        normalized_path = audit_root / "normalised" / f"{interval['trial_id']}.csv"
        rows = read_csv(normalized_path)
        left = (index % 2) * 700
        top = (index // 2) * 245
        panels.append(render_panel(interval["trial_id"], interval["label"], interval, rows, left, top))

    width = 1400
    height = ((len(panels) + 1) // 2) * 245
    document = f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<title>Turning interval review</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{ margin: 0; padding: 20px; font: 14px system-ui, sans-serif; background: Canvas; color: CanvasText; }}
  h1 {{ font-size: 20px; margin: 0 0 6px; }}
  p {{ margin: 0 0 14px; color: GrayText; }}
  svg {{ width: 100%; height: auto; display: block; }}
  .plot-bg {{ fill: none; stroke: GrayText; stroke-opacity: .35; }}
  .interval {{ fill: #e69f00; fill-opacity: .18; }}
  .signal {{ fill: none; stroke: #0072b2; stroke-width: 1.5; }}
  .threshold {{ stroke: #d55e00; stroke-width: 1; stroke-dasharray: 5 4; }}
  .axis {{ stroke: GrayText; stroke-opacity: .55; stroke-width: 1; }}
  .title {{ font-weight: 600; fill: CanvasText; }}
  .note, .tick {{ fill: GrayText; font-size: 11px; }}
</style>
<h1>Turning Stability candidate interval review</h1>
    <p>Blue: gyroscope magnitude. Orange shading: confirmed full-trial interval. Dashed line: reference threshold.</p>
<svg viewBox="0 0 {width} {height}" role="img" aria-label="Turning Stability candidate intervals across all recordings">
{''.join(panels)}
</svg>
</html>
"""
    output_path.write_text(document, encoding="utf-8")
    print(output_path)


if __name__ == "__main__":
    main()
