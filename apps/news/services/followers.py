from datetime import timedelta
from urllib.parse import urlencode

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.games.models import GameFollow
from apps.news.models import Article
from apps.notifications.models import Notification
from apps.notifications.services import create_notification


def notify_article_followers(article, actor=None, *, notify=True):
    with transaction.atomic():
        article = Article.objects.select_for_update().get(pk=article.pk)
        if (
            article.status != Article.StatusType.PUBLISHED
            or article.followers_notification_processed_at is not None
        ):
            return

        now = timezone.now()
        article.followers_notification_processed_at = now
        article.save(update_fields=["followers_notification_processed_at"])

        # Również cichy import zużywa pierwszą publikację, aby późniejsza edycja
        # nie wysłała zaległych powiadomień.
        if not notify or article.game_id is None:
            return

        follows = GameFollow.objects.filter(game_id=article.game_id, created_at__lte=now)
        if article.source == Article.SourceType.STEAM:
            if (
                article.source_published_at is None
                or not now - timedelta(hours=24) <= article.source_published_at <= now
            ):
                return
            follows = follows.filter(created_at__lte=article.source_published_at)
            url = reverse("news:list") + "?" + urlencode({"game": article.game.slug})
        else:
            url = reverse("news:detail", kwargs={"pk": article.pk})

        recipients = User.objects.filter(pk__in=follows.values_list("user_id", flat=True))
        if actor is not None:
            recipients = recipients.exclude(pk=actor.pk)
        if article.author_id is not None:
            recipients = recipients.exclude(pk=article.author_id)
        for recipient in recipients:
            create_notification(
                recipient=recipient,
                actor=actor,
                notification_type=Notification.NotificationType.GAME_NEWS,
                message=f"Nowy artykuł dotyczący obserwowanej gry: {article.title}."[:250],
                url=url,
            )
