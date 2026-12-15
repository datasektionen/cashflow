from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db.models import Q
from django.db.models.aggregates import Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from budget.api.serializers import (
    BudgetLineSerializer,
    CostCentreSerializer,
    CostCentreSummarySerializer,
)
from cashflow.gordian import (
    list_budget_lines_from_gordian,
    list_cost_centres_from_gordian,
    list_secondary_cost_centres_from_gordian,
)
from cashflow.taitan import get_logos, logo_key
from core.api.utils import AuthenticatedUserMixin
from core.models import ClaimPart


class CostCentreTree(APIView):
    """Every cost centre with its secondary cost centres and budget lines.

    Cost centres only found on claims come last, inactive and without
    secondary cost centres.
    """

    def get(self, request: Request) -> Response:
        lines: dict[int, list] = {}
        for bl in list_budget_lines_from_gordian():
            lines.setdefault(bl.scc_id, []).append({**bl.model_dump(), "active": True})

        sccs: dict[int, list] = {}
        for scc in list_secondary_cost_centres_from_gordian():
            sccs.setdefault(scc.cc_id, []).append(
                {
                    **scc.model_dump(),
                    "active": True,
                    "budget_lines": lines.get(scc.id, []),
                }
            )

        ccs = list_cost_centres_from_gordian()
        active = [
            {
                **cc.model_dump(),
                "active": True,
                "secondary_cost_centres": sccs.get(cc.id, []),
            }
            for cc in ccs
        ]

        names = {cc.name for cc in ccs}
        claimed = ClaimPart.objects.values_list("cost_centre", flat=True).distinct()
        inactive = [
            {"id": None, "name": name, "type": None, "active": False}
            for name in sorted({name for name in claimed if name and name not in names})
        ]

        return Response(CostCentreSerializer(active + inactive, many=True).data)


def _normalise(name: str) -> str:
    return " ".join(name.split()).lower()


def _line_key(cc: str, scc: str, bl: str) -> tuple[str, str, str]:
    """The key `_amounts_by_line` uses for a cost centre/secondary/budget line name."""
    return (_normalise(cc), _normalise(scc), _normalise(bl))


def _is_blown(budget: int, uploaded: Decimal) -> bool:
    """Whether a budget line has been overspent.

    GOrdian stores expense budgets as negative numbers, and uses 0 for lines
    without an expense budget (which can't be blown).
    """
    return bool(budget) and uploaded > abs(budget)


@dataclass
class _Claimed:
    """This year's claimed amounts on a budget line."""

    # As written on the claims
    secondary_cost_centre: str = ""
    budget_line: str = ""
    uploaded: Decimal = Decimal(0)
    attested: Decimal = Decimal(0)
    paid: Decimal = Decimal(0)


def _amounts_by_line() -> dict[tuple[str, str, str], _Claimed]:
    """Returns this year's claimed amounts by `_line_key`"""
    year = timezone.localdate().year
    year_start = date(year, 1, 1)
    year_end = date(year + 1, 1, 1)

    rows = (
        ClaimPart.objects.alias(
            effective_date=Coalesce(
                "claim__expense_data__expense_date",
                "claim__invoice_data__invoice_date",
                "claim__invoice_data__paid_at",
            )
        )
        .filter(effective_date__gte=year_start, effective_date__lt=year_end)
        .values("cost_centre", "secondary_cost_centre", "budget_line")
        .annotate(
            uploaded=Sum("amount"),
            attested=Sum("amount", filter=Q(attested_by__isnull=False)),
            paid=Sum(
                "amount",
                filter=Q(claim__expense_data__reimbursement__isnull=False)
                | Q(claim__invoice_data__paid_at__isnull=False),
            ),
        )
    )

    totals: dict[tuple[str, str, str], _Claimed] = {}
    for row in rows:
        scc, bl = row["secondary_cost_centre"], row["budget_line"]
        entry = totals.setdefault(
            _line_key(row["cost_centre"], scc, bl), _Claimed(scc, bl)
        )
        entry.uploaded += row["uploaded"] or Decimal(0)
        entry.attested += row["attested"] or Decimal(0)
        entry.paid += row["paid"] or Decimal(0)

    return totals


@dataclass
class _CostCentreTotals:
    id: int
    name: str
    type: str
    income: int = 0
    expense: int = 0
    blown_lines: int = 0
    logo: str | None = None
    amount_uploaded: Decimal = Decimal(0)
    amount_attested: Decimal = Decimal(0)
    amount_paid: Decimal = Decimal(0)


