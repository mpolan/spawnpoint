
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.utils.text import slugify

from apps.events.models import Event, EventOccurrence, EventCoOrganizer
from apps.accounts.models import FriendRequest


User = get_user_model()

DEMO_PASSWORD = "demo123"

PUBLIC = User.ProfileVisibility.PUBLIC
FRIENDS = User.ProfileVisibility.FRIENDS
PRIVATE = User.ProfileVisibility.PRIVATE

DEMO_USERS = {
    "michal": ("Michał", "Gracz i organizator wydarzeń.", PUBLIC),
    "anna": ("Anna", "Uwielbiam RPG i Cyberpunka.", FRIENDS),
    "ania": ("Anna", "Fanka gier indie.", PUBLIC),
    "kuba": ("Kuba", "Hollow Knight i Hades.", PUBLIC),
    "kubson": ("Kuba", "Gry strategiczne i FPS.", PUBLIC),
    "ola": ("Ola", "Elden Ring i gry kooperacyjne.", PUBLIC),
    "adam": ("Adam", "Turnieje i gry multiplayer.", PUBLIC),
    "tomek": ("Tomek", "Najczęściej gram wieczorami.", FRIENDS),
    "TomekMotorek": ("Tomek", "Motoryzacja i symulatory.", PUBLIC),
    "kasia": ("Kasia", "Stardew Valley i cozy games.", PUBLIC),
    "piotr": ("Piotr", "Fan gier strategicznych.", PUBLIC),
    "natalia": ("Natalia", "RPG i gry przygodowe.", FRIENDS),
    "bartek": ("Bartek", "FPS i gry zespołowe.", PUBLIC),
    "grzesiek": ("Grzesiek", "Lubię gry survivalowe.", PUBLIC),
}

DEMO_NAMES = {
    "michal": ("Michał", "Kowalski"),
    "anna": ("Anna", "Nowak"),
    "ania": ("Anna", "Wiśniewska"),
    "kuba": ("Jakub", "Wójcik"),
    "kubson": ("Jakub", "Kowalczyk"),
    "ola": ("Aleksandra", "Kamińska"),
    "adam": ("Adam", "Lewandowski"),
    "tomek": ("Tomasz", "Tomaszewski"),
    "TomekMotorek": ("Tomasz", "Szymański"),
    "kasia": ("Katarzyna", "Woźniak"),
    "piotr": ("Piotr", "Dąbrowski"),
    "natalia": ("Natalia", "Kozłowska"),
    "bartek": ("Bartosz", "Jankowski"),
    "grzesiek": ("Grzegorz", "Mazur"),
}

S = FriendRequest.InvitationStatus

FRIEND_REQUESTS = [
    # Zaakceptowane - znajomi Michała
    ("michal", "anna", S.ACCEPTED),
    ("kuba", "michal", S.ACCEPTED),
    ("ola", "michal", S.ACCEPTED),
    ("michal", "TomekMotorek", S.ACCEPTED),
    ("michal", "kubson", S.ACCEPTED),

    # Oczekujące - otrzymane przez Michała
    ("kasia", "michal", S.PENDING),
    ("tomek", "michal", S.PENDING),
    ("piotr", "michal", S.PENDING),

    # Oczekujące - wysłane przez Michała
    ("michal", "natalia", S.PENDING),
    ("michal", "bartek", S.PENDING),

    # Zaproszenia odrzucone
    ("michal", "adam", S.DECLINED),
    ("ania", "michal", S.DECLINED),

    # Zaproszenie anulowane
    ("michal", "grzesiek", S.CANCELLED),

    # Relacje pozostałych użytkowników
    ("anna", "kuba", S.ACCEPTED),
    ("ola", "ania", S.ACCEPTED),
    ("tomek", "bartek", S.ACCEPTED),
    ("adam", "piotr", S.PENDING),
    ("natalia", "kasia", S.PENDING),
]


# ============== CO-ORGANIZER INVITATIONS ==============

CS = EventCoOrganizer.InvitationStatus
CR = EventCoOrganizer.RoleType

COMMUNITY = "Spotkanie społeczności SpawnPoint"
WITCHER = "The Witcher 3: Wild Hunt - projekt spotkania"

GTA = "Grand Theft Auto V - wspólne kontrakty"
INDIE = "Wieczór indie - Hollow Knight i Undertale"
DOOM = "Doom - turniej LAN Białystok"
ELDEN_RING = "Elden Ring - weekendowe wyprawy"
MINECRAFT = "Minecraft: Java Edition - wspólne budowanie"
PORTAL = "Kooperacyjny maraton Portal 2"
STARDEW = "Stardew Valley - archiwalne spotkanie"

# (event_title, sender, receiver, status, role)

