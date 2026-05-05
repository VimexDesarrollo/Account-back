"""
Views for AccountStatement, StatementSection, StatementLine and ExpenseCategory.
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import AccountStatement, CategoryDriveFile, ExpenseCategory, StatementLine, StatementSection
from ..permissions import IsAdminOrSuperadmin
from users.services import GoogleSheetsError, GoogleSheetsService


class AccountStatementListView(APIView):
    """List active (non-deleted) account statements or create a new one."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from ..serializers import AccountStatementListSerializer
        qs = (
            AccountStatement.objects
            .filter(deleted_at__isnull=True)
            .select_related('property__owner')
            .prefetch_related('sections')
            .order_by('-period_start', 'property__name')
        )
        property_id = request.query_params.get('property')
        if property_id:
            qs = qs.filter(property_id=property_id)
        status_filter = request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        return Response(AccountStatementListSerializer(qs, many=True).data)

    def post(self, request):
        from ..serializers import AccountStatementWriteSerializer, AccountStatementDetailSerializer
        serializer = AccountStatementWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        instance = serializer.save()
        instance = AccountStatement.objects.select_related('property__owner').get(pk=instance.pk)
        return Response(AccountStatementDetailSerializer(instance).data, status=status.HTTP_201_CREATED)


class AccountStatementDetailView(APIView):
    """Retrieve, update or soft-delete a single active account statement."""
    permission_classes = [IsAuthenticated]

    def _get_active_statement(self, pk):
        try:
            return (
                AccountStatement.objects
                .filter(deleted_at__isnull=True)
                .select_related('property__owner')
                .prefetch_related('sections__lines')
                .get(pk=pk)
            )
        except AccountStatement.DoesNotExist:
            return None

    def get(self, request, pk):
        from ..serializers import AccountStatementDetailSerializer
        stmt = self._get_active_statement(pk)
        if stmt is None:
            return Response({'detail': 'Estado de cuenta no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(AccountStatementDetailSerializer(stmt).data)

    def patch(self, request, pk):
        from ..serializers import AccountStatementWriteSerializer, AccountStatementDetailSerializer
        stmt = self._get_active_statement(pk)
        if stmt is None:
            return Response({'detail': 'Estado de cuenta no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = AccountStatementWriteSerializer(stmt, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        instance = serializer.save()
        return Response(AccountStatementDetailSerializer(self._get_active_statement(instance.pk)).data)

    def delete(self, request, pk):
        """Soft-delete: move to trash."""
        from django.utils import timezone
        stmt = self._get_active_statement(pk)
        if stmt is None:
            return Response({'detail': 'Estado de cuenta no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        stmt.deleted_at = timezone.now()
        stmt.save(update_fields=['deleted_at'])
        return Response(status=status.HTTP_204_NO_CONTENT)


class AccountStatementTrashView(APIView):
    """List statements in the trash (soft-deleted)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from ..serializers import AccountStatementListSerializer
        qs = (
            AccountStatement.trash
            .select_related('property__owner')
            .prefetch_related('sections')
            .order_by('-deleted_at')
        )
        return Response(AccountStatementListSerializer(qs, many=True).data)


class AccountStatementRestoreView(APIView):
    """Restore a trashed statement back to the active list."""
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        from ..serializers import AccountStatementDetailSerializer
        try:
            stmt = (
                AccountStatement.trash
                .select_related('property__owner')
                .prefetch_related('sections__lines')
                .get(pk=pk)
            )
        except AccountStatement.DoesNotExist:
            return Response(
                {'detail': 'Estado de cuenta no encontrado en la papelera.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        stmt.deleted_at = None
        stmt.save(update_fields=['deleted_at'])
        return Response(AccountStatementDetailSerializer(stmt).data)


class AccountStatementPermanentDeleteView(APIView):
    """Permanently delete a statement that is already in the trash."""
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        try:
            stmt = AccountStatement.trash.get(pk=pk)
        except AccountStatement.DoesNotExist:
            return Response(
                {'detail': 'Estado de cuenta no encontrado en la papelera.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        stmt.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class StatementSectionListView(APIView):
    """List or create sections for a given account statement."""
    permission_classes = [IsAuthenticated]

    def _get_statement(self, pk):
        try:
            return AccountStatement.objects.get(pk=pk)
        except AccountStatement.DoesNotExist:
            return None

    def get(self, request, statement_pk):
        from ..serializers import StatementSectionSerializer
        stmt = self._get_statement(statement_pk)
        if stmt is None:
            return Response({'detail': 'Estado de cuenta no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        sections = stmt.sections.prefetch_related('lines').all()
        return Response(StatementSectionSerializer(sections, many=True).data)

    def post(self, request, statement_pk):
        from ..serializers import StatementSectionWriteSerializer, StatementSectionSerializer
        stmt = self._get_statement(statement_pk)
        if stmt is None:
            return Response({'detail': 'Estado de cuenta no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = StatementSectionWriteSerializer(data=request.data, context={'statement': stmt})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        section = serializer.save(statement=stmt)
        section = StatementSection.objects.prefetch_related('lines').get(pk=section.pk)
        return Response(StatementSectionSerializer(section).data, status=status.HTTP_201_CREATED)


class StatementSectionDetailView(APIView):
    """Update or delete a single section."""
    permission_classes = [IsAuthenticated]

    def _get_section(self, pk):
        try:
            return StatementSection.objects.prefetch_related('lines').get(pk=pk)
        except StatementSection.DoesNotExist:
            return None

    def patch(self, request, pk):
        from ..serializers import StatementSectionWriteSerializer, StatementSectionSerializer
        section = self._get_section(pk)
        if section is None:
            return Response({'detail': 'Sección no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = StatementSectionWriteSerializer(
            section, data=request.data, partial=True,
            context={'statement': section.statement},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        section = StatementSection.objects.prefetch_related('lines').get(pk=serializer.save().pk)
        return Response(StatementSectionSerializer(section).data)

    def delete(self, request, pk):
        section = self._get_section(pk)
        if section is None:
            return Response({'detail': 'Sección no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        section.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class StatementLineListView(APIView):
    """List or create lines for a given section."""
    permission_classes = [IsAuthenticated]

    def _get_section(self, pk):
        try:
            return StatementSection.objects.get(pk=pk)
        except StatementSection.DoesNotExist:
            return None

    def get(self, request, section_pk):
        from ..serializers import StatementLineSerializer
        section = self._get_section(section_pk)
        if section is None:
            return Response({'detail': 'Sección no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(StatementLineSerializer(section.lines.all(), many=True).data)

    def post(self, request, section_pk):
        from ..serializers import StatementLineSerializer
        section = self._get_section(section_pk)
        if section is None:
            return Response({'detail': 'Sección no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = StatementLineSerializer(data=request.data, context={'section': section})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        return Response(StatementLineSerializer(serializer.save(section=section)).data, status=status.HTTP_201_CREATED)


class StatementLineDetailView(APIView):
    """Update or delete a single transaction line."""
    permission_classes = [IsAuthenticated]

    def _get_line(self, pk):
        try:
            return StatementLine.objects.get(pk=pk)
        except StatementLine.DoesNotExist:
            return None

    def patch(self, request, pk):
        from ..serializers import StatementLineSerializer
        line = self._get_line(pk)
        if line is None:
            return Response({'detail': 'Línea no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = StatementLineSerializer(line, data=request.data, partial=True, context={'section': line.section})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        return Response(StatementLineSerializer(serializer.save()).data)

    def delete(self, request, pk):
        line = self._get_line(pk)
        if line is None:
            return Response({'detail': 'Línea no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        line.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── Expense Category views ─────────────────────────────────────────────────────

class ExpenseCategoryListView(APIView):
    """Return the full list of expense categories with their linked Drive files."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from ..serializers import ExpenseCategorySerializer
        categories = ExpenseCategory.objects.prefetch_related('drive_files').all()
        return Response(ExpenseCategorySerializer(categories, many=True).data)


class CategoryDriveFileManageView(APIView):
    """Link or unlink a Drive file from an expense category (admin/superadmin only)."""
    permission_classes = [IsAuthenticated, IsAdminOrSuperadmin]

    def _get_category(self, pk):
        try:
            return ExpenseCategory.objects.get(pk=pk)
        except ExpenseCategory.DoesNotExist:
            return None

    def post(self, request, pk):
        from ..serializers import CategoryDriveFileWriteSerializer, CategoryDriveFileSerializer
        category = self._get_category(pk)
        if category is None:
            return Response({'detail': 'Categoría no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = CategoryDriveFileWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        file_id = serializer.validated_data['drive_file_id']
        file_name = serializer.validated_data.get('drive_file_name', '')

        obj, created = CategoryDriveFile.objects.get_or_create(
            category=category,
            drive_file_id=file_id,
            defaults={'drive_file_name': file_name},
        )
        if not created and file_name and obj.drive_file_name != file_name:
            obj.drive_file_name = file_name
            obj.save(update_fields=['drive_file_name'])

        http_status = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(CategoryDriveFileSerializer(obj).data, status=http_status)

    def patch(self, request, pk):
        """Update column_mapping for a linked Drive file."""
        from ..serializers import CategoryDriveFileWriteSerializer, CategoryDriveFileSerializer
        category = self._get_category(pk)
        if category is None:
            return Response({'detail': 'Categoría no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        file_id = request.data.get('drive_file_id', '').strip()
        if not file_id:
            return Response({'detail': 'Se requiere drive_file_id.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            obj = CategoryDriveFile.objects.get(category=category, drive_file_id=file_id)
        except CategoryDriveFile.DoesNotExist:
            return Response({'detail': 'Archivo no vinculado a esta categoría.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = CategoryDriveFileWriteSerializer(obj, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        serializer.save()
        return Response(CategoryDriveFileSerializer(obj).data)

    def delete(self, request, pk):
        category = self._get_category(pk)
        if category is None:
            return Response({'detail': 'Categoría no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        file_id = request.data.get('drive_file_id', '').strip()
        if not file_id:
            return Response({'detail': 'Se requiere drive_file_id.'}, status=status.HTTP_400_BAD_REQUEST)

        deleted, _ = CategoryDriveFile.objects.filter(category=category, drive_file_id=file_id).delete()
        if not deleted:
            return Response({'detail': 'Archivo no vinculado a esta categoría.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CategoryStepSequenceView(APIView):
    """Save the chained-search step sequence for an expense category."""
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        try:
            category = ExpenseCategory.objects.get(pk=pk)
        except ExpenseCategory.DoesNotExist:
            return Response({'detail': 'Categoría no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        sequence = request.data.get('step_sequence')
        if not isinstance(sequence, list):
            return Response(
                {'detail': 'step_sequence debe ser una lista.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        for item in sequence:
            if not isinstance(item, dict):
                return Response(
                    {'detail': 'Cada elemento de step_sequence debe ser un objeto.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if 'primaryFileId' not in item or 'fallbackFileId' not in item:
                return Response(
                    {'detail': 'Cada paso debe tener primaryFileId y fallbackFileId.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        category.step_sequence = sequence
        category.save(update_fields=['step_sequence'])
        return Response({'step_sequence': category.step_sequence})


class CategoryAutofillView(APIView):
    """
    Auto-fill expense data for a line from a linked Drive file.
    Currently supports slug 'property_management' → returns PM FEE MXN.
    """
    permission_classes = [IsAuthenticated]

    SUPPORTED_SLUGS = {'property_management'}

    def post(self, request, pk):
        category = ExpenseCategory.objects.prefetch_related('drive_files').filter(pk=pk).first()
        if category is None:
            return Response({'detail': 'Categoría no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        if category.slug not in self.SUPPORTED_SLUGS:
            return Response(
                {'detail': f'La categoría "{category.name}" no tiene auto-llenado disponible.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        drive_files = list(category.drive_files.all())
        if not drive_files:
            return Response(
                {'detail': 'Esta categoría no tiene archivos de Drive vinculados.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        section_id = request.data.get('section_id')
        if not section_id:
            return Response({'detail': 'Se requiere section_id.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            section = (
                StatementSection.objects
                .select_related('statement__property')
                .get(pk=section_id)
            )
        except StatementSection.DoesNotExist:
            return Response({'detail': 'Sección no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        prop = section.statement.property
        unit_code = prop.nom_code or prop.property_id
        if not unit_code:
            return Response(
                {'detail': 'La propiedad no tiene código de unidad (nom_code o property_id).'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        period_date = section.period_start
        if not period_date:
            return Response(
                {'detail': 'La sección no tiene fecha de inicio de periodo.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        sheets_service = GoogleSheetsService(request.user)
        errors = []
        for drive_file in drive_files:
            try:
                fee = sheets_service.get_pm_fee_mxn(drive_file.drive_file_id, unit_code, period_date)
                return Response({'expense': fee})
            except GoogleSheetsError as exc:
                errors.append(str(exc))

        return Response(
            {'detail': 'No se encontró el fee en los archivos vinculados.', 'errors': errors},
            status=status.HTTP_404_NOT_FOUND,
        )
