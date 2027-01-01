"""Turn inspection records into readable product and condition explanations."""
import re


PRODUCT_CONTEXT = {
    "laptop": (
        "A laptop combines a portable computer, a hinged display and a built-in keyboard. "
        "The display and its bezel form the upper assembly, while the keyboard, trackpad "
        "and most ports sit in the base. A model number on the base label can help identify which "
        "replacement parts and accessories fit this unit."
    ),
    "power_adapter": (
        "A wall charger converts power from a wall outlet into the output used by a compatible device. "
        "The plug pins connect to the outlet, the housing encloses the electronics and the output "
        "connector attaches to the charging cable or device. The adapter label identifies its rated "
        "input and output, which are relevant when checking compatibility."
    ),
    "usb_cable": (
        "A USB cable may carry power, data or both, depending on its design. The plug housings "
        "protect the connectors, the outer jacket covers the conductors, and the strain relief "
        "reduces bending where the cable meets each plug. Connector shape helps identify the "
        "type, while the cable's power and data ratings require its specifications."
    ),
    "phone": (
        "A mobile phone combines a touchscreen, cameras and wireless communication in a handheld "
        "device. The screen, frame and charging port serve different functions. A close-up of "
        "each area helps tell cosmetic marks on the case from faults that may affect normal use."
    ),
    "tablet": (
        "A tablet uses a large touchscreen as its main display and control surface. Its edges house "
        "the buttons and ports, and the rear cover protects the body. The screen, frame and port "
        "areas are each worth a close view when assessing physical condition."
    ),
    "monitor": (
        "A computer monitor displays a signal from a compatible device. The panel presents the image, "
        "the bezel surrounds it and the rear inputs connect it to the source. The condition of the "
        "panel, housing, stand and connectors can be evaluated separately."
    ),
    "television": (
        "A television combines a display with inputs and controls for entertainment sources. "
        "The display panel, surrounding bezel, stand and rear connectors are separate assemblies. "
        "Close-ups of the panel and casing help locate visible wear or breakage."
    ),
    "bottle": (
        "A bottle holds liquids in a body that narrows to an opening. A compatible cap or closure "
        "seals the opening, and the base supports the bottle when upright. Views of the rim, closure "
        "and base help reveal chips or cracks that can be hidden in a front photo."
    ),
}

FOLLOW_UP_CONTEXT = {
    "laptop": (
        "Include the full display and its bezel in the next photo so the location and extent of any "
        "marks are clear. Photograph the hinge, port edges and underside separately. These views can "
        "help distinguish a display-only issue from visible damage elsewhere on the laptop."
    ),
    "power_adapter": (
        "Photograph the unplugged adapter from both ends so the plug pins, output connector and "
        "housing seams are visible. Include a close view of the rating label to document the input "
        "and output markings for this unit."
    ),
    "usb_cable": (
        "Lay the cable out in even light so both connectors, the bends at the ends and the full "
        "length of the jacket are visible. Add a close-up of any gap, kink or split to show exactly "
        "which part of the cable is affected."
    ),
    "phone": (
        "Capture the front and back separately, then take a side view along the frame and a close-up "
        "of the charging port. These angles help locate damage around the screen, edges or connector."
    ),
    "bottle": (
        "Photograph the rim, closure and base from separate angles. A close-up can show whether "
        "a mark sits on the label, on the outside surface or at the edge of the opening."
    ),
}

DAMAGE_EFFECTS = (
    (r"detached screen assembly",
     "A separated display can expose internal parts and leave the screen or its ribbon cable unsupported. "
     "A close inspection can establish which components are still attached and which parts need repair."),
    (r"(?:screen|display|lcd).*(?:fracture|crack|damage)|(?:fracture|crack).*(?:screen|display|lcd)",
     "A fractured display panel can obscure part of the picture or leave lines and dark patches. "
     "Surface glass damage and panel damage call for different repairs. A close view of the "
     "screen surface can help a technician determine which layer is affected."),
    (r"(?:cracked|shattered) glass|glass crack",
     "A break in the outer glass may affect how the surface feels or responds to touch on a "
     "touchscreen. A side-angle close-up can help locate the break and show how far it extends."),
    (r"torn material|torn fabric|ripped seam",
     "A tear at a seam can affect how the material holds together. A close-up from both sides "
     "can show whether the fabric, the stitching or both are affected."),
    (r"damaged insulation|exposed wire|fray",
     "A split in the outer jacket can reduce the cable's protection where it bends. "
     "A close-up can show whether the outer jacket alone is marked or whether a conductor is visible."),
    (r"damaged plug|bent pin|damaged connector",
     "Damage around a connector may affect how it seats. A straight-on view and a side view "
     "can show the alignment of the pins or contacts."),
    (r"surface scratch|\bscratch(?:es)?\b",
     "A shallow mark can be cosmetic. Its depth and location affect whether it interferes with normal "
     "use. A close-up under even light can help distinguish it from a deeper cut or crack."),
    (r"\bdent(?:s|ed)?\b",
     "A dent changes the shape of the outer surface. Check nearby seams and moving parts "
     "for changes in fit or alignment."),
)


