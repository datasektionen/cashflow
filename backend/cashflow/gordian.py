"""This module defines functions to retrieve and parse budget information from the GOrdian API.

https://github.com/datasektionen/gordian
"""

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import chain
from typing import Annotated, Any, Literal

import requests
from django.conf import settings
from django.core.cache import cache
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, TypeAdapter
from requests import Response
from structlog import get_logger
from structlog.contextvars import bind_contextvars

from core.models import ClaimPart

logger = get_logger(__name__)


# ======================
# Data models
# ======================
def validate_cost_centre_type(value: Any) -> Any:
    if value not in ("committee", "partition", "project", "projectX", "other"):
        return "other"
    return value


class GordianModel(BaseModel):
    # Some names on GOrdian end with a space, which claims don't keep
    model_config = ConfigDict(str_strip_whitespace=True)


class GCostCenter(GordianModel):
    id: int = Field(alias="CostCentreID")
    name: str = Field(alias="CostCentreName")
    type: Annotated[
        Literal["committee", "partition", "project", "projectX", "other"],
        BeforeValidator(validate_cost_centre_type),
    ] = Field(alias="CostCentreType")


class GSecondaryCostCenter(GordianModel):
    id: int = Field(alias="SecondaryCostCentreID")
    cc_id: int = Field(alias="CostCentreID")
    name: str = Field(alias="SecondaryCostCentreName")


def validate_account(value: Any) -> list[int]:
    """Ensures the account field is correctly formatted and parses it to a list of account numbers."""
    # In GOrdian the account field can be in the following formats:
    #   (1): 4209            Only one account
    #   (2): 3041, 3042      These specific accounts
    #   (3): 3021-3025       All accounts in the range
    #   (4): (empty)         No accounts
    if isinstance(value, list):
        return [int(x) for x in value]
    elif not isinstance(value, str):
        raise TypeError(f"Expected a list of ints or a string, got {type(value)}")
    if re.fullmatch(r"\d{4}(, \d{4})*", value):  # (1) or (2)
        return [int(a) for a in value.split(",")]
    if bounds := re.fullmatch(r"(\d{4})-(\d{4})", value):  # (3)
        return list(range(int(bounds[1]), int(bounds[2]) + 1))
    # (4), or a malformed account on GOrdian
    return []


class GBudgetLine(GordianModel):
    id: int = Field(alias="BudgetLineID")
    scc_id: int = Field(alias="SecondaryCostCentreID")
    name: str = Field(alias="BudgetLineName")
    account: Annotated[list[int], BeforeValidator(validate_account)] = Field(
        alias="BudgetLineAccount"
    )
    income: int = Field(alias="BudgetLineIncome")
    expense: int = Field(alias="BudgetLineExpense")
    comment: str = Field(alias="BudgetLineComment")


# Type adapters, better for performance to define these once
# These handle parsing list responses from GOrdian
CC_LIST = TypeAdapter(list[GCostCenter])
SCC_LIST = TypeAdapter(list[GSecondaryCostCenter])
BL_LIST = TypeAdapter(list[GBudgetLine])

BUDGET_CACHE_KEY = "gordian:budget"


@dataclass(frozen=True)
class Budget:
    cost_centres: list[GCostCenter]
    secondary_cost_centres: list[GSecondaryCostCenter]
    budget_lines: list[GBudgetLine]


# ======================
# API request functions
# ======================


def get_budget(force_refresh: bool = False) -> Budget:
    """Returns GOrdian's whole budget.

    Once older than GORDIAN_COST_CENTER_CACHE_TIMEOUT hours, the cached budget is
    still returned while a new one is fetched in the background.
    :param force_refresh: Forces fetching from the API, bypassing the cache
    """
    cached = None if force_refresh else cache.get(BUDGET_CACHE_KEY)
    if cached is None:
        # Requests that find nothing cached share one fetch
        with _fetching:
            cached = None if force_refresh else cache.get(BUDGET_CACHE_KEY)
            if cached is None:
                return _refresh_budget()
    budget, fetched_at = cached
    if time.time() - fetched_at > settings.GORDIAN_COST_CENTER_CACHE_TIMEOUT * 60 * 60:
        refresh_budget_in_background()
    return budget


def refresh_budget_in_background() -> None:
    """Fetches the budget in a background thread, unless a fetch is already running."""
    if not _fetching.acquire(blocking=False):
        return

    def refresh() -> None:
        try:
            _refresh_budget()
        except Exception:
            logger.exception("could not refresh the gordian budget")
        finally:
            _fetching.release()

    threading.Thread(target=refresh, daemon=True).start()


