from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = "Prepare the michal presentation scenario without importing or changing IGDB games."

    def add_arguments(self, parser):
        parser.add_argument("--reset-passwords", action="store_true",
                            help="Reset named demo-user passwords to demo123; otherwise preserve existing passwords.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo działa wyłącznie przy DEBUG=True.")
        output = StringIO()
        call_command("seed_accounts", reset_passwords=options["reset_passwords"], stdout=output)
        call_command("seed_events", refresh_dates=True, stdout=output)
        call_command("seed_accounts", stdout=output)
        call_command("seed_reviews", stdout=output)
        call_command("seed_notifications", stdout=output)
        self.stdout.write(output.getvalue())
        self.stdout.write(self.style.SUCCESS(
            "Scenariusz gotowy. Konto prezentacyjne: michal. "
            + ("Hasło kont demonstracyjnych: demo123." if options["reset_passwords"] else
               "Hasła istniejących kont zachowane; nowe konta mają hasło demo123.")
        ))
