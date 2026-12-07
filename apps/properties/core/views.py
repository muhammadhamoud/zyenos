from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.contrib import messages
from django.core.paginator import Paginator
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.template.response import TemplateResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.utils import timezone
from django.views.generic import CreateView, DeleteView, FormView, ListView, TemplateView, UpdateView

from apps.core.common.access import can_manage_mappings, deny_access, get_accessible_properties, user_is_site_owner
from apps.core.common.http import safe_next_url
from apps.core.common.mixins import BreadcrumbMixin
from apps.properties.core.attributes import (
    clean_attribute_value, filter_options, filter_property_ids, opera_resorts_to_set_up, property_profiles,
)
from apps.properties.core.forms import (
    AttributeFilterForm,
    ClusterForm, OrganizationForm, PortfolioForm, PropertyAttributeForm, PropertyForm, PropertyProfileForm, PropertyReportsForm,
    QuickAttributeForm, SetupTemplateForm, SetupUploadForm, can_create_properties, can_manage_organization, organizations_for,
)
from apps.properties.core.models import Cluster, Organization, Portfolio, Property, PropertyAttribute, PropertyAttributeValue
from apps.properties.core.scope import SCOPE_SESSION_KEY, get_scope, set_scope, visible_portfolios
from apps.settings.mappings.services.standardize import onboard_property, summarize


class PropertyBreadcrumbMixin(BreadcrumbMixin):
    """Dashboard > Properties > ... ; `trail` lists the steps after 'Properties'."""

    def trail(self):
        return []

    def get_breadcrumbs(self):
        trail = self.trail()
        return [('Dashboard', reverse('analytics:metrics')), ('Properties', reverse('properties:profile-list') if trail else ''), *trail]


ATTRIBUTES = ('Attributes', reverse_lazy('properties:attribute-list'))
PORTFOLIOS = ('Portfolios', reverse_lazy('properties:portfolio-list'))


class SwitchPropertyView(LoginRequiredMixin, View):
    """
    Set the working scope and return to the page the user came from.
    Accepts `scope` ('property:<id>', 'portfolio:<id>', 'all') or the older `property_id`.
    """

    def post(self, request, *args, **kwargs):
        value = request.POST.get('scope') or f"property:{request.POST.get('property_id', '')}"
        scope = set_scope(request, value)
        if scope:
            messages.success(request, f'Working on {scope.label} ({len(scope.properties)} propert{"y" if len(scope.properties) == 1 else "ies"}).')
        else:
            messages.error(request, 'Unable to switch scope.')

        next_url = safe_next_url(request, 'analytics:metrics')
        parts = urlsplit(next_url)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query.pop('page', None)
        if scope and scope.is_single and scope.properties:
            query['property'] = str(scope.properties[0].pk)
        else:
            query.pop('property', None)
        next_url = urlunsplit(('', '', parts.path, urlencode(query), parts.fragment))
        return redirect(next_url)


class SwitchOptionsView(LoginRequiredMixin, View):
    """Switcher search for long property lists: the matching clusters', properties' and portfolios' buttons (htmx partial)."""

    def get(self, request, *args, **kwargs):
        from apps.core.common.context_processors import SWITCHER_LIMIT, switcher_clusters, switcher_portfolios
        q = (request.GET.get('q') or '').strip()
        accessible = get_accessible_properties(request.user)
        found = accessible.filter(Q(name__icontains=q) | Q(resort__icontains=q) | Q(code__icontains=q)) if q else accessible
        total = found.count()
        shown = list(found.order_by('name')[:SWITCHER_LIMIT])
        scope = get_scope(request)
        current = scope.properties[0] if scope and scope.is_single and scope.properties else None
        clusters = switcher_clusters(request.user, scope, False, q=q) if accessible.count() > 1 else {}
        return render(request, 'partials/nav_items/property_options.html', {
            'switcher_properties': shown, 'switcher_more': total - len(shown), 'client_filter': False,
            'property_scope': scope, 'current_property': current, **clusters,
            **switcher_portfolios(request.user, scope, False, q=q),
        })


