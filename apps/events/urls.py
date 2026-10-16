from django.urls import path
from . import views

app_name = 'events'

urlpatterns = [
    path('', views.EventListView.as_view(), name='list'),
    path('event/create/', views.EventCreateView.as_view(), name='create-event'),
    path('event/invitations/', views.EventCoOrganizerInvitationsView.as_view(), name='invitations'),
    path('event/invitations/<int:inv_id>/accept/', views.AcceptEventCoOrganizerView.as_view(), name='invitation-accept'),
    path('event/invitations/<int:inv_id>/decline/', views.DeclineEventCoOrganizerView.as_view(), name='invitation-decline'),
    
    path('event/<int:pk>/delete/', views.EventDeleteView.as_view(), name='delete-event'),
    path('event/<int:pk>/update/', views.EventUpdateView.as_view(), name='update-event'),
    path('event/<slug:slug>/coorganizers/manage/', views.EventCoOrganizerManageView.as_view(), name='coorganizers'),
    path('event/<slug:slug>/coorganizers/invite/', views.SendEventCoOrganizerRequestView.as_view(), name='coorganizer-invite'),

    path('<slug:slug>/', views.EventDetailView.as_view(), name='detail'),
    path('<int:pk>/register/', views.EventRegistrationView.as_view(), name='register'),
    path('<int:pk>/unregister/', views.EventRegistrationCancelView.as_view(), name='unregister'),

]