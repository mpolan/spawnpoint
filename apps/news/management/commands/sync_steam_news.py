import requests

from django.core.management.base import BaseCommand, CommandError
from apps.news.services.steam_importer import SteamImportError, sync_steam_news

class Command(BaseCommand):
    help = "Importuj aktualności Steam dla gry o podanym APP_ID."

    def add_arguments(self, parser):
        parser.add_argument("--app-id", type=int, required=True, help="Steam APP_ID gry")

    def handle(self, *args, **options):
        app_id = options["app_id"]
        if app_id <= 0:
            raise CommandError("APP_ID musi być dodatni.")

        try:
            articles = sync_steam_news(app_id)
        except (SteamImportError, requests.RequestException) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(self.style.SUCCESS(
            f"Zaimportowano nowych wiadomości: {len(articles)} (APP_ID: {app_id})."
        ))
