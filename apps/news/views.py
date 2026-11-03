from django.views.generic import ListView
from django.db.models import Count, Q

from apps.games.models import Game

from .models import Article

class ArticleListView(ListView):
    template_name='news/list.html'
    model = Article
    context_object_name='articles'
    paginate_by = 20

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "").strip()
        games = []
        for game in self.request.GET.getlist("game"):
            game = game.strip()
            if game:
                games.append(game)

        games_queryset = Game.objects.all()
        if self.request.user.is_staff:
            games_queryset = games_queryset.filter(articles__isnull=False)
        else:
            games_queryset = games_queryset.filter(articles__status=Article.StatusType.PUBLISHED)
        games_queryset = games_queryset.annotate(article_count=Count("articles"))

        context['q_value'] = query
        context['games_value'] = games
        context['games'] = games_queryset.order_by("title", "pk")
        context['has_filters'] = bool(query or games)

        return context

    def get_queryset(self):
        queryset = super().get_queryset().select_related("author", "game")
        if not self.request.user.is_staff:
            queryset = queryset.filter(status=Article.StatusType.PUBLISHED)

        title_q = self.request.GET.get("q", "").strip()
        games_q = []
        for game in self.request.GET.getlist("game"):
            game = game.strip()
            if game:
                games_q.append(game)

        if title_q:
            queryset = queryset.filter(
                Q(title__icontains=title_q)
                | Q(summary__icontains=title_q)
                | Q(body__icontains=title_q)
            )
        if games_q:
            queryset = queryset.filter(game__slug__in=games_q)

        return queryset.order_by("-source_published_at")
