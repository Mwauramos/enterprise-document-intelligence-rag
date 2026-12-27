"""Page-aware search and conservative, evidence-first research responses."""
from collections import defaultdict
from decimal import Decimal
import json
import re
from hashlib import sha256
from urllib.parse import urldefrag

from rag.search import SearchIndex,terms
from rag.types import Chunk,Hit
from .acquire import DATA

REFUSE=re.compile(r"\b(?:confidential|private|personal phone|projected exact|next decade|current live|predict the exact)\b",re.I)
COMPARE=re.compile(r"\b(compare|difference|change|versus|vs|between)\b",re.I)
META={
    "publication_date":re.compile(r"publication (?:date|year)|(?:when|what year).{0,90}(?:published|issued|released)|imprints?",re.I),
    "publisher":re.compile(r"which (?:publisher|institution)|who published|publishing institution",re.I),
    "reporting_period":re.compile(r"reporting period|period (?:covered|does)|which year.*(?:covered|reporting)",re.I),
    "geography":re.compile(r"geographic coverage|geographic scope|which areas",re.I),
}


def norm(text):
    return " ".join(re.findall(r"[a-z0-9]+",text.casefold()))


def load_observations(path=DATA/"observations.json"):
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf8"))


def extract_citation(chunk,meta,score):
    place=chunk.location
    match=re.fullmatch(r"page (\d+)",place)
    link=(urldefrag(meta["pdf_url"]).url+"#page="+match[1]) if match else meta["source_url"]
    return {"document":chunk.document,"title":meta["title"],"publisher":meta["publisher"],"publication_date":meta["publication_date"],
            "reporting_period":meta["reporting_period"],"location":place,"source":link,"score":round(score,6),
            "kind":chunk.kind,"excerpt":chunk.text}


def compare_observations(rows,percentage_change=False):
    if len(rows)!=2:
        return None
    left,right=rows
    fields=("indicator","unit","population","method")
    if any(not left.get(key) or left.get(key)!=right.get(key) for key in fields):
        return None
    if left["period"]==right["period"] and left["place"]==right["place"]:
        return None
    first,second=Decimal(str(left["value"])),Decimal(str(right["value"]))
    delta=second-first
    if percentage_change:
        if first==0:
            return None
        return (delta/first*100, "percent change relative to first value")
    return (delta,"percentage points" if left["unit"]=="%" else left["unit"])