class PropertyCreateView(PropertyBreadcrumbMixin, LoginRequiredMixin, CreateView):
    """
    A property starts from Opera: step 1 lists the resorts in config.property_def that are not set up
    yet, step 2 (?resort=XXX) completes the details (organization, cluster, code, type, rooms). Then
    the property page opens to fill its attributes.

    The site owner (superuser) may also create one by hand (?manual=1): every field is typed in,
    nothing comes from Opera (e.g. a hotel before its first extract). Anyone else is refused.
    """

    model = Property
    form_class = PropertyForm
    template_name = 'properties/property_form.html'

    def trail(self):
        return [('New property', '')]

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        if not can_create_properties(request.user):
            return deny_access(request, 'Only the site owner adds properties.')
        self.manual = request.GET.get('manual') == '1'
        if self.manual and not user_is_site_owner(request.user):
            return deny_access(request, 'Only the site owner can create a property by hand; others start from a PMS resort.')
        self.resorts = opera_resorts_to_set_up()
        resort = '' if self.manual else (request.GET.get('resort') or '').strip().upper()
        self.opera = next((r for r in self.resorts if (r.get('resort') or '').upper() == resort), None)
        if resort and not self.opera:
            messages.error(request, f'Resort {resort} is not in the PMS or is already set up.')
            return redirect('properties:property-create')
        if not self.opera and not self.manual and request.method == 'POST':
            return redirect('properties:property-create')
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user, 'opera': self.opera, 'manual': self.manual}

    def get_initial(self):
        return {**super().get_initial(), **picked_from_query(self.request)}

    def get(self, request, *args, **kwargs):
        if not self.opera and not self.manual:  # step 1: choose the Opera resort (or, site owner, by hand)
            self.object = None
            # TemplateResponse (not render): the Angular API reads its context (apps/api/app/property_pages.py)
            return TemplateResponse(request, self.template_name, {
                **self.get_context_data_base(), 'resorts': self.resorts, 'step': 1,
                'can_create_manually': user_is_site_owner(request.user),
            })
        return super().get(request, *args, **kwargs)

    def get_context_data_base(self):
        return {'breadcrumbs': self.get_breadcrumbs()}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(step=2, opera_row=self.opera, manual=self.manual)
        return context

    @transaction.atomic
    def form_valid(self, form):
        self.object = form.save()
        # Codes from the database plus the organization's standard mappings, so nothing is rebuilt by hand.
        _, results = onboard_property(self.object, user=self.request.user, **form.mapping_choice())
        how = ' by hand' if self.manual else ''
        done = summarize(results) if results else 'no mappings yet (started empty)'
        messages.success(self.request, f'{self.object.name} created{how}: {done}. Now fill in its attributes.')
        return redirect(f"{reverse('properties:profile-update', args=[self.object.pk])}?step=3")


