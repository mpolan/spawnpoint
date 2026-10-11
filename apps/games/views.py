from django.views.generic import ListView, DetailView
from django.db.models import Q

from .models import Game


class GameListView(ListView):
    model = Game
    template_name='games/list.html'
    context_object_name='games'

    def get_queryset(self):
        query = self.request.GET.get("q", "")
        query = query.strip()
        if query:
            return Game.objects.filter(
                Q(title__icontains=query) |
                Q(slug__icontains=query)
            )
        else:
            return super().get_queryset()
    

class GameDetailView(DetailView):
    model = Game
    template_name='games/detail.html'

    slug_field='slug'
    slug_url_kwarg='slug'
    context_object_name='game'