from django import forms
from django.db.models import F

from apps.core.common.access import user_is_site_owner
from apps.core.common.forms import StyledFormMixin
from apps.core.common.http import parse_int
from apps.core.common.widgets import SearchSelect
from apps.properties.core.selectors import get_accessible_properties

# Fields of a source code row that come from the database (Opera sync). On a synced row only the
# site owner may change them; everyone else sees them greyed out. Users still edit the standard
# code / segment / origin it maps to, notes, review flag, dates, order and active flag.
DATABASE_FIELDS = ('property', 'code', 'source_system', 'description', 'room_category', 'room_class', 'number_of_rooms')
DATABASE_FIELD_HELP = 'From the database. Only the site owner can change it.'
# The code is Opera's key: locked on a synced row for everyone, the site owner included (the sync
# matches rows on it). The name stays editable.
OPERA_FIELDS = ('code',)
OPERA_FIELD_HELP = 'From the PMS. The sync matches on this code, so it cannot be changed here.'


def is_from_opera(obj) -> bool:
    return bool(getattr(obj, 'pk', None) and getattr(obj, 'synced_at', None))


def option_label(obj) -> str:
    """
    Label for a mapping choice. A standard code shows where it sits (group > category); a source
    code chosen as a rate code's segment or origin shows what it is mapped to, or that it is new.
    """
    text = f'{obj.code} - {obj.name}' if getattr(obj, 'name', None) else str(getattr(obj, 'code', obj))
    if hasattr(obj, 'synced_at'):  # a source code (segment / origin of a rate code)
        mapping = getattr(obj, 'mapping', None)
        return f'{text}  →  {mapping.code} {mapping.name}' if mapping else f'{text}  ·  new, not mapped yet'
    category = getattr(obj, 'category', None)
    if category is not None:
        group = getattr(category, 'group', None)
        return f'{text}  ·  {group.name + " › " if group else ""}{category.name}'
    parent = getattr(obj, 'group', None)  # two-level domain: the standard code's category
    if parent is not None and not hasattr(obj, 'categories'):
        return f'{text}  ·  {parent.name}'
    return text


def source_choice_ordering():
    """Mapped source codes first (by their standard code), new ones last."""
    return (F('mapping__code').asc(nulls_last=True), 'code')


class BaseMappingModelForm(StyledFormMixin, forms.ModelForm):
    """
    Every choice field that points at a property-scoped model is limited to the properties
    the actor can access and, once a property is chosen, to that property only.
    """

    def __init__(self, *args, actor=None, **kwargs):
        self.actor = actor
        super().__init__(*args, **kwargs)

        properties = get_accessible_properties(actor)
        if 'property' in self.fields:
            self.fields['property'].queryset = properties
            if self.instance.pk:
                # An existing row never moves to another property (its links belong to this one),
                # not even for the site owner. Disabled: a posted value is ignored.
                self.fields['property'].disabled = True
                self.fields['property'].help_text = 'A saved row stays with its property.'
        property_ids = list(properties.values_list('id', flat=True))
        self.selected_property_id = self._selected_property_id(property_ids)

        for name, field in self.fields.items():
            if name == 'property' or not isinstance(field, forms.ModelChoiceField) or field.queryset is None:
                continue
            if not any(f.name == 'property' for f in field.queryset.model._meta.fields):
                continue
            queryset = field.queryset.filter(property_id__in=property_ids)
            # No property chosen yet: offer nothing rather than every property's records.
            field.queryset = (
                queryset.filter(property_id=self.selected_property_id) if self.selected_property_id else queryset.none()
            )

    def _selected_property_id(self, accessible_ids):
        candidate = (
            (self.data.get(self.add_prefix('property')) if self.is_bound else None)
            or getattr(self.instance, 'property_id', None)
            or self.initial.get('property')
        )
        candidate = getattr(candidate, 'pk', candidate)
        property_id = parse_int(candidate)
        return property_id if property_id in accessible_ids else None


class PropertyScopedRelationFormMixin:
    """Orders the parent choice field and re-checks that the chosen parent shares the property."""

    relation_field_name = None
    relation_select_related = ()
    relation_ordering = ()
    relation_error_message = 'Selected value must belong to the selected property.'

    def setup_property_scoped_relation_field(self):
        field = self.fields.get(self.relation_field_name)
        if field is None:
            return
        queryset = field.queryset  # already scoped by BaseMappingModelForm
        if self.relation_select_related:
            queryset = queryset.select_related(*self.relation_select_related)
        if self.relation_ordering:
            queryset = queryset.order_by(*self.relation_ordering)
        field.queryset = queryset

    def validate_property_scoped_relation(self, field_name=None, error_message=None):
        field_name = field_name or self.relation_field_name
        value = self.cleaned_data.get(field_name)
        property_obj = self.cleaned_data.get('property')
        if value and property_obj and getattr(value, 'property_id', None) != property_obj.id:
            raise forms.ValidationError(error_message or self.relation_error_message)
        return value


