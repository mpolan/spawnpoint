from django.urls import path
from . import views

app_name = 'events'

urlpatterns = [
    path('', views.EventListView.as_view(), name='list'),
    path('<slug:slug>/', views.EventDetailView.as_view(), name='detail'),
    path('<int:pk>/register', views.EventRegistrationView.as_view(), name='register'),
    path('<int:pk>/unregister', views.EventRegistrationCancelView.as_view(), name='unregister'),
]