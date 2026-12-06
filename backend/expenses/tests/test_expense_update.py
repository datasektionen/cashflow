import json
from decimal import Decimal

from cashflow.dauth import Permission
from core.factories import ProfileFactory
from expenses.factories import ExpensePartFactory

PARTS = [
    {
        "cost_centre": "A",
        "secondary_cost_centre": "B",
        "budget_line": "C",
        "amount": "250.00",
    }
]


class TestExpenseUpdate:
    def test_owner_can_change_part_amounts(self, client, expense, mocker):
        mocker.patch("cashflow.dauth.get_permissions", return_value={}, autospec=True)
        expense.parts.all().delete()
        ExpensePartFactory(claim=expense, amount=Decimal("100.00"))

        response = client.patch(
            f"/api/expenses/{expense.data_id}/", {"parts": json.dumps(PARTS)}
        )

        assert response.status_code == 200, response.data
        assert response.data["parts"][0]["amount"] == "250.00"
        assert [p.amount for p in expense.parts.all()] == [Decimal("250.00")]

    def test_attester_owner_can_change_part_amounts(self, client, expense, mocker):
        mocker.patch(
            "cashflow.dauth.get_permissions",
            return_value={Permission.ATTEST: ["A"], Permission.VIEW_ALL: True},
            autospec=True,
        )
        expense.parts.all().delete()
        ExpensePartFactory(claim=expense, amount=Decimal("100.00"))

        response = client.patch(
            f"/api/expenses/{expense.data_id}/", {"parts": json.dumps(PARTS)}
        )

        assert response.status_code == 200, response.data
        assert [p.amount for p in expense.parts.all()] == [Decimal("250.00")]

    def test_changing_attested_parts_replaces_them_unattested(
        self, client, expense, mocker
    ):
        mocker.patch("cashflow.dauth.get_permissions", return_value={}, autospec=True)
        expense.parts.all().delete()
        ExpensePartFactory(
            claim=expense, amount=Decimal("100.00"), attested_by=ProfileFactory()
        )

        response = client.patch(
            f"/api/expenses/{expense.data_id}/", {"parts": json.dumps(PARTS)}
        )

        assert response.status_code == 200, response.data
        parts = list(expense.parts.all())
        assert [p.amount for p in parts] == [Decimal("250.00")]
        assert parts[0].attested_by is None

    def test_omitting_parts_keeps_attestation(self, client, expense, mocker):
        mocker.patch("cashflow.dauth.get_permissions", return_value={}, autospec=True)
        expense.parts.all().delete()
        attester = ProfileFactory()
        ExpensePartFactory(
            claim=expense, amount=Decimal("100.00"), attested_by=attester
        )

        response = client.patch(
            f"/api/expenses/{expense.data_id}/", {"description": "d"}
        )

        assert response.status_code == 200, response.data
        assert [p.attested_by for p in expense.parts.all()] == [attester]
