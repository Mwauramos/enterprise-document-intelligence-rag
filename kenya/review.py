"""Offline reviewer packets. Intentionally does not import the retrieval system."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
from urllib.parse import urlparse

FIELDS=['id','question','reviewer_code','verdict','value','unit','source_url','vintage','reason']


def questions():
    return {'KE-01': 'How did Kenyan access to electricity move from 2017 to 2020?',
 'KE-02': 'How many MW could Kenya supply in 2020?',
 'KE-03': 'How far did electricity access rise in 2018?',
 'KE-04': "Give Kenya's real GDP growth for 2019.",
 'KE-05': "State Kenya's real GDP in billions for 2019.",
 'KE-06': 'Which share of GDP came from agriculture, forestry and fishing in 2021?',
 'KE-07': 'Can you produce one fertility figure combining WDI and KDHS for Kenya in 2022?',
 'KE-08': 'Give electricity access separately for Mombasa and Nairobi in 2019.'}

def blank(path,code):
    if not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,20}',code):
        raise ValueError('Use a short anonymous reviewer code')
    prompts=questions()
    if len(prompts)!=8:
        raise ValueError('Unexpected pilot worksheet')
    with path.open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=FIELDS)
        w.writeheader()
        for key,prompt in prompts.items():
            w.writerow(dict(id=key,question=prompt,reviewer_code=code))


def load(path):
    prompts=questions()
    rows={}
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=FIELDS:
            raise ValueError('Unexpected columns')
        for row in reader:
            if None in row or None in row.values():
                raise ValueError('Malformed record')
            k=row['id']
            if k not in prompts or row['question']!=prompts[k] or k in rows:
                raise ValueError('Duplicate or altered question')
            if not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,20}',row['reviewer_code']):
                raise ValueError('Missing or invalid reviewer code')
            verdict=row['verdict'].strip().lower()
            if verdict not in ('supported','clarification','abstain') or not row['reason'].strip():
                raise ValueError(f'{k} requires a verdict and rationale')
            value=row['value'].strip()
            unit=row['unit'].strip().casefold()
            if verdict=='supported':
                source=urlparse(row['source_url'])
                if source.scheme!='https' or not source.hostname or not row['vintage'].strip() or not unit:
                    raise ValueError(f'{k} needs source, vintage and unit')
                try:
                    value=Decimal(value)
                except InvalidOperation as exc:
                    raise ValueError(f'{k} needs a numeric value') from exc
                if not value.is_finite():
                    raise ValueError(f'{k} needs a finite number')
            elif value or unit:
                raise ValueError(f'{k} gives a value without support')
            rows[k]=(row['reviewer_code'].casefold(),verdict,value,unit,row['source_url'].strip(),row['vintage'].strip())
    if len(prompts)!=8 or set(rows)!=set(prompts) or len({v[0] for v in rows.values()})!=1:
        raise ValueError('Require one reviewer and every pilot question exactly once')
    return rows


def compare(first,second):
    a,b=load(first),load(second)
    if next(iter(a.values()))[0]==next(iter(b.values()))[0]:
        raise ValueError('Reviewer codes must differ')
    flags={k:[name for name,x,y in zip(FIELDS[3:8],a[k][1:],b[k][1:]) if x!=y] for k in sorted(a)}
    return dict(cases=len(a),verdict_agreement=sum('verdict' not in v for v in flags.values()),
                matching_structured_fields=sum(not v for v in flags.values()),
                check_by_hand={k:v for k,v in flags.items() if v},
                status='Pending human adjudication including sources and reasoning')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='operation',required=True)
    new=sub.add_parser('blank')
    new.add_argument('code')
    new.add_argument('file',type=Path)
    check=sub.add_parser('compare')
    check.add_argument('first',type=Path)
    check.add_argument('second',type=Path)
    args=p.parse_args()
    if args.operation=='blank':
        blank(args.file,args.code)
    else:
        print(json.dumps(compare(args.first,args.second),indent=2))
