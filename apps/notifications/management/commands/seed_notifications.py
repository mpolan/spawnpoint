from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from apps.accounts.management.commands.seed_accounts import (
    COORGANIZER_REQUESTS, FRIEND_REQUESTS,
)
from apps.accounts.models import FriendRequest
from apps.events.models import Event, EventCoOrganizer, EventOccurrence, EventRegistration
from apps.notifications.models import Notification


class Command(BaseCommand):
    help = "Seed notifications matching demo friendships, invitations and event registrations."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_notifications działa wyłącznie przy DEBUG=True.")
        usernames = {name for _, sender, receiver, *_ in COORGANIZER_REQUESTS for name in (sender, receiver)}
        usernames.update(name for sender, receiver, _ in FRIEND_REQUESTS for name in (sender, receiver))
        users = get_user_model().objects.in_bulk(usernames, field_name="username")
        if set(users) != usernames:
            raise CommandError("Brakuje kont demonstracyjnych. Uruchom seed_accounts.")
        titles = {row[0] for row in COORGANIZER_REQUESTS}
        events = Event.objects.in_bulk(
            [f"demo-{slugify(title)}" for title in titles], field_name="slug"
        )
        if len(events) != len(titles):
            raise CommandError("Brakuje wydarzeń demonstracyjnych. Uruchom seed_events i seed_accounts.")
        rows = []
        types = Notification.NotificationType

        def add(recipient, actor, kind, message, url, read=False, priority=10):
            rows.append((priority, dict(
                recipient=recipient, actor=actor, notification_type=kind,
                message=message, url=url,
            ), read))

        friends_url = reverse("accounts:friends_dashboard")
        for sender_name, receiver_name, status in FRIEND_REQUESTS:
            sender, receiver = users[sender_name], users[receiver_name]
            if not FriendRequest.objects.filter(sender=sender, receiver=receiver, status=status).exists():
                continue
            if status == FriendRequest.InvitationStatus.PENDING:
                priority = {"kasia": 0, "tomek": 3}.get(sender_name, 10)
                add(receiver, sender, types.FRIEND_REQUEST,
                    f"{sender.get_display_name()} chce dodać Cię do znajomych. Otwórz zaproszenia, aby odpowiedzieć.",
                    friends_url, priority=priority)
            elif status == FriendRequest.InvitationStatus.ACCEPTED:
                add(sender, receiver, types.FRIEND_ACCEPTED,
                    f"{receiver.get_display_name()} przyjął Twoje zaproszenie. Możecie teraz planować wspólne sesje.",
                    friends_url, read=True)

        for title, sender_name, receiver_name, status, _ in COORGANIZER_REQUESTS:
            event = events[f"demo-{slugify(title)}"]
            sender, receiver = users[sender_name], users[receiver_name]
            if not EventCoOrganizer.objects.filter(event=event, sender=sender, receiver=receiver, status=status).exists():
                continue
            if status == EventCoOrganizer.InvitationStatus.PENDING:
                add(receiver, sender, types.COORGANIZER_REQUEST,
                    f"{sender.get_display_name()} zaprasza Cię do współorganizowania: {event.title}.",
                    reverse("events:coorganizer-dashboard"),
                    priority={"anna": 1, "ola": 4}.get(sender_name, 10))
            elif status == EventCoOrganizer.InvitationStatus.ACCEPTED:
                add(sender, receiver, types.COORGANIZER_ACCEPTED,
                    f"{receiver.get_display_name()} dołączył do zespołu wydarzenia: {event.title}. Możesz zarządzać jego rolą.",
                    reverse("events:coorganizer-manage", args=[event.slug]), read=True)

        registrations = EventRegistration.objects.filter(
            user=users["michal"], status=EventRegistration.StatusType.REGISTERED,
            occurrence__event__slug__startswith="demo-",
            occurrence__event__status=Event.StatusType.PUBLISHED,
            occurrence__ends_at__gt=timezone.now(),
        ).select_related("occurrence__event").order_by("occurrence__starts_at")
        seen_events = set()
        for registration in registrations:
            occurrence = registration.occurrence
            event = occurrence.event
            cancelled = occurrence.status == EventOccurrence.StatusType.CANCELLED
            if (event.pk, cancelled) in seen_events:
                continue
            seen_events.add((event.pk, cancelled))
            date = timezone.localtime(occurrence.starts_at).strftime("%d.%m, %H:%M")
            message = (
                f"Termin wydarzenia {event.title} ({date}) został anulowany. Sprawdź pozostałe terminy."
                if cancelled else
                f"Jesteś zapisany na {event.title}. Termin: {date}. Szczegóły spotkania znajdziesz na stronie wydarzenia."
            )
            add(users["michal"], event.organizer,
                types.EVENT_CANCELLED if cancelled else types.EVENT_REMINDER,
                message, reverse("events:detail", args=[event.slug]), priority=5 if cancelled else 2)

        created_count = 0
        seeded_count = 0
        michal_notification_ids = []
        now = timezone.now()
        for index, (_, data, read) in enumerate(sorted(rows, key=lambda row: row[0])):
            is_michal = data["recipient"].pk == users["michal"].pk
            if is_michal and len(michal_notification_ids) >= 3:
                continue
            # One reminder per demo event, even after shifting its occurrence dates.
            message = data.pop("message")
            if data["notification_type"] == types.EVENT_REMINDER:
                data["message__startswith"] = message.split(". Termin:")[0] + ". Termin:"
            elif data["notification_type"] == types.EVENT_CANCELLED:
                data["message__startswith"] = message.split(" (")[0] + " ("
            else:
                data["message"] = message
            notification, created = Notification.objects.update_or_create(
                **data, defaults={"message": message, "is_read": read},
            )
            Notification.objects.filter(pk=notification.pk).update(
                created_at=now - timedelta(minutes=3 * index + 2)
            )
            created_count += int(created)
            seeded_count += 1
            if is_michal:
                michal_notification_ids.append(notification.pk)
        if len(michal_notification_ids) != 3:
            raise CommandError("Brakuje trzech scenariuszy powiadomień Michała. Uruchom seed_demo.")
        Notification.objects.filter(recipient=users["michal"]).exclude(
            pk__in=michal_notification_ids
        ).delete()
        self.stdout.write(self.style.SUCCESS(
            f"Powiadomienia demonstracyjne: {seeded_count}; nowych: {created_count}. Michał: dokładnie 3."
        ))
