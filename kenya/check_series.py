"""Reconcile the public preview against a separate World Bank API download."""
from decimal import Decimal
from urllib.request import urlopen
import hashlib
import json
from .guarded import workspace, VERSION

def check():
    w = workspace()
    result = {"version": VERSION, "sources": [], "matches": {}}
    for item in w.series:
        code = item['code']
        url = f'https://api.worldbank.org/v2/country/KEN/indicator/{code}?source=2&date=2000:2024&format=json&per_page=50'
        with urlopen(url, timeout=40) as response:
            raw = response.read()
        meta, rows = json.loads(raw, parse_float=Decimal)
        result['sources'].append(dict(api=url, vintage=meta['lastupdated'],sha256=hashlib.sha256(raw).hexdigest()))
        assert len(rows)==25 and all(r['countryiso3code']=='KEN' and r['indicator']['id']==code for r in rows)
        values={int(r['date']): Decimal(r['value']) for r in rows}
        assert sorted(values)==list(range(2000,2025))
        name=item['aliases'][0]
        for year,current in sorted(values.items()):
            response=w.ask(f"Kenya {name} in {year}?")
            assert response['status']=='supported' and Decimal(response['values'][0]['value'])==current
            assert response['claims'][0]['source']==item['source_url']
            count(result,'lookup')
            if year==2000:
                continue
            previous=values[year-1]
            delta=current-previous
            r=w.ask(f"How did Kenya {name} change year-on-year in {year} in percentage points?")
            assert r['status']=='supported' and r['calculation']['unit']=='percentage points'
            assert Decimal(r['calculation']['value'])==delta
            count(result,'point_change')
            r=w.ask(f"Relative year-over-year change in Kenya {name} in {year}?")
            if previous<=0:
                assert r['status']!='supported' and r['calculation'] is None
                count(result,'nonpositive_baseline_declined')
            else:
                assert r['status']=='supported'
                assert abs(Decimal(r['calculation']['value'])-100*delta/previous)<Decimal('1e-20')
                count(result,'relative_change')
    return result

def count(result, label):
    result['matches'][label]=result['matches'].get(label,0)+1

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    print(json.dumps(check(),indent=2))
