from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import HttpResponseRedirect
from django.conf import settings
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .serializers import UserManageSerializer, UserSerializer
from .services import (
    GoogleOAuthError,
    build_google_oauth_url,
    exchange_google_code,
    generate_oauth_state,
    parse_google_id_token,
)


class GoogleLoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'google_oauth'

    def get(self, request):
        state = generate_oauth_state()
        request.session['google_oauth_state'] = state
        request.session.modified = True
        authorization_url = build_google_oauth_url(state)

        if request.path.startswith('/auth/'):
            return HttpResponseRedirect(authorization_url)

        return Response(
            {
                'authorization_url': authorization_url,
                'state': state,
            },
        )


class GoogleCallbackView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'google_oauth'

    def get(self, request):
        is_browser_callback = request.path.startswith('/auth/')
        code = request.query_params.get('code')
        state = request.query_params.get('state')
        expected_state = request.session.get('google_oauth_state')

        if not code:
            return self._error_response(
                'Missing authorization code.',
                status.HTTP_400_BAD_REQUEST,
                is_browser_callback,
            )

        if not state or not expected_state or state != expected_state:
            return self._error_response(
                'Invalid OAuth state.',
                status.HTTP_400_BAD_REQUEST,
                is_browser_callback,
            )

        try:
            token_data = exchange_google_code(code)
            profile = parse_google_id_token(token_data['id_token'])
        except KeyError:
            return self._error_response(
                'Google response did not include an ID token.',
                status.HTTP_502_BAD_GATEWAY,
                is_browser_callback,
            )
        except GoogleOAuthError as exc:
            return self._error_response(
                str(exc),
                status.HTTP_502_BAD_GATEWAY,
                is_browser_callback,
            )

        if not profile.email or not profile.email_verified:
            return self._error_response(
                'Google account email is not verified.',
                status.HTTP_403_FORBIDDEN,
                is_browser_callback,
            )

        user = get_user_model().objects.filter(email__iexact=profile.email, is_active=True).first()
        if not user:
            return self._error_response(
                'This Google account is not authorized in Vimex.',
                status.HTTP_403_FORBIDDEN,
                is_browser_callback,
            )

        with transaction.atomic():
            if not user.first_name and profile.given_name:
                user.first_name = profile.given_name
            if not user.last_name and profile.family_name:
                user.last_name = profile.family_name
            user.google_subject = profile.subject
            user.is_google_account_verified = True
            user.google_access_token = token_data.get('access_token', '')
            if token_data.get('refresh_token'):
                user.google_refresh_token = token_data['refresh_token']
            expires_in = token_data.get('expires_in')
            if expires_in:
                user.google_token_expiry = datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))
            user.save()

        refresh = RefreshToken.for_user(user)
        request.session.pop('google_oauth_state', None)

        if is_browser_callback:
            fragment = urlencode(
                {
                    'access': str(refresh.access_token),
                    'refresh': str(refresh),
                },
            )
            return HttpResponseRedirect(f'{settings.FRONTEND_URL}/login#{fragment}')

        return Response(
            {
                'access': str(refresh.access_token),
                'refresh': str(refresh),
                'user': UserSerializer(user).data,
            },
        )

    def _error_response(self, detail: str, status_code: int, is_browser_callback: bool):
        if is_browser_callback:
            query = urlencode({'error': detail})
            return HttpResponseRedirect(f'{settings.FRONTEND_URL}/login?{query}')

        return Response({'detail': detail}, status=status_code)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class IsSuperAdmin(IsAuthenticated):
    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role == 'superadmin'


class UserManageListView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        users = get_user_model().objects.all().order_by('first_name', 'last_name', 'email')
        return Response(UserManageSerializer(users, many=True).data)

    def post(self, request):
        serializer = UserManageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserManageSerializer(user).data, status=status.HTTP_201_CREATED)


class UserManageDetailView(APIView):
    permission_classes = [IsSuperAdmin]

    def _get_user(self, pk):
        return get_user_model().objects.filter(pk=pk).first()

    def patch(self, request, pk):
        user = self._get_user(pk)
        if user is None:
            return Response({'detail': 'Usuario no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = UserManageSerializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserManageSerializer(user).data)
