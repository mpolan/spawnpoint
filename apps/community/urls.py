from django.urls import path
from . import views

app_name = 'community'

urlpatterns = [
    path('', views.PostListView.as_view(), name='list'),
    path('my/', views.MyPostListView.as_view(), name='my-posts'),
    path('<int:pk>/', views.PostDetailView.as_view(), name='detail'),
    path('<int:pk>/edit/', views.PostUpdateView.as_view(), name='update-post'),
    path('<int:pk>/delete/', views.PostDeleteView.as_view(), name='delete-post'),
    path('<int:pk>/publish/', views.PostPublishView.as_view(), name='publish-post'),
    path('<int:pk>/unpublish/', views.PostUnPublishView.as_view(), name='unpublish-post'),
    path('<int:pk>/feature/', views.ToggleFeaturedPostView.as_view(), name='toggle-featured'),
    #? === reactions ===
    path('<int:pk>/react/', views.PostReactionView.as_view(), name='react-post'),
    #? === comments ===
    path('<int:pk>/comment/add/', views.CommentCreateView.as_view(), name='add-comment'),
    path('comment/<int:pk>/update/', views.CommentUpdateView.as_view(), name='update-comment'),
    path('comment/<int:pk>/delete/', views.CommentDeleteView.as_view(), name='delete-comment'),
    path('create/', views.PostCreateView.as_view(), name='create-post'),
]
