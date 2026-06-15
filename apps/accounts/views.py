from django.shortcuts import render
from django.views.generic import ListView, DetailView

from .models import User


class UserListView(ListView):
    model = User
    template_name='users/list.html'
    context_object_name='users'

class UserDetailView(DetailView):
    model = User
    template_name='users/detail.html'
    context_object_name='profile_user'