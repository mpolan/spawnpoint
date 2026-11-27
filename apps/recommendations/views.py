from typing import Any
from django.urls import reverse_lazy
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import TemplateView, ListView, DetailView, FormView, UpdateView, DeleteView, View
from django.db.models import Q, F
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models.functions import Coalesce

from .services import get_personalized_recommendations



class RecommendationListView(LoginRequiredMixin, TemplateView):
    template_name = "recommendations/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        recommended_games = get_personalized_recommendations(self.request.user)

        context['recommended_games'] = recommended_games

        return context
