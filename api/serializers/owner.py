import re

import phonenumbers
from rest_framework import serializers

from ..models import Owner


class OwnerSerializer(serializers.ModelSerializer):
    properties = serializers.SerializerMethodField()

    class Meta:
        model = Owner
        fields = ['id', 'owner_id', 'name', 'email', 'language', 'notes', 'nacionalidad', 'rfc', 'telefono', 'properties']

    def get_properties(self, obj):
        return [
            {
                'id': p.id,
                'property_id': p.property_id,
                'name': p.name,
                'nom_code': p.nom_code,
                'reservation_code': p.reservation_code,
                'company': p.company,
                'city': p.city,
            }
            for p in obj.properties.all()
        ]

    def validate_rfc(self, value):
        if not value:
            return value
        if not re.match(r'^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$', value.upper()):
            raise serializers.ValidationError('Formato de RFC inválido. Ejemplo: GARJ801231ABC')
        return value.upper()

    def validate_telefono(self, value):
        if not value or not value.strip():
            return value
        stripped = value.strip()
        # Numbers with explicit country code (+) are normalized to E.164.
        if stripped.startswith('+'):
            try:
                p = phonenumbers.parse(stripped)
                if phonenumbers.is_valid_number(p):
                    return phonenumbers.format_number(p, phonenumbers.PhoneNumberFormat.E164)
            except phonenumbers.NumberParseException:
                pass
            raise serializers.ValidationError(
                'Número internacional inválido. Ejemplo: +52 984 123 4567'
            )
        # Numbers without country code: accept if they look like a phone (7–15 digits).
        digits = re.sub(r'\D', '', stripped)
        if not (7 <= len(digits) <= 15):
            raise serializers.ValidationError(
                'Teléfono inválido. Incluye el código de país para normalizarlo, ej: +52 984 123 4567'
            )
        return stripped
