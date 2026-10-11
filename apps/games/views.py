from django.views.generic import ListView, DetailView

from .models import Game


class GameListView(ListView):
    model = Game
    template_name='games/list.html'
    context_object_name='games'

class GameDetailView(DetailView):
    model = Game
    template_name='games/detail.html'

    slug_field='slug'
    slug_url_kwarg='slug'
    context_object_name='game'