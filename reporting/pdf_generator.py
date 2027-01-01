"""Branded, paginated PDF reports for stored visual inspections."""
from io import BytesIO
import base64
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Image as PDFImage,
                                Table, TableStyle, KeepTogether, PageBreak)

from reporting.narrative import (condition_description, damage_effect,
                                 follow_up_description, product_description)
from reporting.summary import report_view

INK = colors.HexColor("#17283a")
MUTED = colors.HexColor("#456073")
NAVY = colors.HexColor("#142d42")
TEAL = colors.HexColor("#176c64")
TEAL_WASH = colors.HexColor("#e9f4f1")
SLATE_WASH = colors.HexColor("#eff4f8")
LIGHT_TEAL = colors.HexColor("#a6dfd4")
LINE = colors.HexColor("#d4e0e7")
FINDING_COLORS = {
    "review": (colors.HexColor("#84500f"), colors.HexColor("#fcf2e0")),
    "alert": (colors.HexColor("#8b3d32"), colors.HexColor("#f9ece8")),
    "clear": (TEAL, TEAL_WASH),
    "neutral": (MUTED, SLATE_WASH),
}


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
                draw.rectangle(coords, outline="#f0af52", width=max(2, width // 180))
    buf = BytesIO()
    picture.save(buf, format="JPEG", quality=90)
    buf.seek(0)
    scale = min(max_width / picture.width, max_height / picture.height)
    return PDFImage(buf, width=picture.width * scale, height=picture.height * scale)


def generate_pdf(identifier: str, date: str, image: Image.Image, result) -> bytes:
    """Render recorded inspection evidence as a narrative product report."""
    output = BytesIO()
    font, bold = report_fonts()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=38, rightMargin=38,
                            topMargin=61, bottomMargin=48, title="Product inspection report",
                            author="Product Inspector")
    width = doc.width - 12
    rec, view = result.recognition, report_view(result)
    try:
        instant = datetime.fromisoformat(date.replace("Z", "+00:00"))
        if instant.tzinfo:
            instant = instant.astimezone(timezone.utc)
        stamp = instant.strftime("%d %b %Y  /  %H:%M UTC")
    except ValueError:
        stamp = date

    def p(value, size=11, color=INK, strong=False, after=0, **kwargs):
        style = ParagraphStyle("report", fontName=bold if strong else font, fontSize=size,
                               leading=size * 1.36, textColor=color, spaceAfter=after,
                               splitLongWords=True, **kwargs)
        return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)

    def small(value, after=0):
        return p(value, 9, MUTED, after=after)

    def label(value, color=TEAL, after=4):
        return p(value.upper(), 8.5, color, True, after)

    def heading(text, before=12):
        return p(text, 15, NAVY, True, 6, spaceBefore=before, keepWithNext=True)

    def card(cells, widths, background, inset=12, extra_styles=()):
        return Table([cells], colWidths=widths, hAlign="LEFT", style=TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BACKGROUND", (0, 0), (-1, -1), background),
            ("TOPPADDING", (0, 0), (-1, -1), inset),
            ("BOTTOMPADDING", (0, 0), (-1, -1), inset),
            ("LEFTPADDING", (0, 0), (-1, -1), inset),
            ("RIGHTPADDING", (0, 0), (-1, -1), inset),
            *extra_styles,
        ]))

    def fact_row(fields):
        return [[label(field["label"], MUTED),
                 p(field["value"] or "Unconfirmed", 10, INK if field["value"] else MUTED),
                 small(field["source"]) if field["source"] else Spacer(1, 0)]
                for field in fields]

    def frame(canvas, current):
        w, h = A4
        canvas.saveState()
        canvas.setFillColor(TEAL)
        canvas.rect(0, h-4, w, 4, stroke=0, fill=1)
        canvas.setFillColor(NAVY)
        canvas.setFont(bold, 12)
        canvas.drawString(44, h-30, "Product Inspector")
        canvas.setFillColor(MUTED)
        canvas.setFont(font, 9)
        canvas.drawRightString(w-44, h-28, stamp)
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(.6)
        canvas.line(44, h-42, w-44, h-42)
        canvas.line(44, 37, w-44, 37)
        canvas.setFont(font, 8.5)
        canvas.drawString(44, 23, "Inspection " + identifier)
        canvas.drawRightString(w-44, 23, f"Page {current.page}")
        canvas.restoreState()

    verdicts = {
        "supported": ("Detected", "alert"),
        "uncertain": ("Needs review", "review"),
        "unsupported": ("Unsubstantiated", "neutral"),
    }
    findings = sorted(result.findings, key=lambda finding: tuple(verdicts).index(finding.verdict))
    color, wash = FINDING_COLORS[view["tone"]]
    identity = "Product type confirmed by user" if rec.user_confirmed else "Suggested product type"
    title = rec.product_name
    if rec.brand and not title.casefold().startswith(rec.brand.casefold() + " ") and title.casefold() != rec.brand.casefold():
        title = f"{rec.brand} {title}"
    photo = image_flow(image, 176, 168, findings)
    marked = any(f.defect.box and f.verdict != "unsupported" for f in findings)
    caption = "Product photograph with areas marked for review" if marked else "Product photograph used for the inspection"
    basis = f"{len(result.view_rects)} product angles" if result.view_rects else "One product photograph"
    if result.view_rects:
        caption = "Submitted angles in capture order"
    cover_intro = [
        label("Visual inspection report", LIGHT_TEAL, after=13),
        p(title, 27, colors.white, True, 9),
        p(rec.category, 11, LIGHT_TEAL, after=3),
        p(identity, 9.5, colors.white, after=12),
        p(f"{view['method']} · {basis}", 9.5, colors.white),
    ]
    cover = card([cover_intro, [photo, Spacer(1, 4), small(caption)]],
                 [width-204, 204], NAVY, 14, [
                     ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                     ("BACKGROUND", (1, 0), (1, 0), SLATE_WASH)])
    conclusion = card([[label("Condition at a glance", color),
                        p(view["status"], 15, color, True, 4),
                        p(condition_description(result, view), 10.5)]],
                      [width], wash, 12, [("LINEBEFORE", (0, 0), (0, 0), 2.5, color)])
    story = [cover, Spacer(1, 10), conclusion, heading("Product overview")]
    story.extend(p(paragraph, after=6) for paragraph in product_description(result, view))

    facts = view["fields"]
    fact_rows = [fact_row(facts[i:i+2]) for i in range(0, len(facts) - 1, 2)]
    fact_rows.append([*fact_row(facts[-1:]), ""])
    fact_table = Table(fact_rows, colWidths=[width/2]*2, hAlign="LEFT", style=TableStyle([
        ("SPAN", (0, -1), (1, -1)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [SLATE_WASH, colors.white]),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("LINEBELOW", (0, 0), (-1, -1), .4, LINE),
    ]))
    story.extend([heading("Product identity and specifications"), fact_table,
                  PageBreak(), label("Visible condition"),
                  p("Damage assessment", 25, NAVY, True, 5, keepWithNext=True),
                  small(f"Visual grade · {view['grade']}   /   "
                        f"Photo quality · {result.quality.status.lower()} ({image.width} × {image.height} px)", after=10)])
    if findings:
        for finding in findings:
            defect = finding.defect
            status, tone = verdicts[finding.verdict]
            accent, background = FINDING_COLORS[tone]
            severity = f"Severity {defect.severity}" if defect.severity != "unknown" else "Severity undetermined"
            details = [label(status, accent), p(defect.name, 16, NAVY, True, 4),
                       small(f"{defect.location}  /  {severity}", after=7),
                       p(defect.description, 10.5, after=4)]
            if defect.evidence != defect.description:
                details.append(p(defect.evidence, 10.5))
            box = defect.box
            if box and finding.verdict != "unsupported":
                crop = image.crop((int(box.x1 * image.width / 1000), int(box.y1 * image.height / 1000),
                                   round(box.x2 * image.width / 1000), round(box.y2 * image.height / 1000)))
                if crop.width and crop.height:
                    close_up = image_flow(crop, 134, 127)
                    story.append(card([details, [close_up, Spacer(1, 4), small("Close-up from the inspection photo")]],
                                      [width-158, 158], background))
                else:
                    story.append(card([details], [width], background))
            else:
                story.append(card([details], [width], background))
            effect = damage_effect(finding)
            if effect:
                story.extend([heading("What it could mean", before=9), p(effect, after=5)])
            story.append(p(defect.uncertainty, 10.5, MUTED, after=6))
            if finding.review_note and finding.review_note != view["action"]:
                story.append(small(finding.review_note, after=7))
            story.append(Spacer(1, 5))
    else:
        story.append(p(view["explanation"], after=8))

    for visual in result.visualizations:
        if visual.image_data_url.startswith("data:image/jpeg;base64,"):
            data = base64.b64decode(visual.image_data_url.split(",", 1)[1])
            with Image.open(BytesIO(data)) as overlay:
                story.append(KeepTogether([heading("Reference comparison"), image_flow(overlay, width, 185),
                                           small(visual.caption, after=6)]))

    story.extend([
        heading("What to check next"),
        p(view["action"], 11, strong=True, after=5),
        p(follow_up_description(result, view), after=8),
        heading("Inspection scope", before=8),
    ])
    if view["grade"] != "Ungraded" and findings:
        story.append(p(view["explanation"], 10.5, after=6))
    for note in (*result.quality.notes, *result.analysis.notes):
        if note != view["explanation"]:
            story.append(p(note, 10, MUTED, after=4))
    if result.assessment.limitations:
        story.append(p(" ".join(result.assessment.limitations), 10, MUTED, after=5))

    # Emphasize what the current evidence can support at the end of the report.
    if view["tone"] in {"review", "alert"}:
        disposition = ("Examine the affected area in person before making a decision about "
                       "repair, purchase or continued use.")
    elif view["grade"] != "Ungraded":
        disposition = "The visual grade applies to the photographed area. Check the remaining surfaces and function separately."
    else:
        disposition = "The overall condition remains open pending additional views or a hands-on check."
    story.extend([Spacer(1, 7), card([[label("Bottom line"), p(disposition, 10.5, strong=True)]], [width], TEAL_WASH)])
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return output.getvalue()
