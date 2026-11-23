from django.urls import path
from . import views
from . import calendar_views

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

    # CALENDAR:
    path('calendar/', calendar_views.EventCalendarView.as_view(), name='calendar'),
    path("calendar/feed/",calendar_views.EventCalendarFeedView.as_view(), name="calendar-feed"),

    # MY EVENTS:
    path('my-registrations/', views.MyEvenRegistrationView.as_view(), name='my-registrations'),

    path('<slug:slug>/', views.EventDetailView.as_view(), name='detail'),
    path('<slug:slug>/publish', views.PublishEventView.as_view(), name='publish'),
    path('<slug:slug>/unpublish', views.UnPublishEventView.as_view(), name='unpublish'),
    path('<slug:slug>/cancel/', views.CancelEventView.as_view(), name='cancel-event'),
    path('<slug:slug>/occurrence/create/', views.CreateEventOccurrenceView.as_view(), name='create-event-occurrence'),
    path('occurrence/<int:pk>/update/', views.UpdateEventOccurrenceView.as_view(), name='update-event-occurrence'),
    path('occurrence/<int:pk>/cancel/', views.CancelEventOccurrenceView.as_view(), name='cancel-event-occurrence'),
    path('occurrence/<int:pk>/restore/', views.RestoreEventOccurrenceView.as_view(), name='restore-event-occurrence'),
    path('occurrence/<int:pk>/watch-availability/', views.EventAvailabilityWatchView.as_view(), name='watch-availability'),
    path('occurrence/<int:pk>/unwatch-availability/', views.EventAvailabilityUnwatchView.as_view(), name='unwatch-availability'),
    path('<int:pk>/register/', views.EventRegistrationView.as_view(), name='register'),
    path('<int:pk>/unregister/', views.EventRegistrationCancelView.as_view(), name='unregister'),

]