class PropertySetupView(PropertyBreadcrumbMixin, LoginRequiredMixin, View):
    """
    Site owner only: generate the locked setup workbook for existing and new properties, and load it
    back (check first, then load) to create and update many properties with their standards at once.
    """

    template_name = 'properties/property_setup.html'

    def trail(self):
        return [('New property', reverse('properties:property-create')), ('Load from Excel', '')]

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not user_is_site_owner(request.user):
            return deny_access(request, 'Only the site owner loads properties from the setup workbook.')
        return super().dispatch(request, *args, **kwargs)

    def page(self, request, gen=None, upload=None, report=None, failure='', checked=False, status=200):
        # TemplateResponse (not render): the Angular API reads its context (apps/api/app/property_pages.py)
        return TemplateResponse(request, self.template_name, {
            'breadcrumbs': self.get_breadcrumbs(), 'gen': gen or SetupTemplateForm(user=request.user),
            'upload': upload or SetupUploadForm(), 'report': report, 'failure': failure, 'checked': checked,
        }, status=status)

    def get(self, request):
        return self.page(request)

    def post(self, request):
        from apps.properties.core import setup_workbook as sw

        action = request.POST.get('action')
        if action == 'generate':
            gen = SetupTemplateForm(request.POST, user=request.user)
            if not gen.is_valid():
                return self.page(request, gen=gen)
            c = gen.cleaned_data
            data = sw.build_workbook(
                properties=list(c['properties']), new_count=c['new_count'] or 0, organization=c.get('organization'),
                source=c['mapping_source'], template=c.get('mapping_from'), domain_keys=c['domains'], user=request.user)
            stamp = timezone.localtime().strftime('%Y%m%d_%H%M')
            resp = HttpResponse(data, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            resp['Content-Disposition'] = f'attachment; filename="property_setup_{stamp}.xlsx"'
            return resp
        if action in ('check', 'load'):
            upload = SetupUploadForm(request.POST, request.FILES)
            if not upload.is_valid():
                return self.page(request, upload=upload)
            try:
                report = sw.load_workbook_file(upload.cleaned_data['file'], request.user, check_only=action == 'check',
                                               fill_gaps=upload.cleaned_data['fill_gaps'])
            except sw.SetupError as exc:
                return self.page(request, upload=upload, failure=str(exc))
            if report.saved:
                messages.success(request, f'Setup loaded: {report.created} created, {report.updated} updated, '
                                          f'{report.unchanged} unchanged.')
            return self.page(request, upload=SetupUploadForm() if report.saved else upload, report=report,
                             checked=action == 'check')
        return redirect('properties:property-setup')


def picked_from_query(request) -> dict:
    """?organization=&cluster= set after "Add organization" / "Add cluster" sends the user back."""
    return {k: request.GET[k] for k in ('organization', 'cluster') if request.GET.get(k, '').isdigit()}


class PropertyUpdateRedirectView(LoginRequiredMixin, View):
    """Details now live on the property page."""

    def get(self, request, pk):
        return redirect('properties:profile-update', pk=pk)


class PortfolioListView(PropertyBreadcrumbMixin, LoginRequiredMixin, ListView):
    def trail(self):
        return [('Portfolios', '')]

    template_name = 'properties/portfolio_list.html'
    context_object_name = 'portfolios'
    paginate_by = 30

    def get_queryset(self):
        accessible = get_accessible_properties(self.request.user)
        portfolios = visible_portfolios(self.request.user)
        self.q = (self.request.GET.get('q') or '').strip()
        if self.q:  # portfolio name or description, owner, or a property in it
            in_portfolio = accessible.filter(Q(name__icontains=self.q) | Q(resort__icontains=self.q))
            portfolios = portfolios.filter(
                Q(name__icontains=self.q) | Q(description__icontains=self.q)
                | Q(owner__first_name__icontains=self.q) | Q(owner__last_name__icontains=self.q)
                | Q(owner__email__istartswith=self.q) | Q(properties__in=in_portfolio)
            ).distinct()
        self.mine = self.request.GET.get('mine') == '1'
        if self.mine:
            portfolios = portfolios.filter(owner=self.request.user)
        return portfolios.prefetch_related(
            Prefetch('properties', queryset=accessible.order_by('name'), to_attr='visible_properties')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(q=self.q, mine=self.mine, total=context['paginator'].count)
        return context


class PortfolioOwnerMixin(LoginRequiredMixin):
    """Edit and delete are for the portfolio's owner (or a superuser)."""

    def get_queryset(self):
        qs = Portfolio.objects.all()
        return qs if self.request.user.is_superuser else qs.filter(owner=self.request.user)


class PortfolioFormMixin:
    form_class = PortfolioForm
    template_name = 'properties/portfolio_form.html'
    success_url = reverse_lazy('properties:portfolio-list')

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user}

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'Portfolio "{self.object.name}" saved.')
        return response


class PortfolioCreateView(PropertyBreadcrumbMixin, LoginRequiredMixin, PortfolioFormMixin, CreateView):
    def trail(self):
        return [PORTFOLIOS, ('New portfolio', '')]

    model = Portfolio


class PortfolioUpdateView(PropertyBreadcrumbMixin, PortfolioOwnerMixin, PortfolioFormMixin, UpdateView):
    def trail(self):
        return [PORTFOLIOS, (self.object.name, '')]

    model = Portfolio