COORGANIZER_REQUESTS = [

    # ========== MICHAŁ: WŁASNE WYDARZENIA ==========

    # Spotkanie społeczności SpawnPoint
    (COMMUNITY, "michal", "anna", CS.ACCEPTED, CR.ADMIN),
    (COMMUNITY, "michal", "kuba", CS.ACCEPTED, CR.MODERATOR),
    (COMMUNITY, "michal", "ola", CS.ACCEPTED, CR.DEFAULT),

    (COMMUNITY, "michal", "kasia", CS.PENDING, CR.DEFAULT),
    (COMMUNITY, "michal", "bartek", CS.PENDING, CR.DEFAULT),

    (COMMUNITY, "michal", "adam", CS.DECLINED, CR.DEFAULT),
    (COMMUNITY, "michal", "piotr", CS.CANCELLED, CR.DEFAULT),

    # The Witcher 3: Wild Hunt - szkic
    (WITCHER, "michal", "ania", CS.ACCEPTED, CR.ADMIN),
    (WITCHER, "michal", "tomek", CS.ACCEPTED, CR.MODERATOR),
    (WITCHER, "michal", "natalia", CS.ACCEPTED, CR.DEFAULT),

    (WITCHER, "michal", "grzesiek", CS.PENDING, CR.DEFAULT),
    (WITCHER, "michal", "kubson", CS.PENDING, CR.DEFAULT),

    (WITCHER, "michal", "bartek", CS.DECLINED, CR.DEFAULT),
    (WITCHER, "michal", "piotr", CS.CANCELLED, CR.DEFAULT),

    # ========== MICHAŁ: OTRZYMANE ZAPROSZENIA ==========

    (GTA, "anna", "michal", CS.PENDING, CR.DEFAULT),
    (ELDEN_RING, "ola", "michal", CS.PENDING, CR.DEFAULT),

    (INDIE, "kuba", "michal", CS.ACCEPTED, CR.ADMIN),
    (MINECRAFT, "kuba", "michal", CS.ACCEPTED, CR.MODERATOR),
    (DOOM, "anna", "michal", CS.ACCEPTED, CR.DEFAULT),

    (PORTAL, "ola", "michal", CS.DECLINED, CR.DEFAULT),
    (STARDEW, "anna", "michal", CS.CANCELLED, CR.DEFAULT),

    # ========== RELACJE INNYCH UŻYTKOWNIKÓW ==========

    (GTA, "anna", "kuba", CS.ACCEPTED, CR.MODERATOR),
    (INDIE, "kuba", "kasia", CS.ACCEPTED, CR.ADMIN),
    (INDIE, "michal", "ola", CS.ACCEPTED, CR.MODERATOR),
    (INDIE, "michal", "adam", CS.ACCEPTED, CR.DEFAULT),
    (INDIE, "michal", "natalia", CS.PENDING, CR.DEFAULT),
    (MINECRAFT, "kuba", "anna", CS.ACCEPTED, CR.DEFAULT),
    (ELDEN_RING, "ola", "bartek", CS.ACCEPTED, CR.MODERATOR),
    (PORTAL, "ola", "adam", CS.PENDING, CR.DEFAULT),
]


def seed_admin():
    admin, created = User.objects.get_or_create(
        username="admin",
        defaults={
            "display_name": "Administrator",
            "email": "admin@example.test",
            "is_staff": True,
            "is_superuser": True,
        },
    )

    if created:
        admin.set_password("admin")
        admin.save(update_fields=["password"])
    elif not (admin.is_staff and admin.is_superuser):
        raise CommandError(
            "Konto 'admin' już istnieje, ale nie jest superuserem."
        )

    if (admin.first_name, admin.last_name) != ("Adam", "Nowak"):
        admin.first_name, admin.last_name = "Adam", "Nowak"
        admin.save(update_fields=["first_name", "last_name"])

    return created


def seed_users(reset_passwords=False):
    users = {}
    created_count = 0

    for username, (display_name, bio, visibility) in DEMO_USERS.items():
        first_name, last_name = DEMO_NAMES[username]
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "display_name": display_name,
                "bio": bio,
                "profile_visibility": visibility,
                "email": f"{username.lower()}@example.test",
                "first_name": first_name,
                "last_name": last_name,
            },
        )

        updated_fields = []
        if (user.first_name, user.last_name) != (first_name, last_name):
            user.first_name, user.last_name = first_name, last_name
            updated_fields.extend(["first_name", "last_name"])
        if created or reset_passwords:
            user.set_password(DEMO_PASSWORD)
            updated_fields.append("password")
        if updated_fields:
            user.save(update_fields=updated_fields)
        if created:
            created_count += 1

        users[username] = user

    return users, created_count

ORGANIZER_USERNAMES = ("michal", "anna", "kuba", "ola")

ORGANIZER_PERMISSIONS = {
    Event: [
        "view_event",
        "add_event",
        "change_event",
        "delete_event",
    ],
    EventOccurrence: [
        "view_eventoccurrence",
        "add_eventoccurrence",
        "change_eventoccurrence",
        "delete_eventoccurrence",
    ],
}


