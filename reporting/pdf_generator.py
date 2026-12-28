"""Branded, paginated PDF reports for stored visual inspections."""
from io import BytesIO
import base64
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw
from reportlab.lib import colors
from reporting.narrative import condition_description, damage_effect, product_description
from reporting.summary import report_view
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Image as PDFImage,
                                Table, TableStyle, KeepTogether, PageBreak)

INK = colors.HexColor("#182b3c")
MUTED = colors.HexColor("#516777")
TEAL = colors.HexColor("#087e79")
PALE = colors.HexColor("#eef7f6")
LINE = colors.HexColor("#dbe6eb")
AMBER = colors.HexColor("#895412")
SURFACE = colors.HexColor("#f5f7fa")


def report_fonts():
    folder = Path("C:/Windows/Fonts")
    regular, bold = folder / "segoeui.ttf", folder / "seguisb.ttf"
    if regular.exists() and bold.exists():
        if "InspectorSans" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("InspectorSans", str(regular)))
            pdfmetrics.registerFont(TTFont("InspectorSansBold", str(bold)))
            pdfmetrics.registerFontFamily("InspectorSans", normal="InspectorSans",
                bold="InspectorSansBold", italic="InspectorSans", boldItalic="InspectorSansBold")
        return "InspectorSans", "InspectorSansBold"
    return "Helvetica", "Helvetica-Bold"


