from django.shortcuts import render
from django.views.generic import ListView, DetailView, CreateView
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy

from .models import User
from .forms import RegisterForm#, LoginForm

class UserListView(ListView):
    model = User
    template_name='users/list.html'
    context_object_name='users'

class UserDetailView(DetailView):
    model = User
    template_name='users/detail.html'
    context_object_name='profile_user'

class RegisterView(SuccessMessageMixin, CreateView):
    form_class = RegisterForm
    template_name = "registration/register.html"
    success_url = reverse_lazy('accounts:login')

# class LoginView(SuccessMessageMixin, CreateView):
#     # form_class = LoginForm
#     template_name = "users/login.html"
    # success_url = reverse_lazy('accounts:login')