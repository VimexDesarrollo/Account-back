from rest_framework import serializers

from ..models import AccountStatement, StatementLine, StatementSection


class StatementLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = StatementLine
        fields = ['id', 'date', 'payee', 'category', 'memo', 'income', 'expense', 'sort_order']

    def validate(self, data):
        income = data.get('income', getattr(self.instance, 'income', 0) if self.instance else 0) or 0
        expense = data.get('expense', getattr(self.instance, 'expense', 0) if self.instance else 0) or 0

        if income < 0:
            raise serializers.ValidationError({'income': 'El ingreso no puede ser negativo.'})
        if expense < 0:
            raise serializers.ValidationError({'expense': 'El gasto no puede ser negativo.'})

        if income > 0 and expense > 0:
            raise serializers.ValidationError(
                'Una línea no puede tener ingreso y gasto al mismo tiempo.'
            )

        if income == 0 and expense == 0:
            raise serializers.ValidationError(
                'La línea debe tener un ingreso o un gasto mayor a cero.'
            )

        payee = (data.get('payee') or '').strip()
        if not payee:
            raise serializers.ValidationError(
                {'payee': 'El concepto / beneficiario es obligatorio.'}
            )

        date = data.get('date', getattr(self.instance, 'date', None))
        section = self.context.get('section')
        if date and section:
            if section.period_start and date < section.period_start:
                raise serializers.ValidationError(
                    {'date': f'La fecha debe ser igual o posterior al inicio del período ({section.period_start}).'}
                )
            if section.period_end and date > section.period_end:
                raise serializers.ValidationError(
                    {'date': f'La fecha debe ser igual o anterior al fin del período ({section.period_end}).'}
                )

        category = data.get('category', getattr(self.instance, 'category', ''))
        if category == 'property_management':
            if section:
                qs = section.lines.filter(category='property_management')
                if self.instance:
                    qs = qs.exclude(pk=self.instance.pk)
                if qs.exists():
                    raise serializers.ValidationError(
                        'Ya existe una línea de Property Management en esta sección.'
                    )

        return data


class StatementSectionSerializer(serializers.ModelSerializer):
    lines = StatementLineSerializer(many=True, read_only=True)
    closing_balance = serializers.DecimalField(
        max_digits=14, decimal_places=2, read_only=True
    )

    class Meta:
        model = StatementSection
        fields = [
            'id', 'section_type', 'currency', 'period_start', 'period_end',
            'opening_balance', 'sort_order',
            'lines', 'closing_balance',
        ]

    def validate_opening_balance(self, value):
        return value


class StatementSectionWriteSerializer(serializers.ModelSerializer):
    """Para crear/actualizar una sección (sin líneas anidadas)."""
    class Meta:
        model = StatementSection
        fields = [
            'id', 'section_type', 'currency', 'period_start', 'period_end',
            'opening_balance', 'sort_order',
        ]

    def validate(self, data):
        stmt = self.context.get('statement')
        start = data.get('period_start', getattr(self.instance, 'period_start', None))
        end = data.get('period_end', getattr(self.instance, 'period_end', None))

        if bool(start) != bool(end):
            raise serializers.ValidationError(
                'Cada bloque debe tener inicio y fin del periodo, o ninguno de los dos.'
            )
        if start and end and start > end:
            raise serializers.ValidationError(
                {'period_end': 'La fecha de fin debe ser posterior al inicio.'}
            )

        if stmt and not self.instance:
            section_type = data.get('section_type')
            currency = data.get('currency', StatementSection.MXN)
            if StatementSection.objects.filter(
                statement=stmt, section_type=section_type, currency=currency
            ).exists():
                raise serializers.ValidationError(
                    f'Ya existe una sección "{section_type}" en {currency} para este estado de cuenta.'
                )
        return data


class AccountStatementListSerializer(serializers.ModelSerializer):
    """Serializer ligero para la vista de lista."""
    property_name = serializers.CharField(source='property.name', read_only=True)
    property_code = serializers.CharField(source='property.property_id', read_only=True)
    property_nom_code = serializers.CharField(source='property.nom_code', read_only=True)
    property_company = serializers.CharField(source='property.company', read_only=True)
    owner_name = serializers.SerializerMethodField()
    section_summaries = serializers.SerializerMethodField()

    class Meta:
        model = AccountStatement
        fields = [
            'id', 'property', 'property_name', 'property_code', 'property_nom_code', 'property_company',
            'owner_name', 'period_start', 'period_end', 'status', 'usd_exchange_rate', 'notes',
            'section_summaries',
            'created_at', 'updated_at', 'deleted_at',
        ]

    def get_owner_name(self, obj):
        owner = obj.property.owner
        return owner.name if owner else None

    def get_section_summaries(self, obj):
        sections = getattr(obj, '_prefetched_objects_cache', {}).get('sections')
        if sections is None:
            sections = obj.sections.all()
        return [
            {
                'id': section.id,
                'section_type': section.section_type,
                'currency': section.currency,
                'period_start': section.period_start,
                'period_end': section.period_end,
            }
            for section in sections
        ]


class AccountStatementDetailSerializer(serializers.ModelSerializer):
    """Serializer completo anidado para la vista de detalle."""
    property_name = serializers.CharField(source='property.name', read_only=True)
    property_code = serializers.CharField(source='property.property_id', read_only=True)
    property_nom_code = serializers.CharField(source='property.nom_code', read_only=True)
    property_company = serializers.CharField(source='property.company', read_only=True)
    owner_name = serializers.SerializerMethodField()
    sections = StatementSectionSerializer(many=True, read_only=True)
    section_summaries = serializers.SerializerMethodField()

    class Meta:
        model = AccountStatement
        fields = [
            'id', 'property', 'property_name', 'property_code', 'property_nom_code', 'property_company',
            'owner_name', 'period_start', 'period_end', 'status', 'usd_exchange_rate', 'notes',
            'section_summaries', 'sections', 'created_at', 'updated_at', 'deleted_at',
        ]

    def get_owner_name(self, obj):
        owner = obj.property.owner
        return owner.name if owner else None

    def get_section_summaries(self, obj):
        return [
            {
                'id': section.id,
                'section_type': section.section_type,
                'currency': section.currency,
                'period_start': section.period_start,
                'period_end': section.period_end,
            }
            for section in obj.sections.all()
        ]


class AccountStatementWriteSerializer(serializers.ModelSerializer):
    """Para crear/actualizar el encabezado de un estado de cuenta."""
    class Meta:
        model = AccountStatement
        fields = ['id', 'property', 'period_start', 'period_end', 'status', 'usd_exchange_rate', 'notes']

    def validate(self, data):
        start = data.get('period_start', getattr(self.instance, 'period_start', None))
        end = data.get('period_end', getattr(self.instance, 'period_end', None))
        exchange_rate = data.get('usd_exchange_rate', getattr(self.instance, 'usd_exchange_rate', None))
        if bool(start) != bool(end):
            raise serializers.ValidationError(
                'El periodo general requiere inicio y fin, o puede omitirse por completo.'
            )
        if start and end and start > end:
            raise serializers.ValidationError(
                {'period_end': 'La fecha de fin debe ser posterior al inicio.'}
            )
        if exchange_rate is not None and exchange_rate <= 0:
            raise serializers.ValidationError(
                {'usd_exchange_rate': 'El tipo de cambio debe ser mayor a cero.'}
            )
        return data
