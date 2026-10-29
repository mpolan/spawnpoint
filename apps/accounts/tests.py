from django.test import TestCase
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse

from .models import FriendRequest, User
from .services import (
    send_friend_request, accept_friend_request, decline_friend_request, 
    cancel_friend_request, remove_friend,FriendRequestError
)

class FriendRequestTest(TestCase):
    def setUp(self):
        self.sender = User.objects.create_user(
            username='sender',
            password='sender_password'
        )
        self.receiver = User.objects.create_user(
            username='receiver',
            password='receiver_password'
        )

        self.third_user = User.objects.create_user(
            username='third_user',
            password='third_user_password'
        )

    def test_send_friend_request(self):
        result = send_friend_request(self.sender, self.receiver.username)

        self.assertEqual(self.sender, result.sender)
        self.assertEqual(self.receiver, result.receiver)
        self.assertEqual(FriendRequest.InvitationStatus.PENDING, result.status)
        self.assertTrue(FriendRequest.objects.filter(pk=result.pk).exists())

    def test_accept_friend_request(self):
        pending_invite = FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.PENDING
        )

        result = accept_friend_request(self.receiver, pending_invite.pk)
        self.assertEqual(FriendRequest.InvitationStatus.ACCEPTED, result.status)
        
        pending_invite.refresh_from_db()
        self.assertEqual(FriendRequest.InvitationStatus.ACCEPTED, pending_invite.status)

    def test_decline_friend_request(self):
        pending_invite = FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.PENDING
        )

        result = decline_friend_request(self.receiver, pending_invite.pk)
        self.assertEqual(FriendRequest.InvitationStatus.DECLINED, result.status)

        pending_invite.refresh_from_db()
        self.assertEqual(FriendRequest.InvitationStatus.DECLINED, pending_invite.status)

    def test_cancel_friend_request(self):
        pending_invite = FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.PENDING
        )

        result = cancel_friend_request(self.sender, pending_invite.pk)
        self.assertEqual(FriendRequest.InvitationStatus.CANCELLED, result.status)

        pending_invite.refresh_from_db()
        self.assertEqual(FriendRequest.InvitationStatus.CANCELLED, pending_invite.status)

    def test_send_friend_request_to_self(self):
        with self.assertRaises(FriendRequestError):
            send_friend_request(self.sender, self.sender.username)

    def test_send_duplicate_friend_request(self):
        FriendRequest.objects.create(       #? Pending invite
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.PENDING
        )
        with self.assertRaises(FriendRequestError):
            send_friend_request(self.sender, self.receiver.username)

        with self.assertRaises(FriendRequestError):
            send_friend_request(self.receiver, self.sender.username)       

    def test_accept_friend_request_by_sender(self):
        pending_invite = FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.PENDING
        )

        with self.assertRaises(FriendRequestError):
            accept_friend_request(self.sender, pending_invite.pk)

        pending_invite.refresh_from_db()
        self.assertEqual(FriendRequest.InvitationStatus.PENDING, pending_invite.status)
    
    def test_decline_friend_request_by_sender(self):
        pending_invite = FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.PENDING
        )

        with self.assertRaises(FriendRequestError):
            decline_friend_request(self.sender, pending_invite.pk)

        pending_invite.refresh_from_db()
        self.assertEqual(FriendRequest.InvitationStatus.PENDING, pending_invite.status)
        
    def test_cancel_friend_request_by_receiver(self):
        pending_invite = FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.PENDING
        )

        with self.assertRaises(FriendRequestError):
            cancel_friend_request(self.receiver, pending_invite.pk)

        pending_invite.refresh_from_db()
        self.assertEqual(FriendRequest.InvitationStatus.PENDING, pending_invite.status)

    def test_remove_friend_by_sender(self):
        friendship = FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.ACCEPTED
        )

        remove_friend(self.sender, friendship.pk)

        self.assertFalse(
            FriendRequest.objects.filter(
                pk=friendship.pk
            ).exists()
        )

    def test_remove_friend_by_receiver(self):
        friendship = FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.ACCEPTED
        )

        remove_friend(self.receiver, friendship.pk)

        self.assertFalse(
            FriendRequest.objects.filter(
                pk=friendship.pk
            ).exists()
        ) 

    def test_remove_friend_by_third_party(self):
        friendship = FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.ACCEPTED
        )

        with self.assertRaises(FriendRequestError):
            remove_friend(self.third_user, friendship.pk)

        self.assertTrue(
            FriendRequest.objects.filter(
                pk=friendship.pk
            ).exists()
        )

    def test_are_friends_accepted(self):
        FriendRequest.objects.create(           #? Accepted invite AKA friendship
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.ACCEPTED
        )
        self.assertTrue(FriendRequest.are_friends(self.sender, self.receiver))
        self.assertTrue(FriendRequest.are_friends(self.receiver, self.sender))

    def test_are_friends_pending(self):
        FriendRequest.objects.create(           #? Pending invite
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.PENDING
        )
        self.assertFalse(FriendRequest.are_friends(self.sender, self.receiver))
        self.assertFalse(FriendRequest.are_friends(self.receiver, self.sender))

    def test_are_friends_no_relation(self):
        self.assertFalse(FriendRequest.are_friends(self.sender, self.receiver))
        self.assertFalse(FriendRequest.are_friends(self.receiver, self.sender))

    def test_can_view_profile_public(self):
        self.sender.profile_visibility=User.ProfileVisibility.PUBLIC
        
        FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.ACCEPTED
        )
        
        self.assertTrue(self.sender.can_view_profile(AnonymousUser()))
        self.assertTrue(self.sender.can_view_profile(self.third_user))
        self.assertTrue(self.sender.can_view_profile(self.receiver))
        self.assertTrue(self.sender.can_view_profile(self.sender))

    def test_can_view_profile_private(self):
        self.sender.profile_visibility=User.ProfileVisibility.PRIVATE

        FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.ACCEPTED
        )

        self.assertFalse(self.sender.can_view_profile(AnonymousUser()))
        self.assertFalse(self.sender.can_view_profile(self.third_user))
        self.assertFalse(self.sender.can_view_profile(self.receiver))
        self.assertTrue(self.sender.can_view_profile(self.sender))

    def test_can_view_profile_friends(self):
        self.sender.profile_visibility=User.ProfileVisibility.FRIENDS

        FriendRequest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=FriendRequest.InvitationStatus.ACCEPTED
        )

        self.assertFalse(self.sender.can_view_profile(AnonymousUser()))
        self.assertFalse(self.sender.can_view_profile(self.third_user))
        self.assertTrue(self.sender.can_view_profile(self.receiver))
        self.assertTrue(self.sender.can_view_profile(self.sender))

