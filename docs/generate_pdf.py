"""Generate the technician PDF guide from the committed markdown source."""

from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "guide_source.md"
OUTPUT = ROOT / "docs" / "Android-Adware-Scanner-Guide.pdf"


def _styles():
    base = getSampleStyleSheet()
    styles = {
        "h1": ParagraphStyle("H1", parent=base["Heading1"], fontSize=20, textColor=colors.HexColor("#1f3b57"), spaceAfter=10),
        "h2": ParagraphStyle("H2", parent=base["Heading2"], fontSize=14, textColor=colors.HexColor("#1f3b57"), spaceBefore=12, spaceAfter=6),
        "h3": ParagraphStyle("H3", parent=base["Heading3"], fontSize=12, textColor=colors.HexColor("#2f5d8c"), spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("Body", parent=base["BodyText"], fontSize=10, leading=14, alignment=TA_LEFT, spaceAfter=6),
        "bullet": ParagraphStyle("Bullet", parent=base["BodyText"], fontSize=10, leading=13, leftIndent=12),
        "footer": ParagraphStyle("Footer", parent=base["Normal"], fontSize=8, textColor=colors.HexColor("#5b6775")),
    }
    return styles


def _inline(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`([^`]+)`", r"<font face='Courier'>\1</font>", text)
    return text


def _draw_checklist_diagram(styles):
    data = [
        [Paragraph("<b>On-screen checklist (when no authorized phone is connected)</b>", styles["body"])],
        [Paragraph("☐ 1. Unlock the phone", styles["body"])],
        [Paragraph("☐ 2. Turn on Developer options (Build number × 7)", styles["body"])],
        [Paragraph("☐ 3. Turn on USB debugging (Samsung: Auto Blocker off if needed)", styles["body"])],
        [Paragraph("☐ 4. Connect a data-capable USB cable / File transfer", styles["body"])],
        [Paragraph("☐ 5. Tap Allow on “Allow USB debugging?”", styles["body"])],
        [Paragraph("<b>Scan Phone</b> becomes available when the phone is authorized. Auto-scan can be turned off.", styles["body"])],
    ]
    table = Table(data, colWidths=[6.8 * inch])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3b57")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f4f6f8")),
                ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#1f3b57")),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde6")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    # Header row uses white text; Paragraph already has its own color, so paint header background only.
    return table


def _draw_ui_diagram(styles):
    data = [
        [
            Paragraph("<b>Android Adware Scanner</b><br/>Portable USB scan · Refresh · Prerequisites · PDF guide", styles["body"]),
        ],
        [
            Paragraph("Phone: Google Pixel 7 · Android 14 · serial DEMO123456", styles["body"]),
        ],
        [
            Paragraph(
                "<b>Risk</b> &nbsp; High / Medium / Low / Clean &nbsp;&nbsp; "
                "<b>App</b> &nbsp; package, version, install source, date, score<br/>"
                "Reasons appear in the details pane. Check apps, then Remove selected.",
                styles["body"],
            )
        ],
    ]
    table = Table(data, colWidths=[6.8 * inch])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3b57")),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#e7eef5")),
                ("BACKGROUND", (0, 2), (-1, 2), colors.white),
                ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#1f3b57")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return table


def build_story(markdown: str, styles):
    story = []
    lines = markdown.splitlines()
    i = 0
    bullet_buf: list[str] = []

    def flush_bullets():
        nonlocal bullet_buf
        if not bullet_buf:
            return
        items = [ListItem(Paragraph(_inline(item), styles["bullet"])) for item in bullet_buf]
        story.append(ListFlowable(items, bulletType="bullet", leftIndent=18, spaceAfter=8))
        bullet_buf = []

    while i < len(lines):
        line = lines[i].rstrip()
        if line.startswith("| ") and i + 1 < len(lines) and set(lines[i + 1].replace("|", "").strip()) <= {"-", " "}:
            flush_bullets()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                if set(lines[i].replace("|", "").strip()) <= {"-", " "}:
                    i += 1
                    continue
                cells = [c.strip() for c in lines[i].strip("|").split("|")]
                rows.append([Paragraph(_inline(c), styles["body"]) for c in cells])
                i += 1
            table = Table(rows, colWidths=[2.2 * inch, 4.6 * inch] if rows and len(rows[0]) == 2 else None)
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e7eef5")),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9d3de")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 6),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story.append(table)
            story.append(Spacer(1, 8))
            continue
        if line.startswith("# "):
            flush_bullets()
            story.append(Paragraph(_inline(line[2:]), styles["h1"]))
        elif line.startswith("## "):
            flush_bullets()
            story.append(Paragraph(_inline(line[3:]), styles["h2"]))
            if line[3:].startswith("On-screen setup checklist"):
                shot = ROOT / "docs" / "screenshots" / "gui-checklist.png"
                if shot.exists():
                    story.append(Image(str(shot), width=6.8 * inch, height=4.4 * inch))
                else:
                    story.append(_draw_checklist_diagram(styles))
                story.append(Spacer(1, 8))
            if line[3:].startswith("Run the scan"):
                shot = ROOT / "docs" / "screenshots" / "gui-demo-results.png"
                if shot.exists():
                    story.append(Image(str(shot), width=6.8 * inch, height=4.4 * inch))
                else:
                    story.append(_draw_ui_diagram(styles))
                story.append(Spacer(1, 8))
        elif line.startswith("### "):
            flush_bullets()
            story.append(Paragraph(_inline(line[4:]), styles["h3"]))
        elif line.startswith("- "):
            bullet_buf.append(line[2:])
        elif re.match(r"^\d+\. ", line):
            bullet_buf.append(re.sub(r"^\d+\. ", "", line))
        elif not line:
            flush_bullets()
        else:
            flush_bullets()
            story.append(Paragraph(_inline(line), styles["body"]))
        i += 1
    flush_bullets()
    return story


def add_page_number(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(colors.HexColor("#1f3b57"))
    canvas.rect(0, letter[1] - 28, letter[0], 28, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Times-Bold", 9)
    canvas.drawString(0.75 * inch, letter[1] - 18, "Android Adware Scanner  ·  Technician guide")
    canvas.setFillColor(colors.HexColor("#5b6775"))
    canvas.setFont("Times-Roman", 8)
    canvas.drawString(0.75 * inch, 0.45 * inch, "Turn USB debugging and Developer options off before returning the phone.")
    canvas.drawRightString(letter[0] - 0.75 * inch, 0.45 * inch, f"Page {doc.page}")
    canvas.restoreState()


def main() -> None:
    styles = _styles()
    markdown = SOURCE.read_text(encoding="utf-8")
    doc = SimpleDocTemplate(
        str(OUTPUT),
        pagesize=letter,
        leftMargin=0.7 * inch,
        rightMargin=0.7 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
        title="Android Adware Scanner Guide",
        author="Android Adware Scanner",
    )
    doc.build(build_story(markdown, styles), onFirstPage=add_page_number, onLaterPages=add_page_number)
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
