from typing import Any
from django.urls import reverse_lazy
from django.shortcuts import redirect
from django.views import View
from django.views.generic import ListView, DetailView, CreateView, UpdateView
from django.contrib.messages.views import SuccessMessageMixin
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required

from .services import send_friend_request
from .models import User
from .forms import RegisterForm, ProfileEditForm

class UserListView(ListView):
    model = User
    template_name='users/list.html'
    context_object_name='users'

class UserDetailView(DetailView):
    model = User
    template_name='users/detail.html'
    context_object_name='profile_user'

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        viewer = self.request.user
        context["can_view_full_profile"] = self.object.can_view_profile(viewer)
        context['is_owner'] = viewer.is_authenticated and viewer.pk == self.object.pk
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


class SendFriendRequestView(LoginRequiredMixin, View):
    def post(self, request, user_id):
        send_friend_request(request.user, user_id)
        return redirect("accounts:detail", pk=user_id)