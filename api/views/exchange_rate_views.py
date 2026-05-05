"""
Views for the ExchangeRate module.
Supports manual entry (CRUD) and auto-fetch from Banxico SIE API.
"""
import calendar
from datetime import date, datetime

import requests
from django.conf import settings
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import ExchangeRate
from ..serializers import ExchangeRateSerializer

BANXICO_SERIES = 'SF43718'
BANXICO_API_URL = 'https://www.banxico.org.mx/SieAPIRest/service/v1/series/{series}/datos/{start}/{end}'


class ExchangeRateListView(APIView):
    """List exchange rates for a month or create/upsert a rate."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        month = request.query_params.get('month')
        qs = ExchangeRate.objects.all()
        if month:
            try:
                dt = datetime.strptime(month, '%Y-%m')
            except ValueError:
                return Response({'detail': 'Formato de mes inválido. Use YYYY-MM.'}, status=status.HTTP_400_BAD_REQUEST)
            qs = qs.filter(date__year=dt.year, date__month=dt.month)
        return Response(ExchangeRateSerializer(qs, many=True).data)

    def post(self, request):
        date_value = request.data.get('date')
        if not date_value:
            return Response({'detail': 'El campo date es obligatorio.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            existing = ExchangeRate.objects.get(date=date_value)
            serializer = ExchangeRateSerializer(existing, data=request.data, partial=True)
        except ExchangeRate.DoesNotExist:
            serializer = ExchangeRateSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        instance = serializer.save()
        http_status = status.HTTP_200_OK if ExchangeRate.objects.filter(pk=instance.pk).exists() else status.HTTP_201_CREATED
        return Response(ExchangeRateSerializer(instance).data, status=http_status)


class ExchangeRateDetailView(APIView):
    """Partial update a single exchange rate row."""
    permission_classes = [IsAuthenticated]

    def _get(self, pk):
        try:
            return ExchangeRate.objects.get(pk=pk)
        except ExchangeRate.DoesNotExist:
            return None

    def patch(self, request, pk):
        instance = self._get(pk)
        if instance is None:
            return Response({'detail': 'Tipo de cambio no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = ExchangeRateSerializer(instance, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data)


class ExchangeRateFetchBanxicoView(APIView):
    """
    Fetch Banxico Fix rates for a full month and upsert them.
    Requires BANXICO_TOKEN in settings (env var).
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = getattr(settings, 'BANXICO_TOKEN', '')
        if not token:
            return Response(
                {'detail': 'El token de Banxico no está configurado. Agrega BANXICO_TOKEN en las variables de entorno.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        month = request.data.get('month')
        if not month:
            return Response({'detail': 'El campo month es obligatorio (formato YYYY-MM).'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            dt = datetime.strptime(month, '%Y-%m')
        except ValueError:
            return Response({'detail': 'Formato de mes inválido. Use YYYY-MM.'}, status=status.HTTP_400_BAD_REQUEST)

        last_day = calendar.monthrange(dt.year, dt.month)[1]
        start = date(dt.year, dt.month, 1).strftime('%Y-%m-%d')
        end = date(dt.year, dt.month, last_day).strftime('%Y-%m-%d')

        url = BANXICO_API_URL.format(series=BANXICO_SERIES, start=start, end=end)
        try:
            response = requests.get(url, headers={'Bmx-Token': token}, timeout=15)
            response.raise_for_status()
        except requests.RequestException as exc:
            return Response(
                {'detail': f'Error al conectar con Banxico: {exc}'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        try:
            datos = response.json()['bmx']['series'][0]['datos']
        except (KeyError, IndexError, ValueError):
            return Response({'detail': 'Respuesta inesperada de Banxico.'}, status=status.HTTP_502_BAD_GATEWAY)

        updated = []
        for item in datos:
            raw_date = item.get('fecha', '')
            raw_value = item.get('dato', 'N/E')
            if raw_value == 'N/E' or not raw_value:
                continue
            try:
                parsed_date = datetime.strptime(raw_date, '%d/%m/%Y').date()
                parsed_value = round(float(raw_value), 4)
            except (ValueError, TypeError):
                continue

            obj, _ = ExchangeRate.objects.update_or_create(
                date=parsed_date,
                defaults={'banxico_rate': parsed_value},
            )
            updated.append(ExchangeRateSerializer(obj).data)

        return Response({'updated': len(updated), 'rates': updated})
