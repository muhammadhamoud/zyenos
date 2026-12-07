"""Settings > Mappings > Standard mappings: give the working scope the organization's standard hierarchy."""

from django import forms
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import FormView

from apps.core.common.access import user_is_admin
from apps.core.common.forms import StyledFormMixin
from apps.core.common.mixins import BreadcrumbMixin
from apps.properties.core.models import Property
from apps.properties.core.scope import get_scope
from apps.properties.core.selectors import get_accessible_properties
from apps.settings.mappings.services.standardize import apply_standard_mappings, summarize
from apps.settings.mappings.views.common import MappingManageMixin


class StandardMappingForm(StyledFormMixin, forms.Form):
    template = forms.ModelChoiceField(
        queryset=Property.objects.none(), required=False, label='Standard mapping property',
        empty_label='Best-mapped property per mapping type',
        help_text='Its groups, categories and standard codes are copied to properties that have none yet.',
    )
    remember = forms.BooleanField(
        required=False, initial=True, label="Make it the organization's standard (used for new properties)",
    )

    def __init__(self, *args, properties=None, can_remember=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['template'].queryset = properties
        if not can_remember:
            del self.fields['remember']


class StandardMappingView(MappingManageMixin, BreadcrumbMixin, FormView):
    template_name = 'settings/mappings/standard_form.html'
    form_class = StandardMappingForm

    def get_scope_properties(self):
        return list(get_scope(self.request).properties)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['properties'] = get_accessible_properties(self.request.user).order_by('name')
        kwargs['can_remember'] = user_is_admin(self.request.user)
        return kwargs

    def get_initial(self):
        scope = self.get_scope_properties()
        org = scope[0].organization if scope else None
        return {'template': getattr(org, 'mapping_template', None)}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        scope = get_scope(self.request)
        context.update({
            'page_title': 'Standard mappings',
            'page_subtitle': 'Give properties the same groups, categories and standard codes, and map their codes like the others.',
            'scope': scope,
            'breadcrumbs': [('Settings', ''), ('Mappings', reverse('settings_mappings:overview')), ('Standard mappings', '')],
        })
        return context

    PREVIEW_LIMIT = 50   # the preview runs in the request; more properties would take minutes

    def targets(self, template):
        """The scope's properties the standard is given to (not the standard property, only its organization)."""
        return [p for p in self.get_scope_properties()
                if (not template or p.pk != template.pk)
                and (not template or p.organization_id == template.organization_id)]

    def start_apply(self, template, remember) -> tuple[str, str]:
        """Queue the background job for every target property; (message level, message)."""
        targets = self.targets(template)
        if template and remember and user_is_admin(self.request.user):
            org = template.organization
            org.mapping_template = template
            org.save(update_fields=['mapping_template'])
        from apps.jobs.runner import submit
        ids = [p.pk for p in targets]
        job, created = submit(
            'standard_apply',
            {'property_ids': ids, 'template_id': template.pk if template else None, 'user_id': self.request.user.pk},
            user=self.request.user,
            title=f'Standard mappings, {len(ids)} properties' + (f' from {template.code}' if template else ''),
            dedupe_key=f'{self.request.user.pk}:{template.pk if template else "*"}:{len(ids)}:{ids[:1]}:{ids[-1:]}',
            link_url=reverse('settings_mappings:overview'),
        )
        if created:
            return 'success', (f'Standard mappings started for {len(ids)} properties. They run in the '
                               'background; the bell tells you when they are done.')
        return 'info', 'These standard mappings are already running.'

    def preview(self, template) -> dict:
        """What Apply would change (dry run) for the first PREVIEW_LIMIT target properties."""
        targets = self.targets(template)
        rows = []
        for prop in targets[:self.PREVIEW_LIMIT]:
            results = apply_standard_mappings(prop, template=template, user=self.request.user, dry_run=True)
            rows.append({'property': prop, 'results': [r for r in results if r.changed or r.codes_unmatched],
                         'summary': summarize(results)})
        return {'preview': rows, 'preview_more': max(0, len(targets) - self.PREVIEW_LIMIT), 'preview_total': len(targets)}

    def form_valid(self, form):
        template = form.cleaned_data.get('template')
        if self.request.POST.get('action') == 'apply':
            level, message = self.start_apply(template, form.cleaned_data.get('remember'))
            getattr(messages, level)(self.request, message)
            return redirect('settings_mappings:standard')
        return self.render_to_response(self.get_context_data(form=form, template_obj=template, **self.preview(template)))
