import json
from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from urllib.parse import urlsplit

from django.contrib.auth.models import Group, Permission
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import resolve
from django.utils import timezone

from apps.accounts.models import FriendRequest, User
from apps.accounts.management.commands.seed_accounts import DEMO_NAMES
from apps.events.management.commands.seed_events import TOP_GAMES_PATH
from apps.events.models import Event, EventCoOrganizer, EventOccurrence, EventRegistration
from apps.events.permissions import can_assign_coorganizer_role, can_manage_coorganizers
from apps.games.management.commands.seed_reviews import presentation_games
from apps.games.models import Game, GameFollow, Review, Genre, Platform, PlatformFamily
from apps.notifications.models import Notification
from apps.community.models import Comment, Post, PostMedia, PostReaction, Tag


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
        self.assertEqual(Notification.objects.filter(recipient=michal).count(), 3)
        self.assertEqual(Post.objects.count(), 50)
        self.assertEqual(Comment.objects.count(), 53)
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

    def test_notification_seed_keeps_exactly_three_for_michal(self):
        self.seed()
        michal = User.objects.get(username="michal")
        others = list(Notification.objects.exclude(recipient=michal).order_by("pk").values_list("pk", flat=True))
        Notification.objects.create(recipient=michal, notification_type="GN", message="Extra", url="/")
        call_command("seed_notifications", stdout=StringIO())
        self.assertEqual(Notification.objects.filter(recipient=michal).count(), 3)
        self.assertEqual(list(Notification.objects.exclude(recipient=michal).order_by("pk").values_list("pk", flat=True)), others)
        from apps.notifications.context_processors import notification_context
        context = notification_context(type("Request", (), {"user": michal})())
        self.assertEqual(len(context["recent_notifications"]), 3)
        self.assertEqual(context["unread_notifications_count"], 3)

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
        models = (User, Event, EventOccurrence, EventRegistration, FriendRequest, EventCoOrganizer, Review, Notification, GameFollow, Post, Comment, PostReaction, Tag)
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

    def test_names_are_filled_for_existing_and_new_demo_users(self):
        user = User.objects.create_user(username="michal", password="keep-password")
        self.seed()
        user.refresh_from_db()
        self.assertTrue(user.check_password("keep-password"))
        for username, names in DEMO_NAMES.items():
            account = User.objects.get(username=username)
            self.assertEqual((account.first_name, account.last_name), names)
        admin = User.objects.get(username="admin")
        self.assertEqual((admin.first_name, admin.last_name), ("Adam", "Nowak"))

    def test_clear_removes_old_data_preserves_igdb_catalog_and_recreates_demo(self):
        self.seed()
        outsider = User.objects.create_user(username="old-user", password="old-password")
        event = Event.objects.create(title="Old event", slug="old-event", organizer=outsider)
        game = Game.objects.first()
        Review.objects.create(user=outsider, game=game, rating=1, body="Old review")
        Notification.objects.create(recipient=outsider, notification_type="GN", message="Old notification", url="/")
        Group.objects.create(name="Old group")
        Session.objects.create(session_key="old-session", session_data="", expire_date=timezone.now() + timedelta(days=1))
        manual = Game.objects.create(title="Manual game", slug="manual-game")
        family = PlatformFamily.objects.create(name="Demo PC", slug="demo-pc")
        platform = Platform.objects.create(name="PC", slug="pc", igdb_id=6, family=family)
        genre = Genre.objects.create(name="RPG", slug="rpg", igdb_id=12)
        game.platforms.add(platform)
        game.genres.add(genre)
        addon = Game.objects.create(title="IGDB DLC", slug="igdb-dlc", igdb_id=987654321, igdb_game_type="DLC")
        game.dlcs.add(addon)
        game.expansions.add(addon)
        before = list(Game.objects.filter(igdb_id__isnull=False).order_by("pk").values())
        old_user_ids = set(User.objects.values_list("pk", flat=True))
        permissions = set(Permission.objects.values_list("pk", flat=True))
        old_post = Post.objects.create(author=outsider, title="Old community post", body="Old body", post_type="DI")
        orphan_post = Post.objects.create(author=None, title="Orphan post", body="Orphan body", post_type="DI")
        Comment.objects.create(post=old_post, author=outsider, body="Old comment")
        Comment.objects.create(post=orphan_post, author=None, body="Orphan comment")
        PostMedia.objects.create(post=old_post, image="posts/media/old.png")
        PostReaction.objects.create(post=old_post, user=outsider, reaction_type="LI")
        old_tag = Tag.objects.create(name="Old community tag", slug="old-community-tag")
        old_post.tags.add(old_tag)
        old_community_ids = {
            model: set(model.objects.values_list("pk", flat=True))
            for model in (Post, Comment, PostMedia, PostReaction, Tag)
        }

        self.seed(clear=True)

        self.assertFalse(User.objects.filter(pk__in=old_user_ids).exists())
        self.assertFalse(Event.objects.filter(pk=event.pk).exists())
        self.assertFalse(Game.objects.filter(pk=manual.pk).exists())
        self.assertFalse(Group.objects.filter(name="Old group").exists())
        self.assertFalse(Session.objects.exists())
        self.assertEqual(list(Game.objects.order_by("pk").values()), before)
        self.assertTrue(game.platforms.filter(pk=platform.pk).exists())
        self.assertTrue(game.genres.filter(pk=genre.pk).exists())
        self.assertTrue(game.dlcs.filter(pk=addon.pk).exists())
        self.assertTrue(game.expansions.filter(pk=addon.pk).exists())
        self.assertTrue(PlatformFamily.objects.filter(pk=family.pk).exists())
        self.assertSetEqual(set(Permission.objects.values_list("pk", flat=True)), permissions)
        self.assertFalse(Review.objects.filter(body="Old review").exists())
        self.assertFalse(Notification.objects.filter(message="Old notification").exists())
        self.assertTrue(User.objects.get(username="michal").check_password("demo123"))
        self.assertTrue(User.objects.get(username="admin").check_password("admin"))
        self.assertTrue(Notification.objects.filter(recipient__username="michal", is_read=False).exists())
        for model, old_ids in old_community_ids.items():
            self.assertFalse(model.objects.filter(pk__in=old_ids).exists())
        self.assertEqual(Post.objects.count(), 50)
        self.assertEqual(Comment.objects.count(), 53)
        self.assertEqual(PostReaction.objects.count(), 93)
        self.assertFalse(PostMedia.objects.exists())
        self.assertEqual(Post.objects.filter(author=None).count(), 1)
        self.assertFalse(Comment.objects.filter(author=None).exists())

        self.seed(clear=True)
        self.assertEqual(Post.objects.count(), 50)
        self.assertEqual(Comment.objects.count(), 53)
        self.assertEqual(PostReaction.objects.count(), 93)
        self.assertEqual(list(Game.objects.order_by("pk").values()), before)

    def test_clear_rolls_back_if_reseeding_fails(self):
        self.seed()
        models = (User, Event, EventOccurrence, EventRegistration, FriendRequest, EventCoOrganizer, Review, Notification, GameFollow, Group, Post, Comment, PostReaction, Tag)
        before = {model: list(model.objects.order_by("pk").values()) for model in models}
        manual = Game.objects.create(title="Keep on failure", slug="keep-on-failure")
        with patch("apps.community.management.commands.seed_posts.Command.handle", side_effect=CommandError("Test failure")):
            with self.assertRaisesMessage(CommandError, "Test failure"):
                self.seed(clear=True)
        for model in models:
            self.assertEqual(list(model.objects.order_by("pk").values()), before[model])
        self.assertTrue(Game.objects.filter(pk=manual.pk).exists())

    @override_settings(DEBUG=False)
    def test_clear_requires_debug_before_deleting_anything(self):
        account = User.objects.create_user(username="untouched")
        with self.assertRaisesMessage(CommandError, "DEBUG=True"):
            self.seed(clear=True)
        self.assertTrue(User.objects.filter(pk=account.pk).exists())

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
