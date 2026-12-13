import json
from unittest.mock import patch

import requests
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from pytest import fixture, mark, raises

from cashflow import gordian, taitan
from cashflow.dauth import Hive, Permission
from cashflow.utils import may_authenticate_fortnox
from core.models import Claim
from expenses.factories import ExpenseFactory, ExpensePartFactory
from invoices.factories import InvoiceFactory, InvoicePartFactory

UserModel = get_user_model()


@fixture
def user(db):
    return UserModel.objects.create_user(username="testuser")


def test_normal_user_cant_authenticate_fortnox(user):
    with patch("cashflow.dauth.get_permissions", return_value={}):
        assert not may_authenticate_fortnox(user)


def test_permitted_user_may_authenticate_fortnox(user):
    with patch("cashflow.dauth.get_permissions", return_value={"manage-fortnox": True}):
        assert may_authenticate_fortnox(user)


def test_auth_endpoint_forbidden_without_permission(db, user):
    client = Client()
    client.force_login(user)
    with (
        patch("cashflow.utils.has_accounting_permissions", return_value=False),
        patch("cashflow.utils.may_authenticate_fortnox", return_value=False),
    ):
        response = client.get(reverse("fortnox-auth-get"))
    assert response.status_code == 403


def test_auth_endpoint_accessible_with_permission(db, user):
    client = Client()
    client.force_login(user)
    with (
        patch("cashflow.utils.has_accounting_permissions", return_value=False),
        patch("cashflow.utils.may_authenticate_fortnox", return_value=True),
    ):
        response = client.get(reverse("fortnox-auth-get"))
    assert response.status_code != 403


@fixture
def expense(db):
    return ExpenseFactory()


@fixture
def expense_set(db):
    return ExpenseFactory.create_batch(20)


@fixture
def invoice_set(db):
    return InvoiceFactory.create_batch(20)


@fixture
def provider():
    return Hive()


class TestHiveAccountingPermissions:
    def test_user_with_no_scopes_may_not_account(
        self, provider, user, expense_set, mocker
    ):
        mocker.patch("cashflow.dauth.get_permissions", autospec=True, return_value={})
        assert provider.accountable_expenses(user).count() == 0
        for e in expense_set:
            assert provider.may_account(user, e) == False

    def test_user_with_wildcard_scope_may_account_all_expenses(
        self, provider, user, expense_set, mocker
    ):
        mocker.patch(
            "cashflow.dauth.get_permissions",
            autospec=True,
            return_value={Permission.ACCOUNTING: "*"},
        )

        assert provider.accountable_expenses(user).count() == 20
        for e in expense_set:
            assert provider.may_account(user, e) == True

    def test_user_with_scope_may_account_expenses(
        self, provider, user, expense_set, mocker
    ):
        mocker.patch(
            "cashflow.dauth.get_permissions",
            autospec=True,
            return_value={Permission.ACCOUNTING: ["Test"]},
        )
        cc_expenses = ExpenseFactory.create_batch(5)
        for e in cc_expenses:
            ExpensePartFactory.create(claim=e, cost_centre="Test")

        assert provider.accountable_expenses(user).count() == 5
        for e in cc_expenses:
            assert provider.may_account(user, e) == True

    def test_user_with_no_scopes_may_not_account_invoices(
        self, provider, user, invoice_set, mocker
    ):
        mocker.patch("cashflow.dauth.get_permissions", autospec=True, return_value={})
        assert provider.accountable_invoices(user).count() == 0
        for i in invoice_set:
            assert provider.may_account(user, i) == False

    def test_user_with_wildcard_scope_may_account_all_invoices(
        self, provider, user, invoice_set, mocker
    ):
        mocker.patch(
            "cashflow.dauth.get_permissions",
            autospec=True,
            return_value={Permission.ACCOUNTING: "*"},
        )

        assert provider.accountable_invoices(user).count() == 20
        for i in invoice_set:
            assert provider.may_account(user, i) == True

    def test_user_with_scope_may_account_invoices(
        self, provider, user, invoice_set, mocker
    ):
        mocker.patch(
            "cashflow.dauth.get_permissions",
            autospec=True,
            return_value={Permission.ACCOUNTING: ["Test"]},
        )
        cc_invoices = InvoiceFactory.create_batch(5)
        for i in cc_invoices:
            InvoicePartFactory.create(claim=i, cost_centre="Test")

        assert provider.accountable_invoices(user).count() == 5
        for i in cc_invoices:
            assert provider.may_account(user, i) == True

    def test_scope_matches_cost_centre_case_insensitively(self, provider, user, mocker):
        # Hive preserves scope case; get_permissions lowercases it, while the
        # stored cost centre keeps its original case. Matching must therefore be
        # case-insensitive (regression: a mixed-case cost centre was rejected
        # even though the user held the scope).
        mocker.patch(
            "cashflow.dauth.get_permissions",
            autospec=True,
            return_value={Permission.ACCOUNTING: ["mottagningen 2026"]},
        )
        cc_expenses = ExpenseFactory.create_batch(3)
        for e in cc_expenses:
            ExpensePartFactory.create(claim=e, cost_centre="Mottagningen 2026")
        cc_invoices = InvoiceFactory.create_batch(2)
        for i in cc_invoices:
            InvoicePartFactory.create(claim=i, cost_centre="Mottagningen 2026")

        assert provider.accountable_expenses(user).count() == 3
        assert provider.accountable_invoices(user).count() == 2
        for e in cc_expenses:
            assert provider.may_account(user, e) == True
        for i in cc_invoices:
            assert provider.may_account(user, i) == True


