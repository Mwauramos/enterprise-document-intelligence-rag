"""Schema fixtures only. These are not study labels."""
import csv
import pytest
from kenya.review import blank, compare, load, FIELDS


def fixture(path,code,edit=None):
    blank(path,code)
    with path.open() as f:
        rows=list(csv.DictReader(f))
    for row in rows:
        row.update(verdict='abstain',reason='test fixture')
    if edit: rows[0].update(**edit)
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def test_no_overwrite_or_empty_labels(tmp_path):
    p=tmp_path/'a.csv'
    blank(p,'left')
    with pytest.raises(FileExistsError): blank(p,'right')
    with pytest.raises(ValueError): load(p)


def test_mismatch_requires_adjudication(tmp_path):
    a,b=tmp_path/'a.csv',tmp_path/'b.csv'
    fixture(a,'a')
    fixture(b,'b',dict(verdict='supported',value='3.20',unit='test',vintage='fixture',source_url='https://example.org'))
    r=compare(a,b)
    assert r['verdict_agreement']==7 and 'value' in r['check_by_hand']['KE-01']
    with pytest.raises(ValueError): compare(a,a)


@pytest.mark.parametrize('edit',[dict(value='1'),dict(verdict='supported'),dict(reason=''),dict(id='KE-02'),dict(question='changed')])
def test_invalid_labels(tmp_path,edit):
    p=tmp_path/'review.csv'
    fixture(p,'qa',edit)
    with pytest.raises(ValueError): load(p)