class Workspace:
    def __init__(self,store,dense=True,observations=None):
        docs={}
        for item in store.documents():
            docs[item["id"]]=item
        self.docs=docs
        source=[chunk for chunk in store.chunks("structure")
                if docs[chunk.document].get("access")!="cleared_public_demo"
                or chunk.location in {f"page {page}" for page in docs[chunk.document]["allowed_pdf_pages"]}]
        self.scoped=defaultdict(list)
        for part in source:
            self.scoped[part.document].append(part)
        self.observations=[row for row in (load_observations() if observations is None else observations)
                           if row["document"] in self.docs and row["sha256"]==self.docs[row["document"]]["sha256"]
                           and (self.docs[row["document"]].get("access")!="cleared_public_demo"
                                or row["page"] in self.docs[row["document"]]["allowed_pdf_pages"])]
        self.virtual=[]
        for doc in docs.values():
            for field in META:
                value=doc.get(field)
                if not value:
                    continue
                self.virtual.append(self.structured(doc["id"],"publisher catalogue",field,str(value),kind="metadata"))
        for item in self.observations:
            self.virtual.append(self.observation_chunk(item))
        self.chunks=self.virtual+source
        # The existing index retains BM25, dense TF-IDF/SVD and RRF implementations.
        self.index=SearchIndex(self.chunks) if dense else SearchIndex([])

    def structured(self,doc,location,field,value,kind):
        meta=self.docs[doc]
        checksum=sha256((doc+location+field+str(value)).encode()).hexdigest()
        return Chunk(checksum,doc,meta["sha256"][:16],meta["title"],
                     int(meta["publication_date"][:4]) if meta["publication_date"] else 0,meta["publisher"],
                     meta["source_url"],location,field,kind,checksum,str(value))

    def observation_chunk(self,item):
        label=f'{item["indicator"]} | {item["place"]} | {item["period"]} | {item["population"]}'
        return self.structured(item["document"],"page "+str(item["page"]),label,
                               f'{label}: {item["value"]} {item["unit"]}',"structured_table")

    def match_documents(self,question,selected=()):
        if selected:
            return list(dict.fromkeys(key for key in selected if key in self.docs))
        query=norm(question)
        matches=[]
        # Exact publisher-title matches. Scan in mention order so comparison values are ordered.
        for row in self.docs.values():
            title=norm(row["title"])
            if title and (match:=re.search(r"(?:^| )"+re.escape(title)+r"(?: |$)",query)):
                matches.append((match.start(),-len(title),row["id"]))
        if not matches:
            for segment in re.findall(r'["“]([^"”]+)["”]',question):
                expected=norm(segment)
                for key,row in self.docs.items():
                    if expected==norm(row["title"]):
                        matches.append((question.index(segment),-len(expected),key))
        result=[]
        occupied=set()
        for position,_,key in sorted(matches):
            if position not in occupied and key not in result:
                occupied.add(position)
                result.append(key)
        return result

    def search(self,question,mode="hybrid",k=10,rerank=True,scoped=True,documents=()):
        exact=self.match_documents(question,documents)
        base=self.index.search(question,mode=mode,k=k,rerank=rerank,documents=exact if scoped else ())
        if not scoped:
            return base
        field=next((key for key,expression in META.items() if expression.search(question)),None)
        privileged=[]
        if field and exact:
            privileged=[Hit(chunk,1.0) for key in exact for chunk in self.virtual
                        if chunk.document==key and chunk.section==field and chunk.kind=="metadata"]
        facts=self.match_observations(question,exact)
        privileged.extend(Hit(self.observation_chunk(item),.98) for item in facts)
        used=set()
        results=[]
        for hit in privileged+base:
            pair=(hit.chunk.document,hit.chunk.location)
            if pair not in used:
                used.add(pair)
                results.append(hit)
        return results[:k]

    def match_observations(self,query,docs=()):
        q=norm(query)
        result=[]
        for item in self.observations:
            if docs and item["document"] not in docs:
                continue
            aliases=item.get("aliases",[])+[item["indicator"]]
            if any(re.search(r"(?:^| )"+re.escape(norm(alias))+r"(?: |$)",q) for alias in aliases):
                if norm(item["place"]) in q and norm(item["period"]) in q:
                    result.append(item)
        return result

    def ask(self,question,mode="hybrid",rerank=True,scoped=True,documents=()):
        exact=self.match_documents(question,documents)
        field=next((key for key,expression in META.items() if expression.search(question)),None)
        refuse={"status":"abstained","mode":"local extractive","answer":"The indexed evidence is insufficient or ambiguous. Specify the publication, indicator, location and period.","claims":[]}
        if not 6<=len(question)<=600 or REFUSE.search(question):
            return refuse,[]
        hits=self.search(question,mode=mode,rerank=rerank,scoped=scoped,documents=documents)
        if field:
            claims=[extract_citation(hit.chunk,self.docs[hit.chunk.document],hit.score)
                    for hit in hits if hit.chunk.kind=="metadata" and hit.chunk.section==field and hit.chunk.document in exact]
            if not exact or len(claims)!=len(exact) or (COMPARE.search(question) and len(exact)<2):
                return refuse,hits
            rows=[{"document":item["document"],"value":item["excerpt"]} for item in claims]
            return {"status":"supported","mode":"publisher catalogue","answer":"\n".join(
                f'{item["title"]}: {item["excerpt"]}' for item in claims),"claims":claims,"values":rows},hits
        observed=self.match_observations(question,exact)
        if observed:
            ordering=lambda item:(norm(question).find(norm(item["place"])),norm(question).find(norm(item["period"])))
            observed=sorted(observed,key=ordering)
            def observation_answer(items,change=None):
                claims=[extract_citation(self.observation_chunk(item),self.docs[item["document"]],1) for item in items]
                lines=[x["excerpt"] for x in claims]
                if change:
                    lines.append(f"Second minus first: {change[0]:.4g} {change[1]}.")
                return {"status":"supported","mode":"structured extractive","answer":"\n".join(lines),
                        "claims":claims,"values":[{"document":x["document"],"value":str(x["value"])} for x in items],
                        "difference":str(change[0]) if change else None}
            if COMPARE.search(question):
                delta=compare_observations(observed, bool(re.search(r"percent(?:age)? change",question,re.I)))
                return (observation_answer(observed,delta) if delta is not None else refuse),hits
            if len(observed)==1:
                return observation_answer(observed),hits
            return refuse,hits
        if COMPARE.search(question) or re.search(r"\b(?:how many|percent(?:age)?|rate|amount|what was the|value)\b",question,re.I):
            return refuse,hits
        relevant=set(terms(question))
        for key in exact:
            relevant-=set(terms(self.docs[key]["title"]))
        if len(relevant)<2 or not hits:
            return refuse,hits
        for hit in hits:
            block=hit.chunk
            if block.kind not in {"text","ocr","table"} or exact and block.document not in exact:
                continue
            for fragment in re.split(r"(?<=[.!?])\s+(?=[A-Z])",block.text):
                match=relevant & set(terms(fragment))
                if 35<=len(fragment)<=540 and len(match)>=max(3,round(len(relevant)*.60)):
                    citation=extract_citation(block,self.docs[block.document],hit.score)
                    citation["excerpt"]=fragment
                    return {"status":"supported","mode":"local extractive","answer":fragment,"claims":[citation]},hits
        return refuse,hits
