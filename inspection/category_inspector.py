"""Configurable checklists guide attention to visible areas."""
GENERAL = ["Visible surfaces", "Structural appearance", "Wear, stains and deformation"]
CHECKLISTS = {
    "electronics": ["Outer casing", "Screen if visible", "Keyboard or buttons if visible",
                    "Visible connectors", "Visible structural damage"],
    "footwear": ["Sole if visible", "Upper material", "Stitching", "Surface wear", "Tears or stains"],
    "furniture": ["Surface condition", "Structural appearance", "Scratches", "Cracks", "Visible damage"],
    "appliances": ["Outer housing", "Controls if visible", "Visible edges and panels", "Surface damage"],
}
ALIASES = {
    "electronics": ("electronic", "laptop", "smartphone", "phone", "tablet", "computer", "camera"),
    "footwear": ("footwear", "shoe", "sneaker", "boot", "sandal"),
    "furniture": ("furniture", "chair", "table", "desk", "sofa", "cabinet"),
    "appliances": ("appliance", "microwave", "refrigerator", "washing machine", "kettle"),
}


def category_group(category: str, product_name: str = "") -> str:
    text = f"{category} {product_name}".lower()
    for group, aliases in ALIASES.items():
        if any(alias in text for alias in aliases):
            return group
    return "general"


def inspection_criteria(category: str, product_name: str = "") -> list[str]:
    if "cable" in product_name.lower():
        return ["Connector housings", "Strain relief at both ends", "Insulation splits", "Exposed wiring"]
    if "laptop" in product_name.lower():
        return ["Display and bezel", "Hinges", "Keyboard and trackpad", "Casing and ports"]
    if any(term in product_name.lower() for term in ("phone", "tablet")) and "headphone" not in product_name.lower():
        return ["Front glass and display", "Screen-to-frame fit", "Back cover and exposed parts", "Ports and buttons"]
    if any(term in product_name.lower() for term in ("power adapter", "wall charger")):
        return ["Plug pins and alignment", "Outer casing cracks or chips", "Connector opening if visible",
                "Cable strain relief if present", "Surface marks and discoloration"]
    return list(CHECKLISTS.get(category_group(category, product_name), GENERAL))
