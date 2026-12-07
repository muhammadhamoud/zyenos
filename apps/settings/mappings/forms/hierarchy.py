"""
Model forms for every mapping domain.

The standard four-level domains share identical forms, so they are built by
`build_hierarchy_forms`. Only rate codes and day-of-week have hand-written forms.
"""

from django import forms

from apps.settings.mappings.forms.common import (
    BaseCategoryForm,
    BaseGroupForm,
    BaseHierarchyDetailForm,
    BaseHierarchyMappingForm,
    BaseSimpleMappingForm,
)
from apps.settings.mappings.models import DayOfWeekGroup, DayOfWeekMapping, RateCodeDetail

GROUP_FIELDS = ['property', 'code', 'name', 'description', 'sort_order', 'is_active']
CATEGORY_FIELDS = ['property', 'group', 'code', 'name', 'description', 'sort_order', 'is_active']
MAPPING_FIELDS = ['property', 'category', 'code', 'name', 'description', 'sort_order', 'is_active']
DETAIL_FIELDS = [
    'property', 'mapping', 'source_system', 'code', 'name', 'description',
    'notes', 'is_review_required', 'effective_from', 'effective_to', 'sort_order', 'is_active',
]


def _model_form(base, model, fields):
    meta = type('Meta', (), {'model': model, 'fields': fields})
    return type(f'{model.__name__}Form', (base,), {'Meta': meta, '__module__': __name__})


def build_hierarchy_forms(group_model, category_model, mapping_model, detail_model, *, detail_extra_fields=()):
    """Return (group_form, category_form, mapping_form, detail_form) for a standard domain."""
    return (
        _model_form(BaseGroupForm, group_model, GROUP_FIELDS),
        _model_form(BaseCategoryForm, category_model, CATEGORY_FIELDS),
        _model_form(BaseHierarchyMappingForm, mapping_model, MAPPING_FIELDS),
        _model_form(BaseHierarchyDetailForm, detail_model, DETAIL_FIELDS[:-2] + list(detail_extra_fields) + DETAIL_FIELDS[-2:]),
    )


class TwoLevelMappingForm(BaseSimpleMappingForm):
    """Standard code of a two-level domain: its parent is the category (field `group`)."""

    relation_ordering = ('sort_order', 'name')
    relation_error_message = 'Selected category must belong to the selected property.'


class TwoLevelDetailForm(BaseHierarchyDetailForm):
    relation_select_related = ('group',)
    relation_ordering = ('group__sort_order', 'sort_order', 'name')


def build_two_level_forms(category_model, mapping_model, detail_model):
    """(category_form, None, mapping_form, detail_form) for a two-level domain (category -> standard code)."""
    return (
        _model_form(BaseGroupForm, category_model, GROUP_FIELDS),
        None,
        _model_form(TwoLevelMappingForm, mapping_model, ['property', 'group', 'code', 'name', 'description', 'sort_order', 'is_active']),
        _model_form(TwoLevelDetailForm, detail_model, DETAIL_FIELDS),
    )


class RateCodeDetailForm(BaseHierarchyDetailForm):
    """A rate code points at its market segment (SegmentDetail) and booking source (OriginDetail, shown as Booking Source)."""

    relation_select_related = ('mapping', 'mapping__category', 'mapping__category__group')
    relation_ordering = ()  # mapped segments first, then new ones (see setup_mapping_choices)
    relation_error_message = 'Selected market segment must belong to the selected property.'

    class Meta:
        model = RateCodeDetail
        fields = DETAIL_FIELDS[:2] + ['origin', 'commission_code', 'commissionable', 'commission_percent'] + DETAIL_FIELDS[2:]

    def clean_origin(self):
        return self.validate_property_scoped_relation('origin', 'The booking source must belong to the selected property.')


class DayOfWeekGroupForm(BaseGroupForm):
    class Meta:
        model = DayOfWeekGroup
        fields = GROUP_FIELDS


class DayOfWeekMappingForm(BaseCategoryForm):
    """Day-of-week has two levels: group -> day code."""

    class Meta:
        model = DayOfWeekMapping
        fields = ['property', 'group'] + DETAIL_FIELDS[2:]


__all__ = ['build_hierarchy_forms', 'build_two_level_forms', 'RateCodeDetailForm', 'DayOfWeekGroupForm', 'DayOfWeekMappingForm']
