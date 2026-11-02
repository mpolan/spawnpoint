import json
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.messages import ERROR, SUCCESS, get_messages
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import resolve, reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.games.models import Game
from .management.commands.seed_events import EVENTS_DATA, TOP_GAMES_PATH
from apps.accounts.management.commands.seed_accounts import COORGANIZER_REQUESTS
from .models import Event, EventCoOrganizer, EventOccurrence, EventRegistration
from .permissions import (
    can_manage_coorganizers, can_cancel_coorganizer_invitation,
    can_edit_event, can_edit_event_description, can_delete_event,
)
from .services import (
    EventCoOrganizerError, send_event_coorganizer_request,
    set_event_coorganizer_role, cancel_event_coorganizer_request,
)


@override_settings(DEBUG=True)
class SeedEventsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with TOP_GAMES_PATH.open(encoding="utf-8") as source:
            cls.top_games = json.load(source)
        # Deliberately use local slugs unlike the names/slugs supplied by IGDB.
        Game.objects.bulk_create([
            Game(title=data["name"], slug=f"local-{data['id']}", igdb_id=data["id"])
            for data in cls.top_games
        ])
        for username in ("anna", "michal", "kuba", "ola", "adam"):
            User.objects.create_user(username=username)

    def seed(self):
        call_command("seed_events", stdout=StringIO())

    def test_uses_existing_igdb_games_without_modifying_them(self):
        games_before = list(Game.objects.order_by("pk").values())
        self.seed()
        self.assertEqual(Event.objects.count(), len(EVENTS_DATA))
        for data in EVENTS_DATA:
            event = Event.objects.get(title=data["title"])
            self.assertSetEqual(
                set(event.games.values_list("igdb_id", flat=True)), set(data["games"]),
            )
        self.assertEqual(list(Game.objects.order_by("pk").values()), games_before)

    def test_rerun_preserves_occurrences_and_registrations(self):
        self.seed()
        events_before = set(Event.objects.values_list("pk", flat=True))
        occurrences_before = list(EventOccurrence.objects.order_by("pk").values())
        registrations_before = list(EventRegistration.objects.order_by("pk").values())
        self.assertTrue(occurrences_before)
        self.assertTrue(registrations_before)
        self.seed()
        self.assertSetEqual(set(Event.objects.values_list("pk", flat=True)), events_before)
        self.assertEqual(list(EventOccurrence.objects.order_by("pk").values()), occurrences_before)
        self.assertEqual(list(EventRegistration.objects.order_by("pk").values()), registrations_before)

    def test_missing_game_reports_sync_command_before_creating_events(self):
        # A manual game with the expected slug must not substitute for IGDB data.
        Game.objects.filter(igdb_id=1020).update(igdb_id=None, slug="grand-theft-auto-v")
        with self.assertRaisesMessage(CommandError, "sync_top_games") as error:
            self.seed()
        self.assertIn("Grand Theft Auto V (IGDB ID: 1020)", str(error.exception))
        self.assertFalse(Event.objects.exists())

    def test_games_must_be_in_current_top_50_file(self):
        data = [game for game in self.top_games if game["id"] != 1020]
        with patch("apps.events.management.commands.seed_events.json.load", return_value=data):
            with self.assertRaisesMessage(CommandError, "nie występują w top_N.json"):
                self.seed()
        self.assertFalse(Event.objects.exists())

    def test_unreadable_top_50_file_reports_command_error(self):
        with patch("apps.events.management.commands.seed_events.TOP_GAMES_PATH") as path:
            path.open.side_effect = OSError("Missing file")
            with self.assertRaisesMessage(CommandError, "Nie można wczytać listy gier"):
                self.seed()
        self.assertFalse(Event.objects.exists())

    def test_account_seed_can_assign_coorganizers_to_updated_events(self):
        self.seed()
        call_command("seed_accounts", stdout=StringIO())
        self.assertEqual(EventCoOrganizer.objects.count(), len(COORGANIZER_REQUESTS))

    @override_settings(DEBUG=False)
    def test_requires_debug(self):
        with self.assertRaisesMessage(CommandError, "DEBUG=True"):
            self.seed()
        self.assertFalse(Event.objects.exists())


class CoOrganizerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(username="owner")
        cls.staff = User.objects.create_user(username="staff", is_staff=True)
        cls.receiver = User.objects.create_user(username="receiver")
        cls.other = User.objects.create_user(username="other")
        cls.event = Event.objects.create(title="Event", slug="event", organizer=cls.owner)
        cls.invitation = EventCoOrganizer.objects.create(
            event=cls.event, sender=cls.owner, receiver=cls.receiver,
            status=EventCoOrganizer.InvitationStatus.ACCEPTED,
        )

    def assert_role_rejected(self, user, role):
        before = EventCoOrganizer.objects.values().get(pk=self.invitation.pk)
        with self.assertRaises(EventCoOrganizerError):
            set_event_coorganizer_role(user, self.invitation.pk, role)
        self.assertEqual(before, EventCoOrganizer.objects.values().get(pk=self.invitation.pk))
        self.client.force_login(user)
        response = self.client.post(
            reverse("events:coorganizer-role", args=[self.invitation.pk]),
            {"role": role},
        )
        self.assertRedirects(response, reverse("events:coorganizer-dashboard") + "#coorganizer-events")
        self.assertEqual([m.level for m in get_messages(response.wsgi_request)], [ERROR])
        self.assertEqual(before, EventCoOrganizer.objects.values().get(pk=self.invitation.pk))

    def test_owner_and_staff_can_set_all_declared_roles(self):
        for user in (self.owner, self.staff):
            for role in EventCoOrganizer.RoleType.values:
                with self.subTest(user=user.username, role=role):
                    old_time = timezone.now() - timedelta(days=1)
                    previous_role = "MO" if role == "DE" else "DE"
                    EventCoOrganizer.objects.filter(pk=self.invitation.pk).update(
                        role=previous_role, updated_at=old_time,
                    )
                    self.client.force_login(user)
                    response = self.client.post(
                        reverse("events:coorganizer-role", args=[self.invitation.pk]),
                        {"role": role},
                    )
                    self.assertRedirects(response, reverse(
                        "events:coorganizer-manage", args=[self.event.slug],
                    ) + f"#coorganizer-{self.invitation.pk}")
                    self.assertEqual([m.level for m in get_messages(response.wsgi_request)], [SUCCESS])
                    self.invitation.refresh_from_db()
                    self.assertEqual(self.invitation.role, role)
                    self.assertGreater(self.invitation.updated_at, old_time)

    def test_outsider_and_event_admin_changing_own_role_are_rejected(self):
        EventCoOrganizer.objects.filter(pk=self.invitation.pk).update(role="AD")
        for user in (self.other, self.receiver):
            with self.subTest(user=user.username):
                self.assert_role_rejected(user, "MO")

    def test_non_accepted_statuses_are_rejected(self):
        for status in ("PN", "DC", "CA"):
            with self.subTest(status=status):
                EventCoOrganizer.objects.filter(pk=self.invitation.pk).update(status=status)
                self.assert_role_rejected(self.owner, "AD")

    def test_invalid_and_empty_roles_are_rejected(self):
        for role in ("", "INVALID"):
            with self.subTest(role=role):
                self.assert_role_rejected(self.owner, role)

    def test_missing_role_is_rejected(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("events:coorganizer-role", args=[self.invitation.pk]))
        self.assertRedirects(response, reverse("events:coorganizer-dashboard") + "#coorganizer-events")
        self.assertEqual([m.level for m in get_messages(response.wsgi_request)], [ERROR])
        self.invitation.refresh_from_db()
        self.assertEqual(self.invitation.role, "DE")

    def test_missing_invitation_is_a_controlled_error(self):
        missing_id = self.invitation.pk + 1
        with self.assertRaises(EventCoOrganizerError):
            set_event_coorganizer_role(self.owner, missing_id, "AD")
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("events:coorganizer-role", args=[missing_id]), {"role": "AD"},
        )
        self.assertRedirects(response, reverse("events:coorganizer-dashboard") + "#coorganizer-events")
        self.assertEqual([m.level for m in get_messages(response.wsgi_request)], [ERROR])

    def test_unchanged_role_does_not_update_timestamp(self):
        before = self.invitation.updated_at
        set_event_coorganizer_role(self.owner, self.invitation.pk, self.invitation.role)
        self.invitation.refresh_from_db()
        self.assertEqual(self.invitation.updated_at, before)

    def test_reinvitation_resets_role(self):
        for status in ("DC", "CA"):
            with self.subTest(status=status):
                EventCoOrganizer.objects.filter(pk=self.invitation.pk).update(status=status, role="AD")
                invitation = send_event_coorganizer_request(self.event, self.staff, self.receiver.username)
                invitation.refresh_from_db()
                self.assertEqual(invitation.pk, self.invitation.pk)
                self.assertEqual(invitation.status, EventCoOrganizer.InvitationStatus.PENDING)
                self.assertEqual(invitation.role, EventCoOrganizer.RoleType.DEFAULT)
                self.assertEqual(invitation.sender, self.staff)

    def test_pending_and_accepted_invitations_cannot_be_resent(self):
        for status in ("PN", "AC"):
            with self.subTest(status=status):
                EventCoOrganizer.objects.filter(pk=self.invitation.pk).update(status=status, role="AD")
                before = EventCoOrganizer.objects.values().get(pk=self.invitation.pk)
                with self.assertRaises(EventCoOrganizerError):
                    send_event_coorganizer_request(self.event, self.owner, self.receiver.username)
                self.assertEqual(before, EventCoOrganizer.objects.values().get(pk=self.invitation.pk))

    def test_dashboard_lists_pending_invitations_by_event_ownership(self):
        EventCoOrganizer.objects.filter(pk=self.invitation.pk).update(status="PN", sender=self.staff)
        other_event = Event.objects.create(title="Other", slug="other", organizer=self.other)
        EventCoOrganizer.objects.create(event=other_event, sender=self.owner, receiver=self.staff)
        self.client.force_login(self.owner)
        response = self.client.get(reverse("events:coorganizer-dashboard"))
        self.assertEqual(list(response.context["sent_requests"]), [self.invitation])
        self.assertTemplateUsed(response, "events/coorganizer_dashboard.html")

    def test_manage_template_and_invite_remove_redirects(self):
        self.client.force_login(self.owner)
        manage_url = reverse("events:coorganizer-manage", args=[self.event.slug])
        response = self.client.get(manage_url)
        self.assertTemplateUsed(response, "events/coorganizer_manage.html")
        response = self.client.post(
            reverse("events:coorganizer-invite", args=[self.event.slug]),
            {"username": self.other.username},
        )
        self.assertRedirects(response, manage_url + "#coorganizer-pending")
        response = self.client.post(reverse("events:coorganizer-remove", args=[self.invitation.pk]))
        self.assertRedirects(response, manage_url + "#coorganizers")


