from decimal import Decimal

import pytest

from kenya.phase3 import Observation, calculation, valid_claim, workspace


@pytest.fixture(scope="module")
def app():
    return workspace()


def test_three_step_mean_then_compare(app):
    result=app.ask("Compare the average Kenya access to electricity in 2019 and 2020 with 2023.")
    assert result["status"]=="supported"
    assert [item["period"] for item in result["values"]]==["2019","2020","2023"]
    assert result["calculation"]=={"operation":"mean_difference","value":"5.6","unit":"percentage points"}
    assert all(valid_claim(item,app.docs) for item in result["claims"])


def test_citations_require_exact_registered_link(app):
    result=app.ask("Kenya electricity access in 2019?")
    claim=result["claims"][0]
    assert valid_claim(claim,app.docs)
    assert not valid_claim({**claim,"source":"https://example.com/indicator"},app.docs)


def test_partial_values_cannot_form_calculation(app):
    result=app.ask("Compare Kenya GDP growth in 2019 versus 2093.")
    assert result["status"]=="partial"
    assert len(result["claims"])==1
    assert result["calculation"] is None


@pytest.mark.parametrize("prompt",[
    "Give Kenya's quarterly Q4 electricity access for 2020.",
    "Compare Nairobi electricity access to Siaya electricity access in 2023.",
    "What is Kenya electricity generation capacity in 2023?",
    "Give Kenya GDP growth per capita in 2023.",
])
def test_incompatible_requests_cite_nothing(app,prompt):
    result=app.ask(prompt)
    assert result["status"]=="abstained"
    assert result["claims"]==[]


def test_cleared_abstracts_have_separate_anchors(app):
    answer=app.ask("Summarize the scope of Kenya State Corporations Review and Motorization Management in Kenya.")
    assert answer["status"]=="supported"
    assert [item["location"] for item in answer["claims"]]==["publisher abstract","publisher abstract"]
    assert len({item["source"] for item in answer["claims"]})==2


def test_rel_change_rejects_new_denominator_and_zero_baseline():
    def record(number,denominator):
        return Observation("rate","Kenya","2023",Decimal(number),"%","all population "+denominator,"general","survey",{})
    assert calculation("difference",[record("20","total"),record("30","adults")]) is None
    assert calculation("relative_change",[record("0","total"),record("30","total")]) is None
    assert calculation("difference",[record("20","total"),record("30","total")])["value"]=="10"


def test_public_mode_fails_closed_on_local_store():
    with pytest.raises(ValueError,match="cannot access local"):
        workspace("public",private=object())
