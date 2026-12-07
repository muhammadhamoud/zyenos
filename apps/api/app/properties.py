"""
Properties for the Angular app (the Django pages properties:profile-list, portfolio-*, organization-list/detail).
Same queries, forms and rules as apps/properties/core/views.py. Attributes and the organization and cluster forms are
in property_admin.py; property setup from Opera and the full profile form stay on the Django pages for now.

    GET  /api/app/properties/profiles/?q=&f_<key>=&status=inactive&page=   properties of the scope with their attributes
    POST /api/app/properties/profiles/<id>/cell/<attribute_id>/             {"value": "..."} one attribute value (Owner/Admin)
    POST /api/app/properties/<id>/reactivate/                               site owner
    GET  /api/app/portfolios/?q=&mine=1&page=
    GET  /api/app/portfolios/form/[<id>/]                                   what the portfolio form needs
    POST /api/app/portfolios/                                               {"name", "description", "is_shared", "properties": [ids]}
    POST /api/app/portfolios/<id>/                                          same, the owner (or a superuser)
    POST /api/app/portfolios/<id>/delete/
    GET  /api/app/organizations/                                            organizations the user can see
    GET  /api/app/organizations/<id>/                                       details, clusters, properties, people
"""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Prefetch, Q
from django.urls import reverse
from rest_framework import status as http
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response

from apps.api.app.navigation import link, link_for_url
from apps.api.app.paging import page_of
from apps.api.app.views import AppAPIView
from apps.core.common.access import can_manage_mappings, get_accessible_properties, user_is_site_owner
from apps.properties.core.attributes import clean_attribute_value, filter_options, filter_property_ids, property_profiles
from apps.properties.core.models import Portfolio, Property, PropertyAttribute, PropertyAttributeValue


def _display(value):
    value = None if value in (None, '') else str(value)
    return value, ({'true': 'Yes', 'false': 'No'}.get(value, value) if value else '')


def _attr(a) -> dict:
    return {'id': a.pk, 'key': a.key, 'label': a.label, 'data_type': a.data_type, 'choices': [str(c) for c in a.choices or []]}


class ProfilesView(AppAPIView):
    PER_PAGE = 100

    def get(self, request):
        from apps.properties.core.scope import get_scope
        user, g = request.user, request.GET
        scope = get_scope(request._request)
        is_owner = user_is_site_owner(user)
        show_inactive = is_owner and g.get('status') == 'inactive'
        inactive = (Property.objects.filter(is_active=False).select_related('organization', 'cluster').order_by('name')
                    if is_owner else Property.objects.none())
        properties = list(inactive) if show_inactive else (scope.properties if scope else [])
        all_ids = [p.id for p in properties]
        attributes = list(PropertyAttribute.objects.filter(organization_id__in={p.organization_id for p in properties}, is_active=True)
                          .order_by('sort_order', 'label'))
        columns, seen = [], set()           # one column per key, even if several organizations define it
        for a in attributes:
            if a.key not in seen:
                seen.add(a.key)
                columns.append(a)
        filterable = [a for a in columns if a.is_filterable]
        options = filter_options(filterable, all_ids)
        keys = {a.key for a in filterable}
        active = {k[2:]: v for k, v in g.items() if k.startswith('f_') and v and k[2:] in keys}
        matching = set(filter_property_ids(all_ids, active))
        q = (g.get('q') or '').strip().lower()
        matched = [p for p in properties if p.id in matching and (not q or q in f'{p.name} {p.code} {p.resort}'.lower())]
        page = Paginator(matched, self.PER_PAGE).get_page(g.get('page'))
        shown = list(page.object_list)
        profiles = property_profiles([p.id for p in shown])
        by_org_key = {(a.organization_id, a.key): a for a in attributes}
        manage = can_manage_mappings(user)
        rows = []
        for p in shown:
            cells = []
            for c in columns:
                a = by_org_key.get((p.organization_id, c.key))
                value, display = _display(profiles.get(p.id, {}).get('attributes', {}).get(c.key))
                cells.append({'attribute': _attr(a) if a else None, 'value': value, 'display': display})
            rows.append({'id': p.pk, 'name': p.name, 'code': p.code, 'resort': p.resort or '', 'is_active': p.is_active,
                         'organization': p.organization.name, 'cluster': p.cluster.name if p.cluster_id else None,
                         'edit_url': reverse('properties:profile-update', args=[p.pk]), 'cells': cells})
        return Response({
            'scope_label': scope.label if scope else '', 'scope_count': len(scope.properties) if scope else 0,
            'columns': [{'key': c.key, 'label': c.label} for c in columns],
            'filters': [{'key': a.key, 'label': a.label, 'data_type': a.data_type, 'options': options[a.key],
                         'selected': active.get(a.key, '')} for a in filterable],
            'rows': rows, 'matched': len(matched), 'show_inactive': show_inactive,
            'inactive_count': inactive.count() if is_owner else 0, 'can_manage': manage,
            'page': {'page': page.number, 'pages': page.paginator.num_pages, 'count': page.paginator.count,
                     'start': page.start_index(), 'end': page.end_index()},
            'links': {'organizations': '/organizations', 'attributes': reverse('properties:attribute-list'),
                      'attribute_new': reverse('properties:attribute-create'), 'property_new': reverse('properties:property-create')},
        })


