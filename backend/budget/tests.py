from datetime import date
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from cashflow.gordian import GBudgetLine, GCostCenter, GSecondaryCostCenter
from core.factories import ProfileFactory
from core.models import Claim, ClaimPart
from expenses.models import ExpenseData

URL = "/api/cost-centres/summary/"
THIS_YEAR = timezone.localdate().year


def cost_centre(id, name, type="committee"):
    return GCostCenter(CostCentreID=id, CostCentreName=name, CostCentreType=type)


def secondary(id, cc_id, name):
    return GSecondaryCostCenter(
        SecondaryCostCentreID=id, CostCentreID=cc_id, SecondaryCostCentreName=name
    )


def line(id, scc_id, name, expense, income=0):
    return GBudgetLine(
        BudgetLineID=id,
        SecondaryCostCentreID=scc_id,
        BudgetLineName=name,
        BudgetLineAccount="",
        BudgetLineIncome=income,
        BudgetLineExpense=expense,
        BudgetLineComment="",
    )


def claim_part(profile, cc, scc, bl, amount, on=date(THIS_YEAR, 1, 1)):
    data = ExpenseData.objects.create(expense_date=on)
    claim = Claim.objects.create(owner=profile, description="x", expense_data=data)
    return ClaimPart.objects.create(
        claim=claim,
        cost_centre=cc,
        secondary_cost_centre=scc,
        budget_line=bl,
        amount=Decimal(amount),
    )


@pytest.fixture
def gordian(mocker):
    mocker.patch(
        "budget.api.views.get_logos", return_value={"ada": "https://assets/ada.png"}
    )
    mocker.patch(
        "budget.api.views.list_cost_centres_from_gordian",
        return_value=[cost_centre(1, "Ada"), cost_centre(2, "Dive", "project")],
    )
    secondaries = [secondary(10, 1, "Allmänt"), secondary(20, 2, "Fest")]
    lines = [
        line(100, 10, "Mat", -1000, income=200),
        line(101, 10, "Pynt", -500),
        line(200, 20, "Hyra", -3000, income=4000),
    ]
    mocker.patch(
        "budget.api.views.list_secondary_cost_centres_from_gordian",
        side_effect=lambda cost_center=None: [
            scc for scc in secondaries if cost_center in (None, scc.cc_id)
        ],
    )
    mocker.patch(
        "budget.api.views.list_budget_lines_from_gordian",
        side_effect=lambda secondary_cost_center=None: [
            bl for bl in lines if secondary_cost_center in (None, bl.scc_id)
        ],
    )


def by_name(response):
    return {row["name"]: row for row in response.data}


def test_sums_budgets_and_claimed_amounts_per_cost_centre(api_client, user, gordian):
    profile = ProfileFactory(user=user)
    claim_part(profile, "Ada", "Allmänt", "Mat", "1200")
    claim_part(profile, "ada", "Allmänt", "Pynt", "100")
    claim_part(profile, "Ada", "Allmänt", "Mat", "50", on=date(THIS_YEAR - 1, 12, 31))

    response = api_client.get(URL)

    assert response.status_code == 200
    ada = by_name(response)["Ada"]
    assert ada["expense"] == 1500
    assert ada["income"] == 200
    assert Decimal(ada["amount_uploaded"]) == Decimal("1300")
    assert ada["blown_lines"] == 1
    assert ada["logo"] == "https://assets/ada.png"
    dive = by_name(response)["Dive"]
    assert dive["type"] == "project"
    assert Decimal(dive["amount_uploaded"]) == 0
    assert dive["blown_lines"] == 0
    assert dive["logo"] is None


def test_counts_claims_on_lines_missing_from_gordian(api_client, user, gordian):
    claim_part(ProfileFactory(user=user), "Dive", "Gammalt", "Borttagen", "75")

    response = api_client.get(URL)

    assert Decimal(by_name(response)["Dive"]["amount_uploaded"]) == Decimal("75")


def test_detail_lists_claimed_lines_missing_from_gordian(api_client, user, gordian):
    profile = ProfileFactory(user=user)
    claim_part(profile, "Dive", "fest", "Gammal hyra", "50")
    claim_part(profile, "Dive", "Gammalt", "Borttagen", "75")

    response = api_client.get("/api/cost-centres/2/")

    sccs = {scc["name"]: scc for scc in response.data["secondary_cost_centres"]}
    assert sccs.keys() == {"Fest", "Gammalt"}
    [missing] = [bl for bl in sccs["Fest"]["budget_lines"] if not bl["active"]]
    assert missing["name"] == "Gammal hyra"
    assert Decimal(missing["amount_uploaded"]) == Decimal("50")
    assert sccs["Gammalt"]["active"] is False


def test_requires_authentication(db, gordian):
    assert APIClient().get(URL).status_code == 403


def test_tree_nests_the_budget(api_client, user, gordian):
    claim_part(ProfileFactory(user=user), "Gammal", "Allmänt", "Mat", "10")

    response = api_client.get("/api/cost-centres/tree/")

    assert response.status_code == 200
    ccs = by_name(response)
    assert list(ccs) == ["Ada", "Dive", "Gammal"]
    [allmant] = ccs["Ada"]["secondary_cost_centres"]
    assert allmant["cost_centre_id"] == 1
    assert [bl["name"] for bl in allmant["budget_lines"]] == ["Mat", "Pynt"]
    assert allmant["budget_lines"][0]["secondary_cost_centre_id"] == 10
    assert ccs["Gammal"]["active"] is False
    assert "secondary_cost_centres" not in ccs["Gammal"]
