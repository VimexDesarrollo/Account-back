from rest_framework import serializers

from api.models import OwnerSyncConfig
from api.services.owner_sync_service import SYNCABLE_FIELDS

VALID_IDENTIFIER_TYPES = ('email', 'property_code', 'name')


class FieldMappingSerializer(serializers.Serializer):
    column = serializers.CharField(max_length=5)
    field = serializers.ChoiceField(choices=list(SYNCABLE_FIELDS.keys()))


class OwnerSyncConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = OwnerSyncConfig
        fields = [
            'id', 'drive_file_id', 'drive_file_name',
            'identifier_column', 'identifier_type',
            'field_mappings', 'updated_at',
        ]
        read_only_fields = ['id', 'updated_at']

    def validate_identifier_type(self, value):
        if value not in VALID_IDENTIFIER_TYPES:
            raise serializers.ValidationError(
                f'Tipo de identificador inválido. Opciones: {", ".join(VALID_IDENTIFIER_TYPES)}'
            )
        return value

    def validate_field_mappings(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError('field_mappings debe ser una lista.')
        for item in value:
            s = FieldMappingSerializer(data=item)
            if not s.is_valid():
                raise serializers.ValidationError(s.errors)
        return value


class PreviewRequestSerializer(serializers.Serializer):
    drive_file_id = serializers.CharField(max_length=200)
    identifier_column = serializers.CharField(max_length=5)
    identifier_type = serializers.ChoiceField(choices=list(VALID_IDENTIFIER_TYPES))
    field_mappings = serializers.ListField(child=serializers.DictField(), min_length=1)

    def validate_field_mappings(self, value):
        for item in value:
            s = FieldMappingSerializer(data=item)
            if not s.is_valid():
                raise serializers.ValidationError(s.errors)
        return value


class ApplyEntrySerializer(serializers.Serializer):
    owner_id = serializers.IntegerField()
    updates = serializers.DictField(child=serializers.CharField(allow_blank=True))

    def validate_updates(self, value):
        invalid = [k for k in value if k not in SYNCABLE_FIELDS]
        if invalid:
            raise serializers.ValidationError(
                f'Campos no permitidos: {", ".join(invalid)}. Permitidos: {", ".join(SYNCABLE_FIELDS)}'
            )
        return value


class ApplyRequestSerializer(serializers.Serializer):
    changes = serializers.ListField(child=ApplyEntrySerializer(), min_length=1)
