from django.urls import path
from . import views

app_name = 'events'

urlpatterns = [
    path('', views.EventListView.as_view(), name='list'),
    path('event/create/', views.EventCreateView.as_view(), name='create-event'),
    path('event/<int:pk>/delete/', views.EventDeleteView.as_view(), name='delete-event'),
    path('event/<int:pk>/update/', views.EventUpdateView.as_view(), name='update-event'),
    path('<slug:slug>/', views.EventDetailView.as_view(), name='detail'),
    path('<int:pk>/register/', views.EventRegistrationView.as_view(), name='register'),
    path('<int:pk>/unregister/', views.EventRegistrationCancelView.as_view(), name='unregister'),

]