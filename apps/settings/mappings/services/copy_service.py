"""
Copy one domain's mapping rows from one property to another.

Levels are copied top-down (groups, categories, standard codes, source codes). Rows match on
`code` in the target property. Every link to another property-scoped row (group, category,
standard code, a rate code's segment and origin) is re-pointed to the row with the same code
in the target property, or left empty when the target has none. Audit fields, timestamps and
`synced_at` are never copied.

mode="skip" leaves existing target rows alone; mode="update" overwrites their copied fields.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.settings.mappings.models.base import PropertyScopedModel
from apps.settings.mappings.services.registry import MAPPING_DOMAIN_REGISTRY

LEVELS = (('groups', 'group_model'), ('categories', 'category_model'), ('mappings', 'mapping_model'), ('details', 'detail_model'))
NEVER_COPY = {'id', 'property', 'code', 'created_at', 'updated_at', 'created_by', 'updated_by', 'synced_at'}


@dataclass
class CopyStats:
    groups_created: int = 0
    groups_updated: int = 0
    groups_skipped: int = 0
    categories_created: int = 0
    categories_updated: int = 0
    categories_skipped: int = 0
    mappings_created: int = 0
    mappings_updated: int = 0
    mappings_skipped: int = 0
    details_created: int = 0
    details_updated: int = 0
    details_skipped: int = 0

    def add(self, level: str, outcome: str):
        name = f'{level}_{outcome}'
        setattr(self, name, getattr(self, name) + 1)


class MappingCopyService:
    def __init__(self, *, domain_key, source_property, target_property, copy_groups=True, copy_categories=True,
                 copy_mappings=True, copy_details=False, mode='skip', user=None):
        if domain_key not in MAPPING_DOMAIN_REGISTRY:
            raise ValidationError(f'Unknown mapping domain: {domain_key}')
        if source_property.pk == target_property.pk:
            raise ValidationError('Source and target property cannot be the same.')
        self.config = MAPPING_DOMAIN_REGISTRY[domain_key]
        self.source_property, self.target_property = source_property, target_property
        self.enabled = {'groups': copy_groups, 'categories': copy_categories, 'mappings': copy_mappings, 'details': copy_details}
        self.mode, self.user = mode, user
        self.stats = CopyStats()
        self._code_cache: dict[type, dict[str, int]] = {}

    @transaction.atomic
    def execute(self) -> CopyStats:
        for level, model_key in LEVELS:
            model = self.config.get(model_key)
            if model is not None and self.enabled[level]:
                self._copy_level(level, model)
        return self.stats

    # ------------------------------------------------------------------ helpers
    def _target_ids_by_code(self, model) -> dict[str, int]:
        if model not in self._code_cache:
            self._code_cache[model] = dict(model.objects.filter(property=self.target_property).values_list('code', 'id'))
        return self._code_cache[model]

    @staticmethod
    def _copy_fields(model):
        """(plain fields, property-scoped FK fields) to copy."""
        plain, scoped = [], []
        for f in model._meta.concrete_fields:
            if f.name in NEVER_COPY:
                continue
            if f.is_relation and issubclass(f.related_model, PropertyScopedModel):
                scoped.append(f)
            else:
                plain.append(f)
        return plain, scoped

    def _copy_level(self, level, model):
        plain, scoped = self._copy_fields(model)
        sources = model.objects.filter(property=self.source_property).select_related(*(f.name for f in scoped))
        targets = {obj.code: obj for obj in model.objects.filter(property=self.target_property)}
        created = []
        for source in sources:
            target = targets.get(source.code)
            if target is not None and self.mode != 'update':
                self.stats.add(level, 'skipped')
                continue
            is_new = target is None
            if is_new:
                target = model(property=self.target_property, code=source.code, created_by=self.user)
            for f in plain:
                setattr(target, f.attname, getattr(source, f.attname))
            for f in scoped:
                related = getattr(source, f.name)
                setattr(target, f.attname, self._target_ids_by_code(f.related_model).get(related.code) if related else None)
            target.updated_by = self.user
            if is_new:
                created.append(target)
                self.stats.add(level, 'created')
            else:
                target.save()
                self.stats.add(level, 'updated')
        model.objects.bulk_create(created, batch_size=1000)
        self._code_cache.pop(model, None)  # the next level must see the rows just created
