
import json
import requests
from pathlib import Path

from django.db import DataError, IntegrityError
from django.core.management.base import BaseCommand, CommandError

from apps.games.services.igdb_importer import (
    sync_igdb_game,
    IGDBImportError,
)


DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "top_N.json"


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
        self.stdout.write("Preparing to sync games...")

        # ===== LOAD JSON =====
        try:
            with open(DATA_PATH, "r", encoding="utf-8") as f:
                top_games = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError(f"Failed to load {DATA_PATH}: {exc}") from exc

        if not isinstance(top_games, list):
            raise CommandError("JSON data must contain a list of games.")

        # ===== VALIDATE N =====
        N = options["N"]

        if not 1 <= N <= len(top_games):
            raise CommandError(
                f"N must be between 1 and {len(top_games)}."
            )

        self.stdout.write(f"Synchronizing top {N} games...\n")

        # ===== SYNCHRONIZATION =====
        successful_games = 0
        failed_games = []

        for index, el in enumerate(top_games[:N], start=1):
            igdb_id = el["id"]

            try:
                game = sync_igdb_game(igdb_id)

            except (
                IGDBImportError,
                requests.RequestException,
                DataError,
                IntegrityError,
            ) as exc:
                self.stderr.write(
                    self.style.ERROR(
                        f"[{index}/{N}] Failed to synchronize "
                        f"IGDB ID {igdb_id} "
                        f"({el.get('name', 'Unknown')}): {exc}"
                    )
                )

                failed_games.append(igdb_id)
                continue

            successful_games += 1

            self.stdout.write(
                self.style.SUCCESS(
                    f"[{index}/{N}] Successfully synchronized: "
                    f"{game.title} "
                    f"(Local ID: {game.pk}, IGDB ID: {game.igdb_id}) (app_id: {game.steam_app_id})"
                )
            )

        # ===== SUMMARY =====
        self.stdout.write("\nSynchronization completed.")
        self.stdout.write(
            self.style.SUCCESS(
                f"Successful games: {successful_games}"
            )
        )
        self.stdout.write(
            f"Failed games: {len(failed_games)}"
        )

        if failed_games:
            self.stdout.write(
                self.style.WARNING(
                    f"Failed IGDB IDs: {failed_games}"
                )
            )