class UserDetailViewTest(TestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(
            username='user1',
            password='user1_password',
            first_name='Jan',
            last_name='Kowalski',
            bio='Opis profilu sprawdzany w testach widoczności.',
        )
        self.user2 = User.objects.create_user(
            username='user2',
            password='user2_password'
        )
        self.user3 = User.objects.create_user(
            username='user3',
            password='user3_password'
        )

    def test_public_profile_anonymous_access(self):
        self.user1.profile_visibility=User.ProfileVisibility.PUBLIC
        self.user1.save()

        url = reverse("accounts:detail", kwargs={"username": self.user1.username})
        response = self.client.get(url)
    
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_view_full_profile"])
        self.assertContains(response, "O graczu")
        self.assertContains(response, self.user1.bio)

    def test_private_profile_anonymous_access(self):
        self.user1.profile_visibility=User.ProfileVisibility.PRIVATE
        self.user1.save()

        url = reverse("accounts:detail", kwargs={"username": self.user1.username})
        response = self.client.get(url)
    
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["can_view_full_profile"])
        self.assertNotContains(response, "O graczu")
        self.assertNotContains(response, self.user1.bio)
        self.assertNotContains(response, self.user1.last_name)
        self.assertContains(response, "Ten gracz ograniczył widoczność swojego profilu.")

    def test_friends_only_profile_friend_access(self):
        self.user1.profile_visibility=User.ProfileVisibility.FRIENDS
        self.user1.save()

        FriendRequest.objects.create(
            sender=self.user1,
            receiver=self.user2,
            status=FriendRequest.InvitationStatus.ACCEPTED
        )

        self.client.force_login(self.user2)

        url = reverse("accounts:detail", kwargs={"username": self.user1.username})
        response = self.client.get(url)
    
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_view_full_profile"])
        self.assertContains(response, "O graczu")
        self.assertContains(response, self.user1.bio)
    
        
