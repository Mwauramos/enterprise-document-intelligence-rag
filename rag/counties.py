"""Normalize selected labelled county rows, retaining the PDF page anchor."""
import re

INDICATORS = {
    "drinking water": ("Household population with access to at least basic drinking water", "%"),
    "sanitation": ("Household population with at least basic sanitation", "%"),
    "clean fuels": ("Household population relying on clean fuels", "%"),
    "women with no formal education": ("Women age 15-49 with no formal education", "%"),
    "men with no formal education": ("Men age 15-49 with no formal education", "%"),
    "total fertility rate": ("Total fertility rate", "children per woman"),
    "births delivered by a skilled provider": ("Births delivered by a skilled provider", "%"),
}


def county_rows(lines):
    cleaned = [line.strip() for line in lines]
    county = next((line.removesuffix(" County") for line in cleaned if re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z]+)? County", line)), "")
    if not county:
        return
    for label, (prefix, units) in INDICATORS.items():
        row = next((line for line in cleaned if line.startswith(prefix)), "")
        found = re.search(r"(?<!\S)([<>]?\d+(?:\.\d+)?)\s+([<>]?\d+(?:\.\d+)?)$", row)
        if found:
            local, national = found.groups()
            yield county, label, units, local, national