class TestHiveViewExpensesPermissions:
    def test_scoped_view_matches_cost_centre_case_insensitively(
        self, provider, user, mocker
    ):
        # Same casing pitfall as accounting: scope comes back lowercased while the
        # stored cost centre keeps its case. viewable_cost_centres must return the
        # original-case name so the case-sensitive `cost_centre__in` filter matches.
        mocker.patch(
            "cashflow.dauth.get_permissions",
            autospec=True,
            return_value={Permission.VIEW_EXPENSES: ["mottagningen 2026"]},
        )
        cc_expenses = ExpenseFactory.create_batch(3)
        for e in cc_expenses:
            ExpensePartFactory.create(claim=e, cost_centre="Mottagningen 2026")

        assert provider.viewable_cost_centres(user) == ["Mottagningen 2026"]
        viewable_ids = set(Claim.objects.viewable_by(user).values_list("id", flat=True))
        assert {e.id for e in cc_expenses} <= viewable_ids

    def test_accounting_scope_grants_visibility(self, provider, user, mocker):
        # Accounting permission alone (no view-expenses) must make the expense
        # visible, so it shows up in the account queue (viewable_by ∩ accountable).
        mocker.patch(
            "cashflow.dauth.get_permissions",
            autospec=True,
            return_value={Permission.ACCOUNTING: ["mottagningen 2026"]},
        )
        e = ExpenseFactory.create()
        ExpensePartFactory.create(claim=e, cost_centre="Mottagningen 2026")

        viewable = set(Claim.objects.viewable_by(user).values_list("id", flat=True))
        assert e.id in viewable

    def test_attest_scope_grants_visibility(self, provider, user, mocker):
        mocker.patch(
            "cashflow.dauth.get_permissions",
            autospec=True,
            return_value={Permission.ATTEST: ["mottagningen 2026"]},
        )
        e = ExpenseFactory.create()
        ExpensePartFactory.create(claim=e, cost_centre="Mottagningen 2026")

        viewable = set(Claim.objects.viewable_by(user).values_list("id", flat=True))
        assert e.id in viewable

    def test_confirm_permission_grants_full_visibility(
        self, provider, user, expense_set, mocker
    ):
        # confirm is unscoped, so a confirmer may view every expense.
        mocker.patch(
            "cashflow.dauth.get_permissions",
            autospec=True,
            return_value={Permission.CONFIRM: True},
        )
        assert Claim.objects.viewable_by(user).count() == Claim.objects.count() > 0


class TestGordianParsing:

    def test_known_cost_centre_type_kept(self):
        from cashflow.gordian import GCostCenter

        cc = GCostCenter.model_validate(
            {
                "CostCentreID": 1,
                "CostCentreName": "Testnämnden",
                "CostCentreType": "committee",
            }
        )
        assert cc.type == "committee"

    @mark.parametrize(
        ("account", "expected"),
        [
            ("4209", [4209]),
            ("3041, 3042", [3041, 3042]),
            ("3021-3023", [3021, 3022, 3023]),
            ("", []),
            ("2891*", []),
        ],
    )
    def test_account_formats(self, account, expected):
        assert gordian.validate_account(account) == expected

    def test_names_are_trimmed(self):
        scc = gordian.GSecondaryCostCenter(
            SecondaryCostCentreID=1, CostCentreID=1, SecondaryCostCentreName="INDA "
        )
        assert scc.name == "INDA"


