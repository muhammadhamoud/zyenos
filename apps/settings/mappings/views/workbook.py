"""Settings > Mappings: Export to Excel (a direct download, like CSV) / Import from Excel (a background job,
see services/workbook.py)."""

from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.views import View

from apps.core.common.http import safe_next_url
from apps.properties.core.scope import get_scope
from apps.settings.mappings.services import workbook as wbk
from apps.settings.mappings.views.common import MappingAccessMixin, MappingManageMixin


def _wants_json(request):
    return 'application/json' in request.headers.get('Accept', '')


class MappingExportView(MappingAccessMixin, View):
    """POST: the working scope's mappings (one mapping type, or the ones ticked) as an Excel download, built
    during the request like the CSV export: no background job, nothing to wait for."""

    def post(self, request):
        from apps.properties.core.setup_workbook import SetupError, build_workbook, domain_choices
        known = {k: label for k, label, _ in domain_choices()}
        keys = [k for k in request.POST.getlist('domain') if k in known]
        props = [p for p in get_scope(request).properties if p.resort]
        back = safe_next_url(request, 'settings_mappings:overview')

        def refuse(text):
            if _wants_json(request):
                return JsonResponse({'error': text}, status=400)
            messages.error(request, text)
            return redirect(back)

        if not props:
            return refuse('No property with a resort code in your working scope.')
        if request.POST.getlist('domain') and not keys:
            return refuse('Choose at least one mapping type.')
        default = {k for k, _, on in domain_choices() if on}
        label = known[keys[0]] if len(keys) == 1 else ('all' if not keys or set(keys) >= default else f'{len(keys)}-types')
        # filters on the codes (the standards sheets stay complete): needs review, active
        code_filter = {k: True for k in ('review', 'active') if request.POST.get(k)}
        name = wbk.export_name(props, label, code_filter)
        try:
            data = build_workbook(properties=props, domain_keys=keys or None, user=request.user, mode='mappings',
                                  code_filter=code_filter or None)
        except SetupError as exc:
            return refuse(str(exc))
        response = HttpResponse(data, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="{name}"'
        response['Cache-Control'] = 'no-store'
        return response


class MappingImportView(MappingManageMixin, View):
    """POST a filled mappings file: checked, then saved in the background; the page reloads with the result."""

    def post(self, request):
        from apps.jobs.models import BackgroundJob
        from apps.jobs.runner import submit
        back = safe_next_url(request, 'settings_mappings:overview')
        f = request.FILES.get('file')
        if not f:
            messages.error(request, 'Choose the mappings file (.xlsx) first.')
            return redirect(back)
        if not (f.name or '').lower().endswith('.xlsx'):
            messages.error(request, 'Import the mappings file as .xlsx (export one, fill it in, import it).')
            return redirect(back)
        if BackgroundJob.objects.filter(kind=wbk.KIND_IMPORT, created_by=request.user, status__in=BackgroundJob.ACTIVE).exists():
            messages.info(request, 'An import is already running: wait for it to finish, then import the next file.')
            return redirect(back)
        rel, name = wbk.save_upload(f)
        check_only = bool(request.POST.get('check_only'))
        submit(wbk.KIND_IMPORT, {'path': rel, 'filename': name, 'check_only': check_only, 'user_id': request.user.pk},
               user=request.user, title=f'{"Check" if check_only else "Import"} mappings {name}', link_url=back)
        return redirect(back)