class ProfileCellView(AppAPIView):
    def post(self, request, pk, attribute_id):
        if not can_manage_mappings(request.user):
            raise PermissionDenied('Only an Owner or Admin changes property attributes.')
        prop = get_accessible_properties(request.user).filter(pk=pk).first()
        attribute = PropertyAttribute.objects.filter(pk=attribute_id, organization_id=getattr(prop, 'organization_id', None), is_active=True).first()
        if prop is None or attribute is None:
            raise NotFound('Property or attribute not found.')
        raw = str(request.data.get('value') or '')
        try:
            value = clean_attribute_value(attribute, raw)
        except ValidationError as exc:
            return Response({'error': ' '.join(exc.messages), 'value': raw}, status=http.HTTP_400_BAD_REQUEST)
        if value is None:
            PropertyAttributeValue.objects.filter(property=prop, attribute=attribute).delete()
        else:
            PropertyAttributeValue.objects.update_or_create(property=prop, attribute=attribute,
                                                            defaults={'value': value, 'updated_by': request.user})
        effective, display = _display(property_profiles([prop.pk]).get(prop.pk, {}).get('attributes', {}).get(attribute.key))
        return Response({'value': effective, 'display': display})


class ReactivateView(AppAPIView):
    def post(self, request, pk):
        if not user_is_site_owner(request.user):
            raise PermissionDenied('Only the site owner activates or deactivates properties.')
        prop = Property.objects.filter(pk=pk).first()
        if prop is None:
            raise NotFound('Property not found.')
        if not prop.is_active:
            prop.is_active = True
            prop.save(update_fields=['is_active', 'updated_at'])
        return Response({'id': prop.pk, 'is_active': True})


# ---------------------------------------------------------------------------------------------- portfolios
def _portfolio_json(p, user) -> dict:
    return {'id': p.pk, 'name': p.name, 'description': p.description, 'is_shared': p.is_shared,
            'owner': p.owner.get_full_name() or p.owner.email if p.owner_id else None,
            'can_edit': p.owner_id == user.pk or user.is_superuser,
            'properties': [{'id': x.pk, 'name': x.name} for x in getattr(p, 'visible_properties', [])]}


def _own_portfolios(user):
    qs = Portfolio.objects.all()
    return qs if user.is_superuser else qs.filter(owner=user)


class PortfoliosView(AppAPIView):
    def get(self, request):
        from apps.properties.core.scope import visible_portfolios
        user, g = request.user, request.GET
        accessible = get_accessible_properties(user)
        portfolios = visible_portfolios(user).select_related('owner')
        q = (g.get('q') or '').strip()
        if q:   # name or description, owner, or a property in it
            inside = accessible.filter(Q(name__icontains=q) | Q(resort__icontains=q))
            portfolios = portfolios.filter(
                Q(name__icontains=q) | Q(description__icontains=q) | Q(owner__first_name__icontains=q)
                | Q(owner__last_name__icontains=q) | Q(owner__email__istartswith=q) | Q(properties__in=inside)).distinct()
        mine = g.get('mine') == '1'
        if mine:
            portfolios = portfolios.filter(owner=user)
        portfolios = portfolios.prefetch_related(Prefetch('properties', queryset=accessible.order_by('name'), to_attr='visible_properties'))
        rows, page = page_of(portfolios, request, 30)
        return Response({'q': q, 'mine': mine, 'page': page, 'items': [_portfolio_json(p, user) for p in rows]})

    def post(self, request):
        return self.save(request, None)

    def save(self, request, instance):
        from apps.properties.core.forms import PortfolioForm
        d = request.data
        data = {'name': d.get('name') or '', 'description': d.get('description') or '', 'is_shared': bool(d.get('is_shared'))}
        form = PortfolioForm(data={**data, 'properties': [str(x) for x in d.get('properties') or []]}, instance=instance, user=request.user)
        if not form.is_valid():
            return Response({'errors': {k: [str(e) for e in v] for k, v in form.errors.items()}}, status=http.HTTP_400_BAD_REQUEST)
        p = form.save(commit=False)
        if instance is None:
            p.owner = request.user
        p.save()
        form.save_m2m()
        return Response({'id': p.pk, 'name': p.name}, status=http.HTTP_201_CREATED if instance is None else http.HTTP_200_OK)


class PortfolioView(PortfoliosView):
    def get(self, request, pk):   # not used: the form endpoint has the data
        return Response(status=http.HTTP_405_METHOD_NOT_ALLOWED)

    def post(self, request, pk):
        instance = _own_portfolios(request.user).filter(pk=pk).first()
        if instance is None:
            raise NotFound('Portfolio not found, or not yours.')
        return self.save(request, instance)


