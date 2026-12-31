"""Customer-facing scan and removal reports (HTML + plain text)."""

from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from .models import DeviceInfo, RemovalActionResult, ScanResult, SessionReport
from .paths import reports_dir
from .progress import clean, tracker
from .version import APP_NAME, VERSION


def _esc(value: object) -> str:
    return html.escape("" if value is None else str(value))


def render_text(report: SessionReport) -> str:
    lines = [
        f"{APP_NAME} report",
        f"Version: {VERSION}",
        f"Generated: {report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]
    device = report.device or (report.scan.device if report.scan else None)
    if device:
        lines.extend(
            [
                "Device",
                f"  Manufacturer: {device.manufacturer}",
                f"  Model: {device.model}",
                f"  Android: {device.android_version} (SDK {device.sdk})",
                f"  Serial: {device.serial}",
                "",
            ]
        )
    if report.scan:
        lines.append(f"Scan time: {report.scan.scanned_at.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"Adware list source: {clean(report.scan.list_source)}")
        lines.append("")
        counts = {"High": 0, "Medium": 0, "Low": 0, "Clean": 0}
        for app in report.scan.apps:
            counts[app.risk] = counts.get(app.risk, 0) + 1
        lines.append(
            f"Findings: {counts['High']} High, {counts['Medium']} Medium, "
            f"{counts['Low']} Low, {counts['Clean']} Clean"
        )
        lines.append("")
        for app in report.scan.ranked():
            rec = app.record
            lines.append(f"[{app.risk}] {rec.label} ({rec.package}) score={app.score}")
            lines.append(f"  Version: {rec.version_name}  Installer: {rec.installer or 'unknown'}")
            lines.append(f"  Installed: {rec.first_install}  Updated: {rec.last_update}")
            for reason in app.reasons:
                if reason.points or reason.code in {"known_bad", "whitelist", "play_store"}:
                    lines.append(f"  - {reason.text}")
            lines.append("")
    if report.removals:
        lines.append("Removal actions")
        for item in report.removals:
            status = "OK" if item.success else "FAILED"
            lines.append(f"  [{status}] {item.package} / {item.action}: {item.detail}")
        lines.append("")
    lines.append(
        "Reminder: turn USB debugging and Developer options off before returning the phone."
    )
    return "\n".join(lines) + "\n"


def render_html(report: SessionReport) -> str:
    device = report.device or (report.scan.device if report.scan else None)
    rows = []
    if report.scan:
        for app in report.scan.ranked():
            rec = app.record
            reasons = "".join(f"<li>{_esc(r.text)}</li>" for r in app.reasons)
            rows.append(
                "<tr class='risk-{risk}'>"
                "<td>{risk}</td><td>{label}</td><td><code>{pkg}</code></td>"
                "<td>{ver}</td><td>{inst}</td><td>{first}</td><td>{score}</td>"
                "<td><ul>{reasons}</ul></td></tr>".format(
                    risk=_esc(app.risk),
                    label=_esc(rec.label),
                    pkg=_esc(rec.package),
                    ver=_esc(rec.version_name),
                    inst=_esc(rec.installer or "unknown"),
                    first=_esc(rec.first_install),
                    score=app.score,
                    reasons=reasons,
                )
            )
    removal_rows = []
    for item in report.removals:
        removal_rows.append(
            "<tr><td>{pkg}</td><td>{action}</td><td>{status}</td><td>{detail}</td></tr>".format(
                pkg=_esc(item.package),
                action=_esc(item.action),
                status="Success" if item.success else "Failed",
                detail=_esc(item.detail),
            )
        )
    device_html = "<p>No device information.</p>"
    if device:
        device_html = (
            f"<p><strong>{_esc(device.manufacturer)} {_esc(device.model)}</strong><br>"
            f"Android {_esc(device.android_version)} (SDK {_esc(device.sdk)})<br>"
            f"Serial: {_esc(device.serial)}</p>"
        )
    scan_time = ""
    if report.scan:
        scan_time = report.scan.scanned_at.strftime("%Y-%m-%d %H:%M:%S")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{_esc(APP_NAME)} report</title>
<style>
body {{ font-family: Segoe UI, Arial, sans-serif; color: #1c2430; margin: 32px; }}
h1 {{ margin-bottom: 4px; }}
.muted {{ color: #5b6775; }}
table {{ border-collapse: collapse; width: 100%; margin: 16px 0 28px; }}
th, td {{ border: 1px solid #d5dde6; padding: 8px; vertical-align: top; font-size: 13px; }}
th {{ background: #eef3f8; text-align: left; }}
.risk-High td:first-child {{ color: #9b1c1c; font-weight: 700; }}
.risk-Medium td:first-child {{ color: #9a5b00; font-weight: 700; }}
.risk-Low td:first-child {{ color: #1d4e89; font-weight: 700; }}
.risk-Clean td:first-child {{ color: #1f7a4d; font-weight: 700; }}
.note {{ background: #f4f7fb; padding: 12px 16px; border-left: 4px solid #2f5d8c; }}
</style>
</head>
<body>
<h1>{_esc(APP_NAME)}</h1>
<p class="muted">Service report · version {_esc(VERSION)} · generated {_esc(report.generated_at.strftime("%Y-%m-%d %H:%M:%S"))}</p>
<h2>Device</h2>
{device_html}
<p class="muted">Scan time: {_esc(scan_time)}</p>
<h2>Findings</h2>
<table>
<thead><tr><th>Risk</th><th>App</th><th>Package</th><th>Version</th><th>Install source</th><th>Installed</th><th>Score</th><th>Reasons</th></tr></thead>
<tbody>
{''.join(rows) or '<tr><td colspan="8">No scan results.</td></tr>'}
</tbody>
</table>
<h2>Removal actions</h2>
<table>
<thead><tr><th>Package</th><th>Action</th><th>Result</th><th>Detail</th></tr></thead>
<tbody>
{''.join(removal_rows) or '<tr><td colspan="4">No removal actions were recorded.</td></tr>'}
</tbody>
</table>
<p class="note">Before returning the phone, turn USB debugging off and turn Developer options off.</p>
</body>
</html>
"""


def save_report(report: SessionReport, directory: Path | None = None) -> tuple[Path, Path]:
    tracker.update("Preparing the reports folder… step 1/5", 0, 20, 0, 5)
    directory = directory or reports_dir()
    directory.mkdir(parents=True, exist_ok=True)
    stamp = report.generated_at.strftime("%Y%m%d-%H%M%S")
    serial = "device"
    device = report.device or (report.scan.device if report.scan else None)
    if device and device.serial:
        serial = "".join(ch if ch.isalnum() else "_" for ch in device.serial)
    html_path = directory / f"adware-report-{serial}-{stamp}.html"
    text_path = directory / f"adware-report-{serial}-{stamp}.txt"
    tracker.update("Writing HTML report… step 2/5", 0, 100, 1, 5)
    html_path.write_text(render_html(report), encoding="utf-8")
    tracker.update("Writing text report… step 3/5", 0, 100, 2, 5)
    text_path.write_text(render_text(report), encoding="utf-8")
    tracker.update("Checking saved report files… step 4/5", 0, 100, 3, 5)
    if not html_path.exists() or not text_path.exists():
        raise OSError("The report files could not be found after saving.")
    tracker.update("Report files saved… step 5/5", 0, 100, 4, 5)
    return html_path, text_path


def build_session(
    scan: ScanResult | None,
    removals: list[RemovalActionResult] | None = None,
    device: DeviceInfo | None = None,
) -> SessionReport:
    return SessionReport(
        device=device or (scan.device if scan else None),
        scan=scan,
        removals=list(removals or []),
        generated_at=datetime.now(),
    )
