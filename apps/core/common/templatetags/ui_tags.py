from django import template

register = template.Library()


@register.simple_tag
def active_filter_count(form, exclude='q'):
    """Number of filter fields with a value in the request (the search box is not counted)."""
    if form is None or not getattr(form, 'is_bound', False):
        return 0
    excluded = {name.strip() for name in exclude.split(',') if name.strip()}
    data = form.data
    getlist = getattr(data, 'getlist', lambda name: [data.get(name)])
    return sum(1 for name in form.fields if name not in excluded and any(v for v in getlist(name)))


@register.simple_tag
def has_panel_filters(form, exclude='q'):
    """True when the form has fields besides the search box (so the filter toggle is needed)."""
    excluded = {name.strip() for name in exclude.split(',') if name.strip()}
    return form is not None and any(name not in excluded for name in form.fields)


@register.simple_tag(takes_context=True)
def query_without_page(context):
    """The current query string minus `page`, ending in '&' when not empty (for page links)."""
    request = context.get('request')
    if request is None:
        return ''
    params = request.GET.copy()
    params.pop('page', None)
    encoded = params.urlencode()
    return f'{encoded}&' if encoded else ''


_STATUS_BADGES = {
    'success': {'active', 'loaded', 'validated', 'received', 'downloaded', 'success', 'succeeded', 'completed', 'mapped', 'ok'},
    'danger': {'inactive', 'missing', 'failed', 'error', 'critical', 'rejected'},
    'warning': {'expected', 'pending', 'warning', 'needs_review', 'partial', 'unmapped'},
    'info': {'processing', 'running', 'info', 'queued'},
}


@register.filter
def status_badge(status):
    """Badge class for a status value: `<span class="badge {{ x.status|status_badge }}">`."""
    key = str(status or '').strip().lower().replace(' ', '_')
    for css, names in _STATUS_BADGES.items():
        if key in names:
            return f'badge-{css}'
    return ''


@register.simple_tag(takes_context=True)
def page_heading(context):
    """Header title: the view's/template's page_title, else the last breadcrumb label, else the app name."""
    title = context.get('page_title')
    if title:
        return title
    for crumb in reversed(context.get('breadcrumbs') or []):
        label = crumb[0] if isinstance(crumb, (list, tuple)) else crumb
        if label:
            return label
    return context.get('APP_NAME') or 'Zyenos'


@register.simple_tag
def is_checkbox(bound_field):
    """True for a single checkbox (BooleanField), not for checkbox lists."""
    widget = bound_field.field.widget
    return getattr(widget, 'input_type', '') == 'checkbox' and not getattr(widget, 'allow_multiple_selected', False)


@register.filter
def split(value, sep=' '):
    return [part for part in str(value or '').split(sep) if part]
