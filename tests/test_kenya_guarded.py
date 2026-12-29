from decimal import Decimal
import pytest
from kenya.guarded import workspace
from kenya.phase3 import valid_claim

app = workspace()


@pytest.mark.parametrize("query", [
    "What was Kenya electricity generating capacity in 2020?",
    "Electricity access in megawatts in Kenya in 2021?",
    "Kenya electricity price in 2018",
    "Kenya electricity production and access in 2020",
    "Kenya real GDP level in 2019",
    "Kenya real GDP in USD in 2022",
    "How much did electricity access increase in Kenya in 2023?",
    "Kenya agricultural share fell by how much in 2021?",
    "Change in GDP growth from 2020 to 2020?",
    "Pool KDHS and WDI fertility in Kenya for 2022",
    "Give the combined fertility estimate across Kenya surveys in 2014 and 2022",
    "Average the births per woman in Kenya in 2022 across sources",
])
def test_unsupported(query):
    result = app.ask(query)
    assert result['status'] in ('abstained', 'clarification')
    assert not result['claims'] and not result['values'] and result['calculation'] is None


def test_public_coverage():
    count = 0
    for series in app.series:
        for year, value in series['values'].items():
            r = app.ask(f"Kenya {series['aliases'][0]} in {year}?")
            assert r['status'] == 'supported' and len(r['values']) == 1, (series['code'], year, r['answer'])
            assert Decimal(r['values'][0]['value']) == Decimal(value)
            assert r['claims'] and all(valid_claim(c, app.docs) for c in r['claims'])
            count += 1
    assert count == 75


def test_comparison():
    r = app.ask('Compare Kenya electricity access in 2020 and 2022.')
    assert r['status'] == 'supported' and r['calculation']['value'] == '4.5'


def test_explicit_year_over_year():
    relative = app.ask("How much did Kenya electricity access change year over year in 2022?")
    assert relative["calculation"]["operation"] == "yoy"
    assert [v["period"] for v in relative["values"]] == ["2021","2022"]
    absolute = app.ask("Kenya electricity access year-on-year change in percentage points in 2022?")
    assert absolute["calculation"] == {"operation":"difference","value":"-0.5","unit":"percentage points"}
    assert app.ask("Year over year change in Kenya electricity access in 2000?")["calculation"] is None
