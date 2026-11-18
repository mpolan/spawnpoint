
from datetime import datetime, timezone as dt_timezone
import html
import logging
import re

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import transaction
from django.utils.html import strip_tags
from django.utils import timezone

from apps.news.models import Article
from apps.games.models import Game
from .steam_client import SteamNewsClient
from .followers import notify_article_followers


logger = logging.getLogger(__name__)


class SteamImportError(Exception):
    """Error during Steam news synchronization."""
    pass

def clean_steam_content(content: str) -> str:
    if not content:
        return ""

    content = re.sub(
        r"\[(carousel|img|previewyoutube)\b[^\]]*\].*?\[/\1\s*\]",
        " ", content, flags=re.IGNORECASE | re.DOTALL,
    )
    content = re.sub(r"\[/?previewyoutube\b[^\]]*\]", " ", content, flags=re.IGNORECASE)
    content = re.sub(r"\[/(?:p|h[1-4])\s*\]|\[/?hr\s*/?\]", "\n", content, flags=re.IGNORECASE)
    content = re.sub(r"\[\*\]", "\n", content)
    content = re.sub(r"\[/\*\]", "", content)
    content = re.sub(r"\[/?[a-z][^\]\r\n]*\]", "", content, flags=re.IGNORECASE)
    content = strip_tags(content)
    content = html.unescape(content)
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    content = re.sub(r"[^\S\n]+", " ", content)
    content = re.sub(r" *\n *", "\n", content)
    content = re.sub(r"\n{3,}", "\n\n", content)

    return content.strip()

def sync_steam_news(app_id: int) -> list[Article]:
    client = SteamNewsClient()
    if app_id is None or app_id <= 0:
        raise SteamImportError("APP_ID must be positive.")

    try:
        game = Game.objects.get(steam_app_id=app_id)
    except Game.DoesNotExist:
        logger.warning("SPIP: import Steam APP_ID %s: brak lokalnej gry.", app_id)
        return []
    except Game.MultipleObjectsReturned:
        logger.warning("SKIP: import Steam APP_ID %s: wiele pasujących gier.", app_id)
        return []

    has_previous_import = Article.objects.filter(
        game=game, source=Article.SourceType.STEAM,
    ).exists()
    steam_data = client.get_news(app_id)
    articles = []

    for data in steam_data:
        try:
            if not isinstance(data, dict):
                raise ValueError("News item must be an object.")
            
            for field in ("gid", "title", "url"):
                if not isinstance(data.get(field), str) or not data[field].strip():
                    raise ValueError(f"Missing or invalid {field}.")
            
            for field in ("contents", "feedlabel"):
                if not isinstance(data.get(field, ""), str):
                    raise ValueError(f"Invalid {field}.")
            
            timestamp = data.get("date")
            
            if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
                raise ValueError("Missing or invalid date.")

            title = data["title"].strip()
            summary = clean_steam_content(data.get("contents", ""))[:500]
            body = clean_steam_content(data.get("contents", ""))
            status = Article.StatusType.PUBLISHED
            published_at = timezone.now()
            source = Article.SourceType.STEAM
            external_id = data["gid"].strip()
            source_url = data["url"].strip()
            URLValidator(schemes=["http", "https"])(source_url)
            source_name = data.get("feedlabel", "").strip()
            source_published_at = datetime.fromtimestamp(timestamp, tz=dt_timezone.utc)
            author = None

            Article(
                title=title, summary=summary, body=body, status=status,
                source=source, external_id=external_id, source_url=source_url,
                source_name=source_name, source_published_at=source_published_at,
                game=game, author=author,
            ).full_clean(validate_unique=False, validate_constraints=False)

        except (ValidationError, ValueError, TypeError, OverflowError, OSError) as exc:
            logger.warning("SKIP: Wadliwy wpis Steam APP_ID %s: %s", app_id, exc)
            continue

        with transaction.atomic():
            article, created = Article.objects.get_or_create(
                source=source,
                external_id=external_id,
                defaults={
                    "title": title,
                    "summary": summary,
                    "body": body,
                    "status": status,
                    "published_at": published_at,
                    "source_url": source_url,
                    "source_name": source_name,
                    "source_published_at": source_published_at,
                    "author": author,
                    "game": game,
                    "last_synced_at": timezone.now(),
                },
            )
            if created:
                notify_article_followers(article, notify=has_previous_import)
                articles.append(article)

    return articles