def product_description(result, view):
    """Include type-level context and values recorded for the inspected unit."""
    recognition = result.recognition
    context = PRODUCT_CONTEXT.get(view["product_id"], view["overview"])
    if not context:
        context = ("The photo shows a product whose type still requires confirmation." if recognition.needs_confirmation
                   else "The inspection records visual observations for the product shown in the photo.")

    labels = {"brand": "brand", "model_name": "model", "specifications": "specification markings"}
    identity = [f"{labels[field['key']]} “{field['value']}”" for field in view["fields"]
                if field["key"] in labels and field["value"]]
    paragraphs = [context]
    if identity:
        details = identity[0] if len(identity) == 1 else ", ".join(identity[:-1]) + " and " + identity[-1]
        paragraphs.append(f"The record for this unit identifies {details}. "
                          "Check values read from a photograph against the printed label when confirming the unit.")
    if recognition.visible_components:
        paragraphs.append("Components identified in the photo include "
                          + ", ".join(recognition.visible_components) + ".")
    missing = []
    if not recognition.manufacturer:
        missing.append("the manufacturer name")
    if not recognition.made_in:
        missing.append("the “Made in” marking")
    if missing:
        markings = " and ".join(missing)
        paragraphs.append(f"A close-up of {markings} on the unit or its packaging can fill in the missing details.")
    return paragraphs


def condition_description(result, view):
    if result.view_rects:
        return result.assessment.explanation
    if view["supported"]:
        text = ("The inspection found visible evidence of damage in the photographed area. "
                "The assessment describes its location and the factors that may affect use.")
        if view["possible"]:
            text += " Other observations still need a clearer view."
        return text
    if view["possible"]:
        if view["possible"] == 1:
            return ("The inspection flagged one area for review. The photo provides a basis for a closer "
                    "look, and the damage assessment describes the pattern and what could explain it.")
        return ("The inspection flagged multiple signs of possible damage. The damage assessment describes the "
                "evidence for each finding and where additional photos could clarify the condition.")
    if view["grade"] != "Ungraded":
        return ("The visual check found no supported damage in the photographed area. Review the other "
                "sides and assess the product’s function separately for a fuller picture of its condition.")
    if result.screening == "no_signal":
        return ("The preliminary check found no obvious damage pattern. Small marks and areas outside "
                "the frame still need a closer view before the overall condition can be assessed.")
    return ("The available inspection evidence leaves the product’s condition unresolved. Use the "
            "scope and follow-up below to identify what needs another look.")


def follow_up_description(result, view):
    """Describe additional views relevant to the selected product."""
    context = FOLLOW_UP_CONTEXT.get(view["product_id"])
    if context:
        return context
    areas = [area[0].lower() + area[1:] for area in result.criteria if area]
    if areas:
        return "Add close-ups in even light, paying particular attention to " + ", ".join(areas) + "."
    return "Add a clear view of each side and a close-up of the area of concern."


def damage_effect(finding):
    """Explain a possible consequence only when it relates to the recorded finding."""
    if finding.verdict == "unsupported":
        return ""
    defect = finding.defect
    name = re.sub(r"[_-]", " ", defect.name.lower())
    # Use the location to distinguish, for example, a screen crack from a casing crack.
    if re.search(r"\b(?:crack|cracked|fracture)\b", name) and re.search(r"\b(?:display|screen)\b", defect.location.lower()):
        name += " display"
    return next((effect for pattern, effect in DAMAGE_EFFECTS if re.search(pattern, name)), "")
