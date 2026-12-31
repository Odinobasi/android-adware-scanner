from datetime import datetime

from adware_scanner.demo import demo_scan
from adware_scanner.models import RemovalActionResult
from adware_scanner.report import build_session, render_html, render_text, save_report


def test_report_contains_device_and_findings(tmp_path):
    scan = demo_scan()
    report = build_session(
        scan,
        [RemovalActionResult("com.document.pdf.viewer", "uninstall", True, "removed", "adb uninstall")],
    )
    text = render_text(report)
    html = render_html(report)
    assert "Pixel 7" in text
    assert "com.document.pdf.viewer" in text
    assert "USB debugging" in text
    assert "High" in html
    html_path, text_path = save_report(report, tmp_path)
    assert html_path.exists() and text_path.exists()
    assert "adware-report" in html_path.name
