from django.contrib import admin
from django.urls import include, path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(['GET'])
@permission_classes([AllowAny])
def healthcheck(_request):
    return Response({'status': 'ok', 'service': 'vimex-backend'})


urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/health/', healthcheck, name='healthcheck'),
    path('api/users/', include('users.urls')),
    path('api/', include('api.urls')),
    path('auth/google/', include('users.urls_browser')),
]
