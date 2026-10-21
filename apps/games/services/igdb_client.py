
import time

import requests
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


class IGDBClient:
    TOKEN_URL = "https://id.twitch.tv/oauth2/token"
    GAMES_URL = "https://api.igdb.com/v4/games"
    TIMEOUT = 10

    def __init__(self):
        self.client_id = settings.IGDB_CLIENT_ID
        self.client_secret = settings.IGDB_CLIENT_SECRET

        if not self.client_id or not self.client_secret:
            raise ImproperlyConfigured(
                "Missing IGDB_CLIENT_ID or IGDB_CLIENT_SECRET."
            )

        self._access_token = None
        self._token_expires_at = 0

    def get_access_token(self) -> str:
        """Return a valid Twitch application access token."""

        if (
            self._access_token
            and time.monotonic() < self._token_expires_at
        ):
            return self._access_token

        response = requests.post(
            self.TOKEN_URL,
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "grant_type": "client_credentials",
            },
            timeout=self.TIMEOUT,
        )
        response.raise_for_status()

        data = response.json()

        self._access_token = data["access_token"]

        # Refresh slightly before the token expires.
        expires_in = int(data["expires_in"])
        self._token_expires_at = (
            time.monotonic() + max(expires_in - 60, 0)
        )

        return self._access_token

    def get_game(self, igdb_id: int) -> dict | None:
        """Fetch one game from IGDB by its external ID."""

        if igdb_id <= 0:
            raise ValueError("IGDB ID must be positive.")

        token = self.get_access_token()

        query = f"""
            fields
                name,
                slug,
                summary,
                first_release_date,
                cover.image_id,
                genres.name,
                genres.slug,
                platforms.name,
                platforms.slug,
                involved_companies.company.name,
                involved_companies.developer,
                involved_companies.publisher,
                rating,
                rating_count,
                aggregated_rating,
                aggregated_rating_count,
                dlcs,
                expansions,
                external_games.uid,
                external_games.external_game_source,
                game_type.type,
                updated_at;
            where id = {igdb_id};
            limit 1;
        """

        response = requests.post(
            self.GAMES_URL,
            headers={
                "Client-ID": self.client_id,
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            },
            data=query,
            timeout=self.TIMEOUT,
        )
        response.raise_for_status()

        games = response.json()

        return games[0] if games else None