class TestGordianBudget:
    @fixture(autouse=True)
    def empty_cache(self):
        cache.delete(gordian.BUDGET_CACHE_KEY)

    @fixture
    def api(self, mocker):
        responses = {
            "CostCentres": [
                {"CostCentreID": 1, "CostCentreName": "Ada", "CostCentreType": "other"}
            ],
            "SecondaryCostCentres?id=1": [
                {
                    "SecondaryCostCentreID": 10,
                    "CostCentreID": 1,
                    "SecondaryCostCentreName": "Mat",
                },
                {
                    "SecondaryCostCentreID": 11,
                    "CostCentreID": 1,
                    "SecondaryCostCentreName": "Tom",
                },
            ],
            "BudgetLines?id=10": [
                {
                    "BudgetLineID": 100,
                    "SecondaryCostCentreID": 10,
                    "BudgetLineName": "Fika",
                    "BudgetLineAccount": "4209",
                    "BudgetLineIncome": 0,
                    "BudgetLineExpense": -500,
                    "BudgetLineComment": "",
                }
            ],
            # GOrdian answers null when there are none
            "BudgetLines?id=11": None,
        }

        def get(url, params=None, timeout=None):
            key = url.rsplit("/", 1)[1] + (f"?id={params['id']}" if params else "")
            return mocker.Mock(status_code=200, text=json.dumps(responses[key]))

        return mocker.patch("cashflow.gordian.requests.get", side_effect=get)

    def test_fetches_the_whole_budget(self, api):
        [fika] = gordian.list_budget_lines_from_gordian(10)
        assert fika.name == "Fika"
        assert gordian.list_budget_lines_from_gordian(11) == []
        assert len(gordian.list_secondary_cost_centres_from_gordian(1)) == 2

    def test_cached_budget_is_used_without_fetching(self, api):
        gordian.get_budget()
        api.reset_mock()

        assert gordian.list_cost_centres_from_gordian()[0].name == "Ada"
        api.assert_not_called()

    def test_empty_budget_is_not_cached(self, api):
        api.side_effect = None
        api.return_value.text = "[]"

        with raises(ValueError):
            gordian.get_budget()
        assert cache.get(gordian.BUDGET_CACHE_KEY) is None


class TestTaitanLogos:
    @fixture(autouse=True)
    def empty_cache(self):
        cache.delete(taitan.LOGOS_CACHE_KEY)

    @fixture
    def api(self, mocker):
        page = {
            "title": "Nämnder",
            "slug": "/namnder",
            "nav": [
                {
                    "title": "Informationsorganet",
                    "slug": "/namnder/informationsorganet",
                    "nav": [
                        {
                            "title": "Crash & Bränn",
                            "slug": "/namnder/informationsorganet/systemgruppen",
                            "image": "https://assets/systemgruppen.svg",
                        }
                    ],
                },
                {
                    "title": "Jämlikhetsnämnden",
                    "slug": "/namnder/paverkansorganet/jamlikhetsnamnden",
                    "image": "https://assets/jn.svg",
                },
                {
                    "title": "METAspexet",
                    "slug": "/namnder/projekt/metaspexet",
                    "image": "https://assets/metaspexet.svg",
                },
            ],
        }
        response = mocker.Mock(status_code=200, text=json.dumps(page))
        return mocker.patch("cashflow.taitan.requests.get", return_value=response)

    @mark.parametrize(
        ("name", "logo"),
        [
            ("Jämlikhetsnämnden", "https://assets/jn.svg"),
            ("METAspexet 2027", "https://assets/metaspexet.svg"),
            ("Systemgruppen", "https://assets/systemgruppen.svg"),
            ("Centralt", None),
        ],
    )
    def test_finds_a_cost_centres_logo(self, api, name, logo):
        assert taitan.get_logos().get(taitan.logo_key(name)) == logo

    def test_no_logos_while_the_website_is_down(self, api):
        api.side_effect = requests.ConnectionError

        assert taitan.get_logos() == {}
        # Not asked again on every request
        api.reset_mock()
        taitan.get_logos()
        api.assert_not_called()
