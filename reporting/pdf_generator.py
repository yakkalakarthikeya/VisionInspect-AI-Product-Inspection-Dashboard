"""Generate a paginated PDF from the stored, validated inspection."""
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as PDFImage, Table, TableStyle, CondPageBreak
from PIL import Image
from inspection.schemas import InspectionResult

TITLE = "AI-Based General-Purpose Product Inspection and Condition Assessment System"


def generate_pdf(identifier: str, date: str, image: Image.Image, result: InspectionResult) -> bytes:
    output = BytesIO()
    doc = SimpleDocTemplate(output, rightMargin=45, leftMargin=45, topMargin=42, bottomMargin=44,
                            title="Visual Condition Assessment", author="Product Inspection System")
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="SmallNote", parent=styles["BodyText"], fontSize=9, leading=13))
    styles.add(ParagraphStyle(name="ReportBody", parent=styles["BodyText"], alignment=TA_LEFT,
                              leading=13, spaceAfter=4, splitLongWords=True))
    def p(value, style="ReportBody"):
        return Paragraph(escape(str(value)).replace("\n", "<br/>"), styles[style])
    story = [p("Visual Condition Assessment", "Title"), p(TITLE, "SmallNote"), Spacer(1, 12)]
    rows = [["Inspection ID", identifier], ["Date (UTC)", date],
            ["Product", result.recognition.product_name], ["Category", result.recognition.category],
            ["Image quality", result.quality.status], ["Visual grade", result.assessment.grade]]
    table = Table([[p(a, "SmallNote"), p(b, "SmallNote")] for a, b in rows],
                  colWidths=[105, doc.width - 105], hAlign="LEFT")
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e8eef4")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                               ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.lightgrey)]))
    story.extend([table, Spacer(1, 14)])
    image_bytes = BytesIO()
    image.save(image_bytes, format="PNG")
    image_bytes.seek(0)
    scale = min(doc.width / image.width, 2.1 * inch / image.height, 1)
    story.extend([PDFImage(image_bytes, width=image.width * scale, height=image.height * scale),
                  Spacer(1, 12), p("Assessment", "Heading2"), p(result.assessment.explanation),
                  p("Findings", "Heading2")])
    if not result.findings:
        story.append(p("No findings were returned." if not result.analysis.complete else
                       "No significant defect was detected in the supplied view."))
    for i, finding in enumerate(result.findings, 1):
        d = finding.defect
        story.extend([p(f"{i}. {d.name} · {d.severity} · {finding.verdict}", "Heading3"),
                      p(f"Approximate location: {d.location}"), p(d.description),
                      p(f"Evidence: {d.evidence}"), p(f"Review ({finding.confidence} confidence): {finding.review_note}"),
                      p(f"Uncertainty: {d.uncertainty}", "SmallNote")])
    for visual in result.visualizations:
        if visual.image_data_url.startswith("data:image/jpeg;base64,"):
            import base64
            data = base64.b64decode(visual.image_data_url.split(",", 1)[1])
            with Image.open(BytesIO(data)) as overlay:
                scale = min(doc.width / overlay.width, 2.1 * inch / overlay.height, 1)
                width, height = overlay.width * scale, overlay.height * scale
            story.extend([CondPageBreak(160), p("PatchCore anomaly map", "Heading2"),
                          PDFImage(BytesIO(data), width=width, height=height), p(visual.caption, "SmallNote")])
    story.extend([CondPageBreak(180), p("Inspection notes", "Heading2"),
                  p("Recognition uncertainty: " + result.recognition.uncertainty),
                  p("Visible components: " + (", ".join(result.recognition.visible_components) or "None identified")),
                  p("Checklist: " + ", ".join(result.criteria)),
                  p("Image notes: " + ("; ".join(result.quality.notes) or "No quality warnings")),
                  p("Analysis notes: " + ("; ".join(result.analysis.notes) or "None")),
                  p(f"Inference time: {result.elapsed_seconds:.2f} seconds", "SmallNote"),
                  p("Limitations", "Heading2")])
    story.extend(p(note, "SmallNote") for note in result.assessment.limitations)
    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 9)
        canvas.setFillColor(colors.grey)
        canvas.drawRightString(_doc.pagesize[0] - 45, 24, f"Page {_doc.page}")
        canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()