class PortfolioDeleteView(AppAPIView):
    def post(self, request, pk):
        from apps.properties.core.scope import SCOPE_SESSION_KEY
        p = _own_portfolios(request.user).filter(pk=pk).first()
        if p is None:
            raise NotFound('Portfolio not found, or not yours.')
        scope = request.session.get(SCOPE_SESSION_KEY) or {}
        if scope.get('kind') == 'portfolio' and scope.get('id') == p.pk:
            request.session.pop(SCOPE_SESSION_KEY, None)
        p.delete()
        return Response({'deleted': True})


class PortfolioFormView(AppAPIView):
    def get(self, request, pk=None):
        from apps.properties.core.scope import visible_clusters
        instance = None
        if pk:
            instance = _own_portfolios(request.user).filter(pk=pk).first()
            if instance is None:
                raise NotFound('Portfolio not found, or not yours.')
        props = get_accessible_properties(request.user).select_related('organization', 'cluster').order_by('organization__name', 'cluster__name', 'name')
        return Response({
            'portfolio': ({'id': instance.pk, 'name': instance.name, 'description': instance.description, 'is_shared': instance.is_shared,
                           'properties': list(instance.properties.values_list('pk', flat=True))} if instance else None),
            'properties': [{'id': p.pk, 'name': p.name, 'resort': p.resort or '', 'organization': p.organization.name,
                            'organization_id': p.organization_id, 'cluster_id': p.cluster_id} for p in props],
            'clusters': [{'id': c.pk, 'name': c.name, 'organization': c.organization.name} for c in visible_clusters(request.user)],
        })


# ---------------------------------------------------------------------------------------------- organizations
class OrganizationsView(AppAPIView):
    def get(self, request):
        from apps.properties.core.forms import organizations_for
        from apps.properties.core.views import visible_organizations
        user = request.user
        manageable = set(organizations_for(user).values_list('id', flat=True))
        orgs = visible_organizations(user).annotate(
            n_properties=Count('properties', filter=Q(properties__is_active=True), distinct=True),
            n_clusters=Count('clusters', filter=Q(clusters__is_active=True), distinct=True)).order_by('name')
        return Response({
            'can_add': user_is_site_owner(user), 'new': link('properties:organization-create'),
            'items': [{'id': o.pk, 'name': o.name, 'code': o.code, 'is_active': o.is_active, 'properties': o.n_properties,
                       'clusters': o.n_clusters, 'can_edit': o.pk in manageable,
                       'edit': link('properties:organization-update', pk=o.pk)} for o in orgs],
        })


class OrganizationView(AppAPIView):
    def get(self, request, pk):
        from apps.properties.core.forms import can_manage_organization
        from apps.properties.core.views import visible_organizations
        from apps.usermanagement.users.selectors import get_manageable_users
        user = request.user
        org = visible_organizations(user).filter(pk=pk).first()
        if org is None:
            raise NotFound('Organization not found.')
        properties = org.properties.select_related('cluster').order_by('name')
        if not user_is_site_owner(user):
            properties = properties.filter(id__in=get_accessible_properties(user).values('id'))
        people = (get_user_model().objects.filter(organization_assignments__organization=org, organization_assignments__is_active=True)
                  .prefetch_related('groups').distinct().order_by('email'))
        if not user_is_site_owner(user):
            people = people.filter(Q(id__in=get_manageable_users(user).values('id')) | Q(id=user.id))
        can_edit = can_manage_organization(user, org)
        fields = ('legal_name', 'owner_name', 'signatory_name', 'signatory_title', 'signatory_email', 'signatory_phone',
                  'registration_number', 'tax_number', 'contact_email', 'contact_phone', 'headquarters_city',
                  'headquarters_country', 'address', 'description')
        return Response({
            'organization': {'id': org.pk, 'name': org.name, 'code': org.code, 'is_active': org.is_active,
                             'business_type': org.get_business_type_display() if hasattr(org, 'get_business_type_display') else '',
                             **{f: getattr(org, f, '') or '' for f in fields}},
            'clusters': [{'id': c.pk, 'code': c.code, 'name': c.name, 'description': c.description, 'is_active': c.is_active,
                          'properties': c.n, 'edit': link('properties:cluster-update', pk=c.pk)}
                         for c in org.clusters.annotate(n=Count('properties', filter=Q(properties__is_active=True))).order_by('name')],
            'properties': [{'id': p.pk, 'name': p.name, 'resort': p.resort or '', 'is_active': p.is_active,
                            'cluster': p.cluster.name if p.cluster_id else None,
                            'open': link('properties:profile-update', pk=p.pk)} for p in properties],
            'people': [{'name': u.get_full_name() or u.email, 'email': u.email, 'role': u.primary_role or '',
                        'manages': any(g.name in ('Owner', 'Admin') for g in u.groups.all())} for u in people],
            'can_edit': can_edit, 'can_add_users': can_manage_mappings(user),
            'links': {'edit': link('properties:organization-update', pk=org.pk),
                      'cluster_new': link_for_url(reverse('properties:cluster-create') + f'?organization={org.pk}'),
                      'user_new': link('users:create')},
        })
