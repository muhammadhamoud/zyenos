from django.contrib import admin

from apps.properties.core.models import Cluster, Organization, Property, PropertyAttribute, PropertyAttributeValue


@admin.register(Cluster)
class ClusterAdmin(admin.ModelAdmin):
    list_display = ('name', 'organization', 'is_active')
    list_filter = ('organization',)
    search_fields = ('name',)


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'business_type', 'headquarters_city', 'headquarters_country', 'is_active')
    list_filter = ('business_type', 'is_active')
    search_fields = ('name', 'code', 'slug')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'organization', 'property_type', 'city', 'country', 'currency', 'is_active')
    list_filter = ('property_type', 'currency', 'country', 'is_active', 'organization')
    search_fields = ('name', 'code', 'slug', 'city', 'country', 'organization__name')
    autocomplete_fields = ('organization',)
    prepopulated_fields = {'slug': ('name',)}


@admin.register(PropertyAttribute)
class PropertyAttributeAdmin(admin.ModelAdmin):
    list_display = ('label', 'key', 'organization', 'data_type', 'opera_column', 'is_filterable', 'is_active')
    list_filter = ('organization', 'data_type', 'is_filterable', 'is_active')
    search_fields = ('label', 'key')


@admin.register(PropertyAttributeValue)
class PropertyAttributeValueAdmin(admin.ModelAdmin):
    list_display = ('property', 'attribute', 'value', 'updated_at')
    list_filter = ('attribute',)
    search_fields = ('property__name', 'value')
