from django.urls import path, include
from . import views

app_name = 'accounts'

urlpatterns = [
    path('', include("django.contrib.auth.urls")),
    path('users/', views.UserListView.as_view(), name='list'),
    path('me/', views.MyProfileView.as_view(), name='me'),
    path('me/edit/', views.ProfileEditView.as_view(), name='edit'),
    path('u/<str:username>/', views.UserDetailView.as_view(), name='detail'),
    
    path('u/<str:receiver_username>/invite/', views.SendFriendRequestView.as_view(), name='send_friend_request'),
    path('invitations/<int:inv_id>/accept/', views.AcceptFriendRequestView.as_view(), name='accept_friend_request'),
    path('invitations/<int:inv_id>/decline/', views.DeclineFriendRequestView.as_view(), name='decline_friend_request'),
    path('invitations/<int:inv_id>/cancel/', views.CancelFriendRequestView.as_view(), name='cancel_friend_request'),
    
    path('friends/', views.FriendsDashboardView.as_view(), name='friends_dashboard'),
    path('friends/<int:inv_id>/remove/', views.RemoveFriendView.as_view(), name='remove_friend'),

    # path('login/', views.UserListView.as_view(), name='login'),
    path('register/', views.RegisterView.as_view(), name='register'),
]