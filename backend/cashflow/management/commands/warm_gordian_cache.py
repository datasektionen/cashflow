from django.core.management.base import BaseCommand

from cashflow import gordian


class Command(BaseCommand):
    help = (
        "Warm the Gordian cache (cost centres, secondary cost centres, budget lines)."
    )

    def handle(self, *args, **options):
        budget = gordian.get_budget(force_refresh=True)

        self.stdout.write(
            self.style.SUCCESS(
                f"Warmed Gordian cache: {len(budget.cost_centres)} cost centres, "
                f"{len(budget.secondary_cost_centres)} secondary cost centres, "
                f"{len(budget.budget_lines)} budget lines."
            )
        )
