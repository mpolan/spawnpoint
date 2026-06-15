from django.shortcuts import render
from django.views.generic import ListView

from .models import User


class UserListView(ListView):
    model = User
    template_name='users/list.html'
    context_object_name='users'