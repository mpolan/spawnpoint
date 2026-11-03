import requests

class SteamNewsClient:
    BASE_URL = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2"
    TIMEOUT = 10

    def get_news(self, app_id: int, count: int = 10) -> list[dict] | None:

        if app_id <= 0:
            raise ValueError("APP_ID must be positive.")

        response = requests.get(
            self.BASE_URL,
            params={
                "appid": str(app_id),
                "count": str(count),
                "feeds": "steam_community_announcements",
            },
            timeout=self.TIMEOUT,
        )
        response.raise_for_status()

        news = response.json()["appnews"]["newsitems"]
        return news
