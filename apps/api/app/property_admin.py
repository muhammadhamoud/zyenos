"""
Properties admin for the Angular app, part 1 of roadmap step 8b: property attributes (list, create, edit, delete, bulk
delete) and the organization and cluster forms (the Django pages properties:attribute-*, organization-create/update,
cluster-create/update).

The Django views do the work: this module sets them up, builds their form, and on a valid post calls the view's own
form_valid, then takes the messages it queued (so they are shown here and not again on a later Django page) and its
redirect as the next page. The permission checks are the views' own: SettingsManageMixin.test_func for attributes,
get_object() for an organization or cluster (PermissionDenied), and the create rules in their dispatch, repeated
in ENTITIES[...]['may_create'].

    GET  /api/app/attributes/?q=&organization=&data_type=&filter=&status=
    POST /api/app/attributes/delete/                    {"ids": [..]}          (Owner/Admin)
    GET  /api/app/entity/<kind>/new/?next=&organization=   kind: attribute | organization | cluster
    POST /api/app/entity/<kind>/new/
    GET  /api/app/entity/<kind>/<id>/
    POST /api/app/entity/<kind>/<id>/
    DELETE /api/app/entity/attribute/<id>/                                     (Owner/Admin)
"""

from django.contrib.messages import get_messages
from rest_framework import status as http
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response

from apps.api.app.forms_json import form_data, form_json
from apps.api.app.navigation import link, link_for_url
from apps.api.app.views import AppAPIView
from apps.core.common.access import can_manage_mappings, user_is_site_owner
from apps.properties.core import views as pv


def _target(url: str | None) -> dict:
    """{route, href}: the Angular route of a Django URL when its page is ported, else the URL."""
    return link_for_url(url)


def _route(route: str) -> dict:
    return {'route': route, 'href': None}


def _may_create_cluster(user):
    from apps.properties.core.forms import organizations_for
    return organizations_for(user).exists()


ENTITIES = {
    'attribute': {
        'create': pv.PropertyAttributeCreateView, 'update': pv.PropertyAttributeUpdateView,
        'may_create': can_manage_mappings, 'may_edit': lambda user, obj: can_manage_mappings(user),
        'refused': 'You can view attributes, but only an Owner or Admin can change them.',
        'wide': ('description', 'choices_text'),
        'title': lambda obj: f'Edit attribute "{obj.label}"' if obj else 'New property attribute',
        'subtitle': 'Your own columns on the property profile. Use them as filters and in SQL / Power BI.',
        'cancel': lambda obj: '/attributes',
    },
    'organization': {
        'create': pv.OrganizationCreateView, 'update': pv.OrganizationUpdateView,
        'may_create': user_is_site_owner, 'refused': 'Only the site team adds organizations.',
        'wide': ('address', 'description'),
        'title': lambda obj: obj.name if obj else 'Add organization',
        'subtitle': 'Its ID, names, owner, signatory and contacts.',
        'cancel': lambda obj: f'/organizations/{obj.pk}' if obj else '/organizations',
    },
    'cluster': {
        'create': pv.ClusterCreateView, 'update': pv.ClusterUpdateView,
        'may_create': _may_create_cluster, 'refused': 'Only the site team or an Owner/Admin of a whole organization adds clusters.',
        'wide': ('description',),
        'title': lambda obj: obj.name if obj else 'Add cluster',
        'subtitle': 'A group of properties inside one organization.',
        'cancel': lambda obj: f'/organizations/{obj.organization_id}' if obj else '/organizations',
    },
}