_fetching = threading.Lock()


def _refresh_budget() -> Budget:
    budget = _fetch_budget()
    # Never expires, get_budget refreshes it once it is stale
    cache.set(BUDGET_CACHE_KEY, (budget, time.time()), timeout=None)
    return budget


def list_cost_centres_from_gordian() -> list[GCostCenter]:
    """Lists all cost centers on GOrdian."""
    return get_budget().cost_centres


def list_secondary_cost_centres_from_gordian(
    cost_center: int | GCostCenter | None = None,
) -> list[GSecondaryCostCenter]:
    secondary_cost_centers = get_budget().secondary_cost_centres
    if cost_center is None:
        return secondary_cost_centers
    cc_id = cost_center.id if isinstance(cost_center, GCostCenter) else cost_center
    return [scc for scc in secondary_cost_centers if scc.cc_id == cc_id]


def list_budget_lines_from_gordian(
    secondary_cost_center: int | GSecondaryCostCenter | None = None,
) -> list[GBudgetLine]:
    budget_lines = get_budget().budget_lines
    if secondary_cost_center is None:
        return budget_lines
    scc_id = (
        secondary_cost_center.id
        if isinstance(secondary_cost_center, GSecondaryCostCenter)
        else secondary_cost_center
    )
    return [bl for bl in budget_lines if bl.scc_id == scc_id]


def retrieve_account_from_gordian(part: ClaimPart) -> list[int]:
    """Retrieves the account number for the budget line for this expense or invoice part"""

    try:
        cost_center = next(
            cc for cc in list_cost_centres_from_gordian() if cc.name == part.cost_centre
        )
    except StopIteration as e:
        raise ValueError(
            f"Could not find the cost center `{part.cost_centre}` on GOrdian"
        ) from e

    try:
        secondary_cost_center = next(
            scc
            for scc in list_secondary_cost_centres_from_gordian(cost_center)
            if scc.name == part.secondary_cost_centre
        )
    except StopIteration as e:
        raise ValueError(
            f"Could not find the secondary cost center `{cost_center.name}/{part.secondary_cost_centre}` on GOrdian`"
        ) from e

    try:
        budget_line = next(
            bl
            for bl in list_budget_lines_from_gordian(secondary_cost_center)
            if bl.name == part.budget_line
        )
    except StopIteration as e:
        raise ValueError(
            f"Could not find the budget line `{cost_center.name}/{secondary_cost_center.name}/{part.budget_line}` on GOrdian"
        ) from e

    return budget_line.account


# ======================
# Helper functions
# ======================


def _get(endpoint: str, **kwargs) -> Response:
    bind_contextvars(gordian_request_url=endpoint)
    response = requests.get(endpoint, timeout=30, **kwargs)
    bind_contextvars(gordian_response_status_code=response.status_code)
    response.raise_for_status()
    return response


def _fetch_budget() -> Budget:
    # GOrdian has no endpoint for the whole budget, so this takes a request per cost
    # centre and secondary cost centre
    cost_centres = _fetch(CC_LIST, "CostCentres")
    if not cost_centres:
        # GOrdian is empty while a new budget is uploaded, don't cache that
        raise ValueError("GOrdian returned no cost centres")

    with ThreadPoolExecutor(max_workers=8) as pool:
        secondary = _fetch_each(pool, SCC_LIST, "SecondaryCostCentres", cost_centres)
        budget_lines = _fetch_each(pool, BL_LIST, "BudgetLines", secondary)
    return Budget(cost_centres, secondary, budget_lines)


def _fetch[T](
    adapter: TypeAdapter[list[T]], endpoint: str, parent_id: int | None = None
) -> list[T]:
    params = None if parent_id is None else {"id": parent_id}
    response = _get(f"{settings.BUDGET_URL}/api/{endpoint}", params=params)
    # GOrdian answers null when there are none
    if response.text.strip() == "null":
        return []
    return adapter.validate_json(response.text)


def _fetch_each[T](
    pool: ThreadPoolExecutor,
    adapter: TypeAdapter[list[T]],
    endpoint: str,
    parents: list[GCostCenter] | list[GSecondaryCostCenter],
) -> list[T]:
    # One request per parent, in parallel
    children = pool.map(lambda parent: _fetch(adapter, endpoint, parent.id), parents)
    return list(chain.from_iterable(children))
