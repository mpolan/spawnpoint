from django.views.generic import ListView, DetailView, FormView, UpdateView, DeleteView, View

from .models import Article

class ArticleListView(ListView):
    template_name='news/list.html'
    model = Article
    context_object_name='articles'
    paginate_by = 20

    def get_queryset(self):
        queryset =  super().get_queryset().select_related("author", "game")

        if self.request.user.is_staff:
            return queryset
        
        queryset = queryset.filter(status=Article.StatusType.PUBLISHED)
        return queryset