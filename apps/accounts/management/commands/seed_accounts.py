
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType

from apps.events.models import Event, EventOccurrence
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
    "tomek": ("Tomek", "Najczęściej gram wieczorami.", PRIVATE),
    "TomekMotorek": ("Tomek", "Motoryzacja i symulatory.", PUBLIC),
    "kasia": ("Kasia", "Stardew Valley i cozy games.", PUBLIC),
    "piotr": ("Piotr", "Fan gier strategicznych.", PUBLIC),
    "natalia": ("Natalia", "RPG i gry przygodowe.", FRIENDS),
    "bartek": ("Bartek", "FPS i gry zespołowe.", PUBLIC),
    "grzesiek": ("Grzesiek", "Lubię gry survivalowe.", PUBLIC),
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

    return created


def seed_users():
    users = {}
    created_count = 0

    for username, (display_name, bio, visibility) in DEMO_USERS.items():
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "display_name": display_name,
                "bio": bio,
                "profile_visibility": visibility,
            },
        )

        if created:
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=["password"])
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

    group.user_set.set([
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


class Command(BaseCommand):
    help = "Seed development database with demo users and friendships."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                "seed_accounts działa wyłącznie przy DEBUG=True."
            )

        with transaction.atomic():
            admin_created = seed_admin()
            users, users_created = seed_users()
            seed_organizers(users)
            requests_created, requests_updated = seed_friend_requests(users)

        self.stdout.write(
            self.style.SUCCESS(
                "Accounts seeded successfully.\n"
                f"New admin: {int(admin_created)}\n"
                f"New users: {users_created}\n"
                f"New friend requests: {requests_created}\n"
                f"Updated friend requests: {requests_updated}"
            )
        )
