from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Owner
from ..serializers import OwnerSerializer


class OwnerListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        company = request.query_params.get('company')
        qs = Owner.objects.prefetch_related('properties').order_by('name')
        if company:
            qs = qs.filter(properties__company=company).distinct()
        return Response(OwnerSerializer(qs, many=True).data)


class OwnerDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        try:
            owner = Owner.objects.prefetch_related('properties').get(pk=pk)
        except Owner.DoesNotExist:
            return Response({'detail': 'Propietario no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = OwnerSerializer(owner, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        owner = serializer.save()
        owner = Owner.objects.prefetch_related('properties').get(pk=owner.pk)
        return Response(OwnerSerializer(owner).data)
