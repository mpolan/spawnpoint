import requests

from django.core.management.base import BaseCommand, CommandError
from apps.games.services.igdb_importer import sync_igdb_game, IGDBImportError

class Command(BaseCommand):
    help = (
        "Synchronize an existing local game with IGDB. "
        "Use --local-id to link a game during its first synchronization."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "igdb_id",
            type=int,
            help="IGDB game ID"
        )
        parser.add_argument(
            "--local-id",
            default=None,
            type=int,
            help="Local game ID"
        )
        parser.add_argument(
            "--with-addons",
            action="store_true",
            help="Accepted for compatibility; add-ons are synchronized by default",
        )

    def handle(self, *args, **options):
        self.stdout.write("Preparing do sync game...")
        igdb_id = options["igdb_id"]
        local_id = options["local_id"]
        
        if igdb_id <= 0:
            raise CommandError("IGDB ID must be a positive integer.")

        try:
            game = sync_igdb_game(
                igdb_id, local_id, with_addons=True
            )
        except (IGDBImportError, requests.RequestException) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully synchronized: {game.title} "
                f"(Local ID: {game.pk}, IGDB ID: {game.igdb_id})"
            )
        )
        self.stdout.write(
            f"Synchronized DLC: {game.dlcs.count()}, "
            f"expansions: {game.expansions.count()}"
        )
