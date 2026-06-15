from django.contrib import admin
from .models import Game, Genre, Platform, Review

admin.site.register(Game, Genre, Platform, Review)