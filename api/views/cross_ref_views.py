"""
Views for FileCrossReference — cross-document lookup relationships.
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import CategoryDriveFile, FileCrossReference
from ..permissions import IsAdminOrSuperadmin


class FileCrossReferenceListView(APIView):
    """List cross-references for a source file, or create a new one."""

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAuthenticated(), IsAdminOrSuperadmin()]
        return [IsAuthenticated()]

    def get(self, request):
        source_file_id = request.query_params.get('source_file')
        if not source_file_id:
            return Response(
                {'detail': 'Se requiere el parámetro source_file.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            source_file_id = int(source_file_id)
        except (ValueError, TypeError):
            return Response(
                {'detail': 'source_file debe ser un entero.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from ..serializers import FileCrossReferenceSerializer
        qs = (
            FileCrossReference.objects
            .filter(source_file_id=source_file_id)
            .select_related('source_file', 'target_file')
        )
        return Response(FileCrossReferenceSerializer(qs, many=True).data)

    def post(self, request):
        from ..serializers import FileCrossReferenceSerializer

        # Check duplicate early so we can return 409 before serializer unique_together raises 400
        src_id = request.data.get('source_file')
        tgt_id = request.data.get('target_file')
        if src_id and tgt_id:
            try:
                if FileCrossReference.objects.filter(
                    source_file_id=int(src_id), target_file_id=int(tgt_id)
                ).exists():
                    return Response(
                        {'detail': 'Esta relación ya existe.'},
                        status=status.HTTP_409_CONFLICT,
                    )
            except (ValueError, TypeError):
                pass  # invalid ids will be caught by serializer validation below

        serializer = FileCrossReferenceSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        ref = serializer.save()
        ref = FileCrossReference.objects.select_related('source_file', 'target_file').get(pk=ref.pk)
        return Response(FileCrossReferenceSerializer(ref).data, status=status.HTTP_201_CREATED)


class FileCrossReferenceDetailView(APIView):
    """Delete a single cross-reference (admin/superadmin only)."""
    permission_classes = [IsAuthenticated, IsAdminOrSuperadmin]

    def delete(self, request, pk):
        try:
            ref = FileCrossReference.objects.get(pk=pk)
        except FileCrossReference.DoesNotExist:
            return Response(
                {'detail': 'Referencia no encontrada.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        ref.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
