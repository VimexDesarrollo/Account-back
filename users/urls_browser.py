from django.urls import path

from .views import GoogleCallbackView, GoogleLoginView

urlpatterns = [
    path('login/', GoogleLoginView.as_view(), name='google-login-browser'),
    path('callback/', GoogleCallbackView.as_view(), name='google-callback-browser'),
]
