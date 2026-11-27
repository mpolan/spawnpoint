from typing import Any
from django.urls import reverse_lazy
from django.shortcuts import redirect
from django.views import View
from django.views.generic import ListView, DetailView, CreateView, UpdateView, TemplateView
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q

from apps.community.models import Post
from .services import FriendRequestError, send_friend_request, accept_friend_request, decline_friend_request, cancel_friend_request, remove_friend
from .models import User, FriendRequest
from .forms import RegisterForm, ProfileEditForm

class UserListView(ListView):
    model = User
    template_name='users/list.html'
    context_object_name='profile_users'
    paginate_by=10

    def get_queryset(self):
        queryset = super().get_queryset().exclude(pk=self.request.user.pk)
        query = self.request.GET.get('q', '').strip()

        if query:
            queryset = queryset.filter(
                Q(username__icontains=query) |
                Q(display_name__icontains=query)
            )
        return queryset.order_by("username", "pk")
    

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "").strip()
        context['q_value'] = query
        return context

class UserDetailView(DetailView):
    model = User
    slug_field="username"
    slug_url_kwarg="username"
    template_name='users/detail.html'
    context_object_name='profile_user'

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        viewer = self.request.user
        context["can_view_full_profile"] = self.object.can_view_profile(viewer)
        context['is_owner'] = viewer.is_authenticated and viewer.pk == self.object.pk
        context["featured_posts"] = []
        if context["can_view_full_profile"]:
            context["friends_count"] = FriendRequest.objects.filter(
                Q(sender=self.object) | Q(receiver=self.object),
                status=FriendRequest.InvitationStatus.ACCEPTED,
            ).count()
            context["followed_games_count"] = self.object.follows.count()
            context["reviews_count"] = self.object.reviews.count()
            context["posts_count"] = self.object.posts.filter(status=Post.StatusType.PUBLISHED).count()
            context["featured_posts"] = (
                self.object.posts.filter(is_featured=True, status=Post.StatusType.PUBLISHED)
                .select_related("game")
                .prefetch_related("post_media")
                .order_by("-created_at", "-pk")[:3]
            )

        #friend requests
        context["friend_request"] = None
        if viewer.is_authenticated and not context["is_owner"]:
            context["friend_request"] = FriendRequest.objects.filter(
                Q(sender=viewer, receiver=self.object) | 
                Q(sender=self.object, receiver=viewer)
            ).first()
        return context
    

class MyProfileView(LoginRequiredMixin, UserDetailView):
    template_name = 'users/detail.html'
    context_object_name='profile_user'

    def get_object(self):
        return self.request.user

class RegisterView(SuccessMessageMixin, CreateView):
    form_class = RegisterForm
    template_name = "registration/register.html"
    success_url = reverse_lazy('accounts:login')
    success_message = "Konto zostało pomyślnie utworzone"

class ProfileEditView(LoginRequiredMixin, UpdateView):
    form_class = ProfileEditForm
    template_name = 'users/edit.html'
    success_url = reverse_lazy("accounts:me")

    def get_object(self):
        return self.request.user

# ================ FRIENDS: ================

class SendFriendRequestView(LoginRequiredMixin, View):
    def post(self, request, receiver_username):
        try:
            send_friend_request(request.user, receiver_username)
            messages.success(request, "Invitation has been sent")
        except FriendRequestError as e:
            messages.error(request, str(e)) 
        
        return redirect(reverse_lazy("accounts:detail", kwargs={"username": receiver_username}) + "#friend-status")
    
class AcceptFriendRequestView(LoginRequiredMixin, View):
    def post(self, request, inv_id):
        try:
            accept_friend_request(request.user, inv_id)
            messages.success(request, "Invitation accepted")
        except FriendRequestError as e:
            messages.error(request, str(e)) 

        return redirect(reverse_lazy("accounts:friends_dashboard") + "#received-requests")
    
class DeclineFriendRequestView(LoginRequiredMixin, View):
    def post(self, request, inv_id):
        try:
            decline_friend_request(request.user, inv_id)
            messages.success(request, "Invitation declined")
        except FriendRequestError as e:
            messages.error(request, str(e)) 

        return redirect(reverse_lazy("accounts:friends_dashboard") + "#received-requests")

class CancelFriendRequestView(LoginRequiredMixin, View):
    def post(self, request, inv_id):
        try:
            cancel_friend_request(request.user, inv_id)
            messages.success(request, "Invitation cancelled")
        except FriendRequestError as e:
            messages.error(request, str(e)) 

        return redirect(reverse_lazy("accounts:friends_dashboard") + "#sent-requests")

class RemoveFriendView(LoginRequiredMixin, View):
    def post(self, request, inv_id):
        try:
            remove_friend(request.user, inv_id)
            messages.success(request, "Friend removed")
        except FriendRequestError as e:
            messages.error(request, str(e)) 

        return redirect(reverse_lazy("accounts:friends_dashboard") + "#friends")

class FriendsDashboardView(LoginRequiredMixin, TemplateView):
    template_name='users/friends.html'

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        friends = FriendRequest.objects.filter(
            (Q(receiver=self.request.user) |
            Q(sender=self.request.user)),
            status=FriendRequest.InvitationStatus.ACCEPTED
        ).select_related("sender", "receiver")
        
        received_requests = FriendRequest.objects.filter(
            Q(receiver=self.request.user),
            status=FriendRequest.InvitationStatus.PENDING
        ).select_related("sender")

        sent_requests = FriendRequest.objects.filter(
            Q(sender=self.request.user),
            status=FriendRequest.InvitationStatus.PENDING
        ).select_related("receiver")

        context["friends"] = friends
        context["received_requests"] = received_requests
        context["sent_requests"] = sent_requests
        
        return context
