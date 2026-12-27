"""Evidence-constrained planning, lookup, verification, and deterministic calculation."""
import re
from dataclasses import dataclass
from decimal import Decimal, localcontext
from urllib.parse import urlsplit

from .phase2 import Phase2Workspace, indicator_series, load, quantitative_support
from .research import norm

VERSION = "kenya-evidence-v3.0"
YEAR = re.compile(r"\b(?:19|20|21)\d{2}\b")
COUNTIES = ("Baringo Bomet Bungoma Busia Elgeyo-Marakwet Embu Garissa Homa-Bay Isiolo Kajiado Kakamega "
            "Kericho Kiambu Kilifi Kirinyaga Kisii Kisumu Kitui Kwale Laikipia Lamu Machakos Makueni Mandera "
            "Marsabit Meru Migori Mombasa Murang'a Nairobi Nakuru Nandi Narok Nyamira Nyandarua Nyeri Samburu "
            "Siaya Taita-Taveta Tana-River Tharaka-Nithi Trans-Nzoia Turkana Uasin-Gishu Vihiga Wajir West-Pokot").split()
NONANNUAL = re.compile(r"\b(?:quarters?|quarterly|q[1-4]|monthly|weekly|hourly|daily|live|today|tomorrow|this minute)\b")
OUTSIDE = re.compile(r"\b(?:predict|project(?:ed|ion|ions)?|forecast|uganda|tanzania|ethiopia|rwanda|nigeria|gambia|"
                     r"households?|rural|urban|children under|per capita|nominal gdp|by sex|male|female)\b")
OUTSIDE_DOC = re.compile(r"\b(?:full text|verbatim|page\s+\d+|paragraph\s+\d+|table\s+\d+|figures?\s+\d+|"
                         r"guarantee|caused|prove|profit|exact quotation)\b")
CONFLICT = re.compile(r"\b(?:merge|blend|pool|substitute|single official|one official|one unified|reconcile into)\b")
COMPARE = r"compar\w+|change[ds]?|gap|difference|versus|vs|shif\w+|subtract|exceed\w*|between|relative|larger|smaller|higher|lower|rise|fall|grew"
META_FIELD = {
    "reporting_period": r"reporting period|survey year|reference year|period covered|period does|period was|data year|year of fieldwork",
    "publication_date": r"publish\w*|release\w*|issued|publication|appeared|imprint|came out|same year|earlier report|later report|older",
    "publisher": r"who publish\w*|which publisher|publisher name|who issued|publisher of",
}
SIGNALS = {
    "EG.ELC.ACCS.ZS": ("electrical service","electrification rate","electricity coverage","electricity connection","access to power",
                     "access to electric power","population with electricity","people with electricity","electrification share","electricity"),
    "NY.GDP.MKTP.KD.ZG": ("real output growth","annual real series","output shrank","real gdp","gdp growth rate","annual output growth","real growth"),
    "NV.AGR.TOTL.ZS": ("agricultural contribution to gdp","farm sector share of output","agricultural share",
                       "agriculture forestry and fishing","agriculture share","share of output from agriculture"),
    "facilities": ("total facilities assessed","facilities assessed","facilities visited","assessment count","health sites visited",
                   "facility visits","facilities got a visit","sites did","sites visited","facilities did the census visit","counted health facilities"),
    "dhs": ("total fertility rate","national fertility","fertility estimates","fertility","childbearing level","births per woman","total fertility"),
}
SHORT_TITLES = {
    "okr-35946":("june 2021 economic update","june 2021 kenya update"),
    "okr-43808":("public procurement and firms",),
    "okr-42215":("spatial inequality and informality","kenya firm network"),
    "okr-44775":("management of health care facilities and patient attendance",),
    "okr-37985":("managing county assets","county assets and liabilities"),
    "okr-35268":("beyond connections",),
    "dhs14":("2014 kdhs","kdhs 2014","2014 kenya dhs","2014 dhs","dhs 2014"),
    "dhs22":("2022 kdhs","kdhs 2022","2022 kenya dhs","2022 dhs","dhs 2022"),
}


