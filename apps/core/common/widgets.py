"""
Property pickers used on every form that chooses properties (applied by StyledFormMixin).

PropertyMultiPicker  several properties: search, "Select all" / "Select N shown", Clear,
                     "Selected only", and a live count. Plain checkboxes underneath, so the
                     form posts exactly like CheckboxSelectMultiple.
PropertySelect       one property: a searchable list over a hidden native <select>. The select
                     keeps its id/name and fires `change`, so page scripts that listen to
                     id_property (dependent dropdowns, auto-submit filters) keep working.
"""

from django import forms


def property_label(prop) -> str:
    """'TFC JVC · DXBJV': name plus the Opera resort code, so both are searchable."""
    code = getattr(prop, 'resort', '') or getattr(prop, 'code', '')
    return f'{prop.name} · {code}' if code and code.lower() not in prop.name.lower() else prop.name


class PropertyMultiPicker(forms.CheckboxSelectMultiple):
    template_name = 'widgets/property_multi_picker.html'
    search_placeholder = 'Search properties…'
    empty_text = 'No properties available.'

    def __init__(self, attrs=None, choices=(), search_placeholder=None, empty_text=None):
        super().__init__(attrs, choices)
        self.search_placeholder = search_placeholder or self.search_placeholder
        self.empty_text = empty_text or self.empty_text

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        context['widget'].update(search_placeholder=self.search_placeholder, empty_text=self.empty_text)
        return context


class MultiPicker(PropertyMultiPicker):
    """The same searchable checkbox list for any model (organizations, clusters, ...)."""


class ChoiceChips(forms.CheckboxSelectMultiple):
    """A short list of choices (roles, ...) as a row of toggle chips. Posts like CheckboxSelectMultiple."""

    template_name = 'widgets/choice_chips.html'


class RadioChips(forms.RadioSelect):
    """One of a few choices as a row of chips (segmented control). Posts like RadioSelect."""

    template_name = 'widgets/choice_chips.html'


class SearchSelect(forms.Select):
    """Any long single-choice list (countries, currencies, time zones, properties): searchable."""

    template_name = 'widgets/search_select.html'
    search_placeholder = 'Search…'

    def __init__(self, attrs=None, choices=(), search_placeholder=None):
        super().__init__(attrs, choices)
        if search_placeholder:
            self.search_placeholder = search_placeholder

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        context['widget']['search_placeholder'] = self.search_placeholder
        return context


class PropertySelect(SearchSelect):
    search_placeholder = 'Search properties…'