def seed_organizers(users):
    group, _ = Group.objects.get_or_create(
        name="Organizers"
    )

    permissions = []

    for model, codenames in ORGANIZER_PERMISSIONS.items():
        content_type = ContentType.objects.get_for_model(model)

        for codename in codenames:
            permission = Permission.objects.get(
                content_type=content_type,
                codename=codename
            )
            permissions.append(permission)

    group.permissions.set(permissions)

    group.user_set.add(*[
        users[username]
        for username in ORGANIZER_USERNAMES
    ])

def seed_friend_requests(users):
    created_count = 0
    updated_count = 0

    for sender_name, receiver_name, status in FRIEND_REQUESTS:
        sender = users[sender_name]
        receiver = users[receiver_name]

        # Para użytkowników jest unikalna niezależnie
        # od kierunku zaproszenia.
        friend_request = FriendRequest.objects.filter(
            Q(sender=sender, receiver=receiver) |
            Q(sender=receiver, receiver=sender)
        ).first()

        if friend_request is None:
            FriendRequest.objects.create(
                sender=sender,
                receiver=receiver,
                status=status,
            )
            created_count += 1
            continue

        # Ponowny seed przywraca demonstracyjny stan relacji.
        if (
            friend_request.sender_id != sender.pk
            or friend_request.receiver_id != receiver.pk
            or friend_request.status != status
        ):
            friend_request.sender = sender
            friend_request.receiver = receiver
            friend_request.status = status
            friend_request.save(
                update_fields=[
                    "sender",
                    "receiver",
                    "status",
                    "updated_at",
                ]
            )
            updated_count += 1

    return created_count, updated_count



def seed_coorganizer_requests(users):
    created_count = 0
    updated_count = 0

    # Seed_events tworzy slug w formacie:
    # demo-{slugify(title)}
    event_slugs = {
        title: f"demo-{slugify(title)}"
        for title, *_ in COORGANIZER_REQUESTS
    }

    events = Event.objects.in_bulk(
        event_slugs.values(),
        field_name="slug"
    )

    # Na świeżej bazie seed_accounts uruchamiany jest
    # przed seed_events. Wtedy pomijamy ten segment.
    if not events:
        return 0, 0, True

    missing_events = set(event_slugs.values()) - set(events)

    if missing_events:
        raise CommandError(
            "Brakuje wydarzeń demonstracyjnych: "
            + ", ".join(sorted(missing_events))
            + ". Uruchom python manage.py seed_events."
        )

    for title, sender_name, receiver_name, status, role in COORGANIZER_REQUESTS:
        event = events[event_slugs[title]]
        sender = users[sender_name]
        receiver = users[receiver_name]

        invitation, created = EventCoOrganizer.objects.get_or_create(
            event=event,
            receiver=receiver,
            defaults={
                "sender": sender,
                "status": status,
                "role": role,
            },
        )

        if created:
            created_count += 1
            continue

        # Przywracamy dane demonstracyjne, jeśli zostały zmienione
        updated_fields = []

        if invitation.sender_id != sender.pk:
            invitation.sender = sender
            updated_fields.append("sender")

        if invitation.status != status:
            invitation.status = status
            updated_fields.append("status")

        if invitation.role != role:
            invitation.role = role
            updated_fields.append("role")

        if updated_fields:
            invitation.save(
                update_fields=[*updated_fields, "updated_at"]
            )
            updated_count += 1

    return created_count, updated_count, False


class Command(BaseCommand):
    help = "Prepare demo users, friendships and co-organizer roles centered on michal."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset-passwords", action="store_true",
            help="Reset passwords of the named demo users to demo123 (not admin).",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                "seed_accounts działa wyłącznie przy DEBUG=True."
            )

        with transaction.atomic():
            admin_created = seed_admin()
            users, users_created = seed_users(reset_passwords=options["reset_passwords"])
            seed_organizers(users)
            co_created, co_updated, co_skipped = seed_coorganizer_requests(users)
            requests_created, requests_updated = seed_friend_requests(users)

        self.stdout.write(
            self.style.SUCCESS(
                "Accounts seeded successfully.\n"
                f"New admin: {int(admin_created)}\n"
                f"New users: {users_created}\n"
                f"New friend requests: {requests_created}\n"
                f"Updated friend requests: {requests_updated}\n"
                f"New co-organizer invitations: {co_created}\n"
                f"Updated co-organizer invitations: {co_updated}\n" 
            )
        )
        if co_skipped:
            self.stdout.write(
                self.style.WARNING(
                    "Co-organizer invitations skipped: "
                    "brak wydarzeń demonstracyjnych. "
                    "Uruchom seed_events, a następnie ponownie seed_accounts."
                )
            )
