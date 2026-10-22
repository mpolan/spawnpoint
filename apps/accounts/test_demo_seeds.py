import json
from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from urllib.parse import urlsplit

from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import resolve
from django.utils import timezone

from apps.accounts.models import FriendRequest, User
from apps.events.management.commands.seed_events import TOP_GAMES_PATH
from apps.events.models import Event, EventCoOrganizer, EventOccurrence, EventRegistration
from apps.events.permissions import can_assign_coorganizer_role, can_manage_coorganizers
from apps.games.management.commands.seed_reviews import presentation_games
from apps.games.models import Game, GameFollow, Review
from apps.notifications.models import Notification


@override_settings(DEBUG=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class DemoSeedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with TOP_GAMES_PATH.open(encoding="utf-8") as source:
            data = json.load(source)[:50]
        Game.objects.bulk_create([
            Game(title=row["name"], slug=f"local-igdb-{row['id']}", igdb_id=row["id"],
                 igdb_rating=row.get("rating"), igdb_rating_count=row.get("rating_count"),
                 igdb_game_type="Main Game")
            for row in data
        ])

    def seed(self, **options):
        call_command("seed_demo", stdout=StringIO(), **options)

    def test_complete_presentation_scenario_and_unchanged_igdb(self):
        before = list(Game.objects.order_by("pk").values())
        self.seed()
        michal = User.objects.get(username="michal")
        self.assertFalse(michal.is_staff)
        self.assertFalse(michal.is_superuser)
        self.assertTrue(michal.groups.filter(name="Organizers").exists())
        self.assertEqual(FriendRequest.objects.filter(receiver=michal, status="PN").count(), 3)
        self.assertEqual(EventCoOrganizer.objects.filter(receiver=michal, status="PN").count(), 2)
        for game in presentation_games():
            self.assertEqual(game.reviews.count(), 4)
            self.assertEqual(len(set(game.reviews.values_list("body", flat=True))), 4)
            self.assertTrue(GameFollow.objects.filter(game=game, user=michal).exists())
        self.assertFalse(Review.objects.filter(user=michal).exists())
        self.assertEqual(list(Game.objects.order_by("pk").values()), before)
        latest = list(Notification.objects.filter(recipient=michal)[:5])
        self.assertEqual({row.notification_type for row in latest}, {"FR", "CR", "ER"})
        self.assertTrue(all(not row.is_read for row in latest))
        self.assertTrue(Notification.objects.filter(recipient=michal, notification_type="EC").exists())
        for row in Notification.objects.all():
            resolve(urlsplit(row.url).path)
            row.full_clean()
        for row in Review.objects.all():
            row.full_clean()
        for row in EventOccurrence.objects.all():
            row.full_clean()

    def test_roles_match_real_permission_rules(self):
        self.seed()
        michal = User.objects.get(username="michal")
        community = Event.objects.get(title="Spotkanie społeczności SpawnPoint")
        self.assertTrue(can_manage_coorganizers(michal, community))
        self.assertSetEqual(set(community.coorganizer_invitations.filter(status="AC").values_list("role", flat=True)), {"AD", "MO", "DE"})
        indie = Event.objects.get(title="Wieczór indie - Hollow Knight i Undertale")
        ola = indie.coorganizer_invitations.get(receiver__username="ola")
        kasia = indie.coorganizer_invitations.get(receiver__username="kasia")
        self.assertTrue(can_assign_coorganizer_role(michal, ola, "DE"))
        self.assertFalse(can_assign_coorganizer_role(michal, kasia, "DE"))
        minecraft = Event.objects.get(title="Minecraft: Java Edition - wspólne budowanie")
        self.assertFalse(can_manage_coorganizers(michal, minecraft))

    def test_rerun_restores_demo_states_preserves_ids_and_other_data(self):
        outsider = User.objects.create_user(username="independent", password="keep")
        group, _ = Group.objects.get_or_create(name="Organizers")
        outsider.groups.add(group)
        self.seed()
        michal = User.objects.get(username="michal")
        michal.set_password("keep-my-password")
        michal.save(update_fields=["password"])
        own_review = Review.objects.create(user=michal, game=Game.objects.first(), rating=3, body="Moja recenzja z prezentacji")
        other_notification = Notification.objects.create(recipient=outsider, notification_type="GN", message="Własne dane", url="/")
        models = (User, Event, EventOccurrence, EventRegistration, FriendRequest, EventCoOrganizer, Review, Notification, GameFollow)
        ids = {model: set(model.objects.values_list("pk", flat=True)) for model in models}
        Notification.objects.filter(recipient=michal).update(is_read=True)
        FriendRequest.objects.filter(receiver=michal, sender__username="kasia").update(status="AC")
        EventCoOrganizer.objects.filter(receiver=michal, status="PN").update(status="DC")
        next_date = timezone.localdate() + timedelta(days=2)
        with patch("apps.events.management.commands.seed_events.timezone.localdate", return_value=next_date):
            self.seed()
        for model in models:
            self.assertSetEqual(set(model.objects.values_list("pk", flat=True)), ids[model])
        self.assertTrue(Notification.objects.filter(recipient=michal, is_read=False).exists())
        self.assertEqual(FriendRequest.objects.get(receiver=michal, sender__username="kasia").status, "PN")
        self.assertEqual(EventCoOrganizer.objects.filter(receiver=michal, status="PN").count(), 2)
        michal.refresh_from_db()
        self.assertTrue(michal.check_password("keep-my-password"))
        self.assertTrue(outsider.groups.filter(name="Organizers").exists())
        own_review.refresh_from_db()
        self.assertEqual(own_review.body, "Moja recenzja z prezentacji")
        other_notification.refresh_from_db()
        self.assertEqual(other_notification.message, "Własne dane")
        future = Event.objects.get(title="Spotkanie społeczności SpawnPoint").occurrences.order_by("starts_at").first()
        self.assertEqual(timezone.localtime(future.starts_at).date(), next_date + timedelta(days=4))

    def test_deleted_notification_is_recreated_and_password_reset_is_explicit(self):
        self.seed()
        michal = User.objects.get(username="michal")
        count = Notification.objects.count()
        Notification.objects.filter(recipient=michal).first().delete()
        michal.set_password("another-password")
        michal.save(update_fields=["password"])
        self.seed(reset_passwords=True)
        self.assertEqual(Notification.objects.count(), count)
        michal.refresh_from_db()
        self.assertTrue(michal.check_password("demo123"))

    def test_missing_igdb_game_rolls_back_entire_scenario(self):
        Game.objects.filter(igdb_id=1020).delete()
        with self.assertRaisesMessage(CommandError, "sync_top_games"):
            self.seed()
        self.assertFalse(User.objects.exists())
        self.assertFalse(Event.objects.exists())
        self.assertFalse(Notification.objects.exists())
        self.assertFalse(Review.objects.exists())

    @override_settings(DEBUG=False)
    def test_all_demo_commands_require_debug(self):
        for command in ("seed_accounts", "seed_events", "seed_reviews", "seed_notifications", "seed_demo"):
            with self.subTest(command=command):
                with self.assertRaisesMessage(CommandError, "DEBUG=True"):
                    call_command(command, stdout=StringIO())
