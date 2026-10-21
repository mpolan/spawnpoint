import json
import requests
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from apps.games.services.igdb_importer import sync_igdb_game, IGDBImportError

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "top_N.json"

with open(DATA_PATH, 'r') as f:
    TOP_N = json.load(f)
print("** LEN TOP_N ** : ", len(TOP_N))
class Command(BaseCommand):
    help = (
        "Synchronizes the top N games from IGDB using data/top_N.json. "
        "Updates existing games and imports missing ones, including DLCs and expansions."
    )
    def add_arguments(self, parser):
        parser.add_argument(
            "N",
            type=int,
            nargs="?",
            default=50,
            help="Number of top-ranked games to synchronize (default: 50)."
        )
    def handle(self, *args, **options):
        self.stdout.write("Preparing do sync games...")
        N = options["N"]
        if not 1 <= N <= len(TOP_N):
            raise CommandError(
                f"N must be between 1 and {len(TOP_N)}."
            )
        for el in TOP_N[:N]:
            try:     
                game = sync_igdb_game(el['id'])
            except (IGDBImportError, requests.RequestException) as exc:
                self.stderr.write(
                    self.style.ERROR(
                        f"Failed to synchronize IGDB ID {el['id']}: {exc}"
                    )
                )
                continue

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
