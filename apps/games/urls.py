from django.urls import path
from . import views

app_name = 'games'


urlpatterns = [
    path('', views.GameListView.as_view(), name='list'),
    path('<slug:slug>/', views.GameDetailView.as_view(), name='detail'),
    path('<slug:slug>/follow/', views.FollowGameView.as_view(), name='follow'),
    path('unfollow/<int:pk>/', views.UnFollowGameView.as_view(), name='unfollow'),
    path('<slug:slug>/review/', views.CreateRatingView.as_view(), name='review'),
    path('review/<int:pk>/edit/', views.UpdateRatingView.as_view(), name='update-review'),
    path('review/<int:pk>/delete/', views.DeleteRatingView.as_view(), name='delete-review'),
]