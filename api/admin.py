from django.contrib import admin

from .models import Owner, Property


@admin.register(Owner)
class OwnerAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'language', 'property_count')
    search_fields = ('name', 'email', 'nacionalidad', 'rfc', 'telefono')
    list_filter = ('language',)
    ordering = ('name',)

    def property_count(self, obj):
        return obj.properties.count()
    property_count.short_description = 'Propiedades'


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ('property_id', 'name', 'company', 'nom_code', 'reservation_code', 'owner', 'is_active')
    list_filter = ('company', 'is_active', 'city', 'owner__language')
    search_fields = ('name', 'property_id', 'nom_code', 'reservation_code', 'owner__name')
    ordering = ('company', 'name')
    autocomplete_fields = ('owner',)
