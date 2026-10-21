from django.urls import path
from . import views

app_name = 'notifications'

urlpatterns = [
    path("<int:pk>/read/", views.mark_as_read, name="mark_as_read"),
]