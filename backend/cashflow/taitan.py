"""Logos of the cost centres, from the committee pages on the section's website.

Taitan serves the website's content: https://github.com/datasektionen/bawang-content
"""

import re

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils.text import slugify
from pydantic import BaseModel
from structlog import get_logger

logger = get_logger(__name__)

LOGOS_CACHE_KEY = "taitan:logos"


class _Page(BaseModel):
    title: str
    slug: str
    image: str | None = None
    nav: list["_Page"] | None = None


def get_logos() -> dict[str, str]:
    """Returns logo URLs by `logo_key`, or none while the website is unreachable.

    Cached for LOGO_CACHE_TIMEOUT hours.
    """
    logos = cache.get(LOGOS_CACHE_KEY)
    if logos is None:
        try:
            logos = _fetch_logos()
            timeout = settings.LOGO_CACHE_TIMEOUT * 60 * 60
        except (requests.RequestException, ValueError) as e:
            logger.warning("could not fetch logos from taitan", error=str(e))
            # Tried again in a while, not on every request until then
            logos, timeout = {}, 5 * 60
        cache.set(LOGOS_CACHE_KEY, logos, timeout=timeout)
    return logos


def logo_key(name: str) -> str:
    """The key of a cost centre or committee page in `get_logos`.

    A year's edition of a project, like "METAspexet 2027", gets the project's logo.
    """
    return slugify(re.sub(r"\s+\d{4}$", "", name.strip()))


def _fetch_logos() -> dict[str, str]:
    response = requests.get(f"{settings.TAITAN_URL}/namnder", timeout=5)
    response.raise_for_status()

    logos: dict[str, str] = {}
    pages = [_Page.model_validate_json(response.text)]
    while pages:
        page = pages.pop()
        pages.extend(page.nav or [])
        if page.image:
            # Pages are found by title, or by address when the title is a nickname
            logos[logo_key(page.title)] = page.image
            logos[page.slug.rsplit("/", 1)[-1]] = page.image
    return logos
