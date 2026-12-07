import hashlib
from collections import defaultdict
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.core.paginator import InvalidPage

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, IntegerField, Q, Value
from django.db.models.deletion import ProtectedError
from django.db.models.functions import Coalesce
from django.db import transaction
from django.utils import timezone
from django.http import (
    Http404,
    HttpResponseBadRequest,
    JsonResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView

from apps.core.common.access import (
    deny_access,
    can_manage_mappings,
    can_view_mappings,
    filter_queryset_for_user,
)
from apps.core.common.mixins import AuditFormMixin, BreadcrumbMixin
from apps.properties.core.selectors import get_accessible_properties
from apps.settings.mappings.forms.common import GroupFilterForm, MappingFilterForm, option_label, source_choice_ordering
from apps.settings.mappings.templatetags.mapping_extras import choice_label
from apps.settings.mappings.selectors.common import mapping_overview_metrics
from apps.settings.mappings.services import get_mapping_domain
from apps.settings.mappings.views.exporting import CsvExportMixin
from apps.settings.mappings.services.registry import MAPPING_DOMAIN_REGISTRY
from apps.settings.mappings.services.opera_sync import syncable_domains
from apps.properties.core.scope import LARGE_SCOPE, get_scope
from apps.core.common.http import parse_int, parse_int_list, safe_next_url


class MappingAccessMixin(LoginRequiredMixin):
    login_url = 'login'
    redirect_field_name = 'next'

    def dispatch(self, request, *args, **kwargs):
        if not can_view_mappings(request.user):
            return deny_access(request, 'You do not have access to mappings.')

        return super().dispatch(request, *args, **kwargs)


class MappingManageMixin(MappingAccessMixin):
    
    def dispatch(self, request, *args, **kwargs):
        if not can_manage_mappings(request.user):
            return deny_access(request, 'You can view mappings, but only an Owner or Admin can change them.')

        return super().dispatch(request, *args, **kwargs)


class MappingOverviewView(MappingAccessMixin, BreadcrumbMixin, TemplateView):
    template_name = 'settings/mappings/overview.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        scope = get_scope(self.request)
        context.update(mapping_overview_metrics(self.request.user, scope.property_ids))
        context['scope'] = scope
        context['has_multiple_properties'] = len(context.get('available_properties') or get_accessible_properties(self.request.user)) > 1
        context['can_sync'] = can_manage_mappings(self.request.user)
        from apps.settings.mappings.services import guides
        context['guides'] = {'exchange': guides.EXCHANGE_GUIDE, 'copy': guides.COPY_GUIDE}   # the (?) on the two other cards
        from django.db.models import Count as models_count, Max
        from apps.planning.exchange.services import currency_usage, tables_for_scope
        rate_tables = tables_for_scope(self.request.user, scope)
        context['exchange'] = {**rate_tables.aggregate(count=models_count('id'), latest=Max('as_of')),
                               'currencies': len(currency_usage(scope.properties)) if scope else 0}
        context['breadcrumbs'] = [
            ('Dashboard', reverse('analytics:metrics')),
            ('Settings', ''),
            ('Mappings', ''),
        ]
        return context


class MappingAuditView(MappingAccessMixin, BreadcrumbMixin, TemplateView):
    """Mapping coverage per property and domain for the working scope (opened from the overview)."""

    template_name = 'settings/mappings/audit.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        scope = get_scope(self.request)
        metrics = mapping_overview_metrics(self.request.user, scope.property_ids)
        coverage = metrics['coverage_by_property']
        domains = metrics['domains']
        list_urls = {d['key']: reverse(d['list_url_name'], kwargs={'domain': d['slug']}) for d in domains}

        rows = []
        for prop in scope.properties:
            cells, total, unmapped = [], 0, 0
            for d in domains:
                cell = coverage.get(prop.id, {}).get(d['key'])
                if cell and cell['total']:
                    total += cell['total']
                    unmapped += cell['unmapped']
                    cell = {**cell, 'url': f"{list_urls[d['key']]}?property={prop.id}&unmapped=on"}
                cells.append(cell)
            pct = round(100 * (total - unmapped) / total) if total else None
            rows.append({'property': prop, 'cells': cells, 'total': total, 'unmapped': unmapped, 'pct': pct})

        context.update(
            scope=scope,
            domains=domains,
            rows=rows,
            total_codes=metrics['total_mapped'] + metrics['total_unmapped'],
            total_unmapped=metrics['total_unmapped'],
            breadcrumbs=[
                ('Dashboard', reverse('analytics:metrics')),
                ('Mappings', reverse('settings_mappings:overview')),
                ('Audit', ''),
            ],
        )
        return context


class OperaSyncView(MappingManageMixin, View):
    """POST: queue a background job that pulls new source codes from Opera for every property in the
    working scope and maps them (apps/jobs/tasks.py opera_sync). The page returns at once; progress shows
    on the Mappings page and the bell says when it is done."""

    def post(self, request, *args, **kwargs):
        from apps.settings.mappings.services.opera_sync import start_sync
        domain_key = request.POST.get('domain') or None
        if domain_key and domain_key not in syncable_domains():
            return HttpResponseBadRequest('Unknown domain.')
        level, message = start_sync(request.user, get_scope(request), domain_key)
        getattr(messages, level)(request, message)
        return redirect(safe_next_url(request, 'settings_mappings:overview'))


class DomainViewMixin:
    domain_key_url_kwarg = 'domain'
    persistent_query_keys = ('q', 'property', 'is_active', 'review_required', 'unmapped')

    def get_domain(self):
        domain_key = self.kwargs[self.domain_key_url_kwarg]
        try:
            return get_mapping_domain(domain_key)
        except KeyError as exc:
            raise Http404('Mapping domain not found.') from exc

    allow_missing_model = False

    def dispatch(self, request, *args, **kwargs):
        # A level the domain does not have (e.g. rate-code groups) is a 404, not a crash.
        model_key = getattr(self, 'model_key', None)
        if model_key and not self.allow_missing_model and self.get_domain().get(model_key) is None:
            raise Http404('This mapping domain has no such level.')
        return super().dispatch(request, *args, **kwargs)

    def get_standard_code_model(self):
        """Model a source code maps to: the domain's standard code, or (rate codes) a market segment."""
        config = self.get_domain()
        if config.get('mapping_model') is not None:
            return config['mapping_model']
        detail_model = config.get('detail_model')
        if detail_model is not None:
            return detail_model._meta.get_field('mapping').related_model
        return None

    def get_persistent_querydict(self):
        querydict = self.request.GET.copy()
        filtered = querydict.__class__(mutable=True)

        for key in self.persistent_query_keys:
            value = querydict.get(key)
            if value not in (None, ''):
                filtered[key] = value

        return filtered

    def get_persistent_querystring(self):
        return self.get_persistent_querydict().urlencode()

    def with_persistent_query(self, url):
        query = self.get_persistent_querystring()
        if not query:
            return url
        separator = '&' if '?' in url else '?'
        return f'{url}{separator}{query}'

    def get_success_url_with_filters(self, url_name, **kwargs):
        url = reverse(url_name, kwargs=kwargs)
        return self.with_persistent_query(url)

    # def get_root_list_url(self):
    #     config = self.get_domain()
    #     if config.get('has_details') and config.get('detail_model'):
    #         return reverse('settings_mappings:detail-list', kwargs={'domain': self.kwargs['domain']})
    #     return reverse('settings_mappings:domain-list', kwargs={'domain': self.kwargs['domain']})

    def get_root_list_url(self):
        config = self.get_domain()

        if config.get('has_details') and config.get('detail_model'):
            return reverse('settings_mappings:detail-list', kwargs={'domain': self.kwargs['domain']})

        if config.get('has_mapping', True) and config.get('mapping_model'):
            return reverse('settings_mappings:domain-list', kwargs={'domain': self.kwargs['domain']})

        raise Http404('This mapping domain has no list view configured.')
    

    def get_root_list_url_with_filters(self):
        return self.with_persistent_query(self.get_root_list_url())

    def get_model_class(self):
        config = self.get_domain()
        model = config.get(self.model_key)
        if model is None:
            raise Http404(f'{self.model_key} is not configured for this mapping domain.')
        return model

    def get_model_field_names(self, model):
        return {field.name for field in model._meta.get_fields()}

    def model_has_field(self, model, field_name):
        return field_name in self.get_model_field_names(model)

    def get_base_queryset(self):
        model = self.get_model_class()
        return filter_queryset_for_user(model.objects.all(), self.request.user)

    def get_queryset(self):
        return self.get_base_queryset()

    # def get_select_related_fields_for_model(self, model):
    #     field_names = self.get_model_field_names(model)
    #     select_related_fields = ['property']

    #     if 'group' in field_names:
    #         select_related_fields.append('group')

    #     if 'category' in field_names:
    #         select_related_fields.append('category')
    #         try:
    #             category_model = model._meta.get_field('category').related_model
    #             if self.model_has_field(category_model, 'group'):
    #                 select_related_fields.append('category__group')
    #         except Exception:
    #             pass

    #     if 'mapping' in field_names:
    #         select_related_fields.append('mapping')
    #         try:
    #             mapping_model = model._meta.get_field('mapping').related_model
    #             mapping_field_names = self.get_model_field_names(mapping_model)

    #             if 'category' in mapping_field_names:
    #                 select_related_fields.append('mapping__category')
    #                 try:
    #                     category_model = mapping_model._meta.get_field('category').related_model
    #                     if self.model_has_field(category_model, 'group'):
    #                         select_related_fields.append('mapping__category__group')
    #                 except Exception:
    #                     pass
    #             elif 'group' in mapping_field_names:
    #                 select_related_fields.append('mapping__group')
    #         except Exception:
    #             pass

    #     if 'source_system' in field_names:
    #         select_related_fields.append('source_system')

    #     return select_related_fields

    def get_select_related_fields_for_model(self, model):
        field_names = self.get_model_field_names(model)
        select_related_fields = ['property']

        if 'group' in field_names:
            select_related_fields.append('group')

        if 'category' in field_names:
            select_related_fields.append('category')
            try:
                category_model = model._meta.get_field('category').related_model
                category_field_names = self.get_model_field_names(category_model)

                if 'group' in category_field_names:
                    select_related_fields.append('category__group')
                elif 'mapping' in category_field_names:
                    select_related_fields.extend([
                        'category__mapping',
                        'category__mapping__category',
                        'category__mapping__category__group',
                    ])
            except Exception:
                pass

        if 'mapping' in field_names:
            select_related_fields.append('mapping')
            try:
                mapping_model = model._meta.get_field('mapping').related_model
                mapping_field_names = self.get_model_field_names(mapping_model)

                if 'category' in mapping_field_names:
                    select_related_fields.append('mapping__category')
                    try:
                        category_model = mapping_model._meta.get_field('category').related_model
                        category_field_names = self.get_model_field_names(category_model)

                        if 'group' in category_field_names:
                            select_related_fields.append('mapping__category__group')
                        elif 'mapping' in category_field_names:
                            select_related_fields.extend([
                                'mapping__category__mapping',
                                'mapping__category__mapping__category',
                                'mapping__category__mapping__category__group',
                            ])
                    except Exception:
                        pass
                elif 'group' in mapping_field_names:
                    select_related_fields.append('mapping__group')
            except Exception:
                pass

        if 'source_system' in field_names:
            select_related_fields.append('source_system')

        if 'origin' in field_names:
            select_related_fields.append('origin')

        return select_related_fields

    def get_enriched_queryset(self):
        model = self.get_model_class()
        return self.get_base_queryset().select_related(*self.get_select_related_fields_for_model(model))

    SEARCH_TEXT_FIELDS = ('code', 'name', 'description')
    SEARCH_LINKS = ('group', 'category', 'mapping')
    SEARCH_ID_LIST_MAX = 5000

    def get_search_query(self, model, q, depth=0):
        """
        Rows whose own code / name / description contains `q`, or whose group, category or mapping
        (followed up to four links) does. Each linked level is a separate `<link>_id IN (subquery)`, not
        a join, so PostgreSQL filters the big detail tables by index or one scan instead of joining
        millions of rows (a search over 5 million rate codes went from 90 s to well under a second).
        """
        field_names = self.get_model_field_names(model)
        search_q = Q()
        for name in self.SEARCH_TEXT_FIELDS:
            if name in field_names:
                search_q |= Q(**{f'{name}__icontains': q})
        if depth >= 4:
            return search_q
        for link in self.SEARCH_LINKS:
            if link not in field_names:
                continue
            field = model._meta.get_field(link)
            if not (getattr(field, 'many_to_one', False) and field.related_model is not None):
                continue
            related = field.related_model
            inner = self.get_search_query(related, q, depth + 1)
            if inner:
                # Usually only a few parents match: pass their ids as a list, which the link's index
                # (and the trigram indexes of scripts/performance.sql) can combine; a subquery inside
                # an OR would force a scan of the whole table.
                ids = list(related.objects.filter(inner).values_list('pk', flat=True)[:self.SEARCH_ID_LIST_MAX + 1])
                if len(ids) > self.SEARCH_ID_LIST_MAX:
                    search_q |= Q(**{f'{field.attname}__in': related.objects.filter(inner).values('pk')})
                elif ids:
                    search_q |= Q(**{f'{field.attname}__in': ids})
        return search_q

    def get_ordering_for_model(self, model):
        field_names = self.get_model_field_names(model)
        ordering = ['property__name']

        if 'group' in field_names:
            ordering.extend(['sort_order', 'name'])
            return ordering

        if 'category' in field_names:
            try:
                category_model = model._meta.get_field('category').related_model
                if self.model_has_field(category_model, 'group'):
                    ordering.extend(['category__group__sort_order', 'category__sort_order', 'sort_order', 'name'])
                else:
                    ordering.extend(['category__sort_order', 'sort_order', 'name'])
            except Exception:
                ordering.extend(['sort_order', 'name'])
            return ordering

        # if 'mapping' in field_names:
        #     try:
        #         mapping_model = model._meta.get_field('mapping').related_model
        #         mapping_field_names = self.get_model_field_names(mapping_model)

        #         if 'category' in mapping_field_names:
        #             category_model = mapping_model._meta.get_field('category').related_model
        #             if self.model_has_field(category_model, 'group'):
        #                 ordering.extend([
        #                     'mapping__category__group__sort_order',
        #                     'mapping__category__sort_order',
        #                     'mapping__sort_order',
        #                     'sort_order',
        #                     'name',
        #                 ])
        #                 return ordering
        #             ordering.extend([
        #                 'mapping__category__sort_order',
        #                 'mapping__sort_order',
        #                 'sort_order',
        #                 'name',
        #             ])
        #             return ordering

        #         if 'group' in mapping_field_names:
        #             ordering.extend([
        #                 'mapping__group__sort_order',
        #                 'mapping__sort_order',
        #                 'sort_order',
        #                 'name',
        #             ])
        #             return ordering

        #         ordering.extend(['mapping__sort_order', 'sort_order', 'name'])
        #         return ordering
        #     except Exception:
        #         ordering.extend(['sort_order', 'name'])
        #         return ordering
        
        if 'mapping' in field_names:
            try:
                mapping_model = model._meta.get_field('mapping').related_model
                mapping_field_names = self.get_model_field_names(mapping_model)

                if 'category' in mapping_field_names:
                    category_model = mapping_model._meta.get_field('category').related_model
                    category_field_names = self.get_model_field_names(category_model)

                    if 'group' in category_field_names:
                        ordering.extend([
                            'mapping__category__group__sort_order',
                            'mapping__category__sort_order',
                            'mapping__sort_order',
                            'sort_order',
                            'name',
                        ])
                        return ordering

                    if 'mapping' in category_field_names:
                        ordering.extend([
                            'mapping__category__mapping__category__group__sort_order',
                            'mapping__category__mapping__category__sort_order',
                            'mapping__category__sort_order',
                            'mapping__sort_order',
                            'sort_order',
                            'name',
                        ])
                        return ordering

                    ordering.extend([
                        'mapping__category__sort_order',
                        'mapping__sort_order',
                        'sort_order',
                        'name',
                    ])
                    return ordering

                if 'group' in mapping_field_names:
                    ordering.extend([
                        'mapping__group__sort_order',
                        'mapping__sort_order',
                        'sort_order',
                        'name',
                    ])
                    return ordering

                ordering.extend(['mapping__sort_order', 'sort_order', 'name'])
                return ordering
            except Exception:
                ordering.extend(['sort_order', 'name'])
                return ordering
    
        if 'sort_order' in field_names and 'name' in field_names:
            ordering.extend(['sort_order', 'name'])
        elif 'sort_order' in field_names and 'code' in field_names:
            ordering.extend(['sort_order', 'code'])
        elif 'name' in field_names:
            ordering.append('name')
        elif 'code' in field_names:
            ordering.append('code')

        return ordering

    def get_breadcrumb_label(self):
        return self.get_domain()['label']

    def get_base_breadcrumbs(self):
        return [
            ('Dashboard', reverse('analytics:metrics')),
            ('Settings', ''),
            ('Mappings', reverse('settings_mappings:overview')),
            (self.get_breadcrumb_label(), self.get_root_list_url_with_filters()),
        ]

    def add_common_list_context(self, context, filter_form_class):
        config = self.get_domain()
        context['domain'] = config
        context['filter_form'] = getattr(self, 'filter_form', filter_form_class(actor=self.request.user))
        context['can_manage'] = can_manage_mappings(self.request.user)
        context['breadcrumbs'] = self.get_base_breadcrumbs() + [(self.page_title, '')]

        querydict = self.request.GET.copy()
        querydict.pop('page', None)
        context['current_query'] = querydict.urlencode()
        context['persistent_query'] = self.get_persistent_querystring()
        context['root_list_url'] = self.get_root_list_url_with_filters()

        page_obj = context.get('page_obj')
        paginator = context.get('paginator')
        if page_obj and paginator:
            current = page_obj.number
            total = paginator.num_pages
            start = max(current - 2, 1)
            end = min(current + 2, total)
            context['page_range_window'] = range(start, end + 1)

        # Inline-edit option lists, only for the properties on this page.
        page_items = page_obj.object_list if page_obj else context.get('object_list', [])
        page_property_ids = sorted({obj.property_id for obj in page_items})

        def options_by_property(model):
            grouped = defaultdict(list)
            queryset = filter_queryset_for_user(
                model.objects.filter(is_active=True, property_id__in=page_property_ids).select_related(
                    *self.get_select_related_fields_for_model(model)
                ),
                self.request.user,
            ).order_by(*self.get_ordering_for_model(model))
            for obj in queryset:
                grouped[obj.property_id].append(obj)
            return grouped

        if config.get('group_model'):
            context['group_options_by_property'] = dict(options_by_property(config['group_model']))
        if config.get('category_model'):
            context['category_options_by_property'] = dict(options_by_property(config['category_model']))

        mapping_source_model = self.get_standard_code_model()
        mapping_options = options_by_property(mapping_source_model) if mapping_source_model else {}
        context['mapping_options_by_property'] = dict(mapping_options)
        detail_model = config.get('detail_model')
        if self.current_level == 'detail' and detail_model is not None and self.model_has_field(detail_model, 'origin'):
            context['origin_options_by_property'] = dict(options_by_property(detail_model._meta.get_field('origin').related_model))

        # Bulk mapping works across properties: a standard code is matched by code in each row's property.
        context['bulk_mapping_enabled'] = bool(self.current_level == 'detail' and mapping_options)
        seen, bulk_options = set(), []
        for property_id in page_property_ids:
            for obj in mapping_options.get(property_id, []):
                if obj.code not in seen:
                    seen.add(obj.code)
                    bulk_options.append({
                        'id': obj.id,
                        'name': ' · '.join(filter(None, [obj.code, getattr(obj, 'name', '')])),
                        'category_name': getattr(getattr(obj, 'category', None), 'name', ''),
                    })
        context['bulk_mapping_options'] = bulk_options
        context['bulk_mapping_multi_property'] = len(page_property_ids) > 1

        return context

    def reset_review_required_if_present(self, form):
        if hasattr(form.instance, 'is_review_required'):
            form.instance.is_review_required = False

    def filter_by_standard_filters(self, queryset, cleaned, include_review_required=False):
        if cleaned.get('property'):
            queryset = queryset.filter(property=cleaned['property'])

        if cleaned.get('is_active') == 'active':
            queryset = queryset.filter(is_active=True)
        elif cleaned.get('is_active') == 'inactive':
            queryset = queryset.filter(is_active=False)

        if include_review_required:
            if cleaned.get('review_required') == 'yes':
                queryset = queryset.filter(is_review_required=True)
            elif cleaned.get('review_required') == 'no':
                queryset = queryset.filter(is_review_required=False)

        return queryset

    def render_domain_not_found(self, message, status=404):
        config = self.get_domain()
        domain_slug = self.kwargs.get(self.domain_key_url_kwarg, '')

        return render(
            self.request,
            'errors/inline_404.html',
            {
                'page_title': 'Page not found',
                'message': message,
                'domain': config,
                'domain_slug': domain_slug,
                'breadcrumbs': [
                    ('Dashboard', reverse('analytics:metrics')),
                    ('Settings', ''),
                    ('Mappings', reverse('settings_mappings:overview')),
                    ('Not found', ''),
                ],
            },
            status=status,
        )


class BaseDomainCreateView(MappingManageMixin, AuditFormMixin, BreadcrumbMixin, DomainViewMixin, CreateView):
    success_message = 'Saved successfully.'
    template_name = 'settings/mappings/domain_form.html'
    page_title = ''

    def get_initial(self):
        """Start on the property the user is working on (header switcher); they can still pick another."""
        initial = super().get_initial()
        scope = get_scope(self.request)
        if 'property' not in initial and scope is not None and len(scope.properties) == 1:
            initial['property'] = scope.properties[0].pk
        return initial

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['actor'] = self.request.user
        return kwargs

    def form_valid(self, form):
        self.reset_review_required_if_present(form)
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['domain'] = self.get_domain()
        context['page_title'] = self.page_title
        context['can_manage'] = can_manage_mappings(self.request.user)
        context['breadcrumbs'] = self.get_base_breadcrumbs() + [(self.page_title, '')]
        context['current_level'] = getattr(self, 'current_level', None)
        context['root_list_url'] = self.get_root_list_url_with_filters()
        context['persistent_query'] = self.get_persistent_querystring()
        return context


class BaseDomainUpdateView(MappingManageMixin, AuditFormMixin, BreadcrumbMixin, DomainViewMixin, UpdateView):
    success_message = 'Updated successfully.'
    template_name = 'settings/mappings/domain_form.html'
    page_title = ''

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['actor'] = self.request.user
        return kwargs

    def form_valid(self, form):
        self.reset_review_required_if_present(form)
        return super().form_valid(form)

    def get_queryset(self):
        return self.get_enriched_queryset()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['domain'] = self.get_domain()
        context['page_title'] = self.page_title
        context['can_manage'] = can_manage_mappings(self.request.user)
        context['breadcrumbs'] = self.get_base_breadcrumbs() + [(self.page_title, '')]
        context['current_level'] = getattr(self, 'current_level', None)
        context['root_list_url'] = self.get_root_list_url_with_filters()
        context['persistent_query'] = self.get_persistent_querystring()
        return context


class BaseDomainListView(CsvExportMixin, MappingAccessMixin, BreadcrumbMixin, DomainViewMixin, ListView):
    context_object_name = 'objects'
    paginate_by = 30
    filter_form_class = GroupFilterForm
    page_title = ''
    current_level = None

    def get_queryset(self):
        model = self.get_model_class()
        queryset = self.get_enriched_queryset()
        self.filter_form = self.filter_form_class(self.request.GET or None, actor=self.request.user)

        if self.filter_form.is_valid():
            cleaned = self.filter_form.cleaned_data
            q = cleaned.get('q')
            if q:
                queryset = queryset.filter(self.get_search_query(model, q))

            queryset = self.filter_by_standard_filters(
                queryset,
                cleaned,
                include_review_required=(self.filter_form_class is MappingFilterForm),
            )
            if cleaned.get('unmapped') and 'mapping' in self.get_model_field_names(model):
                queryset = queryset.filter(mapping__isnull=True)
        if not (self.filter_form.is_bound and self.filter_form.is_valid() and self.filter_form.cleaned_data.get('property')):
            queryset = queryset.filter(property_id__in=get_scope(self.request).property_ids)

        # No DISTINCT: every filter above follows single-valued links (group, category), so rows never
        # repeat, and DISTINCT over all columns made PostgreSQL sort the whole scope (seconds at 1,000 properties).
        return queryset.order_by(*self.get_list_ordering(model))

    def get_list_ordering(self, model):
        """Small scopes: by property name, then the domain's order. Large scopes (e.g. All properties,
        1,000 properties and millions of codes): by property id and code, which the (property, code)
        index returns directly (8 ms instead of sorting millions of rows, about 2 s and more)."""
        scope = get_scope(self.request)
        if scope is not None and len(scope.properties) > LARGE_SCOPE and 'code' in self.get_model_field_names(model):
            return ['property_id', 'code']
        return self.get_ordering_for_model(model)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context = self.add_common_list_context(context, self.filter_form_class)
        context['current_level'] = self.current_level
        return context

    # def get(self, request, *args, **kwargs):
    #     self.object_list = self.get_queryset()

    #     if self.should_export():
    #         return self.render_to_csv_response(self.object_list)

    #     context = self.get_context_data()
    #     return self.render_to_response(context)

    

    def get(self, request, *args, **kwargs):
        self.object_list = self.get_queryset()

        if self.should_export():
            return self.render_to_csv_response(self.object_list)

        try:
            context = self.get_context_data()
            return self.render_to_response(context)
        except InvalidPage:
            querydict = request.GET.copy()
            querydict['page'] = 1
            return redirect(f'{request.path}?{querydict.urlencode()}')
    

    def get_export_filename(self):
        domain = self.get_domain()
        level = self.current_level or 'mapping'
        return f"{domain['key']}_{level}.csv"

    def get_export_headers(self):
        if self.current_level == 'group':
            return [
                ('Property', lambda o: o.property.name),
                ('Code', 'code'),
                ('Name', 'name'),
                ('Description', 'description'),
                ('Sort Order', 'sort_order'),
                ('Active', lambda o: 'Yes' if o.is_active else 'No'),
            ]

        if self.current_level == 'category':
            return [
                ('Property', lambda o: o.property.name),
                ('Code', 'code'),
                ('Name', 'name'),
                ('Group Code', lambda o: getattr(o.group, 'code', '')),
                ('Group Name', lambda o: getattr(o.group, 'name', '')),
                ('Description', 'description'),
                ('Sort Order', 'sort_order'),
                ('Active', lambda o: 'Yes' if o.is_active else 'No'),
            ]

        if self.current_level == 'detail':
            return [
                ('Property', lambda o: o.property.name),
                ('Code', 'code'),
                ('Name', 'name'),
                ('Description', 'description'),
                ('Mapping Code', lambda o: getattr(o.mapping, 'code', '')),
                ('Mapping Name', lambda o: getattr(o.mapping, 'name', '')),
                ('Category Code', lambda o: getattr(_mapping_category(o.mapping), 'code', '')),
                ('Category Name', lambda o: getattr(_mapping_category(o.mapping), 'name', '')),
                ('Group Code', lambda o: getattr(getattr(getattr(o.mapping, 'category', None), 'group', None), 'code', '')),
                ('Group Name', lambda o: getattr(getattr(getattr(o.mapping, 'category', None), 'group', None), 'name', '')),
                ('Source System', lambda o: getattr(o.source_system, 'name', '')),
                ('Notes', 'notes'),
                ('Review Required', lambda o: 'Yes' if o.is_review_required else 'No'),
                ('Effective From', lambda o: o.effective_from or ''),
                ('Effective To', lambda o: o.effective_to or ''),
                ('Sort Order', 'sort_order'),
                ('Active', lambda o: 'Yes' if o.is_active else 'No'),
            ]

        return [
            ('Property', lambda o: o.property.name),
            ('Code', 'code'),
            ('Name', 'name'),
            ('Description', 'description'),
            ('Group Code', lambda o: getattr(getattr(o, 'group', None), 'code', '')),
            ('Group Name', lambda o: getattr(getattr(o, 'group', None), 'name', '')),
            ('Category Code', lambda o: getattr(getattr(o, 'category', None), 'code', '')),
            ('Category Name', lambda o: getattr(getattr(o, 'category', None), 'name', '')),
            ('Sort Order', 'sort_order'),
            ('Source System', lambda o: getattr(getattr(o, 'source_system', None), 'name', '')),
            ('Review Required', lambda o: 'Yes' if getattr(o, 'is_review_required', False) else 'No'),
            ('Active', lambda o: 'Yes' if o.is_active else 'No'),
        ]


def _mapping_category(mapping):
    """The category of a standard code: `category`, or `group` in a two-level domain."""
    if mapping is None:
        return None
    return getattr(mapping, 'category', None) if hasattr(mapping, 'category_id') else getattr(mapping, 'group', None)


class DomainGroupListView(BaseDomainListView):
    template_name = 'settings/mappings/domain_list.html'
    model_key = 'group_model'
    filter_form_class = GroupFilterForm
    page_title = 'Groups'
    current_level = 'group'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_group'):
            raise Http404('This mapping domain does not support groups.')
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        domain = self.get_domain()
        context['page_title'] = f"{domain['label']} {domain['group_label_plural'].lower()}"
        context['breadcrumbs'] = self.get_base_breadcrumbs() + [(domain['group_label_plural'], '')]
        return context


class DomainGroupCreateView(BaseDomainCreateView):
    template_name = 'settings/mappings/domain_form.html'
    model_key = 'group_model'
    current_level = 'group'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_group'):
            raise Http404('This mapping domain does not support groups.')
        return super().dispatch(request, *args, **kwargs)

    def get_form_class(self):
        return self.get_domain()['group_form']

    def get_success_url(self):
        return self.get_success_url_with_filters(
            'settings_mappings:group-list',
            domain=self.kwargs['domain'],
        )

    @property
    def page_title(self):
        return f"Create {self.get_domain()['label']} group"


class DomainGroupUpdateView(BaseDomainUpdateView):
    template_name = 'settings/mappings/domain_form.html'
    model_key = 'group_model'
    current_level = 'group'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_group'):
            raise Http404('This mapping domain does not support groups.')
        return super().dispatch(request, *args, **kwargs)

    def get_form_class(self):
        return self.get_domain()['group_form']

    def get_success_url(self):
        return self.get_success_url_with_filters(
            'settings_mappings:group-list',
            domain=self.kwargs['domain'],
        )

    @property
    def page_title(self):
        return f"Edit {self.get_domain()['label']} group"


class DomainCategoryListView(BaseDomainListView):
    template_name = 'settings/mappings/domain_list.html'
    model_key = 'category_model'
    filter_form_class = GroupFilterForm
    page_title = 'Categories'
    current_level = 'category'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_category'):
            raise Http404('This mapping domain does not support categories.')
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = f"{self.get_domain()['label']} categories"
        context['breadcrumbs'] = self.get_base_breadcrumbs() + [('Categories', '')]
        return context


class DomainCategoryCreateView(BaseDomainCreateView):
    template_name = 'settings/mappings/domain_form.html'
    model_key = 'category_model'
    current_level = 'category'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_category'):
            raise Http404('This mapping domain does not support categories.')
        return super().dispatch(request, *args, **kwargs)

    def get_form_class(self):
        return self.get_domain()['category_form']

    def get_success_url(self):
        return self.get_success_url_with_filters(
            'settings_mappings:category-list',
            domain=self.kwargs['domain'],
        )

    @property
    def page_title(self):
        return f"Create {self.get_domain()['label']} category"


class DomainCategoryUpdateView(BaseDomainUpdateView):
    template_name = 'settings/mappings/domain_form.html'
    model_key = 'category_model'
    current_level = 'category'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_category'):
            raise Http404('This mapping domain does not support categories.')
        return super().dispatch(request, *args, **kwargs)

    def get_form_class(self):
        return self.get_domain()['category_form']

    def get_success_url(self):
        return self.get_success_url_with_filters(
            'settings_mappings:category-list',
            domain=self.kwargs['domain'],
        )

    @property
    def page_title(self):
        return f"Edit {self.get_domain()['label']} category"


class DomainMappingListView(BaseDomainListView):
    template_name = 'settings/mappings/domain_list.html'
    model_key = 'mapping_model'
    filter_form_class = GroupFilterForm
    current_level = 'mapping'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = self.get_domain()['label']
        context['breadcrumbs'] = self.get_base_breadcrumbs()[:-1] + [(self.get_domain()['label'], '')]
        return context


class DomainMappingCreateView(BaseDomainCreateView):
    template_name = 'settings/mappings/domain_form.html'
    model_key = 'mapping_model'
    current_level = 'mapping'

    def get_form_class(self):
        return self.get_domain()['mapping_form']

    def get_success_url(self):
        if self.get_domain().get('has_details'):
            return self.get_success_url_with_filters(
                'settings_mappings:detail-list',
                domain=self.kwargs['domain'],
            )
        return self.get_success_url_with_filters(
            'settings_mappings:domain-list',
            domain=self.kwargs['domain'],
        )

    @property
    def page_title(self):
        return f"Create {self.get_domain()['label']}"


class DomainMappingUpdateView(BaseDomainUpdateView):
    template_name = 'settings/mappings/domain_form.html'
    model_key = 'mapping_model'
    current_level = 'mapping'

    def get_form_class(self):
        return self.get_domain()['mapping_form']

    def get_success_url(self):
        return self.get_success_url_with_filters(
            'settings_mappings:domain-detail',
            domain=self.kwargs['domain'],
            pk=self.object.pk,
        )

    @property
    def page_title(self):
        return f"Edit {self.get_domain()['label']}"


class DomainMappingDetailView(MappingAccessMixin, BreadcrumbMixin, DomainViewMixin, DetailView):
    template_name = 'settings/mappings/domain_detail.html'
    context_object_name = 'object'
    model_key = 'mapping_model'
    current_level = 'mapping'

    def get_queryset(self):
        return self.get_enriched_queryset()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['domain'] = self.get_domain()
        context['can_manage'] = can_manage_mappings(self.request.user)
        context['breadcrumbs'] = self.get_base_breadcrumbs() + [(self.object.code, '')]
        context['current_level'] = self.current_level
        context['persistent_query'] = self.get_persistent_querystring()
        context['root_list_url'] = self.get_root_list_url_with_filters()
        return context


class DomainDetailListView(BaseDomainListView):
    template_name = 'settings/mappings/domain_list.html'
    model_key = 'detail_model'
    filter_form_class = MappingFilterForm
    page_title = 'Details'
    current_level = 'detail'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_details'):
            raise Http404('This mapping domain does not support details.')
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = f"{self.get_domain()['label']} details"
        context['breadcrumbs'] = self.get_base_breadcrumbs()[:-1] + [(f"{self.get_domain()['label']} details", '')]
        return context


class DomainDetailCreateView(BaseDomainCreateView):
    template_name = 'settings/mappings/domain_form.html'
    model_key = 'detail_model'
    current_level = 'detail'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_details'):
            raise Http404('This mapping domain does not support details.')
        return super().dispatch(request, *args, **kwargs)

    def get_form_class(self):
        return self.get_domain()['detail_form']

    def get_success_url(self):
        return self.get_success_url_with_filters(
            'settings_mappings:detail-list',
            domain=self.kwargs['domain'],
        )

    @property
    def page_title(self):
        return f"Create {self.get_domain()['label']} detail"


class DomainDetailUpdateView(BaseDomainUpdateView):
    template_name = 'settings/mappings/domain_form.html'
    model_key = 'detail_model'
    current_level = 'detail'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_details'):
            raise Http404('This mapping domain does not support details.')
        return super().dispatch(request, *args, **kwargs)

    def get_form_class(self):
        return self.get_domain()['detail_form']

    def get_success_url(self):
        return self.get_success_url_with_filters(
            'settings_mappings:detail-detail',
            domain=self.kwargs['domain'],
            pk=self.object.pk,
        )

    @property
    def page_title(self):
        return f"Edit {self.get_domain()['label']} detail"


class DomainDetailDetailView(MappingAccessMixin, BreadcrumbMixin, DomainViewMixin, DetailView):
    template_name = 'settings/mappings/domain_detail.html'
    context_object_name = 'object'
    model_key = 'detail_model'
    current_level = 'detail'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_details'):
            raise Http404('This mapping domain does not support details.')
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return self.get_enriched_queryset()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['domain'] = self.get_domain()
        context['can_manage'] = can_manage_mappings(self.request.user)
        context['current_level'] = self.current_level
        context['breadcrumbs'] = self.get_base_breadcrumbs() + [(self.object.code, '')]
        context['persistent_query'] = self.get_persistent_querystring()
        context['root_list_url'] = self.get_root_list_url_with_filters()
        return context


class BaseDomainInlineUpdateView(MappingManageMixin, DomainViewMixin, View):
    model_key = None
    field_name = None
    partial_template_name = 'settings/mappings/partials/inline_relation_cell.html'
    option_context_name = 'options'
    display_attr = 'name'

    def get_model_class(self):
        return self.get_domain()[self.model_key]

    def get_related_model_class(self):
        # Read it from the foreign key: a rate code's "mapping" is a market segment, not a registry level.
        return self.get_model_class()._meta.get_field(self.field_name).related_model

    def get_object_queryset(self):
        model = self.get_model_class()
        return filter_queryset_for_user(
            model.objects.select_related(*self.get_select_related_fields_for_model(model)),
            self.request.user,
        )

    def get_related_queryset(self, obj):
        related_model = self.get_related_model_class()
        queryset = filter_queryset_for_user(
            related_model.objects.filter(
                property_id=obj.property_id,
                is_active=True,
            ),
            self.request.user,
        )

        if hasattr(related_model, 'synced_at'):  # source codes (rate code segment / origin): mapped first
            return queryset.select_related('mapping').order_by(*source_choice_ordering())

        related_field_names = self.get_model_field_names(related_model)
        ordering = ['sort_order']
        if 'name' in related_field_names:
            ordering.append('name')
        elif 'code' in related_field_names:
            ordering.append('code')

        return queryset.order_by(*ordering)

    def get(self, request, *args, **kwargs):
        obj = get_object_or_404(self.get_object_queryset(), pk=kwargs['pk'])
        return self.render_cell(obj)

    def post(self, request, *args, **kwargs):
        obj = get_object_or_404(self.get_object_queryset(), pk=kwargs['pk'])
        error = self.apply(obj, request.POST.get(self.field_name))
        if error:
            return HttpResponseBadRequest(error)
        return self.render_cell(obj)

    def apply(self, obj, raw):
        """Set the link to the chosen option (one of the row's property). An error text, or None once saved.
        Also used by the Angular API (apps/api/app/mapping_lists.py)."""
        value = parse_int(raw)
        if not value:
            return f'Missing {self.field_name}.'
        related_obj = self.get_related_queryset(obj).filter(pk=value).first()
        if related_obj is None:
            return 'That choice is not available for this property.'
        setattr(obj, self.field_name, related_obj)
        update_fields = [self.field_name, 'updated_by', 'updated_at']
        obj.updated_by = self.request.user
        if getattr(obj, 'is_review_required', False):
            obj.is_review_required = False  # mapping a code is the review
            update_fields.append('is_review_required')
        obj.save(update_fields=update_fields)
        obj.refresh_from_db()
        return None

    def render_cell(self, obj):
        current_related = getattr(obj, self.field_name, None)
        return render(
            self.request,
            self.partial_template_name,
            {
                'object': obj,
                'field_name': self.field_name,
                'display_value': choice_label(current_related) if current_related else '—',
                'current_related_id': getattr(current_related, 'pk', None),
                self.option_context_name: self.get_related_queryset(obj),
                'post_url_name': self.request.resolver_match.view_name,
                'domain_key': self.kwargs.get('domain'),
                'domain': self.get_domain(),
            },
        )


class DomainCategoryInlineGroupUpdateView(BaseDomainInlineUpdateView):
    model_key = 'category_model'
    field_name = 'group'

    def dispatch(self, request, *args, **kwargs):
        config = self.get_domain()
        if not config.get('has_category') or not config.get('has_group'):
            raise Http404('This mapping domain does not support category/group inline updates.')
        return super().dispatch(request, *args, **kwargs)


class DomainMappingInlineCategoryUpdateView(BaseDomainInlineUpdateView):
    model_key = 'mapping_model'
    field_name = 'category'

    def dispatch(self, request, *args, **kwargs):
        config = self.get_domain()
        if not config.get('has_category'):
            raise Http404('This mapping domain does not support mapping/category inline updates.')
        return super().dispatch(request, *args, **kwargs)


class DomainDetailInlineMappingUpdateView(BaseDomainInlineUpdateView):
    model_key = 'detail_model'
    field_name = 'mapping'

    def dispatch(self, request, *args, **kwargs):
        config = self.get_domain()
        if not config.get('has_details'):
            raise Http404('This mapping domain does not support detail/mapping inline updates.')
        return super().dispatch(request, *args, **kwargs)


class DomainDetailInlineOriginUpdateView(BaseDomainInlineUpdateView):
    """Rate codes only: change the origin (Opera origin of booking) from the list."""

    model_key = 'detail_model'
    field_name = 'origin'

    def dispatch(self, request, *args, **kwargs):
        if self.kwargs.get('domain') != 'rate-codes':
            raise Http404('Only rate codes have an origin.')
        return super().dispatch(request, *args, **kwargs)


class BaseDomainInlineTextUpdateView(MappingManageMixin, DomainViewMixin, View):
    model_key = None
    field_name = None
    partial_template_name = 'settings/mappings/partials/inline_text_cell.html'
    display_fallback = '—'

    def get_model_class(self):
        return self.get_domain()[self.model_key]

    def get_object_queryset(self):
        model = self.get_model_class()
        return filter_queryset_for_user(
            model.objects.select_related(*self.get_select_related_fields_for_model(model)),
            self.request.user,
        )

    def get_field_value(self, obj):
        value = getattr(obj, self.field_name, '')
        return value if value not in [None, ''] else self.display_fallback

    def clean_value(self, value):
        return (value or '').strip()

    def get(self, request, *args, **kwargs):
        obj = get_object_or_404(self.get_object_queryset(), pk=kwargs['pk'])
        return self.render_cell(obj)

    def post(self, request, *args, **kwargs):
        obj = get_object_or_404(self.get_object_queryset(), pk=kwargs['pk'])
        if self.field_name not in request.POST:
            return HttpResponseBadRequest(f'Missing {self.field_name}.')
        error = self.apply(obj, request.POST.get(self.field_name))
        if error:
            return HttpResponseBadRequest(error)
        return self.render_cell(obj)

    def apply(self, obj, raw):
        """Save the text. An error text, or None once saved (also used by the Angular API)."""
        value = self.clean_value(raw)
        if not value:
            return f'{self.field_name} cannot be empty.'
        max_length = obj._meta.get_field(self.field_name).max_length
        if max_length and len(value) > max_length:
            return f'{self.field_name} can be at most {max_length} characters.'
        setattr(obj, self.field_name, value)
        obj.updated_by = self.request.user
        obj.save(update_fields=[self.field_name, 'updated_by', 'updated_at'])
        obj.refresh_from_db()
        return None

    def user_can_manage(self):
        return can_manage_mappings(self.request.user)


    def render_cell(self, obj):
        return render(
            self.request,
            self.partial_template_name,
            {
                'object': obj,
                'field_name': self.field_name,
                'display_value': self.get_field_value(obj),
                'raw_value': getattr(obj, self.field_name, '') or '',
                'post_url_name': self.request.resolver_match.view_name,
                'domain_key': self.kwargs.get('domain'),
                'domain': self.get_domain(),
                'can_manage': self.user_can_manage(),
            },
        )


class DomainDetailInlineNameUpdateView(BaseDomainInlineTextUpdateView):
    model_key = 'detail_model'
    field_name = 'name'

    def dispatch(self, request, *args, **kwargs):
        config = self.get_domain()
        if not config.get('has_details'):
            raise Http404('This mapping domain does not support detail/name inline updates.')
        return super().dispatch(request, *args, **kwargs)


class DomainDetailInlineCommissionUpdateView(BaseDomainInlineTextUpdateView):
    """Rate codes only: the commission % typed in the list (the Angular rate code list). Empty clears it."""

    model_key = 'detail_model'
    field_name = 'commission_percent'

    def dispatch(self, request, *args, **kwargs):
        if self.kwargs.get('domain') != 'rate-codes':
            raise Http404('Only rate codes have a commission.')
        return super().dispatch(request, *args, **kwargs)

    def apply(self, obj, raw):
        from decimal import Decimal, InvalidOperation
        text = str(raw if raw is not None else '').strip().rstrip('%').strip().replace(',', '.')
        if text:
            try:
                value = Decimal(text)
            except InvalidOperation:
                return 'Commission % must be a number, e.g. 10 or 12.5.'
            if not value.is_finite() or value < 0 or value > 100:
                return 'Commission % must be between 0 and 100.'
            if value != value.quantize(Decimal('0.01')):
                return 'Commission % can have at most 2 decimals.'
        else:
            value = None
        obj.commission_percent = value
        obj.updated_by = self.request.user
        obj.save(update_fields=['commission_percent', 'updated_by', 'updated_at'])
        obj.refresh_from_db()
        return None


class BaseDomainOptionsView(MappingManageMixin, DomainViewMixin, View):
    model_key = None
    allow_missing_model = True  # mapping options fall back to the detail's FK target (rate codes)

    def get_option_model(self):
        model = self.get_domain().get(self.model_key)
        detail_model = self.get_domain().get('detail_model')
        if model is None and self.model_key == 'mapping_model' and detail_model is not None:
            model = detail_model._meta.get_field('mapping').related_model  # rate codes -> segments
        return model

    def get(self, request, *args, **kwargs):
        property_id = parse_int(request.GET.get('property_id'))
        model = self.get_option_model()

        if model is None:
            raise Http404('This mapping domain does not support this option type.')

        queryset = filter_queryset_for_user(
            model.objects.filter(is_active=True).select_related(*self.get_select_related_fields_for_model(model)),
            request.user,
        )

        if property_id:
            queryset = queryset.filter(property_id=property_id)
        else:
            queryset = queryset.none()

        if hasattr(model, 'synced_at'):  # rate code -> segment source codes: mapped first, then new
            queryset = queryset.select_related('mapping').order_by(*source_choice_ordering())
        else:
            queryset = queryset.order_by(*self.get_ordering_for_model(model))
        return JsonResponse({
            'results': [
                {
                    'id': obj.id,
                    'name': getattr(obj, 'name', str(obj)),
                    'code': getattr(obj, 'code', ''),
                    'label': option_label(obj),
                }
                for obj in queryset
            ]
        })


class DomainGroupOptionsView(BaseDomainOptionsView):
    model_key = 'group_model'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_group'):
            raise Http404('This mapping domain does not support groups.')
        return super().dispatch(request, *args, **kwargs)


class DomainCategoryOptionsView(BaseDomainOptionsView):
    model_key = 'category_model'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_category'):
            raise Http404('This mapping domain does not support categories.')
        return super().dispatch(request, *args, **kwargs)


class DomainMappingOptionsView(BaseDomainOptionsView):
    model_key = 'mapping_model'


def hierarchy_property_context(request):
    """
    Property choices of the hierarchy pages and the one shown first: `?property=` when the user can
    open it, otherwise the navbar's working scope (its property, or the first property of the
    portfolio, cluster or "all properties" scope).
    """
    from apps.properties.core.scope import get_scope

    properties = list(get_accessible_properties(request.user).order_by('name'))
    ids = {p.id for p in properties}
    selected = parse_int(request.GET.get('property'))
    if selected not in ids:
        scope = get_scope(request)
        in_scope = [p.id for p in (scope.properties if scope else []) if p.id in ids]
        selected = in_scope[0] if in_scope else (properties[0].id if properties else None)
    return {'properties': properties, 'selected_property_id': selected}


class DomainHierarchyView(MappingAccessMixin, BreadcrumbMixin, DomainViewMixin, TemplateView):
    template_name = 'settings/mappings/domain_hierarchy.html'

    def dispatch(self, request, *args, **kwargs):
        config = self.get_domain()
        if not config.get('has_group'):
            raise Http404('This mapping domain does not support hierarchy browsing.')
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        domain = self.get_domain()
        context['domain'] = domain
        context['page_title'] = f"{domain['label']} hierarchy"
        context.update(hierarchy_property_context(self.request))
        context['breadcrumbs'] = [
            ('Dashboard', reverse('analytics:metrics')),
            ('Settings', ''),
            ('Mappings', reverse('settings_mappings:overview')),
            (
                domain['label'],
                self.get_success_url_with_filters(
                    'settings_mappings:domain-list',
                    domain=self.kwargs['domain'],
                ),
            ),
            ('Hierarchy', ''),
        ]
        context['persistent_query'] = self.get_persistent_querystring()
        context['root_list_url'] = self.get_root_list_url_with_filters()
        return context


class DomainHierarchyOptionsView(MappingManageMixin, DomainViewMixin, View):
    def get(self, request, *args, **kwargs):
        domain = self.get_domain()
        property_id = parse_int(request.GET.get('property_id'))
        level = request.GET.get('level')
        parent_id = parse_int(request.GET.get('parent_id'))

        if not property_id or not level:
            return JsonResponse({'results': []})

        has_category = domain.get('has_category', False)
        detail_model = domain.get('detail_model')
        has_details = domain.get('has_details', False) and detail_model is not None

        def serialize(qs):
            return [
                {
                    'id': obj.id,
                    'code': getattr(obj, 'code', ''),
                    'name': getattr(obj, 'name', ''),
                    'label': f"{getattr(obj, 'code', '')} - {getattr(obj, 'name', '')}".strip(' -'),
                    'child_count': int(getattr(obj, 'child_count', 0) or 0),
                }
                for obj in qs
            ]

        if level == 'groups':
            model = domain.get('group_model')
            if not model:
                return JsonResponse({'results': []})

            qs = filter_queryset_for_user(
                model.objects.filter(property_id=property_id, is_active=True),
                request.user,
            )

            if has_details:
                if has_category:
                    qs = qs.annotate(
                        child_count=Count(
                            'categories__mappings__details',
                            filter=Q(
                                categories__mappings__details__property_id=property_id,
                                categories__mappings__details__is_active=True,
                            ),
                            distinct=True,
                        )
                    )
                else:
                    qs = qs.annotate(
                        child_count=Count(
                            'mappings__details',
                            filter=Q(
                                mappings__details__property_id=property_id,
                                mappings__details__is_active=True,
                            ),
                            distinct=True,
                        )
                    )
            else:
                qs = qs.annotate(child_count=Count('id') - Count('id'))

            qs = qs.order_by('sort_order', 'name')
            return JsonResponse({'results': serialize(qs)})

        if level == 'categories':
            model = domain.get('category_model')
            if not model or not parent_id:
                return JsonResponse({'results': []})

            qs = filter_queryset_for_user(
                model.objects.filter(property_id=property_id, group_id=parent_id, is_active=True),
                request.user,
            ).select_related('group')

            if has_details:
                qs = qs.annotate(
                    child_count=Count(
                        'mappings__details',
                        filter=Q(
                            mappings__details__property_id=property_id,
                            mappings__details__is_active=True,
                        ),
                        distinct=True,
                    )
                )
            else:
                qs = qs.annotate(child_count=Count('id') - Count('id'))

            qs = qs.order_by('sort_order', 'name')
            return JsonResponse({'results': serialize(qs)})

        if level == 'mappings':
            model = domain.get('mapping_model')
            if not model or not parent_id:
                return JsonResponse({'results': []})

            model_fields = {f.name for f in model._meta.get_fields()}
            filters = {'property_id': property_id, 'is_active': True}

            if 'category' in model_fields:
                filters['category_id'] = parent_id
            elif 'group' in model_fields:
                filters['group_id'] = parent_id
            else:
                return JsonResponse({'results': []})

            qs = filter_queryset_for_user(
                model.objects.filter(**filters),
                request.user,
            )

            if has_details:
                qs = qs.annotate(
                    child_count=Count(
                        'details',
                        filter=Q(
                            details__property_id=property_id,
                            details__is_active=True,
                        ),
                        distinct=True,
                    )
                )
            else:
                qs = qs.annotate(child_count=Count('id') - Count('id'))

            qs = qs.order_by('sort_order', 'name')
            return JsonResponse({'results': serialize(qs)})

        if level == 'details':
            model = domain.get('detail_model')
            if not model or not parent_id:
                return JsonResponse({'results': []})

            filters = {
                'property_id': property_id,
                'is_active': True,
                'mapping_id': parent_id,
            }

            qs = filter_queryset_for_user(
                model.objects.filter(**filters),
                request.user,
            )

            model_fields = {f.name for f in model._meta.get_fields()}

            if 'number_of_rooms' in model_fields:
                qs = qs.annotate(
                    child_count=Coalesce('number_of_rooms', Value(0, output_field=IntegerField()))
                )
            else:
                qs = qs.annotate(
                    child_count=Value(0, output_field=IntegerField())
                )

            qs = qs.order_by('sort_order', 'name')
            return JsonResponse({'results': serialize(qs)})

        return JsonResponse({'results': []})


class BaseDomainDeleteView(MappingManageMixin, BreadcrumbMixin, DomainViewMixin, DeleteView):
    template_name = 'settings/mappings/domain_confirm_delete.html'
    context_object_name = 'object'
    page_title = ''
    current_level = None

    def get_queryset(self):
        return self.get_enriched_queryset()

    def get_success_url(self):
        return self.with_persistent_query(self.root_list_url)

    @property
    def root_list_url(self):
        if self.current_level == 'group':
            return reverse('settings_mappings:group-list', kwargs={'domain': self.kwargs['domain']})
        if self.current_level == 'category':
            return reverse('settings_mappings:category-list', kwargs={'domain': self.kwargs['domain']})
        return reverse('settings_mappings:domain-list', kwargs={'domain': self.kwargs['domain']})

    def form_valid(self, form):
        # DeleteView deletes here (Django >= 4.0), so this is where a protected row is caught.
        success_url = self.get_success_url()
        try:
            self.object.delete()
        except ProtectedError:
            messages.error(
                self.request,
                'This record cannot be deleted because other records use it. Move or delete those first.',
            )
            return redirect(success_url)
        messages.success(self.request, f'{self.get_domain()["label"]} {self.current_level} deleted.')
        return redirect(success_url)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['domain'] = self.get_domain()
        context['page_title'] = self.page_title
        context['current_level'] = self.current_level
        context['can_manage'] = can_manage_mappings(self.request.user)
        context['root_list_url'] = self.with_persistent_query(self.root_list_url)
        context['breadcrumbs'] = self.get_base_breadcrumbs() + [(self.page_title, '')]
        context['persistent_query'] = self.get_persistent_querystring()
        return context


class DomainGroupDeleteView(BaseDomainDeleteView):
    model_key = 'group_model'
    current_level = 'group'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_group'):
            raise Http404('This mapping domain does not support groups.')
        return super().dispatch(request, *args, **kwargs)

    @property
    def page_title(self):
        return f'Delete {self.get_domain()["label"]} group'


class DomainCategoryDeleteView(BaseDomainDeleteView):
    model_key = 'category_model'
    current_level = 'category'

    def dispatch(self, request, *args, **kwargs):
        if not self.get_domain().get('has_category'):
            raise Http404('This mapping domain does not support categories.')
        return super().dispatch(request, *args, **kwargs)

    @property
    def page_title(self):
        return f'Delete {self.get_domain()["label"]} category'


class DomainMappingDeleteView(BaseDomainDeleteView):
    model_key = 'mapping_model'
    current_level = 'mapping'

    @property
    def page_title(self):
        return f'Delete {self.get_domain()["label"]}'
    

class DetailBulkMappingUpdateView(MappingManageMixin, DomainViewMixin, View):
    """
    Map the selected source codes to one standard code. Rows from other properties (portfolio
    or all-properties scope) are mapped to the standard code with the same code in their own
    property; rows whose property has no such code are skipped and reported.
    """

    def redirect_back(self):
        fallback = reverse('settings_mappings:detail-list', kwargs={'domain': self.kwargs['domain']})
        parts = urlsplit(safe_next_url(self.request, fallback))
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != 'page']
        return redirect(urlunsplit(('', '', parts.path, urlencode(query), '')))

    def post(self, request, domain, *args, **kwargs):
        config = MAPPING_DOMAIN_REGISTRY.get(domain)
        if not config or not config.get('has_details'):
            messages.error(request, 'Bulk mapping is not available for this domain.')
            return self.redirect_back()

        level, message = self.bulk_map(config, parse_int(request.POST.get('mapping_id')),
                                       parse_int_list(request.POST.getlist('detail_ids')))
        getattr(messages, level)(request, message)
        return self.redirect_back()

    def bulk_map(self, config, mapping_id, detail_ids) -> tuple[str, str]:
        """('success' | 'warning' | 'error', message). Also used by the Angular API."""
        request = self.request
        detail_model = config['detail_model']
        standard_model = self.get_standard_code_model()
        if not mapping_id:
            return 'error', 'Select a standard code first.'
        if not detail_ids:
            return 'error', 'Select at least one row.'
        chosen = filter_queryset_for_user(standard_model.objects.all(), request.user).filter(pk=mapping_id).first()
        if chosen is None:
            return 'error', 'That standard code is not available.'
        details = filter_queryset_for_user(detail_model.objects.all(), request.user).filter(pk__in=detail_ids)
        ids_by_property = defaultdict(list)
        for detail_id, property_id in details.values_list('id', 'property_id'):
            ids_by_property[property_id].append(detail_id)
        targets = dict(
            standard_model.objects.filter(property_id__in=list(ids_by_property), code=chosen.code)
            .values_list('property_id', 'id')
        )

        updated = 0
        extra = {'updated_by': request.user, 'updated_at': timezone.now()}
        if self.model_has_field(detail_model, 'is_review_required'):
            extra['is_review_required'] = False
        with transaction.atomic():
            for property_id, ids in ids_by_property.items():
                if property_id in targets:
                    updated += detail_model.objects.filter(id__in=ids).update(mapping_id=targets[property_id], **extra)
        skipped = len(detail_ids) - updated

        label = ' · '.join(filter(None, [chosen.code, getattr(chosen, 'name', '')]))
        if skipped:
            return 'warning', f'{updated} rows mapped to {label}. {skipped} skipped: their property has no standard code {chosen.code}.'
        return 'success', f'{updated} rows mapped to {label}.'
