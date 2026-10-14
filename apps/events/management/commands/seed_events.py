
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.events.models import Event, EventOccurrence, EventRegistration
from apps.games.models import Game


User = get_user_model()

DEMO_PASSWORD = "sp_demo_password"

DEMO_USERS = {
    "sp_demo_anna": "Anna",
    "sp_demo_kuba": "Kuba",
    "sp_demo_ola": "Ola",
    "sp_demo_adam": "Adam",
}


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


EVENTS_DATA = [
    {
        "title": "Cyberpunk 2077 - wspólne kontrakty",
        "description": "Cotygodniowe wspólne sesje dla fanów Cyberpunka.",
        "organizer": "sp_demo_anna",
        "games": ["cyberpunk-2077"],
        "category": Event.CategoryType.REGULAR,
        "recurrence": Event.RecurrenceType.WEEKLY,
        "recurrence_description": "Spotkania co tydzień o 20:00.",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(2, 20, capacity=6, registrations={
                "sp_demo_kuba": EventRegistration.StatusType.REGISTERED,
                "sp_demo_ola": EventRegistration.StatusType.REGISTERED,
            }),
            slot(9, 20, capacity=6, registrations={
                "sp_demo_adam": EventRegistration.StatusType.REGISTERED,
            }),
            slot(16, 20, capacity=6),
        ],
    },
    {
        "title": "Wieczór indie - Hollow Knight i Hades",
        "description": "Spotkania dla fanów niezależnych gier.",
        "organizer": "sp_demo_kuba",
        "games": ["hollow-knight", "hades"],
        "category": Event.CategoryType.REGULAR,
        "recurrence": Event.RecurrenceType.WEEKLY,
        "recurrence_description": "Raz w tygodniu, bez limitu uczestników.",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(1, 19, registrations={
                "sp_demo_anna": EventRegistration.StatusType.REGISTERED,
            }),
            slot(8, 19),
        ],
    },
    {
        "title": "DOOM Eternal - turniej LAN Białystok",
        "description": "Stacjonarny turniej z ograniczoną liczbą miejsc.",
        "organizer": "sp_demo_anna",
        "games": ["doom-eternal"],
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
                    "sp_demo_kuba": EventRegistration.StatusType.REGISTERED,
                    "sp_demo_ola": EventRegistration.StatusType.REGISTERED,
                },
            ),
        ],
    },
    {
        "title": "Elden Ring - weekendowe wyprawy",
        "description": "Wspólne eksplorowanie świata Elden Ring.",
        "organizer": "sp_demo_ola",
        "games": ["elden-ring"],
        "category": Event.CategoryType.REGULAR,
        "recurrence": Event.RecurrenceType.CUSTOM,
        "recurrence_description": "Spotkania co dwa tygodnie.",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(3, 19, duration=3, capacity=4, registrations={
                "sp_demo_anna": EventRegistration.StatusType.REGISTERED,
                "sp_demo_adam": EventRegistration.StatusType.CANCELLED,
            }),
            slot(17, 19, duration=3, capacity=4),
        ],
    },
    {
        "title": "Civilization VI - liga strategów",
        "description": "Regularne rozgrywki strategiczne.",
        "organizer": "sp_demo_kuba",
        "games": ["sid-meiers-civilization-vi"],
        "category": Event.CategoryType.REGULAR,
        "recurrence": Event.RecurrenceType.MONTHLY,
        "recurrence_description": "Spotkania planowane raz w miesiącu.",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(6, 18, duration=4, capacity=8, registrations={
                "sp_demo_anna": EventRegistration.StatusType.REGISTERED,
            }),
            slot(
                36, 18, duration=4, capacity=8,
                status=EventOccurrence.StatusType.CANCELLED,
            ),
        ],
    },
    {
        "title": "Spotkanie społeczności SpawnPoint",
        "description": "Spotkanie integracyjne społeczności graczy.",
        "organizer": "sp_demo_adam",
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
                registrations={
                    "sp_demo_ola": EventRegistration.StatusType.REGISTERED,
                },
            ),
        ],
    },
    {
        "title": "Kooperacyjny maraton It Takes Two",
        "description": "Specjalny wieczór wspólnej rozgrywki.",
        "organizer": "sp_demo_ola",
        "games": ["it-takes-two"],
        "category": Event.CategoryType.SPECIAL,
        "recurrence": Event.RecurrenceType.NONE,
        "recurrence_description": "",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(
                11, 18, duration=4, capacity=8, price="10.00",
                registrations={
                    "sp_demo_anna": EventRegistration.StatusType.REGISTERED,
                    "sp_demo_kuba": EventRegistration.StatusType.REGISTERED,
                },
            ),
        ],
    },
    {
        "title": "Stardew Valley - archiwalne spotkanie",
        "description": "Zakończone spotkanie społeczności.",
        "organizer": "sp_demo_anna",
        "games": ["stardew-valley"],
        "category": Event.CategoryType.REGULAR,
        "recurrence": Event.RecurrenceType.NONE,
        "recurrence_description": "",
        "status": Event.StatusType.PUBLISHED,
        "occurrences": [
            slot(-8, 18, registrations={
                "sp_demo_kuba": EventRegistration.StatusType.REGISTERED,
            }),
        ],
    },
    {
        "title": "Baldur's Gate 3 - projekt turnieju",
        "description": "Wydarzenie w przygotowaniu. Brak terminów.",
        "organizer": "sp_demo_ola",
        "games": ["baldurs-gate-3"],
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


def seed_data():
    games_by_slug = Game.objects.in_bulk(field_name="slug")

    required_games = {
        slug
        for data in EVENTS_DATA
        for slug in data["games"]
    }

    missing_games = required_games - set(games_by_slug)

    if missing_games:
        raise CommandError(
            "Brak gier: "
            + ", ".join(sorted(missing_games))
            + ". Uruchom najpierw python manage.py seed_games."
        )

    # ============== USERS ==============

    users = {}

    for username, display_name in DEMO_USERS.items():
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"display_name": display_name},
        )

        if created:
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=["password"])

        users[username] = user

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
            games_by_slug[slug]
            for slug in data["games"]
        ])

        # Zachowujemy już istniejące terminy i zapisy.
        # Dzięki temu ponowny seed ich nie duplikuje.
        if event.occurrences.exists():
            continue

        # ============== OCCURRENCES ==============

        for occurrence_data in data["occurrences"]:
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

            occurrence = EventOccurrence(
                event=event,
                starts_at=starts_at,
                ends_at=ends_at,
                capacity=occurrence_data["capacity"],
                mode=occurrence_data["mode"],
                location=occurrence_data["location"],
                meeting_url=(
                    "https://example.com/spawnpoint-demo"
                    if is_online else ""
                ),
                price=Decimal(occurrence_data["price"]),
                status=occurrence_data["status"],
            )

            occurrence.full_clean()
            occurrence.save()
            created_occurrences += 1

            # ============== REGISTRATIONS ==============

            for username, status in occurrence_data["registrations"].items():
                registration = EventRegistration(
                    occurrence=occurrence,
                    user=users[username],
                    status=status,
                )

                registration.full_clean()
                registration.save()
                created_registrations += 1

    return (
        created_events,
        created_occurrences,
        created_registrations,
    )


class Command(BaseCommand):
    help = "Seed development database with sample events."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                "seed_events jest przeznaczony wyłącznie "
                "do środowiska deweloperskiego (DEBUG=True)."
            )

        self.stdout.write("Seeding Events database...")

        with transaction.atomic():
            events, occurrences, registrations = seed_data()

        self.stdout.write(
            self.style.SUCCESS(
                "Events seeded successfully.\n"
                f"New events: {events}\n"
                f"New occurrences: {occurrences}\n"
                f"New registrations: {registrations}"
            )
        )
