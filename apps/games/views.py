from django.views.generic import ListView, DetailView
from django.db.models import Q, F

from .models import Game, Genre, Platform


class GameListView(ListView):
    model = Game
    template_name='games/list.html'
    context_object_name='games'

    def get_queryset(self):
        queryset = super().get_queryset().prefetch_related("platforms", "genres")
        
        query = self.request.GET.get("q", "").strip()
        genre = self.request.GET.get("genre", "").strip()
        platform = self.request.GET.get("platform", "").strip()
        #? Sort:
        sort = self.request.GET.get("sort", "").strip()

        if query:
            queryset = queryset.filter(
                Q(title__icontains=query) |
                Q(slug__icontains=query) 
            )
        if genre:
            queryset = queryset.filter(
                Q(genres__slug=genre)
            )
        if platform:
            queryset = queryset.filter(
                Q(platforms__slug=platform)
            )
        queryset = queryset.order_by('title')
        
        if sort:
            if sort == "title_z_a":
                queryset = queryset.order_by('-title')
            elif sort == "premiere_newest":
                queryset = queryset.order_by('-release_date')
            elif sort == "premiere_oldest":
                queryset = queryset.order_by(F('release_date').desc(nulls_last=True))
        
        queryset = queryset.distinct()
        return queryset
        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "").strip()
        genre = self.request.GET.get("genre", "").strip()
        platform = self.request.GET.get("platform", "").strip()
        sort = self.request.GET.get("sort", "").strip()

        context['q_value'] = query
        context['genre_value'] = genre
        context['platform_value'] = platform
        context['sort_value'] = sort
        context['genres'] = Genre.objects.order_by('name')
        context['platforms'] = Platform.objects.order_by('name')
        

        return context
    

class GameDetailView(DetailView):
    model = Game
    template_name='games/detail.html'

    slug_field='slug'
    slug_url_kwarg='slug'
    context_object_name='game'