class EntityFormView(AppAPIView):
    """An attribute, organization or cluster form, through the Django create/update view of that kind."""

    def _setup(self, request, kind, pk):
        spec = ENTITIES.get(kind)
        if spec is None:
            raise NotFound('Unknown form.')
        user = request.user
        view = spec['update' if pk else 'create']()
        view.setup(request._request, **({'pk': pk} if pk else {}))
        if pk:
            if kind == 'attribute':
                obj = view.get_queryset().filter(pk=pk).first()
                if obj is None:
                    raise NotFound('Attribute not found.')
                if not spec['may_edit'](user, obj):
                    raise PermissionDenied(spec['refused'])
            else:
                obj = view.get_object()   # 404, or PermissionDenied when the user may not change it
        else:
            if not spec['may_create'](user):
                raise PermissionDenied(spec['refused'])
            obj = None
        view.object = obj
        return spec, view, obj

    def _form(self, view, data=None):
        kwargs = view.get_form_kwargs()
        kwargs.update(data=data, files=None)
        return view.get_form_class()(**kwargs)

    def _payload(self, request, kind, spec, obj, form):
        nxt = request.query_params.get('next', '')
        return {'kind': kind, 'id': obj.pk if obj else None, 'title': spec['title'](obj), 'subtitle': spec['subtitle'],
                'form': form_json(form, wide=spec['wide']),
                'cancel': _target(nxt) if nxt.startswith('/') and not nxt.startswith('//') else _route(spec['cancel'](obj)),
                'can_delete': kind == 'attribute' and obj is not None}

    def get(self, request, kind, pk=None):
        spec, view, obj = self._setup(request, kind, pk)
        return Response(self._payload(request, kind, spec, obj, self._form(view)))

    def post(self, request, kind, pk=None):
        spec, view, obj = self._setup(request, kind, pk)
        locked = {name for name, f in self._form(view).fields.items() if f.disabled}
        form = self._form(view, form_data({k: v for k, v in request.data.items() if k not in locked}))
        if not form.is_valid():
            return Response(self._payload(request, kind, spec, obj, form), status=http.HTTP_400_BAD_REQUEST)
        response = view.form_valid(form)   # saves, queues its message, redirects where the Django page goes
        messages = [str(m) for m in get_messages(request._request)]
        return Response({'id': view.object.pk, 'message': ' '.join(messages), 'next': _target(response.url)})

    def delete(self, request, kind, pk):
        if kind != 'attribute':
            raise NotFound('Only attributes are deleted here.')
        spec, view, obj = self._setup(request, kind, pk)
        label = obj.label
        obj.delete()
        return Response({'message': f'Attribute "{label}" and its values deleted.', 'next': _route('/attributes')})


class AttributesView(AppAPIView):
    def get(self, request):
        view = pv.PropertyAttributeListView()
        view.setup(request._request)
        view.object_list = view.get_queryset()
        ctx = view.get_context_data()
        manage = can_manage_mappings(request.user)
        return Response({
            'filters': form_json(view.filter_form), 'meta': ctx['meta'], 'total': ctx['total'], 'can_manage': manage,
            'create': link('properties:attribute-create') if manage else None,
            'profiles': link('properties:profile-list'),
            'rows': [{'id': a.pk, 'label': a.label, 'description': a.description or '', 'key': a.key,
                      'type': a.get_data_type_display(), 'choices': [str(c) for c in a.choices or []],
                      'opera': a.get_opera_column_display() if a.opera_column else '', 'filter': a.is_filterable,
                      'values': a.value_count, 'organization': a.organization.name, 'active': a.is_active,
                      'edit': link('properties:attribute-update', pk=a.pk) if manage else None}
                     for a in ctx['attributes']],
        })


class AttributesDeleteView(AppAPIView):
    def post(self, request):
        if not can_manage_mappings(request.user):
            raise PermissionDenied('Only an Owner or Admin deletes attributes.')
        view = pv.PropertyAttributeBulkDeleteView()
        view.setup(request._request)
        level, message = view.delete_ids([int(i) for i in request.data.get('ids') or [] if str(i).isdigit()])
        return Response({'level': level, 'message': message},
                        status=http.HTTP_200_OK if level == 'success' else http.HTTP_400_BAD_REQUEST)
