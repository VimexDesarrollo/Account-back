from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import GoogleCallbackView, GoogleLoginView, MeView, UserManageDetailView, UserManageListView

urlpatterns = [
    path('auth/google/login/', GoogleLoginView.as_view(), name='google-login'),
    path('auth/google/callback/', GoogleCallbackView.as_view(), name='google-callback'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('me/', MeView.as_view(), name='me'),
    path('manage/', UserManageListView.as_view(), name='users-manage-list'),
    path('manage/<int:pk>/', UserManageDetailView.as_view(), name='users-manage-detail'),
]
