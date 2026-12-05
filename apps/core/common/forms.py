from django import forms

from apps.core.common.widgets import PropertyMultiPicker, PropertySelect, property_label

# Field names that always hold properties, even before the form sets their queryset.
PROPERTY_FIELD_NAMES = {'property', 'properties', 'source_property', 'target_property'}


def _is_property_field(name, field) -> bool:
    if not isinstance(field, forms.ModelChoiceField):
        return False
    queryset = getattr(field, 'queryset', None)
    model = getattr(queryset, 'model', None)
    if model is not None:
        return model._meta.label == 'propertycore.Property'
    return name in PROPERTY_FIELD_NAMES


class StyledFormMixin:
    input_classes = 'mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 shadow-sm outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-200 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:focus:border-blue-400 dark:focus:ring-blue-950'
    select_classes = input_classes
    textarea_classes = input_classes + ' min-h-[110px]'
    checkbox_classes = 'h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500 dark:border-slate-700 dark:bg-slate-900'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_styles()

    def _apply_styles(self):
        self._use_property_pickers()
        for field in self.fields.values():
            widget = field.widget
            css_class = self.input_classes
            if isinstance(widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple, forms.RadioSelect)):
                css_class = self.checkbox_classes  # not the full-width text-input look on each box
            elif isinstance(widget, forms.Textarea):
                css_class = self.textarea_classes
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                css_class = self.select_classes
            existing = widget.attrs.get('class', '')
            widget.attrs['class'] = f'{existing} {css_class}'.strip()
            if isinstance(widget, forms.DateInput):
                widget.input_type = 'date'
            if isinstance(widget, forms.DateTimeInput):
                widget.input_type = 'datetime-local'

    def _use_property_pickers(self):
        """Every property field gets a searchable picker (apps/core/common/widgets.py)."""
        for name, field in self.fields.items():
            if not _is_property_field(name, field) or isinstance(field.widget, forms.HiddenInput):
                continue
            attrs = {k: v for k, v in field.widget.attrs.items() if k != 'class'}
            if isinstance(field, forms.ModelMultipleChoiceField):
                field.widget = PropertyMultiPicker(attrs=attrs)
            else:
                field.widget = PropertySelect(attrs=attrs)
            field.label_from_instance = property_label
            field.widget.choices = field.choices  # keep options if the queryset was already set
