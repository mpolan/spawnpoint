from django.views.generic import ListView, DetailView, CreateView, UpdateView
from django.contrib.messages.views import SuccessMessageMixin
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy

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

class MyProfileView(LoginRequiredMixin, DetailView):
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