class CostCentreSummaryList(APIView, AuthenticatedUserMixin):
    """Budget and claimed totals per GOrdian cost centre for this year.

    `expense` and `income` are the summed GOrdian budgets (expense as a positive
    number). The amounts are summed over every claim part on the cost centre
    this year, including parts on budget lines no longer on GOrdian. `logo` is
    the URL of the committee's logo on the section's website, if it has one.
    """

    def get(self, request: Request) -> Response:
        amounts = _amounts_by_line()
        cost_centres = list_cost_centres_from_gordian()
        cc_by_id = {cc.id: cc for cc in cost_centres}
        scc_by_id = {scc.id: scc for scc in list_secondary_cost_centres_from_gordian()}
        logos = get_logos()

        totals = {
            cc.id: _CostCentreTotals(
                id=cc.id, name=cc.name, type=cc.type, logo=logos.get(logo_key(cc.name))
            )
            for cc in cost_centres
        }

        for bl in list_budget_lines_from_gordian():
            scc = scc_by_id.get(bl.scc_id)
            if scc is None or scc.cc_id not in cc_by_id:
                continue
            cc = cc_by_id[scc.cc_id]
            entry = totals[cc.id]
            entry.income += bl.income
            entry.expense += abs(bl.expense)
            line = amounts.get(_line_key(cc.name, scc.name, bl.name), _Claimed())
            if _is_blown(bl.expense, line.uploaded):
                entry.blown_lines += 1

        cc_id_by_name = {_normalise(cc.name): cc.id for cc in cost_centres}
        for (cc_name, _, _), line in amounts.items():
            cc_id = cc_id_by_name.get(cc_name)
            if cc_id is None:
                continue
            entry = totals[cc_id]
            entry.amount_uploaded += line.uploaded
            entry.amount_attested += line.attested
            entry.amount_paid += line.paid

        return Response(CostCentreSummarySerializer(totals.values(), many=True).data)


class CostCentreDetailView(APIView, AuthenticatedUserMixin):
    def get(self, request: Request, cost_centre_id: int) -> Response:
        try:
            cost_centre = next(
                cc for cc in list_cost_centres_from_gordian() if cc.id == cost_centre_id
            )
        except StopIteration:
            raise NotFound(f"No cost_centre with id {cost_centre_id} found")

        secondary_cost_centres = list_secondary_cost_centres_from_gordian(
            cost_center=cost_centre.id
        )

        # This year's claims on the cost centre, by secondary cost centre and line
        claimed = {
            key[1:]: line
            for key, line in _amounts_by_line().items()
            if key[0] == _normalise(cost_centre.name)
        }

        scc_data: dict[str, dict] = {}
        for scc in secondary_cost_centres:
            budget_lines = []
            for bl in list_budget_lines_from_gordian(secondary_cost_center=scc.id):
                line_amounts = claimed.pop(
                    (_normalise(scc.name), _normalise(bl.name)), _Claimed()
                )
                budget_lines.append(
                    {
                        "id": bl.id,
                        "name": bl.name,
                        "secondary_cost_centre_id": scc.id,
                        "accounts": bl.account,
                        "income": bl.income,
                        "expense": bl.expense,
                        "comment": bl.comment,
                        "active": True,
                        "amount_uploaded": line_amounts.uploaded,
                        "amount_attested": line_amounts.attested,
                        "amount_paid": line_amounts.paid,
                        "blown": _is_blown(bl.expense, line_amounts.uploaded),
                    }
                )

            scc_data[_normalise(scc.name)] = {
                "id": scc.id,
                "name": scc.name,
                "cost_centre_id": scc.cc_id,
                "active": True,
                "budget_lines": budget_lines,
            }

        # Claims on lines missing from GOrdian's budget, e.g. after a line was renamed
        for (scc_key, _), line in claimed.items():
            scc_entry = scc_data.setdefault(
                scc_key,
                {
                    "id": None,
                    "name": line.secondary_cost_centre,
                    "cost_centre_id": None,
                    "active": False,
                    "budget_lines": [],
                },
            )
            scc_entry["budget_lines"].append(
                {
                    "id": None,
                    "name": line.budget_line,
                    "income": None,
                    "expense": None,
                    "comment": None,
                    "active": False,
                    "amount_uploaded": line.uploaded,
                    "amount_attested": line.attested,
                    "amount_paid": line.paid,
                    "blown": False,
                }
            )

        data = {
            "id": cost_centre.id,
            "name": cost_centre.name,
            "type": cost_centre.type,
            "active": True,
            "secondary_cost_centres": list(scc_data.values()),
        }

        return Response(CostCentreSerializer(data).data)


class BudgetLineDetailView(APIView, AuthenticatedUserMixin):
    def get(self, request: Request, budget_line_id: int) -> Response:
        try:
            budget_line = next(
                bl for bl in list_budget_lines_from_gordian() if bl.id == budget_line_id
            )
        except StopIteration:
            raise NotFound(f"No budget_line with id {budget_line_id} found")

        scc = next(
            scc
            for scc in list_secondary_cost_centres_from_gordian()
            if scc.id == budget_line.scc_id
        )
        cc = next(cc for cc in list_cost_centres_from_gordian() if cc.id == scc.cc_id)

        amounts = _amounts_by_line()
        line_amounts = amounts.get(
            _line_key(cc.name, scc.name, budget_line.name), _Claimed()
        )

        data = {
            "id": budget_line.id,
            "name": budget_line.name,
            "secondary_cost_centre_id": scc.id,
            "accounts": budget_line.account,
            "income": budget_line.income,
            "expense": budget_line.expense,
            "comment": budget_line.comment,
            "active": True,
            "amount_uploaded": line_amounts.uploaded,
            "amount_attested": line_amounts.attested,
            "amount_paid": line_amounts.paid,
            "blown": _is_blown(budget_line.expense, line_amounts.uploaded),
        }

        return Response(BudgetLineSerializer(data).data)