class EventRoleTestData(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(username="owner")
        cls.staff = User.objects.create_user(username="staff", is_staff=True)
        cls.admin = User.objects.create_user(username="admin")
        cls.second_admin = User.objects.create_user(username="second-admin")
        cls.moderator = User.objects.create_user(username="moderator")
        cls.default = User.objects.create_user(username="default")
        cls.outsider = User.objects.create_user(username="outsider")
        cls.invitee = User.objects.create_user(username="invitee")
        cls.event = Event.objects.create(
            title="Draft event", slug="draft-event", organizer=cls.owner,
            description="Original description", status=Event.StatusType.DRAFT,
        )
        cls.relations = {}
        for user, role in (
            (cls.admin, EventCoOrganizer.RoleType.ADMIN),
            (cls.second_admin, EventCoOrganizer.RoleType.ADMIN),
            (cls.moderator, EventCoOrganizer.RoleType.MODERATOR),
            (cls.default, EventCoOrganizer.RoleType.DEFAULT),
        ):
            cls.relations[user.username] = EventCoOrganizer.objects.create(
                event=cls.event, sender=cls.owner, receiver=user,
                status=EventCoOrganizer.InvitationStatus.ACCEPTED, role=role,
            )
        cls.pending = EventCoOrganizer.objects.create(
            event=cls.event, sender=cls.second_admin, receiver=cls.invitee,
        )


class EventRolePermissionTests(EventRoleTestData):
    def test_role_permission_matrix(self):
        for user, manage, edit, description, delete in (
            (self.staff, True, True, True, True),
            (self.owner, True, True, True, True),
            (self.admin, True, True, True, False),
            (self.moderator, False, False, True, False),
            (self.default, False, False, False, False),
            (self.outsider, False, False, False, False),
        ):
            with self.subTest(user=user.username):
                self.assertEqual(can_manage_coorganizers(user, self.event), manage)
                self.assertEqual(can_cancel_coorganizer_invitation(user, self.pending), manage)
                self.assertEqual(can_edit_event(user, self.event), edit)
                self.assertEqual(can_edit_event_description(user, self.event), description)
                self.assertEqual(can_delete_event(user, self.event), delete)

    def test_only_pending_invitations_can_be_cancelled(self):
        for status in ("AC", "DC", "CA"):
            self.pending.status = status
            for user in (self.staff, self.owner, self.admin):
                with self.subTest(status=status, user=user.username):
                    self.assertFalse(can_cancel_coorganizer_invitation(user, self.pending))


class EventRoleServiceTests(EventRoleTestData):
    def test_admin_can_invite(self):
        invitation = send_event_coorganizer_request(self.event, self.admin, self.outsider.username)
        invitation.refresh_from_db()
        self.assertEqual(invitation.sender, self.admin)
        self.assertEqual(invitation.receiver, self.outsider)
        self.assertEqual(invitation.status, EventCoOrganizer.InvitationStatus.PENDING)
        self.assertEqual(invitation.role, EventCoOrganizer.RoleType.DEFAULT)

    def test_owner_staff_and_admin_can_cancel_another_senders_invitation(self):
        for user in (self.owner, self.staff, self.admin):
            with self.subTest(user=user.username):
                old_time = timezone.now() - timedelta(days=1)
                EventCoOrganizer.objects.filter(pk=self.pending.pk).update(status="PN", updated_at=old_time)
                result = cancel_event_coorganizer_request(user, self.pending.pk)
                self.pending.refresh_from_db()
                self.assertEqual(result.pk, self.pending.pk)
                self.assertEqual(self.pending.status, EventCoOrganizer.InvitationStatus.CANCELLED)
                self.assertGreater(self.pending.updated_at, old_time)

    def test_cancellation_denied_without_changes(self):
        for user in (self.moderator, self.default, self.outsider):
            with self.subTest(user=user.username):
                before = EventCoOrganizer.objects.values().get(pk=self.pending.pk)
                with self.assertRaises(EventCoOrganizerError):
                    cancel_event_coorganizer_request(user, self.pending.pk)
                self.assertEqual(before, EventCoOrganizer.objects.values().get(pk=self.pending.pk))

    def test_non_pending_cancellation_denied_without_changes(self):
        for status in ("AC", "DC", "CA"):
            EventCoOrganizer.objects.filter(pk=self.pending.pk).update(status=status)
            before = EventCoOrganizer.objects.values().get(pk=self.pending.pk)
            for user in (self.owner, self.staff, self.admin):
                with self.subTest(status=status, user=user.username):
                    with self.assertRaises(EventCoOrganizerError):
                        cancel_event_coorganizer_request(user, self.pending.pk)
                    self.assertEqual(before, EventCoOrganizer.objects.values().get(pk=self.pending.pk))

    def test_admin_can_promote_default_to_moderator(self):
        invitation = self.relations[self.default.username]
        set_event_coorganizer_role(self.admin, invitation.pk, EventCoOrganizer.RoleType.MODERATOR)
        invitation.refresh_from_db()
        self.assertEqual(invitation.role, EventCoOrganizer.RoleType.MODERATOR)

    def test_admin_cannot_change_own_or_other_admin_role(self):
        for target in (self.admin, self.second_admin):
            with self.subTest(target=target.username):
                invitation = self.relations[target.username]
                before = EventCoOrganizer.objects.values().get(pk=invitation.pk)
                with self.assertRaises(EventCoOrganizerError):
                    set_event_coorganizer_role(self.admin, invitation.pk, EventCoOrganizer.RoleType.MODERATOR)
                self.assertEqual(before, EventCoOrganizer.objects.values().get(pk=invitation.pk))


class EventRoleViewTests(EventRoleTestData):
    def test_moderator_can_edit_description(self):
        self.client.force_login(self.moderator)
        response = self.client.post(reverse("events:update-event", args=[self.event.pk]), {
            "description": "Updated description", "recurrence_description": "Updated recurrence",
        })
        self.assertRedirects(response, reverse("events:detail", args=[self.event.slug]))
        self.event.refresh_from_db()
        self.assertEqual(self.event.description, "Updated description")
        self.assertEqual(self.event.recurrence_description, "Updated recurrence")

    def test_moderator_cannot_inject_title_into_post(self):
        self.client.force_login(self.moderator)
        original_title = self.event.title
        response = self.client.post(reverse("events:update-event", args=[self.event.pk]), {
            "title": "Unauthorized title", "description": "Allowed description",
        })
        self.assertRedirects(response, reverse("events:detail", args=[self.event.slug]))
        self.event.refresh_from_db()
        self.assertEqual(self.event.title, original_title)
        self.assertEqual(self.event.description, "Allowed description")

    def test_default_cannot_edit_event(self):
        self.client.force_login(self.default)
        url = reverse("events:update-event", args=[self.event.pk])
        before = Event.objects.values().get(pk=self.event.pk)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"description": "Unauthorized"}).status_code, 404)
        self.assertEqual(before, Event.objects.values().get(pk=self.event.pk))

    def test_admin_cannot_delete_event(self):
        self.client.force_login(self.admin)
        url = reverse("events:delete-event", args=[self.event.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertTrue(Event.objects.filter(pk=self.event.pk).exists())

    def test_accepted_coorganizers_can_view_draft(self):
        for user in (self.admin, self.moderator, self.default):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.get(reverse("events:detail", args=[self.event.slug]))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["event"], self.event)

    def test_outsider_and_pending_invitee_cannot_view_draft(self):
        for user in (self.outsider, self.invitee):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.get(reverse("events:detail", args=[self.event.slug])).status_code, 404)

    def test_detail_hides_unauthorized_actions(self):
        for user, edit, manage in (
            (self.admin, True, True), (self.moderator, True, False), (self.default, False, False),
        ):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.get(reverse("events:detail", args=[self.event.slug]))
                for name, args, visible in (
                    ("update-event", [self.event.pk], edit),
                    ("coorganizer-manage", [self.event.slug], manage),
                    ("delete-event", [self.event.pk], False),
                ):
                    assertion = self.assertContains if visible else self.assertNotContains
                    assertion(response, 'href="' + reverse("events:" + name, args=args) + '"')

    def test_manage_panel_hides_admin_role_controls(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("events:coorganizer-manage", args=[self.event.slug]))
        for user in (self.admin, self.second_admin):
            invitation = self.relations[user.username]
            self.assertNotContains(response, 'action="' + reverse("events:coorganizer-role", args=[invitation.pk]) + '"')
        self.assertNotContains(response, 'action="' + reverse(
            "events:coorganizer-remove", args=[self.relations[self.second_admin.username].pk],
        ) + '"')
        for user in (self.moderator, self.default):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse("events:coorganizer-manage", args=[self.event.slug])).status_code, 404)


