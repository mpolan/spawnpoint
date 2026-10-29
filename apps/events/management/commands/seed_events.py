
import json
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps import games
from apps.events.models import Event, EventOccurrence, EventRegistration
from apps.games.models import Game


User = get_user_model()
TOP_GAMES_PATH = Path(games.__file__).resolve().parent / "data" / "top_N.json"

def slot(
    days,
    hour,
    duration=2,
    mode=EventOccurrence.ModeType.ONLINE,
    capacity=None,
    price="0.00",
    location="",
    status=EventOccurrence.StatusType.SCHEDULED,
    registrations=None,
):
    return {
        "days": days,
        "hour": hour,
        "duration": duration,
        "mode": mode,
        "capacity": capacity,
        "price": price,
        "location": location,
        "status": status,
        "registrations": registrations or {},
    }


# Game references use IGDB IDs from top_N.json, independent of local slugs.
EVENTS_DATA = [
    {
        "title": "Grand Theft Auto V - wspólne kontrakty",
        "description": "Cotygodniowe wspólne sesje dla fanów GTA V.",
        "organizer": "anna",
        "games": [1020],
        "category": Event.CategoryType.REGULAR,
        "recurrence": Event.RecurrenceType.WEEKLY,
        "recurrence_description": "Spotkania co tydzień o 20:00.",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(2, 20, capacity=6, registrations={
                "michal": EventRegistration.StatusType.REGISTERED,
                "ola": EventRegistration.StatusType.REGISTERED,
            }),
            slot(9, 20, capacity=6, registrations={
                "adam": EventRegistration.StatusType.REGISTERED,
            }),
            slot(16, 20, capacity=6),
        ],
    },
    {
        "title": "Wieczór indie - Hollow Knight i Undertale",
        "description": "Spotkania dla fanów niezależnych gier.",
        "organizer": "kuba",
        "games": [14593, 12517],
        "category": Event.CategoryType.REGULAR,
        "recurrence": Event.RecurrenceType.WEEKLY,
        "recurrence_description": "Raz w tygodniu, bez limitu uczestników.",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(1, 19, registrations={
                "michal": EventRegistration.StatusType.REGISTERED,
            }),
            slot(8, 19),
        ],
    },
    {
        "title": "Doom - turniej LAN Białystok",
        "description": "Stacjonarny turniej z ograniczoną liczbą miejsc.",
        "organizer": "anna",
        "games": [7351],
        "category": Event.CategoryType.SPECIAL,
        "recurrence": Event.RecurrenceType.NONE,
        "recurrence_description": "",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(
                5, 16, duration=5,
                mode=EventOccurrence.ModeType.IN_PERSON,
                capacity=2,
                price="35.00",
                location="Białystok, ul. Lipowa 1",
                registrations={
                    "kuba": EventRegistration.StatusType.REGISTERED,
                    "ola": EventRegistration.StatusType.REGISTERED,
                },
            ),
        ],
    },
    {
        "title": "Elden Ring - weekendowe wyprawy",
        "description": "Wspólne eksplorowanie świata Elden Ring.",
        "organizer": "ola",
        "games": [119133],
        "category": Event.CategoryType.REGULAR,
        "recurrence": Event.RecurrenceType.CUSTOM,
        "recurrence_description": "Spotkania co dwa tygodnie.",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(3, 19, duration=3, capacity=4, registrations={
                "anna": EventRegistration.StatusType.REGISTERED,
                "michal": EventRegistration.StatusType.CANCELLED,
            }),
            slot(17, 19, duration=3, capacity=4),
        ],
    },
    {
        "title": "Minecraft: Java Edition - wspólne budowanie",
        "description": "Regularne spotkania na wspólnym serwerze Minecraft.",
        "organizer": "kuba",
        "games": [121],
        "category": Event.CategoryType.REGULAR,
        "recurrence": Event.RecurrenceType.MONTHLY,
        "recurrence_description": "Spotkania planowane raz w miesiącu.",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(6, 18, duration=4, capacity=8, registrations={
                "anna": EventRegistration.StatusType.REGISTERED,
            }),
            slot(
                36, 18, duration=4, capacity=8,
                status=EventOccurrence.StatusType.CANCELLED,
                registrations={"michal": EventRegistration.StatusType.REGISTERED},
            ),
        ],
    },
    {
        "title": "Spotkanie społeczności SpawnPoint",
        "description": (
            "Spotkanie społeczności prowadzone przez Michała. Najpierw poznajemy nowych "
            "graczy, później planujemy wspólne sesje i dzielimy się rekomendacjami. "
            "Anna koordynuje zapisy, Kuba prowadzi spotkanie, a Ola pomaga uczestnikom. "
            "Można dołączyć bez wcześniejszego doświadczenia."
        ),
        "organizer": "michal",
        "games": [],
        "category": Event.CategoryType.REGULAR,
        "recurrence": Event.RecurrenceType.NONE,
        "recurrence_description": "",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(
                4, 17, duration=3,
                mode=EventOccurrence.ModeType.IN_PERSON,
                location="Warszawa, ul. Marszałkowska 1",
                capacity=12,
                registrations={
                    "ola": EventRegistration.StatusType.REGISTERED,
                    "anna": EventRegistration.StatusType.REGISTERED,
                    "kuba": EventRegistration.StatusType.REGISTERED,
                },
            ),
            slot(12, 19, capacity=10, registrations={
                "anna": EventRegistration.StatusType.REGISTERED,
            }),
        ],
    },
    {
        "title": "Kooperacyjny maraton Portal 2",
        "description": "Specjalny wieczór wspólnej rozgrywki.",
        "organizer": "ola",
        "games": [72],
        "category": Event.CategoryType.SPECIAL,
        "recurrence": Event.RecurrenceType.NONE,
        "recurrence_description": "",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(
                11, 18, duration=4, capacity=8, price="10.00",
                registrations={
                    "anna": EventRegistration.StatusType.REGISTERED,
                    "kuba": EventRegistration.StatusType.REGISTERED,
                },
            ),
        ],
    },
    {
        "title": "Stardew Valley - archiwalne spotkanie",
        "description": "Zakończone spotkanie społeczności.",
        "organizer": "anna",
        "games": [17000],
        "category": Event.CategoryType.REGULAR,
        "recurrence": Event.RecurrenceType.NONE,
        "recurrence_description": "",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(-8, 18, registrations={
                "kuba": EventRegistration.StatusType.REGISTERED,
            }),
        ],
    },
    {
        "title": "The Witcher 3: Wild Hunt - projekt spotkania",
        "description": "Wydarzenie w przygotowaniu. Brak terminów.",
        "organizer": "michal",
        "games": [1942],
        "category": Event.CategoryType.SPECIAL,
        "recurrence": Event.RecurrenceType.NONE,
        "recurrence_description": "",
        "status": Event.StatusType.DRAFT,
        "occurrences": [],
    },
]