def mentions(clean, phrase):
    return f" {norm(phrase)} " in f" {clean} "


def include(clean, patterns):
    return re.search(r"\b(?:" + patterns + r")\b", clean) is not None


@dataclass(frozen=True)
class Observation:
    indicator: str
    place: str
    period: str
    number: Decimal
    unit: str
    denominator: str
    population: str
    method: str
    claim: dict

    @property
    def signature(self):
        return self.indicator, self.unit, self.denominator, self.population, self.method


def reject(reason, message, status="abstained"):
    return {"status":status, "reason":reason, "mode":"Evidence check", "answer":message, "claims":[],
            "values":[], "calculation":None, "retrieved":[]}


def valid_claim(claim, docs):
    row = docs.get(claim["document"])
    if not row or urlsplit(claim["source"]).scheme != "https":
        return False
    location = claim["location"]
    if location.startswith("page "):
        return claim["source"] == row["pdf_url"].split("#")[0] + "#page=" + location.split()[-1]
    return claim["source"] == row["source_url"]


def calculation(operation, facts):
    if len(facts)<2 or len({fact.signature for fact in facts})!=1:
        return None
    nums=[fact.number for fact in facts]
    first,last=nums[0],nums[-1]
    unit=facts[0].unit
    delta_unit="percentage points" if unit.startswith("%") or unit=="annual %" else unit
    if operation in {"rank","rank_ascending"}:
        return {"operation":operation,"unit":unit,"ranking":[[fact.place,fact.period,str(fact.number)]
                for fact in sorted(facts,key=lambda fact:fact.number,reverse=operation=="rank")]}
    with localcontext() as precision:
        precision.prec=28
        if operation=="difference":
            value,unit=last-first,delta_unit
        elif operation=="absolute_difference":
            value,unit=abs(last-first),delta_unit
        elif operation in {"relative_change","yoy"} and first>0:
            value,unit=(last-first)/first*100,"% relative to the first observation"
        elif operation=="mean":
            value=sum(nums)/len(nums)
        elif operation=="mean_difference" and len(nums)>=3:
            value,unit=last-sum(nums[:-1])/len(nums[:-1]),delta_unit
        elif operation=="sum" and unit=="facilities" and len({fact.place for fact in facts})==len(facts) and all(
            fact.place!="Kenya national" for fact in facts
        ):
            value=sum(nums)
        elif operation=="share" and last>0 and 0<=first<=last and facts[-1].place=="Kenya national":
            value,unit=first/last*100,"% of assessed facilities"
        elif operation=="ratio" and last>0:
            value,unit=first/last,"ratio"
        else:
            return None
    if not value.is_finite():
        return None
    return {"operation":operation,"value":str(value),"unit":unit}


def plan_operation(clean, years):
    if include(clean,r"smallest to largest|lowest to highest|ascending|lowest first"):
        return "rank_ascending"
    if include(clean,r"rank|order from|sort|highest|lowest|largest to smallest"):
        return "rank"
    if include(clean,r"average|mean"):
        if len(years)>=3 and include(clean,COMPARE+r"|benchmark|above|below|target"):
            return "mean_difference"
        return "mean"
    if include(clean,r"sum|combined count|add up|total for both|together"):
        return "sum"
    if include(clean,r"ratio"):
        return "ratio"
    if include(clean,r"share of the national|percent(?:age)? of (?:the )?(?:national|all)|percentage associated with"):
        return "share"
    if include(clean,r"year over year|year on year|yoy"):
        return "yoy"
    if include(clean,r"relative|percent change|percentage change|as a percentage of the starting"):
        return "relative_change"
    if include(clean,r"absolute difference|absolute gap|unsigned"):
        return "absolute_difference"
    return "difference"