class EventRoleDashboardTests(EventRoleTestData):
    def test_pending_visibility_and_cancellation_actions(self):
        other_event = Event.objects.create(title="Other", slug="other", organizer=self.outsider)
        unrelated = EventCoOrganizer.objects.create(event=other_event, sender=self.admin, receiver=self.invitee)
        for user, expected in (
            (self.staff, {self.pending.pk, unrelated.pk}),
            (self.owner, {self.pending.pk}), (self.admin, {self.pending.pk}),
            (self.moderator, set()), (self.default, set()),
        ):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.get(reverse("events:coorganizer-dashboard"))
                self.assertEqual({item.pk for item in response.context["sent_requests"]}, expected)
                for invitation in (self.pending, unrelated):
                    assertion = self.assertContains if invitation.pk in expected else self.assertNotContains
                    assertion(response, 'action="' + reverse("events:coorganizer-cancel", args=[invitation.pk]) + '"')

    def test_role_labels_and_management_links(self):
        for user, manage in ((self.admin, True), (self.moderator, False), (self.default, False)):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.get(reverse("events:coorganizer-dashboard"))
                self.assertContains(response, self.relations[user.username].get_role_display())
                invitation = list(response.context["coorganizers"])[0]
                self.assertEqual(invitation.can_manage_coorganizers, manage)
                assertion = self.assertContains if manage else self.assertNotContains
                assertion(response, 'href="' + reverse("events:coorganizer-manage", args=[self.event.slug]) + '"')

    def test_pending_admin_does_not_gain_management_access(self):
        EventCoOrganizer.objects.filter(pk=self.relations[self.admin.username].pk).update(status="PN")
        self.client.force_login(self.admin)
        response = self.client.get(reverse("events:coorganizer-dashboard"))
        self.assertFalse(response.context["sent_requests"].exists())
        self.assertNotContains(response, 'href="' + reverse("events:coorganizer-manage", args=[self.event.slug]) + '"')

    def test_admin_can_submit_dashboard_cancellation(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("events:coorganizer-cancel", args=[self.pending.pk]))
        self.assertRedirects(response, reverse("events:coorganizer-manage", args=[self.event.slug]) + "#coorganizer-pending")
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, EventCoOrganizer.InvitationStatus.CANCELLED)
        self.assertEqual([message.level for message in get_messages(response.wsgi_request)], [SUCCESS])

    def test_moderator_cannot_submit_hidden_cancellation(self):
        self.client.force_login(self.moderator)
        response = self.client.post(reverse("events:coorganizer-cancel", args=[self.pending.pk]))
        self.assertRedirects(response, reverse("events:coorganizer-dashboard") + "#coorganizer-sent")
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, EventCoOrganizer.InvitationStatus.PENDING)
        self.assertEqual([message.level for message in get_messages(response.wsgi_request)], [ERROR])


