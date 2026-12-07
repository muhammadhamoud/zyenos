from django import template

register = template.Library()

# @register.filter
# def get_item(dictionary, key):
#     if dictionary is None:
#         return []
#     return dictionary.get(key, [])

@register.filter
def get_item(value, key):
    if hasattr(value, 'get'):
        return value.get(key)
    return None


@register.filter
def choice_label(obj, full=False):
    """
    'CODE - name' for a choice. With full (or for a source code such as a rate code's market
    segment or origin) it adds where the choice sits or what it is mapped to; see option_label.
    """
    if obj is None or obj == '':
        return '—'
    from apps.settings.mappings.forms.common import option_label

    if full or hasattr(obj, 'synced_at'):
        return option_label(obj)
    name = getattr(obj, 'name', '')
    code = getattr(obj, 'code', '')
    return f'{code} - {name}' if code and name else (name or code or str(obj))


# Status fields shown together in one row at the bottom of the mapping edit forms, with short labels.
STATUS_FIELDS = {
    'effective_from': 'Effective from',
    'effective_to': 'Effective to',
    'sort_order': 'Sort order',
    'is_review_required': 'Needs review',
    'is_active': 'Active',
}


@register.filter
def is_status_field(field):
    return field.name in STATUS_FIELDS


@register.filter
def status_fields(form):
    """The form's status fields, in STATUS_FIELDS order."""
    return [form[name] for name in STATUS_FIELDS if name in form.fields and not form[name].is_hidden]


@register.filter
def status_label(field):
    return STATUS_FIELDS.get(field.name, field.label)



@register.inclusion_tag('settings/mappings/partials/excel_tools.html', takes_context=True)
def mapping_excel_tools(context, domain_key=''):
    """Export to Excel / Import from Excel buttons (one mapping type on its page, a choice on the overview)."""
    from apps.core.common.access import can_manage_mappings
    from apps.properties.core.setup_workbook import domain_choices
    from apps.settings.mappings.services.workbook import export_choice
    request = context['request']
    label = next((lbl for k, lbl, _ in domain_choices() if k == domain_key), '') if domain_key else ''
    return {'request': request, 'domain_key': domain_key, 'domain_label': label, 'csrf_token': context.get('csrf_token'),
            'can_import': can_manage_mappings(request.user), 'export': export_choice(request),
            'selected_property': request.GET.get('property', ''),
            'domains': [] if domain_key else domain_choices()}


@register.inclusion_tag('settings/mappings/partials/import_result.html', takes_context=True)
def mapping_import_result(context):
    """The result of the user's last import (shown once), and the imports this page waits for."""
    from apps.settings.mappings.services import workbook
    request = context['request']
    return {'result': workbook.latest_result(request.user), 'running': workbook.running_imports(request.user)}
