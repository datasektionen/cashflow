from django.urls import path

from budget.api.views import (
    BudgetLineDetailView,
    CostCentreDetailView,
    CostCentreSummaryList,
    CostCentreTree,
)

urlpatterns = [
    path(
        "cost-centres/summary/",
        CostCentreSummaryList.as_view(),
        name="costcentre-summary",
    ),
    path("cost-centres/tree/", CostCentreTree.as_view(), name="costcentre-tree"),
    path(
        "cost-centres/<int:cost_centre_id>/",
        CostCentreDetailView.as_view(),
        name="costcentre-detail",
    ),
    path(
        "budget-lines/<int:budget_line_id>/",
        BudgetLineDetailView.as_view(),
        name="budgetline-detail",
    ),
]
