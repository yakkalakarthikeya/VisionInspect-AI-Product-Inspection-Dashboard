"""Combine independently analyzed angles without treating a collage as model input."""
from PIL import Image, ImageDraw

from inspection.schemas import Analysis, Box


def combine_views(images, results):
    base = results[0]
    cell_width = max(image.width for image in images)
    cell_height = max(image.height for image in images) + 36
    width = 2 * cell_width
    height = ((len(images) + 1) // 2) * cell_height
    sheet = Image.new("RGB", (width, height), "#e6ebee")
    draw = ImageDraw.Draw(sheet)
    rects, findings, notes, visuals = [], [], [], []
    for index, (image, result) in enumerate(zip(images, results)):
        x, y = (index % 2) * cell_width, (index // 2) * cell_height + 36
        label = f"Angle {index + 1}"
        draw.text((x + 8, y - 28), label, fill="#173857", font_size=19)
        sheet.paste(image, (x, y))
        rects.append((x, y, image.width, image.height))
        for finding in result.findings:
            defect = finding.defect
            box = defect.box
            if box:
                left = int((1000 * x + box.x1 * image.width) / width)
                top = int((1000 * y + box.y1 * image.height) / height)
                right = min(1000, max(left + 1, round((1000 * x + box.x2 * image.width) / width)))
                bottom = min(1000, max(top + 1, round((1000 * y + box.y2 * image.height) / height)))
                box = Box(x1=left, y1=top, x2=right, y2=bottom)
            defect = defect.model_copy(update={"box": box, "location": f"{label} · {defect.location}"[:200]})
            findings.append(finding.model_copy(update={"defect": defect}))
        notes.extend(f"{label} · {note}" for note in (*result.quality.notes, *result.analysis.notes))
        visuals.extend(v.model_copy(update={"caption": f"{label} · {v.caption}"}) for v in result.visualizations)

    findings.sort(key=lambda finding: {"supported": 0, "uncertain": 1, "unsupported": 2}[finding.verdict])
    findings = findings[:20]
    visible = [f for f in findings if f.verdict != "unsupported"]
    incomplete = any(not r.analysis.complete and r.screening != "no_signal" for r in results)
    screening = "flagged" if visible else "limited" if incomplete else "no_signal"
    explanation = ("Review the findings by angle. Overall grading is unavailable for this combined report."
                   if visible else "Some views could not be assessed. Retake the affected angles."
                   if incomplete else "No obvious damage was flagged in the assessed views.")
    return sheet, base.model_copy(update={
        "view_rects": rects,
        "analysis": Analysis(complete=False, defects=[f.defect for f in findings], notes=notes[:20]),
        "quality": base.quality.model_copy(update={"width": width, "height": height,
            "status": "warning" if any(r.quality.status == "warning" for r in results) else "usable", "notes": []}),
        "assessment": base.assessment.model_copy(update={"grade": "Insufficient Evidence", "explanation": explanation,
            "limitations": ["This inspection covers the visible areas in the submitted photographs.",
                            "Function, safety, internal condition and unseen surfaces require separate checks."]}),
        "findings": findings, "visualizations": visuals, "screening": screening,
        "elapsed_seconds": round(sum(r.elapsed_seconds for r in results), 3),
        "next_step": visible[0].review_note if visible else "",
    })
