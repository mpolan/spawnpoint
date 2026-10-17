from django.urls import path
from . import views

app_name = 'events'

urlpatterns = [
    path('', views.EventListView.as_view(), name='list'),
    path('create/', views.EventCreateView.as_view(), name='create-event'),
    path('coorganizers/', views.EventCoOrganizerDashboardView.as_view(), name='coorganizer-dashboard'),
    path('invitations/<int:inv_id>/accept/', views.AcceptEventCoOrganizerView.as_view(), name='coorganizer-accept'),
    path('invitations/<int:inv_id>/decline/', views.DeclineEventCoOrganizerView.as_view(), name='coorganizer-decline'),
    path('invitations/<int:inv_id>/cancel/', views.CancelEventCoOrganizerView.as_view(), name='coorganizer-cancel'),
    path('coorganizers/<int:inv_id>/remove/', views.RemoveEventCoOrganizerView.as_view(), name='coorganizer-remove'),
    path('coorganizers/<int:inv_id>/role/', views.SetEventCoOrganizerRoleView.as_view(), name='coorganizer-role'),

    path('<int:pk>/delete/', views.EventDeleteView.as_view(), name='delete-event'),
    path('<int:pk>/update/', views.EventUpdateView.as_view(), name='update-event'),
    path('<slug:slug>/coorganizers/', views.EventCoOrganizerManageView.as_view(), name='coorganizer-manage'),
    path('<slug:slug>/coorganizers/invite/', views.SendEventCoOrganizerRequestView.as_view(), name='coorganizer-invite'),

    path('<slug:slug>/', views.EventDetailView.as_view(), name='detail'),
    path('<slug:slug>/occurence/create/', views.CreateEventOccurenceView.as_view(), name='create-event-occurence'),
    path('<int:pk>/register/', views.EventRegistrationView.as_view(), name='register'),
    path('<int:pk>/unregister/', views.EventRegistrationCancelView.as_view(), name='unregister'),

]