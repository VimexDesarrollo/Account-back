from rest_framework import serializers

from .models import User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            'id',
            'email',
            'first_name',
            'last_name',
            'role',
            'is_active',
            'is_google_account_verified',
        )
        read_only_fields = fields


class UserManageSerializer(serializers.ModelSerializer):
    """Serializer for superadmin user management (create + update)."""

    class Meta:
        model = User
        fields = ('id', 'email', 'first_name', 'last_name', 'role', 'is_active', 'is_google_account_verified')
        read_only_fields = ('id', 'is_google_account_verified')

    def validate_email(self, value):
        value = value.strip().lower()
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Ya existe un usuario con ese correo.')
        return value

    def validate_role(self, value):
        valid = {r.value for r in User.Role}
        if value not in valid:
            raise serializers.ValidationError(
                f'Rol inválido. Opciones: {", ".join(sorted(valid))}.'
            )
        return value

    def create(self, validated_data):
        email = validated_data['email']
        user = User(
            email=email,
            first_name=validated_data.get('first_name', ''),
            last_name=validated_data.get('last_name', ''),
            role=validated_data.get('role', User.Role.CONTADORA),
            is_active=validated_data.get('is_active', True),
        )
        user.set_unusable_password()
        user.save()
        return user
