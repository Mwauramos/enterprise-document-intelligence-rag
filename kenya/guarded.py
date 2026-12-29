"""Conservative preview wrapper. Historical evaluation imports phase3 unchanged."""
import re
from . import phase3

VERSION = "kenya-preview-guard-2"


class Guarded(phase3.EvidenceWorkspace):
    def ask(self, question):
        q = phase3.norm(question)
        has = lambda pattern: re.search(r"\b(?:" + pattern + r")\b", q)
        if has(r"electricity|electrification|electric|power") and has(
                r"generat\w*|capacit\w*|installed|mw|gw|kw|kwh|gwh|mwh|megawatts?|kilowatts?|"
                r"outages?|supply|consumption|prices?|costs?|bills?|charges?|tariffs?|production|demand|renewable"):
            return phase3.reject("wrong_indicator", "The series measures population access to electricity. Please request access as a population percentage.")
        if has(r"gdp|output|agricultur\w*") and has(
                r"levels?|shillings?|usd|dollars?|kes|ksh|billions?|millions?|constant prices|absolute value|amount in"):
            return phase3.reject("wrong_unit", "Only annual real GDP growth and the agricultural share of GDP are available here.")
        if has(r"fertility|births per woman|childbearing") and has(
                r"pool\w*|merg\w*|mix\w*|combin\w*|blend\w*|averag\w*|mean|weighted|harmoni[sz]\w*|consolidat\w*|unified|single figure"):
            return phase3.reject("incompatible_sources", "Ask for each fertility estimate separately with its source and period.")
        years = set(phase3.YEAR.findall(q))
        yoy = has(r"year over year|year on year|yoy")
        comparison = has(
                r"increas\w*|decreas\w*|chang\w*|gains?|improv\w*|declin\w*|drop\w*|fell|grew|rose|rise|fall|difference|higher|lower|grown|went up|went down")
        if yoy and has(r"percentage points?|points?|pp"):
            if len(years) != 1:
                return phase3.reject("missing_baseline", "Specify one target year for the annual difference.", "clarification")
            year = int(next(iter(years)))
            question = re.sub(r"(?i)\b(?:year[ -]over[ -]year|year[ -]on[ -]year|yoy)\b", "difference", question)
            question = phase3.YEAR.sub(f"{year-1} and {year}", question)
        if comparison and len(years) < 2 and not (yoy and years):
            return phase3.reject("missing_baseline", "Please specify both the baseline and comparison years.", "clarification")
        return super().ask(question)


def workspace(mode="public", private=None, local_indicators=None):
    source = phase3.workspace(mode, private, local_indicators)
    return Guarded(source.store, source.mode)
