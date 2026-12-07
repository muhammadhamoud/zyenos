"""
A Django form as JSON for the Angular app, and the JSON body back as form data. The pages draw the form from
form_json (frontend/src/app/shared/django-field.ts) and post the values; the server validates and saves with the
Django form itself, so both front ends follow the same rules and messages.
"""

import datetime

from django import forms
from django.http import QueryDict


def _kind(field) -> str:
    w = field.widget
    if isinstance(w, forms.HiddenInput):
        return 'hidden'
    if isinstance(w, forms.CheckboxInput):
        return 'checkbox'
    if isinstance(w, (forms.CheckboxSelectMultiple, forms.SelectMultiple)):
        return 'multi'
    if isinstance(w, forms.RadioSelect):
        return 'radio'
    if isinstance(field, forms.ChoiceField):
        return 'select'
    if isinstance(field, forms.DateField):
        return 'date'
    if isinstance(field, (forms.IntegerField, forms.DecimalField, forms.FloatField)):
        return 'number'
    if isinstance(w, forms.Textarea):
        return 'textarea'
    return 'text'


def _value(value, kind):
    if kind == 'checkbox':
        return bool(value)
    if kind == 'multi':
        return [str(x) for x in (value or [])]
    if value is None:
        return ''
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()[:10]
    return str(getattr(value, 'pk', value))


def form_json(form, labels=None, status=(), wide=()) -> dict:
    """Every visible field of a Django form: what the Angular form needs to draw it, with the bound errors.
    labels: shorter labels by field name; status: fields drawn together at the bottom (dates, order, flags);
    wide: fields that take the whole row (textareas always do)."""
    labels = labels or {}
    fields = []
    for name, field in form.fields.items():
        kind = _kind(field)
        if kind == 'hidden':
            continue
        out = {
            'name': name, 'label': labels.get(name) or str(field.label or name.replace('_', ' ').capitalize()),
            'kind': kind, 'value': _value(form[name].value(), kind), 'required': field.required,
            'disabled': field.disabled, 'help': str(field.help_text or ''),
            'errors': [str(e) for e in form.errors.get(name, [])],
            'status': name in status, 'wide': kind == 'textarea' or name in wide,
        }
        if kind in ('select', 'multi', 'radio'):
            out['choices'] = [{'value': str(val), 'label': str(label)} for val, label in field.choices if str(val) != '']
            out['empty'] = str(getattr(field, 'empty_label', None) or '') if kind == 'select' else ''
        if getattr(field, 'max_length', None):
            out['max_length'] = field.max_length
        fields.append(out)
    return {'fields': fields, 'errors': [str(e) for e in form.non_field_errors()]}


def form_data(data, prefix: str = '') -> QueryDict:
    """The JSON body as the POST data a Django form expects (a ticked box is 'on', an unticked one is left out).
    With a prefix, the names get it (a form built with prefix='details' reads details-name)."""
    qd = QueryDict(mutable=True)
    for key, value in (data or {}).items():
        key = f'{prefix}-{key}' if prefix else key
        if value is None or value is False:
            continue
        if value is True:
            qd[key] = 'on'
        elif isinstance(value, list):
            qd.setlist(key, [str(x) for x in value])
        else:
            qd[key] = str(value)
    return qd
