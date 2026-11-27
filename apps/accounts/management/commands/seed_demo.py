from io import StringIO

from django.conf import settings
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.events.models import Event
from apps.games.models import Game
from apps.community.models import Post, Tag


class Command(BaseCommand):
    help = "Prepare the michal presentation scenario without importing or changing IGDB games."

    def add_arguments(self, parser):
        parser.add_argument(
            "--clear", action="store_true",
            help=(
                "Delete ALL users (including admin), events, friendships, reviews, follows, "
                "notifications, community posts, comments, reactions, media records and tags, "
                "groups, sessions and admin logs, then recreate demo data. "
                "Preserve IGDB games (igdb_id set), their catalog metadata and relations. "
                "Delete games without an IGDB ID. New demo passwords: demo123; admin: admin."
            ),
        )
        parser.add_argument("--reset-passwords", action="store_true",
                            help="Reset named demo-user passwords to demo123; otherwise preserve existing passwords.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo działa wyłącznie przy DEBUG=True.")
        if options["clear"]:
            # SET_NULL would leave posts and comments orphaned after deleting users.
            # Deleting posts also cascades to comments, reactions and media records.
            Post.objects.all().delete()
            Tag.objects.all().delete()
            # Events protect their organizers; remove them before deleting accounts.
            # User cascades clear friendships, reviews, follows and notifications.
            Event.objects.all().delete()
            LogEntry.objects.all().delete()
            get_user_model().objects.all().delete()
            Group.objects.all().delete()
            Session.objects.all().delete()
            Game.objects.filter(igdb_id__isnull=True).delete()
        output = StringIO()
        call_command("seed_accounts", reset_passwords=options["reset_passwords"], stdout=output)
        call_command("seed_events", refresh_dates=True, stdout=output)
        call_command("seed_accounts", stdout=output)
        call_command("seed_reviews", stdout=output)
        call_command("seed_notifications", stdout=output)
        call_command("seed_posts", stdout=output)
        self.stdout.write(output.getvalue())
        self.stdout.write(self.style.SUCCESS(
            "Scenariusz gotowy. Konto prezentacyjne: michal. "
            + ("Hasło kont demonstracyjnych: demo123; admin: admin." if options["clear"] else
               "Hasło kont demonstracyjnych: demo123." if options["reset_passwords"] else
               "Hasła istniejących kont zachowane; nowe konta mają hasło demo123.")
        ))
