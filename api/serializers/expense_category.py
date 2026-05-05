from rest_framework import serializers

from ..models import CategoryDriveFile, ExpenseCategory

VALID_MAPPING_FIELDS = {
    # Línea de captura
    'date', 'payee', 'income', 'expense', 'memo',
    'account', 'category', 'notes', 'balance',
    # Datos de la propiedad
    'property_code', 'property_name', 'nom_code', 'city', 'zone',
    # Datos del propietario
    'owner_name', 'owner_email',
}


class CategoryDriveFileSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategoryDriveFile
        fields = ['id', 'drive_file_id', 'drive_file_name', 'column_mapping', 'frozen_rows', 'frozen_columns']


class ExpenseCategorySerializer(serializers.ModelSerializer):
    drive_files = CategoryDriveFileSerializer(many=True, read_only=True)

    class Meta:
        model = ExpenseCategory
        fields = ['id', 'name', 'slug', 'drive_files', 'step_sequence']


class CategoryDriveFileWriteSerializer(serializers.ModelSerializer):
    column_mapping = serializers.JSONField(required=False, default=dict)
    frozen_rows = serializers.IntegerField(required=False, default=0, min_value=0, max_value=10)
    frozen_columns = serializers.IntegerField(required=False, default=0, min_value=0, max_value=26)

    class Meta:
        model = CategoryDriveFile
        fields = ['drive_file_id', 'drive_file_name', 'column_mapping', 'frozen_rows', 'frozen_columns']

    def validate_drive_file_id(self, value):
        stripped = value.strip()
        if not stripped:
            raise serializers.ValidationError('El ID del archivo no puede estar vacío.')
        return stripped

    def validate_column_mapping(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError('column_mapping debe ser un objeto.')
        invalid = {v for v in value.values() if v is not None and v not in VALID_MAPPING_FIELDS}
        if invalid:
            raise serializers.ValidationError(
                f'Campos inválidos: {invalid}. Válidos: {VALID_MAPPING_FIELDS}.'
            )
        return value
