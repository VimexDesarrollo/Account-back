from rest_framework import serializers

from ..models import FileCrossReference


class FileCrossReferenceSerializer(serializers.ModelSerializer):
    target_file_name = serializers.CharField(source='target_file.drive_file_name', read_only=True)
    source_file_name = serializers.CharField(source='source_file.drive_file_name', read_only=True)
    join_fields = serializers.SerializerMethodField()

    class Meta:
        model = FileCrossReference
        fields = ['id', 'source_file', 'target_file', 'source_file_name', 'target_file_name', 'join_fields', 'created_at']

    def get_join_fields(self, obj):
        src = set(obj.source_file.column_mapping.values())
        tgt = set(obj.target_file.column_mapping.values())
        return sorted(src & tgt)

    def validate(self, data):
        source = data.get('source_file')
        target = data.get('target_file')
        if source and target and source == target:
            raise serializers.ValidationError('Un archivo no puede cotejar consigo mismo.')
        return data