def make_datetime(days, hour):
    target_date = timezone.localdate() + timedelta(days=days)
    naive_datetime = datetime.combine(target_date, time(hour=hour))
    return timezone.make_aware(
        naive_datetime,
        timezone.get_current_timezone(),
    )


def seed_data(refresh_dates=False):
    try:
        with TOP_GAMES_PATH.open(encoding="utf-8") as source:
            top_games = {game["id"]: game["name"] for game in json.load(source)}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CommandError(f"Nie można wczytać listy gier {TOP_GAMES_PATH}: {exc}") from exc

    required_games = {
        igdb_id
        for data in EVENTS_DATA
        for igdb_id in data["games"]
    }

    outside_top_50 = required_games - set(top_games)
    if outside_top_50:
        raise CommandError(
            "Gry wydarzeń nie występują w top_N.json (IGDB ID): "
            + ", ".join(map(str, sorted(outside_top_50)))
            + ". Zaktualizuj EVENTS_DATA."
        )

    games_by_igdb_id = Game.objects.in_bulk(required_games, field_name="igdb_id")
    missing_games = required_games - set(games_by_igdb_id)

    if missing_games:
        raise CommandError(
            "Brak gier: "
            + ", ".join(
                f"{top_games[igdb_id]} (IGDB ID: {igdb_id})"
                for igdb_id in sorted(missing_games)
            )
            + ". Uruchom najpierw python manage.py sync_top_games."
        )



    # ============== USERS ==============

    required_usernames = {
        data["organizer"]
        for data in EVENTS_DATA
    }

    for data in EVENTS_DATA:
        for occurrence_data in data["occurrences"]:
            required_usernames.update(
                occurrence_data["registrations"].keys()
            )

    users = User.objects.in_bulk(
        required_usernames,
        field_name="username"
    )

    missing_users = required_usernames - set(users)

    if missing_users:
        raise CommandError(
            "Brak użytkowników: "
            + ", ".join(sorted(missing_users))
            + ". Uruchom najpierw python manage.py seed_accounts."
        )

    # ============== EVENTS ==============

    created_events = 0
    created_occurrences = 0
    created_registrations = 0

    for data in EVENTS_DATA:
        event, created = Event.objects.update_or_create(
            slug=f"demo-{slugify(data['title'])}",
            defaults={
                "title": data["title"],
                "description": data["description"],
                "organizer": users[data["organizer"]],
                "category": data["category"],
                "recurrence": data["recurrence"],
                "recurrence_description": data["recurrence_description"],
                "status": data["status"],
            },
        )

        if created:
            created_events += 1

        event.games.set([
            games_by_igdb_id[igdb_id]
            for igdb_id in data["games"]
        ])

        # Zachowujemy już istniejące terminy i zapisy.
        # Dzięki temu ponowny seed ich nie duplikuje.
        existing_occurrences = list(event.occurrences.order_by("starts_at", "pk"))
        if existing_occurrences and not refresh_dates:
            continue

        # ============== OCCURRENCES ==============

        for index, occurrence_data in enumerate(data["occurrences"]):
            starts_at = make_datetime(
                occurrence_data["days"],
                occurrence_data["hour"],
            )
            ends_at = starts_at + timedelta(
                hours=occurrence_data["duration"]
            )

            is_online = (
                occurrence_data["mode"]
                == EventOccurrence.ModeType.ONLINE
            )

            occurrence = (
                existing_occurrences[index] if index < len(existing_occurrences)
                else EventOccurrence(event=event)
            )
            values = dict(
                starts_at=starts_at, ends_at=ends_at,
                capacity=occurrence_data["capacity"], mode=occurrence_data["mode"],
                location=occurrence_data["location"], meeting_url=(
                    "https://example.com/spawnpoint-demo"
                    if is_online else ""
                ),
                price=Decimal(occurrence_data["price"]),
                status=occurrence_data["status"],
            )
            for field, value in values.items():
                setattr(occurrence, field, value)
            is_new = occurrence.pk is None
            occurrence.full_clean()
            occurrence.save()
            created_occurrences += int(is_new)

            # ============== REGISTRATIONS ==============

            for username, status in occurrence_data["registrations"].items():
                registration, created = EventRegistration.objects.update_or_create(
                    occurrence=occurrence,
                    user=users[username],
                    defaults={"status": status},
                )
                created_registrations += int(created)

    return (
        created_events,
        created_occurrences,
        created_registrations,
    )


class Command(BaseCommand):
    help = "Seed presentation events using existing IGDB games from top_N.json."

    def add_arguments(self, parser):
        parser.add_argument(
            "--refresh-dates", action="store_true",
            help="Refresh demo dates relative to today and restore scenario registrations, preserving IDs.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                "seed_events jest przeznaczony wyłącznie "
                "do środowiska deweloperskiego (DEBUG=True)."
            )

        self.stdout.write("Seeding Events database...")

        with transaction.atomic():
            events, occurrences, registrations = seed_data(refresh_dates=options["refresh_dates"])

        self.stdout.write(
            self.style.SUCCESS(
                "Events seeded successfully.\n"
                f"New events: {events}\n"
                f"New occurrences: {occurrences}\n"
                f"New registrations: {registrations}"
            )
        )