class CreateEventOccurrenceViewTests(EventRoleTestData):
    def setUp(self):
        self.url = reverse("events:create-event-occurrence", args=[self.event.slug])
        starts_at = timezone.localtime() + timedelta(days=1)
        self.data = {
            "starts_at": starts_at.strftime("%Y-%m-%dT%H:%M"),
            "ends_at": (starts_at + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
            "capacity": 10,
            "mode": EventOccurrence.ModeType.IN_PERSON,
            "location": "Test venue",
            "price": "0.00",
        }

    def test_owner_creates_occurrence_for_own_event(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["event_slug"], self.event.slug)
        response = self.client.post(self.url, self.data)
        self.assertRedirects(response, reverse("events:detail", args=[self.event.slug]) + f"#occurrence-{EventOccurrence.objects.get().pk}")
        occurrence = EventOccurrence.objects.get()
        self.assertEqual(occurrence.event, self.event)
        self.assertEqual(occurrence.status, EventOccurrence.StatusType.SCHEDULED)
        self.assertEqual(occurrence.location, self.data["location"])

    def test_admin_can_create_but_moderator_and_default_cannot(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        response = self.client.post(self.url, self.data)
        self.assertRedirects(response, reverse("events:detail", args=[self.event.slug]) + f"#occurrence-{EventOccurrence.objects.get().pk}")
        self.assertEqual(EventOccurrence.objects.get().event, self.event)
        for user in (self.moderator, self.default):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.get(self.url).status_code, 404)
                self.assertEqual(self.client.post(self.url, self.data).status_code, 404)
                self.assertEqual(EventOccurrence.objects.count(), 1)

    def test_anonymous_user_is_redirected_to_login(self):
        for method in (self.client.get, self.client.post):
            with self.subTest(method=method.__name__):
                response = method(self.url, data=self.data if method.__name__ == "post" else {})
                self.assertRedirects(response, reverse("accounts:login") + "?next=" + self.url)
        self.assertFalse(EventOccurrence.objects.exists())

    def test_missing_event_returns_404(self):
        self.client.force_login(self.owner)
        url = reverse("events:create-event-occurrence", args=["missing-event"])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, self.data).status_code, 404)
        self.assertFalse(EventOccurrence.objects.exists())

    def test_invalid_form_does_not_create_occurrence(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {**self.data, "starts_at": ""})
        self.assertEqual(response.status_code, 200)
        self.assertIn("starts_at", response.context["form"].errors)
        self.assertEqual(response.context["event_slug"], self.event.slug)
        self.assertFalse(EventOccurrence.objects.exists())


