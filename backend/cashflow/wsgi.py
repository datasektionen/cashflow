"""
WSGI config for cashflow project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/1.8/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cashflow.settings")

application = get_wsgi_application()

# Fetch the budget before the first request needs it
from cashflow.gordian import refresh_budget_in_background  # noqa: E402

refresh_budget_in_background()
