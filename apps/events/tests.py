from datetime import timedelta

from django.contrib.messages import ERROR, SUCCESS, get_messages
from django.test import SimpleTestCase, TestCase
from django.urls import resolve, reverse
from django.utils import timezone

from apps.accounts.models import User
from .models import Event, EventCoOrganizer
from .services import (
    EventCoOrganizerError, send_event_coorganizer_request,
    set_event_coorganizer_role,
)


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
        self.assertRedirects(response, reverse("events:coorganizer-dashboard"))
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
                    ))
                    self.assertEqual([m.level for m in get_messages(response.wsgi_request)], [SUCCESS])
                    self.invitation.refresh_from_db()
                    self.assertEqual(self.invitation.role, role)
                    self.assertGreater(self.invitation.updated_at, old_time)

    def test_unauthorized_users_including_event_admin_cannot_change_role(self):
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
        self.assertRedirects(response, reverse("events:coorganizer-dashboard"))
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
        self.assertRedirects(response, reverse("events:coorganizer-dashboard"))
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
        self.assertRedirects(response, manage_url)
        response = self.client.post(reverse("events:coorganizer-remove", args=[self.invitation.pk]))
        self.assertRedirects(response, manage_url)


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
