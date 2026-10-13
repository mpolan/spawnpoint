from django.contrib import admin
from .models import Game, Genre, Platform, Review, GameFollow

admin.site.register(Game)
admin.site.register(Genre)
admin.site.register(Platform)
admin.site.register(Review)
admin.site.register(GameFollow)