class PortfolioDeleteView(PropertyBreadcrumbMixin, PortfolioOwnerMixin, DeleteView):
    def trail(self):
        return [PORTFOLIOS, (self.object.name, ''), ('Delete', '')]

    model = Portfolio
    template_name = 'properties/portfolio_confirm_delete.html'
    success_url = reverse_lazy('properties:portfolio-list')

    def form_valid(self, form):
        request_scope = self.request.session.get(SCOPE_SESSION_KEY) or {}
        if request_scope.get('kind') == 'portfolio' and request_scope.get('id') == self.get_object().id:
            self.request.session.pop(SCOPE_SESSION_KEY, None)
        messages.success(self.request, 'Portfolio deleted.')
        return super().form_valid(form)


# ---------------------------------------------------------------- property attributes / profiles
class SettingsManageMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Owners and Admins maintain properties, attribute definitions and values; others only view."""

    def test_func(self):
        return can_manage_mappings(self.request.user)


class PropertyAttributeQuerysetMixin:
    def get_queryset(self):
        org_ids = get_accessible_properties(self.request.user).values('organization_id')
        return PropertyAttribute.objects.filter(organization_id__in=org_ids).select_related('organization')


class PropertyAttributeListView(PropertyBreadcrumbMixin, LoginRequiredMixin, PropertyAttributeQuerysetMixin, ListView):
    def trail(self):
        return [ATTRIBUTES[:1] + ('',)]

    template_name = 'properties/attribute_list.html'
    context_object_name = 'attributes'

    def get_queryset(self):
        base = super().get_queryset()
        self.total = base.count()
        orgs = Organization.objects.filter(id__in=base.values('organization_id')).order_by('name')
        self.filter_form = AttributeFilterForm(self.request.GET or None, organizations=orgs)
        return self.filter_form.apply(base).annotate(value_count=Count('values')).order_by('organization__name', 'sort_order', 'label')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        n = len(context['attributes'])
        context.update(
            filter_form=self.filter_form, total=self.total,
            meta=f'{n} of {self.total} attributes' if n != self.total else f'{n} attribute{"s" if n != 1 else ""}',
            create_url=reverse('properties:attribute-create') if can_manage_mappings(self.request.user) else '',
        )
        return context


class PropertyAttributeFormMixin(PropertyAttributeQuerysetMixin):
    form_class = PropertyAttributeForm
    template_name = 'properties/attribute_form.html'
    success_url = reverse_lazy('properties:attribute-list')

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user}

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'Attribute "{self.object.label}" saved (key: {self.object.key}).')
        return response


class PropertyAttributeCreateView(PropertyBreadcrumbMixin, SettingsManageMixin, PropertyAttributeFormMixin, CreateView):
    def trail(self):
        return [ATTRIBUTES, ('New attribute', '')]

    model = PropertyAttribute


class PropertyAttributeUpdateView(PropertyBreadcrumbMixin, SettingsManageMixin, PropertyAttributeFormMixin, UpdateView):
    def trail(self):
        return [ATTRIBUTES, (self.object.label, '')]

    model = PropertyAttribute


class PropertyAttributeDeleteView(PropertyBreadcrumbMixin, SettingsManageMixin, PropertyAttributeQuerysetMixin, DeleteView):
    def trail(self):
        return [ATTRIBUTES, (self.object.label, ''), ('Delete', '')]

    model = PropertyAttribute
    template_name = 'properties/attribute_confirm_delete.html'
    success_url = reverse_lazy('properties:attribute-list')

    def form_valid(self, form):
        messages.success(self.request, f'Attribute "{self.object.label}" and its values deleted.')
        return super().form_valid(form)


class PropertyAttributeBulkDeleteView(SettingsManageMixin, PropertyAttributeQuerysetMixin, View):
    """POST ids: delete the ticked attributes and their values at once (only attributes the user may manage),
    then back to the list with its search and filters."""

    def delete_ids(self, ids) -> tuple[str, str]:
        """Delete these attributes (those the user may manage) and their values; (message level, message)."""
        qs = self.get_queryset().filter(pk__in=ids)
        found = list(qs.values_list('label', flat=True))
        if not found:
            return 'info', 'Tick the attributes to delete first.'
        values = PropertyAttributeValue.objects.filter(attribute__in=qs).count()
        with transaction.atomic():
            qs.delete()
        names = ', '.join(sorted(set(found))[:5]) + ('…' if len(set(found)) > 5 else '')
        return 'success', (f'{len(found)} attribute{"s" if len(found) != 1 else ""} ({names}) and '
                           f'{values:,} value{"s" if values != 1 else ""} deleted.')

    def post(self, request):
        level, message = self.delete_ids([int(i) for i in request.POST.getlist('ids') if str(i).isdigit()])
        getattr(messages, level)(request, message)
        return redirect(safe_next_url(request, 'properties:attribute-list'))


class PropertyProfileListView(PropertyBreadcrumbMixin, LoginRequiredMixin, TemplateView):
    """Properties in the working scope with their attributes; filter by any filterable attribute."""

    def trail(self):
        return []

    template_name = 'properties/profile_list.html'
    paginate_by = 100

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        scope = get_scope(self.request)
        is_owner = user_is_site_owner(self.request.user)
        show_inactive = is_owner and self.request.GET.get('status') == 'inactive'
        inactive = Property.objects.filter(is_active=False).select_related('organization', 'cluster').order_by('name') if is_owner else Property.objects.none()
        properties = list(inactive) if show_inactive else scope.properties
        all_ids = [p.id for p in properties]
        attributes = list(PropertyAttribute.objects.filter(
            organization_id__in={p.organization_id for p in properties}, is_active=True,
        ).order_by('sort_order', 'label'))

        columns, seen = [], set()  # one column per key, even if several organizations define it
        for attribute in attributes:
            if attribute.key not in seen:
                seen.add(attribute.key)
                columns.append(attribute)
        filterable = [a for a in columns if a.is_filterable]
        options = filter_options(filterable, all_ids)
        keys = {a.key for a in filterable}
        active_filters = {k[2:]: v for k, v in self.request.GET.items() if k.startswith('f_') and v and k[2:] in keys}

        matching = set(filter_property_ids(all_ids, active_filters))
        q = (self.request.GET.get('q') or '').strip().lower()
        matched = [p for p in properties if p.id in matching and (not q or q in f'{p.name} {p.code} {p.resort}'.lower())]
        # One page at a time: 1,000 properties with every attribute is several MB of HTML.
        paginator = Paginator(matched, self.paginate_by)
        page_obj = paginator.get_page(self.request.GET.get('page'))
        shown = list(page_obj.object_list)
        profiles = property_profiles([p.id for p in shown])
        by_org_key = {(a.organization_id, a.key): a for a in attributes}
        context.update({
            'scope': scope,
            'columns': columns,
            'rows': [
                {'property': p, 'cells': [
                    profile_cell(p, by_org_key.get((p.organization_id, c.key)),
                                 profiles.get(p.id, {}).get('attributes', {}).get(c.key))
                    for c in columns
                ]}
                for p in shown
            ],
            'filters': [{'attribute': a, 'options': options[a.key], 'selected': active_filters.get(a.key, '')} for a in filterable],
            'matched': len(matched),
            'show_inactive': show_inactive,
            'inactive_count': inactive.count() if is_owner else 0,
            'page_obj': page_obj, 'paginator': paginator, 'is_paginated': paginator.num_pages > 1,
            'q': self.request.GET.get('q', ''),
            'filtered': bool(active_filters or q),
            'can_manage': can_manage_mappings(self.request.user),
        })
        return context


def profile_cell(property_obj, attribute, value, error=''):
    """What properties/partials/profile_cell.html needs for one property and one attribute column."""
    value = None if value in (None, '') else str(value)
    display = {'true': 'Yes', 'false': 'No'}.get(value, value) if value else ''
    return {'property_id': property_obj.id, 'attribute': attribute, 'value': value, 'display': display, 'error': error}


class PropertyReactivateView(LoginRequiredMixin, View):
    """POST: the site owner switches a deactivated property back on."""

    def post(self, request, pk):
        if not user_is_site_owner(request.user):
            return deny_access(request, 'Only the site owner activates or deactivates properties.')
        prop = get_object_or_404(Property, pk=pk)
        if not prop.is_active:
            prop.is_active = True
            prop.save(update_fields=['is_active', 'updated_at'])
            messages.success(request, f'{prop.name} is active again.')
        return redirect(safe_next_url(request, 'properties:profile-list'))


class PropertyProfileCellView(SettingsManageMixin, View):
    """Save one attribute value of one property from the profiles table; returns the updated cell."""

    def post(self, request, pk, attribute_id):
        property_obj = get_object_or_404(get_accessible_properties(request.user), pk=pk)
        attribute = get_object_or_404(PropertyAttribute, pk=attribute_id, organization_id=property_obj.organization_id, is_active=True)
        raw = request.POST.get('value', '')
        error = ''
        try:
            value = clean_attribute_value(attribute, raw)
        except ValidationError as exc:
            error = ' '.join(exc.messages)
        else:
            if value is None:
                PropertyAttributeValue.objects.filter(property=property_obj, attribute=attribute).delete()
            else:
                PropertyAttributeValue.objects.update_or_create(
                    property=property_obj, attribute=attribute, defaults={'value': value, 'updated_by': request.user},
                )
        effective = property_profiles([property_obj.id]).get(property_obj.id, {}).get('attributes', {}).get(attribute.key)
        cell = profile_cell(property_obj, attribute, raw if error else effective, error)
        return render(request, 'properties/partials/profile_cell.html', {'cell': cell, 'can_manage': True})


class PropertyProfileUpdateView(PropertyBreadcrumbMixin, LoginRequiredMixin, FormView):
    """
    One page per property: details (organization, cluster, name, rooms, ...), attribute values and the
    read-only Opera property_def. Everyone with access to the property views it; Owners and Admins edit.
    """

    def trail(self):
        return [(self.property_obj.name, '')]

    template_name = 'properties/profile_form.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            # The site owner also opens deactivated properties (to reactivate them); others only active ones.
            base = Property.objects.all() if user_is_site_owner(request.user) else get_accessible_properties(request.user)
            self.property_obj = get_object_or_404(base.select_related('organization', 'cluster'), pk=kwargs['pk'])
            self.can_edit = can_manage_mappings(request.user)
            if request.method == 'POST' and not self.can_edit:
                return deny_access(request, 'You can view this property, but only an Owner or Admin can change it.')
        return super().dispatch(request, *args, **kwargs)

    def get_opera(self):
        if not hasattr(self, '_opera'):
            self._opera = property_profiles([self.property_obj.id]).get(self.property_obj.id, {}).get('opera') or {}
        return self._opera

    def get_form(self, form_class=None):
        attributes = PropertyAttribute.objects.filter(organization_id=self.property_obj.organization_id, is_active=True)
        return PropertyProfileForm(
            **self.get_form_kwargs(), property_obj=self.property_obj, attributes=attributes, opera=self.get_opera(),
        )

    def get_details_form(self):
        posted = self.request.method == 'POST' and 'add_attribute' not in self.request.POST
        return PropertyForm(
            self.request.POST if posted else None, instance=self.property_obj, user=self.request.user,
            opera=self.get_opera(), prefix='details', initial=picked_from_query(self.request),
        )

    def get_reports_form(self):
        """Report subscriptions: only the site team changes them."""
        if not user_is_site_owner(self.request.user):
            return None
        posted = self.request.method == 'POST' and 'add_attribute' not in self.request.POST
        return PropertyReportsForm(self.request.POST if posted else None, property_obj=self.property_obj)

    def get_attribute_form(self):
        data = self.request.POST if self.request.method == 'POST' and 'add_attribute' in self.request.POST else None
        return QuickAttributeForm(data, organization=self.property_obj.organization)

    def post(self, request, *args, **kwargs):
        if 'add_attribute' not in request.POST:
            form, details, reports = self.get_form(), self.get_details_form(), self.get_reports_form()
            if form.is_valid() and details.is_valid() and (reports is None or reports.is_valid()):
                return self.forms_valid(form, details, reports)
            return self.render_to_response(self.get_context_data(form=form, details_form=details, reports_form=reports))
        attribute_form = self.get_attribute_form()
        if not attribute_form.is_valid():
            return self.render_to_response(self.get_context_data(attribute_form=attribute_form))
        attribute = attribute_form.save()
        messages.success(request, f'Attribute "{attribute.label}" added for {self.property_obj.organization.name}. Set its value below.')
        return redirect(f"{request.path}?{urlencode({'next': request.POST.get('next', ''), 'edit': attribute.id})}")

    @transaction.atomic
    def forms_valid(self, form, details, reports=None):
        form.save(user=self.request.user)  # values first, so a move to another organization carries them
        prop = details.save()
        if reports is not None:
            reports.save()
        text = f'{prop.name} saved.'
        moved = getattr(details, 'moved', None)
        if moved:
            text += (f' Moved to {prop.organization.name}: {moved["attributes_copied"]} attribute(s) copied to it, '
                     f'removed from {moved["portfolios_left"]} portfolio(s) of the old organization.')
        messages.success(self.request, text)
        return redirect(safe_next_url(self.request, 'properties:profile-list', use_referer=False))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault('attribute_form', self.get_attribute_form())
        context.setdefault('details_form', self.get_details_form())
        context.setdefault('reports_form', self.get_reports_form())
        today = timezone.localdate()
        context['report_subscriptions'] = [
            {'sub': s, 'current': (not s.starts_on or s.starts_on <= today) and (not s.ends_on or s.ends_on >= today)}
            for s in self.property_obj.report_group_subscriptions.filter(is_active=True, report_group__is_active=True)
            .select_related('report_group').annotate(n=Count('report_group__reports', filter=Q(report_group__reports__is_active=True)))
            .order_by('report_group__sort_order', 'report_group__name')
        ]
        context['can_edit'] = self.can_edit
        context['step'] = self.request.GET.get('step')
        context['open_attribute'] = f"attr_{self.request.GET.get('edit')}"
        context['property'] = self.property_obj
        context['opera'] = sorted((k, v) for k, v in self.get_opera().items() if v not in (None, ''))
        return context


# ---------------------------------------------------------------- organizations and clusters
ORGANIZATIONS = ('Organizations', reverse_lazy('properties:organization-list'))


def visible_organizations(user):
    """Site team: all. Others: organizations they hold whole or have a property in."""
    if user_is_site_owner(user):
        return Organization.objects.all()
    return Organization.objects.filter(
        Q(id__in=get_accessible_properties(user).values('organization_id'))
        | Q(user_access__user=user, user_access__is_active=True)
    ).distinct()


def with_params(url: str, **params) -> str:
    """Add query parameters to a (local) URL, replacing ones with the same name."""
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.update({k: str(v) for k, v in params.items()})
    return urlunsplit(('', '', parts.path, urlencode(query), parts.fragment))


class OrganizationListView(PropertyBreadcrumbMixin, LoginRequiredMixin, TemplateView):
    template_name = 'properties/organization_list.html'

    def trail(self):
        return [('Organizations', '')]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        manageable = set(organizations_for(user).values_list('id', flat=True))
        context['organizations'] = [
            {'org': o, 'can_edit': o.id in manageable}
            for o in visible_organizations(user).annotate(
                n_properties=Count('properties', filter=Q(properties__is_active=True), distinct=True),
                n_clusters=Count('clusters', filter=Q(clusters__is_active=True), distinct=True),
            ).order_by('name')
        ]
        context['can_add'] = user_is_site_owner(user)
        return context


class OrganizationDetailView(PropertyBreadcrumbMixin, LoginRequiredMixin, TemplateView):
    """One organization: details (owner, signatory, contacts), clusters, properties and who manages it."""

    template_name = 'properties/organization_detail.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            self.organization = get_object_or_404(visible_organizations(request.user), pk=kwargs['pk'])
        return super().dispatch(request, *args, **kwargs)

    def trail(self):
        return [ORGANIZATIONS, (self.organization.name, '')]

    def get_context_data(self, **kwargs):
        from apps.usermanagement.users.selectors import get_manageable_users
        context = super().get_context_data(**kwargs)
        org, user = self.organization, self.request.user
        properties = org.properties.select_related('cluster').order_by('name')
        if not user_is_site_owner(user):
            properties = properties.filter(id__in=get_accessible_properties(user).values('id'))
        people = get_user_model().objects.filter(
            organization_assignments__organization=org, organization_assignments__is_active=True,
        ).prefetch_related('groups').distinct().order_by('email')
        if not user_is_site_owner(user):
            people = people.filter(Q(id__in=get_manageable_users(user).values('id')) | Q(id=user.id))
        context.update(
            organization=org,
            clusters=org.clusters.annotate(n=Count('properties', filter=Q(properties__is_active=True))).order_by('name'),
            properties=properties,
            people=[{'user': u, 'manages': any(g.name in ('Owner', 'Admin') for g in u.groups.all())} for u in people],
            can_edit=can_manage_organization(user, org),
            can_add_users=can_manage_mappings(user),
        )
        return context


class OrganizationFormMixin(PropertyBreadcrumbMixin, LoginRequiredMixin):
    model = Organization
    form_class = OrganizationForm
    template_name = 'properties/entity_form.html'

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user}

    def get_success_url(self):
        if self.request.POST.get('next') or self.request.GET.get('next'):
            # back to the form that asked for it, with the new organization chosen
            return with_params(safe_next_url(self.request, 'properties:organization-list', use_referer=False), organization=self.object.pk)
        return reverse('properties:organization-detail', args=[self.object.pk])


class OrganizationCreateView(OrganizationFormMixin, CreateView):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not user_is_site_owner(request.user):
            return deny_access(request, 'Only the site team adds organizations.')
        return super().dispatch(request, *args, **kwargs)

    def trail(self):
        return [ORGANIZATIONS, ('Add organization', '')]

    def form_valid(self, form):
        back = ' It is chosen below; Save to keep it.' if self.request.GET.get('next') else ''
        messages.success(self.request, f'Organization {form.instance.name} added.{back}')
        return super().form_valid(form)


class OrganizationUpdateView(OrganizationFormMixin, UpdateView):
    def get_object(self, queryset=None):
        org = get_object_or_404(Organization, pk=self.kwargs['pk'])
        if not can_manage_organization(self.request.user, org):
            raise PermissionDenied('Only the site team or an Owner/Admin of this organization can change it.')
        return org

    def trail(self):
        return [ORGANIZATIONS, (self.object.name, reverse('properties:organization-detail', args=[self.object.pk])), ('Edit', '')]

    def form_valid(self, form):
        messages.success(self.request, f'{form.instance.name} saved.')
        return super().form_valid(form)


class ClusterFormMixin(PropertyBreadcrumbMixin, LoginRequiredMixin):
    model = Cluster
    form_class = ClusterForm
    template_name = 'properties/entity_form.html'

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user}

    def get_success_url(self):
        if self.request.POST.get('next') or self.request.GET.get('next'):
            return with_params(safe_next_url(self.request, 'properties:organization-list', use_referer=False),
                               organization=self.object.organization_id, cluster=self.object.pk)
        return reverse('properties:organization-detail', args=[self.object.organization_id])


class ClusterCreateView(ClusterFormMixin, CreateView):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not organizations_for(request.user).exists():
            return deny_access(request, 'Only the site team or an Owner/Admin of a whole organization adds clusters.')
        return super().dispatch(request, *args, **kwargs)

    def get_initial(self):
        return {**super().get_initial(), **picked_from_query(self.request)}

    def trail(self):
        return [ORGANIZATIONS, ('Add cluster', '')]

    def form_valid(self, form):
        back = ' It is chosen below; Save to keep it.' if self.request.GET.get('next') else ''
        messages.success(self.request, f'Cluster {form.instance.name} added to {form.instance.organization.name}.{back}')
        return super().form_valid(form)


class ClusterUpdateView(ClusterFormMixin, UpdateView):
    def get_object(self, queryset=None):
        cluster = get_object_or_404(Cluster.objects.select_related('organization'), pk=self.kwargs['pk'])
        if not can_manage_organization(self.request.user, cluster.organization):
            raise PermissionDenied('Only the site team or an Owner/Admin of this organization can change its clusters.')
        return cluster

    def trail(self):
        org = self.object.organization
        return [ORGANIZATIONS, (org.name, reverse('properties:organization-detail', args=[org.pk])), (self.object.name, '')]

    def form_valid(self, form):
        messages.success(self.request, f'Cluster {form.instance.name} saved.')
        return super().form_valid(form)