class EvidenceWorkspace:
    def __init__(self, store, mode):
        self.store=store
        self.mode=mode
        self.docs=store.docs
        self.publications=store.publications
        self.series=store.series

    def document_ids(self, question, clean):
        found=self.store.match_documents(question)
        aliases=[]
        for key, names in SHORT_TITLES.items():
            if key not in self.docs or key in found:
                continue
            for name in names:
                if mentions(clean,name):
                    aliases.append((clean.index(norm(name)),key))
                    break
        found+= [key for _,key in sorted(aliases)]
        return sorted(dict.fromkeys(found),key=lambda key:min(
            (clean.index(norm(alias)) for alias in (self.docs[key]["title"], *SHORT_TITLES.get(key,())) if mentions(clean,alias)),
            default=len(clean)))

    def result(self, mode, answer, claims, values, calculations=None, status="supported", reason=None, retrieved=()):
        if not claims or any(not valid_claim(item,self.docs) for item in claims):
            return reject("citation_unverified","An official source could not be verified for this answer.")
        return {"status":status, "reason":reason, "mode":mode, "answer":answer, "claims":claims, "values":values,
                "calculation":calculations, "retrieved":list(dict.fromkeys(retrieved or [(c["document"],c["location"]) for c in claims]))}

    def descriptive(self, question, clean, documents):
        if OUTSIDE_DOC.search(clean):
            return reject("outside_document_scope","The indexed material cannot verify the requested full-text or precise claim.")
        field=next((key for key,pattern in META_FIELD.items() if include(clean,pattern)),None)
        if field and documents:
            claims=[]
            values=[]
            for key in documents:
                row=self.docs[key]
                value=row.get(field)
                if value is None:
                    continue
                if field=="publication_date" and include(clean,r"year|years") and not include(clean,r"dates?|month|same year"):
                    value=value[:4]
                claims.append(self.catalogue_claim(key,"publisher catalogue",value))
                values.append({"document":key,"value":value,"location":"publisher catalogue"})
            if claims:
                gaps=len(claims)!=len(documents)
                reply="\n".join(f"{c['title']}: {c['excerpt']}." for c in claims)
                if include(clean,r"same year") and len(claims)==2:
                    reply+="\n"+("Both were published in the same year." if values[0]["value"][:4]==values[1]["value"][:4]
                                  else "They were published in different years.")
                return self.result("Publisher metadata",reply+("\nA requested field has no verified record." if gaps else ""),
                                   claims,values,status="partial" if gaps else "supported",reason="missing_metadata" if gaps else None)
        abstracts={row["id"]:row for row in self.publications}
        if documents and all(key in abstracts for key in documents) and include(
            clean,r"summari[sz]\w*|outlin\w*|study design|method|approach|abstract|overview|topic|in scope|focus|examin\w*|"
            r"investigat\w*|cover\w*|subject|scope|research question|look at"
        ) and not include(clean,r"how many|how much|exact amount|effect size|findings|proved|specific results"):
            claims=[self.catalogue_claim(key,"publisher abstract",abstracts[key]["summary"]) for key in documents]
            return self.result("Publisher-abstract retrieval","\n\n".join(f"{x['title']}\n{x['excerpt']}" for x in claims),
                               claims,[{"document":c["document"],"location":c["location"],"value":c["excerpt"]} for c in claims])
        if documents and self.mode=="local" and include(clean,r"passage|excerpt|section|verbatim") and not include(clean,r"prove|recommend"):
            result,hits=self.store.ask(question,documents=documents)
            if result["claims"] and result["mode"]=="local extractive":
                return self.result("Local PDF passage",result["answer"],result["claims"],result.get("values",[]),
                                   retrieved=[(h.chunk.document,h.chunk.location) for h in hits])
        return reject("unresolved_question","Name a publication or a covered indicator and its population and period.","clarification")

    def catalogue_claim(self, key, location, excerpt):
        doc=self.docs[key]
        return dict(document=key,title=doc["title"],source=doc["source_url"],location=location,excerpt=excerpt,
                    publisher=doc["publisher"],kind="metadata" if location=="publisher catalogue" else "abstract")

    def lookup(self, signal, place, year):
        series=next((item for item in self.series if item["code"]==signal),None)
        if series:
            if place!="Kenya" or year not in series["values"]:
                return []
            unit=series["unit"]
            # Within a locked indicator, metadata definitions and population apply to all annual rows.
            return [Observation(signal,place,year,Decimal(series["values"][year]),unit,
                unit,series["geography"]+" "+series["definition"],series["id"],quantitative_support(series,year))]
        indicator="total facilities assessed" if signal=="facilities" else "total fertility rate"
        found=[]
        for fact in self.store.observations:
            if (fact["place"],fact["period"],fact["indicator"])!=(place,year,indicator):
                continue
            doc=self.docs[fact["document"]]
            if fact["sha256"]!=doc["sha256"]:
                continue
            anchor=f"page {fact['page']}"
            claim=dict(document=doc["id"],title=doc["title"],publisher=doc["publisher"],location=anchor,kind="table",
                        source=doc["pdf_url"].split("#")[0]+f"#page={fact['page']}",
                        excerpt=f"{fact['locator']} | {place}, {year}: {fact['value']} {fact['unit']}")
            found.append(Observation(signal,place,year,Decimal(fact["value"]),fact["unit"],fact["population"],
                                     fact["population"],fact["method"],claim))
        return found

    def ask(self, question):
        clean=norm(question)
        if not 6<=len(question)<=650:
            return reject("invalid_length","Enter a research question up to 650 characters.","clarification")
        docs=self.document_ids(question,clean)
        years=list(dict.fromkeys(YEAR.findall(clean)))
        counties=sorted((name.replace("-"," ") for name in COUNTIES if mentions(clean,name)),key=lambda n:clean.index(norm(n)))
        signals=[series["code"] for series in self.series if any(mentions(clean,alias) for alias in
                 (*series["aliases"],*SIGNALS.get(series["code"],())))]
        if any(mentions(clean,synonym) for synonym in SIGNALS["facilities"]):
            signals.append("facilities")
        if any(mentions(clean,synonym) for synonym in SIGNALS["dhs"]) and (
            include(clean,r"dhs|kdhs|demographic survey|demographic and health survey|2014 and 2022") or
            ("SP.DYN.TFRT.IN" not in signals and include(clean,r"national|kenya"))
        ):
            signals.append("dhs")
        if NONANNUAL.search(clean) or OUTSIDE.search(clean):
            return reject("incompatible_scope","The requested place, population or time frequency is outside the verified evidence.")
        if docs and include(clean,r"publication date|publication year|reporting period|survey year|reference year|data year|which publisher"):
            return self.descriptive(question,clean,docs)
        if not signals:
            return self.descriptive(question,clean,docs)
        if CONFLICT.search(clean) and not (set(signals)=={"dhs","SP.DYN.TFRT.IN"} and
            include(clean,r"each|both|separate|differs|differ") and not include(clean,r"merge|blend|pool|single official|one official")):
            return reject("incompatible_sources","Separate source estimates and methods before drawing a comparison.")
        if not years:
            return reject("missing_period","Specify the year or years you want to compare.","clarification")
        if len(years)>6:
            return reject("too_many_periods","Choose up to six specific annual observations.","clarification")
        if len(signals)>1:
            if set(signals)=={"dhs","SP.DYN.TFRT.IN"} and len(years)==1 and include(clean,r"each|both|separate|differs|differ"):
                facts=[fact for signal in ("dhs","SP.DYN.TFRT.IN") for fact in self.lookup(signal,"Kenya",years[0])]
                if len(facts)==2:
                    return self.compose(facts,None,"Survey and modelled estimates use different methods. Both source values are shown separately.")
            return reject("incompatible_indicators","The indicators use distinct definitions or denominators. Ask about one series at a time.")
        signal=signals[0]
        operation=plan_operation(clean,years)
        if signal=="facilities":
            if not counties and not include(clean,r"national|nationwide|countrywide|kenya"):
                return reject("missing_geography","Name the county or request Kenya's national facility count.","clarification")
            places=counties or ["Kenya national"]
            if operation=="share" and len(counties)==1:
                places=places+["Kenya national"]
            if len(places)>1 and len(years)>1:
                return reject("ambiguous_grid","Specify one year for the county comparison.","clarification")
        else:
            if counties:
                return reject("wrong_geography","The requested indicator is available for Kenya nationally.")
            if not include(clean,r"kenya|kenyan") and not (signal=="dhs" and (docs or include(clean,r"kdhs|kenyan demographic survey"))):
                return reject("missing_geography","Specify Kenya for these national series.","clarification")
            places=["Kenya"]
        if signal=="EG.ELC.ACCS.ZS" and include(clean,r"generation|production|installed capacity|renewable share|energy mix"):
            return reject("incompatible_indicator","Electricity access does not measure generation or installed capacity.")
        if len(places)==2 and operation in {"difference","relative_change","absolute_difference"} and include(clean,r"more.* than|greater.* than|minus"):
            places.reverse()
        if signal!="facilities" and len(years)==2 and operation=="difference" and include(clean,r"minus"):
            years.reverse()
        if operation=="yoy" and len(years)==1:
            years.insert(0,str(int(years[0])-1))
        if operation=="yoy" and (len(years)!=2 or int(years[1])-int(years[0])!=1):
            return reject("nonconsecutive_yoy","A year-over-year comparison requires consecutive annual observations.")
        components=[self.lookup(signal,place,year) for place in places for year in years]
        if any(len(group)>1 for group in components):
            return reject("conflicting_records","Multiple source records match the same measure. Specify the source.")
        facts=[group[0] for group in components if group]
        if not facts:
            return reject("missing_evidence","There is no verified observation for this place and period.")
        if any(not group for group in components):
            return self.compose(facts,None,"Some requested observations are unavailable. No comparison was calculated.","partial","missing_observations")
        if len(facts)==1:
            if include(clean,r"year over year|year on year|change|difference|between|versus|ratio|average|mean|sum|rank|higher|lower|"
                               r"above average|below average|threshold|target|why|cause\w*|recovery|forecast|project\w*"):
                return reject("missing_comparator","A comparison or explanation requires additional evidence.","clarification")
            return self.compose(facts)
        if operation in {"difference","absolute_difference","relative_change","ratio","yoy","share"} and len(facts)!=2:
            return reject("ambiguous_arithmetic","Specify two observations or ask for an explicit mean or ranking.","clarification")
        if operation=="difference" and not include(clean,COMPARE+r"|more|less") and not counties:
            return self.compose(facts)
        calc=calculation(operation,facts)
        if calc is None:
            return reject("calculation_invalid","These observations do not share compatible definitions or a valid baseline.")
        return self.compose(facts,calc)

    def compose(self, facts, calc=None, note="", status="supported", reason=None):
        claims=[fact.claim for fact in facts]
        values=[{"document":c["document"],"location":c["location"],"value":str(f.number),
                 "unit":f.unit,"place":f.place,"period":f.period} for f,c in zip(facts,claims)]
        sentences=[c["excerpt"] for c in claims]
        if calc and calc["operation"] in {"rank","rank_ascending"}:
            sentences.append("Ranking: "+", ".join(f"{place} {period}: {value}" for place,period,value in calc["ranking"]))
        elif calc:
            sentences.append(f"{calc['operation'].replace('_',' ').capitalize()}: {Decimal(calc['value']):.6f} {calc['unit']}.")
        if note:
            sentences.append(note)
        return self.result("Verified structured evidence","\n".join(sentences),claims,values,calc,status,reason)


def workspace(mode="public", private=None, local_indicators=None):
    if mode not in {"public","local"} or (mode=="public" and (private is not None or local_indicators is not None)):
        raise ValueError("Public mode cannot access local sources")
    publications=load("cleared-publications.json")
    series=indicator_series(local_indicators)
    if any(item["rights_url"].rstrip("/")!="https://creativecommons.org/licenses/by/3.0/igo" for item in publications):
        raise ValueError("Unverified public publication permission")
    if mode=="public" and any(not item["public"] for item in series):
        raise ValueError("Unverified public indicator permission")
    store=Phase2Workspace(publications,series,private)
    return EvidenceWorkspace(store,mode)