class BaseGroupForm(BaseMappingModelForm):
    pass


class BaseCategoryForm(PropertyScopedRelationFormMixin, BaseMappingModelForm):
    relation_field_name = 'group'
    relation_ordering = ('sort_order', 'name')
    relation_error_message = 'Selected group must belong to the selected property.'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_property_scoped_relation_field()

    def clean_group(self):
        return self.validate_property_scoped_relation('group', self.relation_error_message)


class BaseHierarchyMappingForm(PropertyScopedRelationFormMixin, BaseMappingModelForm):
    relation_field_name = 'category'
    relation_select_related = ('group',)
    relation_ordering = ('group__sort_order', 'sort_order', 'name')
    relation_error_message = 'Selected category must belong to the selected property.'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_property_scoped_relation_field()

    def clean_category(self):
        return self.validate_property_scoped_relation('category', self.relation_error_message)


class BaseHierarchyDetailForm(PropertyScopedRelationFormMixin, BaseMappingModelForm):
    relation_field_name = 'mapping'
    relation_select_related = ('category', 'category__group')
    relation_ordering = ('category__group__sort_order', 'category__sort_order', 'sort_order', 'name')
    relation_error_message = 'Selected mapping must belong to the selected property.'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_property_scoped_relation_field()
        self.setup_mapping_choices()
        self.lock_database_fields()

    def setup_mapping_choices(self):
        for name in ('mapping', 'origin'):
            field = self.fields.get(name)
            if not isinstance(field, forms.ModelChoiceField):
                continue
            if hasattr(field.queryset.model, 'synced_at'):  # rate code -> segment / origin source codes
                field.queryset = field.queryset.select_related('mapping').order_by(*source_choice_ordering())
            field.label_from_instance = option_label
            field.widget = SearchSelect(attrs=dict(field.widget.attrs), search_placeholder=f'Search {field.label.lower()}…')
            field.widget.choices = field.choices

    @property
    def is_from_database(self):
        return is_from_opera(self.instance)

    def lock_database_fields(self):
        if not self.is_from_database:
            return
        locked = {name: OPERA_FIELD_HELP for name in OPERA_FIELDS}
        if not user_is_site_owner(self.actor):
            locked = {**{name: DATABASE_FIELD_HELP for name in DATABASE_FIELDS}, **locked}
        for name, help_text in locked.items():
            field = self.fields.get(name)
            if field is not None and not field.disabled:
                field.disabled = True  # Django ignores posted values for disabled fields
                field.help_text = help_text

    def clean_mapping(self):
        return self.validate_property_scoped_relation('mapping', self.relation_error_message)


class MappingFilterForm(StyledFormMixin, forms.Form):
    q = forms.CharField(required=False, label='Search')
    property = forms.ModelChoiceField(required=False, queryset=None)
    is_active = forms.ChoiceField(
        required=False,
        choices=[('', 'All'), ('active', 'Active'), ('inactive', 'Inactive')],
    )
    review_required = forms.ChoiceField(
        required=False,
        choices=[('', 'All'), ('yes', 'Needs review'), ('no', 'Ready')],
    )
    unmapped = forms.BooleanField(required=False, label='Unmapped only')

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['property'].queryset = get_accessible_properties(actor)


class GroupFilterForm(StyledFormMixin, forms.Form):
    q = forms.CharField(required=False, label='Search')
    property = forms.ModelChoiceField(required=False, queryset=None)
    is_active = forms.ChoiceField(
        required=False,
        choices=[('', 'All'), ('active', 'Active'), ('inactive', 'Inactive')],
    )

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['property'].queryset = get_accessible_properties(actor)


class BaseSimpleMappingForm(PropertyScopedRelationFormMixin, BaseMappingModelForm):
    relation_field_name = 'group'
    relation_ordering = ('name',)
    relation_error_message = 'Selected group must belong to the selected property.'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_property_scoped_relation_field()

    def clean_group(self):
        return self.validate_property_scoped_relation('group', self.relation_error_message)
