from rest_framework import serializers

from ..models import ExchangeRate


class ExchangeRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExchangeRate
        fields = ['id', 'date', 'banxico_rate', 'bank_name', 'bank_sale', 'bank_purchase', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']

    def validate_banxico_rate(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError('La tasa Banxico debe ser mayor a cero.')
        return value

    def validate_bank_sale(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError('La tasa de venta debe ser mayor a cero.')
        return value

    def validate_bank_purchase(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError('La tasa de compra debe ser mayor a cero.')
        return value