class CoOrganizerURLTests(SimpleTestCase):
    def test_routes_reverse_and_resolve_without_slug_conflicts(self):
        routes = [
            ("coorganizer-dashboard", {}, "coorganizers/"),
            ("coorganizer-manage", {"slug": "sample"}, "sample/coorganizers/"),
            ("coorganizer-invite", {"slug": "sample"}, "sample/coorganizers/invite/"),
            ("coorganizer-accept", {"inv_id": 1}, "invitations/1/accept/"),
            ("coorganizer-decline", {"inv_id": 1}, "invitations/1/decline/"),
            ("coorganizer-cancel", {"inv_id": 1}, "invitations/1/cancel/"),
            ("coorganizer-remove", {"inv_id": 1}, "coorganizers/1/remove/"),
            ("coorganizer-role", {"inv_id": 1}, "coorganizers/1/role/"),
            ("detail", {"slug": "sample"}, "sample/"),
        ]
        for name, kwargs, path in routes:
            with self.subTest(name=name):
                url = "/events/" + path
                self.assertEqual(reverse("events:" + name, kwargs=kwargs), url)
                match = resolve(url)
                self.assertEqual(match.view_name, "events:" + name)
                self.assertEqual(match.kwargs, kwargs)


class OccurrenceManagementTests(EventRoleTestData):
    def setUp(self):
        self.occurrence = EventOccurrence.objects.create(
            event=self.event, starts_at=timezone.now() + timedelta(days=2),
            ends_at=timezone.now() + timedelta(days=2, hours=2),
            capacity=10, mode=EventOccurrence.ModeType.IN_PERSON, location="Original", price=0,
        )
        self.url = reverse("events:update-event-occurrence", args=[self.occurrence.pk])
        self.data = {
            "starts_at": (timezone.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"),
            "ends_at": (timezone.now() + timedelta(days=3, hours=2)).strftime("%Y-%m-%dT%H:%M"),
            "capacity": 10, "mode": "IP", "location": "New location", "meeting_url": "", "price": "0",
        }

    def post_edit(self, user, **changes):
        self.client.force_login(user)
        return self.client.post(self.url, {**self.data, **changes})

    def test_moderator_edits_dates_and_location_but_not_injected_fields(self):
        old_start = self.occurrence.starts_at
        self.client.force_login(self.moderator)
        form = self.client.get(self.url).context["form"]
        self.assertEqual(set(form.fields), {"starts_at", "ends_at", "location", "meeting_url", "capacity"})
        response = self.post_edit(self.moderator, mode="ON", price="99")
        self.assertRedirects(response, reverse("events:detail", args=[self.event.slug]) + f"#occurrence-{self.occurrence.pk}")
        self.occurrence.refresh_from_db()
        self.assertGreater(self.occurrence.starts_at, old_start)
        self.assertEqual(self.occurrence.location, "New location")
        self.assertEqual(self.occurrence.mode, "IP")
        self.assertEqual(self.occurrence.price, 0)

    def test_moderator_capacity_transitions(self):
        for old, new, allowed in ((10, 11, True), (10, 10, True), (10, 9, False),
                                  (10, None, True), (None, 10, False), (None, None, True)):
            with self.subTest(old=old, new=new):
                EventOccurrence.objects.filter(pk=self.occurrence.pk).update(capacity=old)
                response = self.post_edit(self.moderator, capacity="" if new is None else new)
                self.assertEqual(response.status_code, 302 if allowed else 200)
                if not allowed:
                    self.assertIn("capacity", response.context["form"].errors)
                self.occurrence.refresh_from_db()
                self.assertEqual(self.occurrence.capacity, new if allowed else old)

    def test_full_editors_can_change_mode_price_and_reduce_capacity(self):
        for user in (self.staff, self.owner, self.admin):
            with self.subTest(user=user.username):
                EventOccurrence.objects.filter(pk=self.occurrence.pk).update(mode="IP", price=0, capacity=10)
                response = self.post_edit(user, mode="ON", meeting_url="https://example.com/meeting", price="25", capacity=5)
                self.assertEqual(response.status_code, 302)
                self.occurrence.refresh_from_db()
                self.assertEqual(self.occurrence.mode, "ON")
                self.assertEqual(self.occurrence.price, 25)
                self.assertEqual(self.occurrence.capacity, 5)

    def test_price_locked_even_after_registration_cancelled(self):
        EventRegistration.objects.create(occurrence=self.occurrence, user=self.outsider, status="CA")
        for user in (self.staff, self.owner, self.admin):
            with self.subTest(user=user.username):
                response = self.post_edit(user, price="10")
                self.assertEqual(response.status_code, 200)
                self.assertIn("price", response.context["form"].errors)
                self.occurrence.refresh_from_db()
                self.assertEqual(self.occurrence.price, 0)

    def test_capacity_cannot_drop_below_active_registrations(self):
        for user in (self.outsider, self.invitee):
            EventRegistration.objects.create(occurrence=self.occurrence, user=user)
        EventRegistration.objects.create(occurrence=self.occurrence, user=self.default, status="CA")
        for user in (self.staff, self.owner, self.admin):
            with self.subTest(user=user.username):
                response = self.post_edit(user, capacity=1)
                self.assertIn("capacity", response.context["form"].errors)
                self.occurrence.refresh_from_db()
                self.assertEqual(self.occurrence.capacity, 10)
        self.assertEqual(self.post_edit(self.owner, capacity=2).status_code, 302)

    def test_required_location_and_online_url_validation_preserved(self):
        for mode, missing in (("IP", "location"), ("ON", "meeting_url")):
            EventOccurrence.objects.filter(pk=self.occurrence.pk).update(mode=mode)
            for user in (self.owner, self.moderator):
                with self.subTest(mode=mode, user=user.username):
                    response = self.post_edit(user, mode=mode, location="", meeting_url="")
                    self.assertEqual(response.status_code, 200)
                    self.assertTrue(response.context["form"].errors)
                    self.assertFalse(response.context["form"].is_valid())

    def test_cancel_restore_idempotent_and_preserve_registrations(self):
        registration = EventRegistration.objects.create(occurrence=self.occurrence, user=self.outsider)
        for user in (self.staff, self.owner, self.admin, self.moderator):
            self.client.force_login(user)
            for action, status in (("cancel", "CA"), ("restore", "SC")):
                for repeat in range(2):
                    with self.subTest(user=user.username, action=action, repeat=repeat):
                        response = self.client.post(reverse("events:" + action + "-event-occurrence", args=[self.occurrence.pk]))
                        self.assertRedirects(response, reverse("events:detail", args=[self.event.slug]) + f"#occurrence-{self.occurrence.pk}")
                        self.occurrence.refresh_from_db()
                        self.assertEqual(self.occurrence.status, status)
                        registration.refresh_from_db()
                        self.assertEqual(registration.status, EventRegistration.StatusType.REGISTERED)

    def test_restore_started_and_finished_occurrences_denied(self):
        self.client.force_login(self.moderator)
        for end in (timezone.now() + timedelta(hours=1), timezone.now() - timedelta(minutes=1)):
            EventOccurrence.objects.filter(pk=self.occurrence.pk).update(
                starts_at=timezone.now() - timedelta(hours=2), ends_at=end, status="CA",
            )
            response = self.client.post(reverse("events:restore-event-occurrence", args=[self.occurrence.pk]))
            self.assertEqual(response.status_code, 404)
            self.occurrence.refresh_from_db()
            self.assertEqual(self.occurrence.status, "CA")

    def test_unauthorized_management_get_and_post(self):
        for user in (self.default, self.outsider, self.invitee):
            self.client.force_login(user)
            for url in (self.url, reverse("events:create-event-occurrence", args=[self.event.slug])):
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, self.data).status_code, 404)
            for action in ("cancel", "restore"):
                self.assertEqual(self.client.post(reverse("events:" + action + "-event-occurrence", args=[self.occurrence.pk])).status_code, 404)
        self.occurrence.refresh_from_db()
        self.assertEqual(self.occurrence.location, "Original")
        self.assertEqual(self.occurrence.status, "SC")
        self.assertEqual(EventOccurrence.objects.count(), 1)

    def test_unaccepted_moderator_has_no_management_rights(self):
        for status in ("PN", "DC", "CA"):
            EventCoOrganizer.objects.filter(pk=self.relations[self.moderator.username].pk).update(status=status)
            self.assertEqual(self.post_edit(self.moderator).status_code, 404)
            for action in ("cancel", "restore"):
                response = self.client.post(reverse("events:" + action + "-event-occurrence", args=[self.occurrence.pk]))
                self.assertEqual(response.status_code, 404)

    def test_anonymous_management_redirects_and_status_actions_require_post(self):
        urls = [self.url, reverse("events:create-event-occurrence", args=[self.event.slug])]
        urls += [reverse("events:" + action + "-event-occurrence", args=[self.occurrence.pk]) for action in ("cancel", "restore")]
        for url in urls:
            self.assertRedirects(self.client.post(url, self.data), reverse("accounts:login") + "?next=" + url)
        self.client.force_login(self.owner)
        for url in urls[2:]:
            self.assertEqual(self.client.get(url).status_code, 405)

    def test_detail_actions_match_roles_and_status(self):
        self.event.status = Event.StatusType.PUBLISHED
        self.event.save(update_fields=["status"])
        for user, create, edit in ((self.staff, True, True), (self.owner, True, True),
                                   (self.admin, True, True), (self.moderator, False, True),
                                   (self.default, False, False), (self.outsider, False, False), (None, False, False)):
            if user is None:
                self.client.logout()
            else:
                self.client.force_login(user)
            for status, future in (("SC", True), ("CA", True), ("CA", False)):
                with self.subTest(user=user, status=status, future=future):
                    EventOccurrence.objects.filter(pk=self.occurrence.pk).update(
                        status=status, starts_at=timezone.now() + timedelta(hours=1 if future else -1),
                    )
                    response = self.client.get(reverse("events:detail", args=[self.event.slug]))
                    self.assertEqual(response.status_code, 200)
                    for action, args, visible in (
                        ("create", [self.event.slug], create), ("update", [self.occurrence.pk], edit),
                        ("cancel", [self.occurrence.pk], edit and status == "SC"),
                        ("restore", [self.occurrence.pk], edit and status == "CA" and future),
                    ):
                        assertion = self.assertContains if visible else self.assertNotContains
                        assertion(response, reverse("events:" + action + "-event-occurrence", args=args))
