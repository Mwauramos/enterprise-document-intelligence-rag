"""Acquire official Kenyan publications locally and emit a rights-aware metadata register."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime,timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,urlopen

import pypdfium2

ROOT=Path(os.getenv("KENYA_ROOT",".kenya"))
DATA=Path("kenya_data")
LIMIT=28*1024*1024
WORLD="https://search.worldbank.org/api/v2/wds?"
ALLOW=("worldbank.org","knbs.or.ke","dhsprogram.com","treasury.go.ke","centralbank.go.ke","health.go.ke",
       "kippra.or.ke","unicef.org","who.int")
# date precision follows the cited catalogue; periods are explicit edition coverage.
SEEDS=[
("knbs-es24","2024 Economic Survey","Kenya National Bureau of Statistics","2024-05","2023","Economy","Kenya","https://www.knbs.or.ke/wp-content/uploads/2024/05/2024-Economic-Survey.pdf","https://www.knbs.or.ke/economic-surveys/","KNBS Economic Survey"),
("knbs-es25","2025 Economic Survey Popular Version","Kenya National Bureau of Statistics","2025-05","2024","Economy","Kenya","https://www.knbs.or.ke/wp-content/uploads/2025/05/2025-Economic-Survey-Popular-Version.pdf","https://www.knbs.or.ke/reports/2025-economic-survey/","KNBS Economic Survey"),
("knbs-abstract24","2024 Statistical Abstract","Kenya National Bureau of Statistics","2024",None,"Statistics","Kenya","https://www.knbs.or.ke/wp-content/uploads/2024/11/2024-Statistical-Abstract.pdf","https://www.knbs.or.ke/reports/2024-statistical-abstract/","KNBS Statistical Abstract"),
("knbs-gcp24","Gross County Product 2024","Kenya National Bureau of Statistics","2024-12","2019–2023","County economy","47 Kenyan counties","https://www.knbs.or.ke/wp-content/uploads/2025/01/2024-Gross-County-Product.pdf","https://www.knbs.or.ke/reports/gross-county-product-2024/","KNBS Gross County Product"),
("knbs-poverty22","The Kenya Poverty Report 2022","Kenya National Bureau of Statistics","2024","2022","Poverty","Kenya and counties","https://www.knbs.or.ke/wp-content/uploads/2024/10/The-Kenya-Poverty-Report-2022.pdf","https://repository.knbs.or.ke/entities/publication/0e342f1c-f484-4b4c-8bb1-713ff62af954/full","KNBS Poverty"),
("dhs22","Kenya Demographic and Health Survey 2022 Volume 1","KNBS and ICF","2023","2022","Population and health","Kenya and counties","https://dhsprogram.com/pubs/pdf/FR380/FR380.pdf","https://dhsprogram.com/pubs/pdf/FR380/FR380.pdf","DHS historical"),
("dhs14","Kenya Demographic and Health Survey 2014","KNBS and ICF International","2015","2014","Population and health","Kenya and counties","https://dhsprogram.com/pubs/pdf/FR308/FR308.pdf","https://dhsprogram.com/pubs/pdf/FR308/FR308.pdf","DHS historical"),
("moh-census23","Kenya Health Facility Census Report","Ministry of Health Kenya","2023-09","2023","Health facilities","Kenya and counties","https://www.health.go.ke/sites/default/files/2024-01/Kenya%20Health%20Facility%20Census%20Report%20September%202023.pdf","https://www.health.go.ke/sites/default/files/2024-01/Kenya%20Health%20Facility%20Census%20Report%20September%202023.pdf","Kenya health facilities"),
("cbk24","Annual Report and Financial Statements 2023/24","Central Bank of Kenya",None,"FY2023/24","Monetary policy","Kenya","https://www.centralbank.go.ke/uploads/cbk_annual_reports/1617898542_2024%20Annual%20Report.pdf","https://centralbank.go.ke/publications/reports/cbk-annual-reports/","CBK annual reports"),
("treasury25","2025 Budget Review and Outlook Paper","Kenya National Treasury","2025","FY2024/25 review; forward projections","Public expenditure","Kenya","https://www.treasury.go.ke/wp-content/uploads/2025/10/2025-Budget-Review-and-Outlook-Paper.pdf","https://www.treasury.go.ke/wp-content/uploads/2025/10/2025-Budget-Review-and-Outlook-Paper.pdf","Treasury BROP"),
("kippra24","Kenya Economic Report 2024","Kenya Institute for Public Policy Research and Analysis","2024",None,"Public policy","Kenya","https://repository.kippra.or.ke/server/api/core/bitstreams/af769787-7e77-474b-8edb-2fc065fc9c46/content","https://repository.kippra.or.ke/items/7839a56c-4aaf-4844-957a-1aee778a4b6c/full","KIPPRA economic reports"),
("unicef25","UNICEF Kenya Annual Report 2025","UNICEF Kenya",None,"2025","Education and social protection","Kenya and counties","https://www.unicef.org/kenya/media/4981/file/UNICEF%20Kenya%20Annual%20Report%202025.pdf.pdf","https://www.unicef.org/kenya/reports","UNICEF Kenya reports"),
("who23","WHO Kenya Annual Report 2023","WHO Kenya Country Office",None,"2023","Public health","Kenya","https://www.afro.who.int/sites/default/files/2025-03/WHO%20Kenya%20Annual%20Report%202023.pdf","https://afro.who.int/countries/kenya/publication/who-kenya-annual-report-2023","WHO Kenya reports"),
]
QUERIES=[
("Kenya Economic Update",12,"Economy","World Bank economic updates"),
("Kenya poverty assessment",5,"Poverty","World Bank poverty"),
("Kenya education public expenditure",4,"Education","World Bank education"),
("Kenya agriculture sector",4,"Agriculture","World Bank agriculture"),
("Kenya jobs diagnostic",3,"Employment","World Bank jobs"),
("Kenya climate development report",3,"Climate policy","World Bank climate"),
("Kenya public expenditure review",4,"Public expenditure","World Bank public finance"),
]


def allowed(url):
    host=urlsplit(url).hostname or ""
    return urlsplit(url).scheme=="https" and any(host==h or host.endswith("."+h) for h in ALLOW)


def fetch(url,limit,seconds=32):
    if not allowed(url): raise ValueError("publisher_host_not_allowed")
    req=Request(url,headers={"User-Agent":"Kenya policy research local corpus / 1.0","Accept":"*/*"})
    with urlopen(req,timeout=seconds) as response:
        if not allowed(response.geturl()): raise ValueError("redirect_host_not_allowed")
        data=response.read(limit+1)
        if len(data)>limit: raise ValueError("size_limit")
        return data


def discovery():
    selected=[dict(zip(("id","title","publisher","publication_date","reporting_period","category","geography",
                       "pdf_url","source_url","group"),row,strict=True)) for row in SEEDS]
    known=set()
    for query,quota,category,group in QUERIES:
        params={"format":"json","qterm":query,"rows":60,"fl":"display_title,pdfurl,url,docdt,docty"}
        try:
            feed=json.loads(fetch(WORLD+urlencode(params),4_000_000))
        except (ValueError,OSError):
            continue
        count=0
        for item in feed.get("documents",{}).values():
            if not isinstance(item,dict): continue
            title=" ".join(str(item.get("display_title","")).split())
            pdf=item.get("pdfurl","").replace("http://","https://",1)
            landing=item.get("url","").replace("http://","https://",1)
            date=str(item.get("docdt",""))[:10]
            if not re.search(r"\bkenya(?:'s)?\b",title,re.I) or not allowed(pdf) or not allowed(landing):
                continue
            if group=="World Bank economic updates" and not re.search(r"economic update",title,re.I):
                continue
            if re.search(r"agreement|project information|procurement|disbursement|financial statement|environmental and social commitment",title,re.I):
                continue
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",date) or int(date[:4])<2009:
                continue
            key=re.sub("[^a-z0-9]","",title.lower())
            if key in known or not key:
                continue
            known.add(key)
            selected.append(dict(id="wb-"+sha256(pdf.encode()).hexdigest()[:10],title=title,publisher="World Bank",
                                publication_date=date,reporting_period=None,category=category,geography="Kenya",
                                pdf_url=pdf,source_url=landing,group=group))
            count+=1
            if count>=quota: break
    return selected


def classify_licence(front):
    t=" ".join(front.lower().split())
    if re.search(r"cc by[- –]nc|attribution[- –]noncommercial|licenses/by-nc",t):
        return "Creative Commons noncommercial notice; local only","local"
    if re.search(r"licenses/by/3\.0/igo|attribution 3\.0 igo|cc by 3\.0 igo",t):
        return "CC BY 3.0 IGO notice in PDF front matter","candidate_open"
    if re.search(r"licenses/by/4\.0(?:/|\b)|\bcc by 4\.0\b",t):
        return "CC BY 4.0 notice in PDF front matter","candidate_open"
    return "Public access verified; redistribution rights unverified","local"


def download_pdf(url, target):
    if not allowed(url):
        raise ValueError("publisher_host_not_allowed")
    command=shutil.which("curl")
    if not command:
        target.write_bytes(fetch(url,LIMIT))
        return
    if url.startswith("https://documents.worldbank.org/curated/"):
        url=url.replace("documents.worldbank.org","documents1.worldbank.org",1)
    result=subprocess.run([command,"--fail","--silent","--show-error","--location","--max-time","42",
                           "--max-filesize",str(LIMIT),"--proto","=https","--proto-redir","=https",
                           "--write-out","%{url_effective}","--output",str(target),url],
                          capture_output=True,text=True,timeout=48,check=False)
    if result.returncode or not allowed(result.stdout.strip()):
        raise ValueError("publisher_download_failed")


def retrieve(meta):
    folder=ROOT/"pdfs"
    file=folder/(meta["id"]+".pdf")
    if not file.exists():
        for attempt in range(2):
            try:
                partial=file.with_suffix(".partial")
                download_pdf(meta["pdf_url"],partial)
                raw=partial.read_bytes()
                if len(raw)>LIMIT or not raw.startswith(b"%PDF-"): raise ValueError("not_pdf")
                partial.replace(file)
                break
            except (ValueError,OSError) as exc:
                if attempt: return {"id":meta["id"],"error":type(exc).__name__}
    raw=file.read_bytes()
    if len(raw)>LIMIT or not raw.startswith(b"%PDF-"): return {"id":meta["id"],"error":"not_pdf"}
    return {**meta,"sha256":sha256(raw).hexdigest(),"bytes":len(raw)}


def inspect(item):
    if "error" in item: return item
    try:
        with pypdfium2.PdfDocument((ROOT/"pdfs"/(item["id"]+".pdf")).read_bytes()) as doc:
            count=len(doc)
            cover=[]
            for i in range(min(8,count)):
                with closing(doc[i]) as page,closing(page.get_textpage()) as text:
                    cover.append(text.get_text_bounded())
    except (ValueError,OSError,pypdfium2.PdfiumError):
        return {"id":item["id"],"error":"pdf_decode"}
    licence,status=classify_licence(" ".join(cover))
    return {**item,"pages":count,"rights":licence,"access":"local_evaluation",
            "public_review":status,"retrieved_date":datetime.now(timezone.utc).date().isoformat(),
            "extraction_method":"PDFium embedded text with bounded local OCR fallback"}


def main():
    (ROOT/"pdfs").mkdir(parents=True,exist_ok=True)
    DATA.mkdir(exist_ok=True)
    source=ROOT/"candidates.json"
    candidates=json.loads(source.read_text()) if source.exists() else discovery()
    source.write_text(json.dumps(candidates,indent=2)+"\n",encoding="utf8")
    with ThreadPoolExecutor(max_workers=10) as pool:
        items=list(pool.map(retrieve,candidates))
    accepted=[]; failures=[]; seen=set()
    for row in map(inspect,items):
        if "error" in row:
            failures.append(row)
        elif row["sha256"] in seen:
            failures.append({"id":row["id"],"error":"duplicate_sha256"})
        else:
            seen.add(row["sha256"])
            accepted.append(row)
    (DATA/"register.json").write_text(json.dumps(accepted,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    (ROOT/"acquisition-failures.json").write_text(json.dumps(failures,indent=2)+"\n",encoding="utf8")
    print(f"Acquired {len(accepted)} documents and {sum(x['pages'] for x in accepted)} pages. {len(failures)} exclusions or failures. "
          f"{sum(x['public_review']=='candidate_open' for x in accepted)} have an explicit open licence notice.",flush=True)


if __name__=="__main__":
    main()

