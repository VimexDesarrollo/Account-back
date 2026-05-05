"""
Views for owner data sync from Google Drive.

GET  /api/owners/sync/config/   — retrieve the last saved config (admin+)
PATCH /api/owners/sync/config/  — save config (superadmin only)
POST /api/owners/sync/preview/  — compute diff without writing (admin+)
POST /api/owners/sync/apply/    — apply confirmed changes (admin+)
"""
import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import OwnerSyncConfig
from api.permissions import IsAdminOrSuperadmin
from api.serializers import ApplyRequestSerializer, OwnerSyncConfigSerializer, PreviewRequestSerializer
from api.services import owner_sync_service
from users.services import GoogleSheetsError
from users.views import IsSuperAdmin

logger = logging.getLogger(__name__)


class OwnerSyncConfigView(APIView):
    """GET (admin+) / PATCH (superadmin) the singleton sync configuration."""

    def get_permissions(self):
        if self.request.method == 'PATCH':
            return [IsSuperAdmin()]
        return [IsAdminOrSuperadmin()]

    def get(self, request):
        config = OwnerSyncConfig.objects.first()
        if config is None:
            return Response(None)
        return Response(OwnerSyncConfigSerializer(config).data)

    def patch(self, request):
        config = OwnerSyncConfig.objects.first()
        serializer = OwnerSyncConfigSerializer(config, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        instance = serializer.save(updated_by=request.user)
        return Response(OwnerSyncConfigSerializer(instance).data)


class OwnerSyncPreviewView(APIView):
    """POST: Read a Drive sheet and return a preview of what would change."""
    permission_classes = [IsAdminOrSuperadmin]

    def post(self, request):
        serializer = PreviewRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        try:
            preview = owner_sync_service.build_preview(
                user=request.user,
                file_id=data['drive_file_id'],
                identifier_column=data['identifier_column'],
                identifier_type=data['identifier_type'],
                field_mappings=data['field_mappings'],
            )
        except ValueError as e:
            return Response({'detail': str(e)}, status=status.HTTP_403_FORBIDDEN)
        except GoogleSheetsError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception('OwnerSyncPreviewView 500 user=%s', request.user.email)
            return Response(
                {'detail': 'Error inesperado al leer el archivo.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(preview)


class OwnerSyncApplyView(APIView):
    """POST: Apply a list of confirmed changes to Owner records."""
    permission_classes = [IsAdminOrSuperadmin]

    def post(self, request):
        serializer = ApplyRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            count = owner_sync_service.apply_changes(serializer.validated_data['changes'])
        except ValueError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception('OwnerSyncApplyView 500 user=%s', request.user.email)
            return Response(
                {'detail': 'Error inesperado al aplicar los cambios.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response({'updated': count})