def image_flow(image, max_width, max_height, annotate=None):
    picture = image.convert("RGB")
    picture.thumbnail((1400, 1400))
    if annotate:
        draw = ImageDraw.Draw(picture)
        width, height = picture.size
        for finding in annotate:
            box = finding.defect.box
            if box and finding.verdict != "unsupported":
                coords = (box.x1 * width / 1000, box.y1 * height / 1000,
                          box.x2 * width / 1000, box.y2 * height / 1000)
                draw.rectangle(coords, outline="#ff6547", width=max(2, width // 180))
    buf = BytesIO()
    picture.save(buf, format="JPEG", quality=90)
    buf.seek(0)
    scale = min(max_width / picture.width, max_height / picture.height)
    return PDFImage(buf, width=picture.width * scale, height=picture.height * scale)


def generate_pdf(identifier: str, date: str, image: Image.Image, result) -> bytes:
    """Render only recorded evidence. Opening a PDF never reruns the models."""
    output = BytesIO()
    font, bold = report_fonts()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=34, rightMargin=34,
        topMargin=69, bottomMargin=53, title="Product inspection report", author="Product Inspector")
    width = doc.width - 12  # Account for the document frame's two internal margins.
    rec, view = result.recognition, report_view(result)
    try:
        instant = datetime.fromisoformat(date.replace("Z", "+00:00"))
        if instant.tzinfo:
            instant = instant.astimezone(timezone.utc)
        stamp = instant.strftime("%d %b %Y   /   %H:%M UTC")
    except ValueError:
        stamp = date
    def p(value, size=10, color=INK, strong=False, after=0, **kwargs):
        style = ParagraphStyle("item", fontName=bold if strong else font, fontSize=size,
            leading=size * 1.36, textColor=color, spaceAfter=after, splitLongWords=True, **kwargs)
        return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)

    def small(value, after=0):
        return p(value, 9, MUTED, after=after)

    def label(value, color=TEAL):
        return p(value.upper(), 8.5, color, True, 3)

    def panel(rows, widths, bg=None, pad=9, rules=()):
        style = [("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
        for side in ("LEFT", "RIGHT", "TOP", "BOTTOM"):
            style.append((side + "PADDING", (0, 0), (-1, -1), pad))
        if bg:
            style.append(("BACKGROUND", (0, 0), (-1, -1), bg))
        return Table(rows, colWidths=widths, hAlign="LEFT", style=TableStyle(style + list(rules)))

    def heading(text):
        return p(text, 14, INK, True, 6, spaceBefore=12, keepWithNext=True)

    def frame(canvas, current):
        w, h = A4
        canvas.saveState()
        canvas.setFillColor(TEAL)
        canvas.rect(0, h-4, w, 4, stroke=0, fill=1)
        canvas.rect(40, h-43, 3, 24, stroke=0, fill=1)
        canvas.setFont(bold, 14)
        canvas.setFillColor(INK)
        canvas.drawString(51, h-34, "Product Inspector")
        canvas.setFont(bold, 9)
        canvas.drawRightString(w-40, h-23, "VISUAL INSPECTION REPORT")
        canvas.setFont(font, 9)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(w-40, h-38, stamp)
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(.6)
        canvas.line(40, h-54, w-40, h-54)
        canvas.line(40, 43, w-40, 43)
        canvas.setFillColor(MUTED)
        canvas.setFont(font, 8.5)
        canvas.drawString(40, 26, "Report ID    " + identifier)
        canvas.drawRightString(w-40, 26, f"Page {current.page:02}")
        canvas.restoreState()

    accent = {"review": AMBER, "alert": colors.HexColor("#A33C30"), "clear": TEAL, "neutral": INK}[view["tone"]]
    identification = "Product type confirmed by user" if rec.user_confirmed else "Suggested product type"
    intro = [label(rec.category),
             p(rec.product_name, 26, INK, True, 4),
             small(identification, after=14),
             label("Visible condition", accent),
             p(view["status"], 14, accent, True, 3),
             small("Visual grade   /   " + view["grade"])]
    photo = image_flow(image, 167, 150, result.findings)
    caption = ("Inspection photo with damage areas marked"
               if any(f.defect.box and f.verdict != "unsupported" for f in result.findings)
               else "Inspection photo")
    story = [panel([[intro, [photo, Spacer(1, 4), small(caption)]]], [width-189, 189], SURFACE, 11, [
        ("LEFTPADDING", (0, 0), (0, 0), 15), ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#edf1f5"))])]
    story.append(heading("Product overview"))
    for paragraph in product_description(result, view):
        story.append(p(paragraph, 11, after=6))
    if rec.visible_components:
        story.append(small("Components identified in the photo · " + ", ".join(rec.visible_components)))

    story.append(heading("Product and manufacturing details"))
    facts = view["fields"]
    def fact(field):
        source = field["source"]
        field_label = field["label"] + ("   /   " + source if source else "")
        return [p(field_label, 8.5, MUTED, after=2),
                p(field["value"] or "Unconfirmed", 10.5, INK if source else MUTED, bool(source))]
    rows = [[fact(facts[i]), fact(facts[i+1])] for i in (0, 2, 4)]
    rows.append([fact(facts[6]), ""])
    rules = [("LINEBELOW", (0, 0), (-1, -1), .55, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LEFTPADDING", (0, 0), (0, -1), 0), ("SPAN", (0, -1), (1, -1))]
    story.append(panel(rows, [width/2]*2, pad=6, rules=rules))
    if any(f["source"] in {"Label photo", "Product photo"} for f in facts):
        story.extend([Spacer(1, 5), small("Verify automatically read text against the original label.")])

    story.append(Spacer(1, 12))
    summary = [
        [label("Method"), label("Photo quality"), label("Findings")],
        [p(view["method"]), p(f"{result.quality.status.capitalize()} / {image.width} × {image.height} px"),
         p(f'{view["supported"]} detected / {view["possible"]} for review')],
    ]
    story.append(panel(summary, [width/3]*3, PALE, 8, rules=[
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, 0), 0),
        ("TOPPADDING", (0, 1), (-1, 1), 0)]))
    story.extend([PageBreak(), label(rec.product_name), p("Damage assessment", 24, INK, True, 8),
                  p(condition_description(result, view), 11, after=9)])
    if view["grade"] != "Ungraded":
        story.append(small(view["explanation"], after=8))
    findings = sorted(result.findings, key=lambda finding: finding.verdict == "unsupported")
    if not findings and view["grade"] == "Ungraded" and result.screening != "no_signal":
        story.append(small(view["explanation"], after=8))
    for i, finding in enumerate(findings, 1):
        defect = finding.defect
        status = {"unsupported": "Unsubstantiated", "uncertain": "Needs review",
                  "supported": "Detected"}[finding.verdict]
        name = f"{i}. {defect.name}" if len(findings) > 1 else defect.name
        severity = f"Severity {defect.severity}" if defect.severity != "unknown" else "Severity undetermined"
        detail = [p(name, 15, INK, True, 3), small(f"{status}   /   {defect.location}   /   {severity}", after=8),
                  label("What the photo shows" if finding.verdict == "supported" else "Observation"),
                  p(defect.description, 10.5, after=4)]
        if defect.evidence != defect.description:
            detail.append(p(defect.evidence, 10.5, after=4))
        box = defect.box
        if box and finding.verdict != "unsupported":
            x1, y1 = int(box.x1 * image.width / 1000), int(box.y1 * image.height / 1000)
            crop = image.crop((x1, y1, max(x1 + 1, round(box.x2 * image.width / 1000)),
                               max(y1 + 1, round(box.y2 * image.height / 1000))))
            story.append(panel([[detail, [image_flow(crop, 139, 152), Spacer(1, 4),
                                         small("Enlarged area from the inspection photo")]]],
                               [width-160, 160], SURFACE, 9))
        else:
            story.append(KeepTogether(detail))
        effect = damage_effect(finding)
        if effect:
            story.extend([heading("Potential effect"), p(effect, 11, after=5)])
        story.extend([heading("What remains uncertain"), p(defect.uncertainty, 10.5, after=5)])
        if finding.review_note.strip() and finding.review_note != view["action"]:
            story.append(small(finding.review_note, after=7))
    for visual in result.visualizations:
        if visual.image_data_url.startswith("data:image/jpeg;base64,"):
            data = base64.b64decode(visual.image_data_url.split(",", 1)[1])
            with Image.open(BytesIO(data)) as overlay:
                story.append(KeepTogether([label("Reference comparison"), image_flow(overlay, width, 185),
                                           small(visual.caption)]))
    story.append(panel([[[label("Recommended next step"), p(view["action"], 10.5, INK, True)]]],
                       [width], PALE, 10, [("LINEBEFORE", (0, 0), (0, 0), 2.5, TEAL)]))
    if result.criteria:
        story.append(heading("Areas for follow-up"))
        story.append(p("Use additional angles or close-ups to check " + ", ".join(
            area[0].lower() + area[1:] for area in result.criteria if area) + ".", 10.5, after=4))
    story.append(heading("Inspection scope"))
    for note in result.quality.notes:
        story.append(p(note, 9.5, AMBER, after=3))
    for note in result.analysis.notes:
        if note != view["explanation"]:
            story.append(p(note, 9, MUTED, after=3))
    story.append(p(rec.uncertainty, 9, MUTED, after=3))
    for limitation in result.assessment.limitations:
        story.append(p(limitation, 9, MUTED, after=3))
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return output.getvalue()
