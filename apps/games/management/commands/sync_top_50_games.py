import json
import requests
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from apps.games.services.igdb_importer import sync_igdb_game, IGDBImportError

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "top_50.json"

with open(DATA_PATH, 'r') as f:
    TOP_50 = json.load(f)

class Command(BaseCommand):
    help = (
        "..."
    )

    def handle(self, *args, **options):
        self.stdout.write("Preparing do sync games...")

        for el in TOP_50:
            try:     
                game = sync_igdb_game(el['id'])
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
