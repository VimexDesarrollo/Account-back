from rest_framework import serializers

from ..models import Owner, Property


class PropertySerializer(serializers.ModelSerializer):
    owner = serializers.PrimaryKeyRelatedField(
        queryset=Owner.objects.all(),
        allow_null=True,
        required=False,
        default=None,
    )
    maps_link = serializers.URLField(allow_blank=True, required=False, default='')

    class Meta:
        model = Property
        fields = [
            'id', 'property_id', 'name', 'nom_code', 'reservation_code',
            'company', 'owner', 'is_active', 'city', 'address', 'maps_link',
        ]

    def validate_name(self, value):
        stripped = value.strip()
        if not stripped:
            raise serializers.ValidationError('El nombre no puede estar vacío.')
        return stripped
