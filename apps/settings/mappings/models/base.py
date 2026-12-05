"""
Abstract bases for every mapping domain.

Each domain is a per-property hierarchy of *standard* codes plus the *source* codes that come
from the PMS (opera.config) and are mapped onto them:

    Group  ->  Category  ->  Mapping (standard code)  <-  Detail (Opera source code)

Shared behaviour lives here so the domain modules only declare tables and foreign keys:
code normalisation, the (property, code) unique constraint, the same-property check on every
foreign key, and the group/category shortcuts.
"""

from django.core.exceptions import ValidationError
from django.db import models

from apps.core.common.models import ActivatableModel, AuditUserModel, SortableModel, TimeStampedModel


def normalize_code(value) -> str | None:
    return None if value is None else str(value).strip().upper()


class PropertyScopedModel(TimeStampedModel, ActivatableModel, AuditUserModel):
    property = models.ForeignKey('propertycore.Property', on_delete=models.CASCADE, related_name='%(class)ss')
    code = models.CharField(max_length=80)

    class Meta:
        abstract = True
        constraints = [
            models.UniqueConstraint(fields=['property', 'code'], name='%(class)s_property_code_uniq'),
        ]

    def clean(self):
        super().clean()
        self.code = normalize_code(self.code)
        errors = {}
        # Every parent in the hierarchy must belong to the same property.
        for field in self._meta.concrete_fields:
            if not field.is_relation or field.name == 'property':
                continue
            if not issubclass(field.related_model, PropertyScopedModel):
                continue
            parent = getattr(self, field.name, None)
            if parent is not None and self.property_id and parent.property_id != self.property_id:
                errors[field.name] = f'{field.verbose_name.capitalize()} must belong to the same property.'
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.code = normalize_code(self.code)
        super().save(*args, **kwargs)


class MappingGroupBase(PropertyScopedModel, SortableModel):
    """Top level of a hierarchy (also used for standard codes, which carry the same fields)."""

    name = models.CharField(max_length=140)
    color = models.CharField(max_length=140, blank=True, null=True)
    icon = models.CharField(max_length=140, blank=True, null=True)
    image = models.ImageField(upload_to='mappings/images/', blank=True, null=True)
    description = models.TextField(blank=True, null=True)

    class Meta(PropertyScopedModel.Meta):
        abstract = True
        ordering = ['sort_order', 'name']

    def __str__(self):
        return f'{self.code} - {self.name}'


class MappingCategoryBase(PropertyScopedModel, SortableModel):
    name = models.CharField(max_length=140)
    description = models.TextField(blank=True, null=True)

    class Meta(PropertyScopedModel.Meta):
        abstract = True
        ordering = ['sort_order', 'name']

    def __str__(self):
        return f'{self.code} - {self.name}'


class StandardCodeBase(MappingGroupBase):
    """The standard code a property's source codes are mapped to (has a `category` FK)."""

    class Meta(MappingGroupBase.Meta):
        abstract = True

    @property
    def group(self):
        category = getattr(self, 'category', None)
        return category.group if category else None


class SourceMappingBase(PropertyScopedModel, SortableModel):
    """A source (PMS) code, typically synced from opera.config, mapped to a standard code."""

    source_system = models.ForeignKey(
        'dataopsfiles.SourceSystem', on_delete=models.SET_NULL, null=True, blank=True, related_name='%(class)ss'
    )
    name = models.CharField(max_length=160, blank=True, null=True)
    description = models.CharField(max_length=160, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    is_review_required = models.BooleanField(default=False)
    metadata = models.JSONField(default=dict, blank=True)
    synced_at = models.DateTimeField(null=True, blank=True, help_text='Last time the code was seen in the PMS.')

    class Meta(PropertyScopedModel.Meta):
        abstract = True
        ordering = ['code']

    def save(self, *args, **kwargs):
        # A code always has a source system: Opera when the property is in the Opera extract, else PMS.
        if self.source_system_id is None and self.property_id:
            from apps.settings.mappings.services.source_systems import default_source_system_id
            self.source_system_id = default_source_system_id(self.property)
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError({'effective_to': 'Effective end date cannot be before effective start date.'})

    @property
    def category(self):
        mapping = getattr(self, 'mapping', None)
        return getattr(mapping, 'category', None) if mapping else None

    @property
    def group(self):
        mapping = getattr(self, 'mapping', None)
        return getattr(mapping, 'group', None) if mapping else None

    def __str__(self):
        return f'{self.code} - {self.name or ""}'.rstrip(' -')
