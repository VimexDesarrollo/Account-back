from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from users.services import GoogleSheetsService, GoogleSheetsError
from ..models import Property
from ..serializers import PropertySerializer


def _serialize_property(p: Property) -> dict:
    return {
        'id': p.id,
        'property_id': p.property_id,
        'name': p.name,
        'nom_code': p.nom_code,
        'reservation_code': p.reservation_code,
        'company': p.company,
        'owner_id': p.owner_id,
        'owner_name': p.owner.name if p.owner else None,
        'owner_language': p.owner.language if p.owner else None,
        'is_active': p.is_active,
        'city': p.city,
        'address': p.address,
        'maps_link': p.maps_link,
    }


class PropertyListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        company = request.query_params.get('company')
        qs = Property.objects.select_related('owner').all()
        if company:
            qs = qs.filter(company=company)
        return Response([_serialize_property(p) for p in qs])

    def post(self, request):
        serializer = PropertySerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        prop = serializer.save()
        prop = Property.objects.select_related('owner').get(pk=prop.pk)
        return Response(_serialize_property(prop), status=status.HTTP_201_CREATED)


class PropertyDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_property(self, pk):
        try:
            return Property.objects.select_related('owner').get(pk=pk)
        except Property.DoesNotExist:
            return None

    def patch(self, request, pk):
        prop = self._get_property(pk)
        if prop is None:
            return Response({'detail': 'Propiedad no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = PropertySerializer(prop, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        prop = serializer.save()
        prop = Property.objects.select_related('owner').get(pk=prop.pk)
        return Response(_serialize_property(prop))

    def delete(self, request, pk):
        prop = self._get_property(pk)
        if prop is None:
            return Response({'detail': 'Propiedad no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        prop.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PropertyImportView(APIView):
    """
    Lee encabezados de columna de un archivo Drive y crea Property records en bulk.
    Omite nombres que ya existen para la empresa dada.

    POST /api/properties/import/
    Body: { "file_id": "<drive_id>", "company": "vimex" | "stella" }
    """
    permission_classes = [IsAuthenticated]

    VALID_COMPANIES = {c[0] for c in Property.COMPANY_CHOICES}

    def post(self, request):
        file_id = request.data.get('file_id', '').strip()
        company = request.data.get('company', '').strip()

        if not file_id:
            return Response({'detail': 'file_id es requerido.'}, status=status.HTTP_400_BAD_REQUEST)
        if company not in self.VALID_COMPANIES:
            return Response(
                {'detail': f'company debe ser uno de: {", ".join(self.VALID_COMPANIES)}'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            sheets_service = GoogleSheetsService(request.user)
            headers = sheets_service.extract_headers(file_id)
        except ValueError as e:
            return Response({'detail': str(e)}, status=status.HTTP_403_FORBIDDEN)
        except GoogleSheetsError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            return Response(
                {'detail': 'Error inesperado al leer el archivo.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        if not headers:
            return Response(
                {'detail': 'No se encontraron encabezados en la primera fila.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        existing = set(Property.objects.filter(company=company).values_list('name', flat=True))
        new_properties = [
            Property(name=name, company=company)
            for name in headers
            if name not in existing
        ]
        created = Property.objects.bulk_create(new_properties)

        return Response({
            'imported': len(created),
            'skipped': len(headers) - len(created),
            'total_headers': len(headers),
            'properties': [{'id': p.id, 'name': p.name, 'company': p.company} for p in created],
        }, status=status.HTTP_201_CREATED)
