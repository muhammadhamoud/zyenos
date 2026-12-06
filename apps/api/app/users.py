"""
Users and access for the Angular app (the Django pages users:*). Same rules as apps/usermanagement/users/views.py:
only users get_manageable_users() returns (never yourself, never a user who also works outside your properties), the
create and edit forms (UserCreateForm, UserUpdateForm: roles you may give, access only within your own, site team for
the site owner) and the same services.

    GET  /api/app/users/?q=&role=&property=&status=&page=   the list with its filters
    GET  /api/app/users/form/[<id>/]                       what the create / edit form needs
    POST /api/app/users/                                   create: the form's fields; organizations/clusters/properties are id lists
    GET  /api/app/users/<id>/                              one user, with access
    POST /api/app/users/<id>/                              edit
    POST /api/app/users/<id>/toggle-active/
    POST /api/app/users/<id>/send-welcome/                 site owner
    GET  /api/app/users/suggest-username/?email=
"""

from django.db.models import Q
from django.http import QueryDict
from rest_framework import status as http
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response

from apps.api.app.paging import page_of
from apps.api.app.views import AppAPIView
from apps.core.common.access import ALL_ROLE_NAMES, can_manage_users, get_user_property_ids, user_is_site_owner
from apps.usermanagement.users.selectors import get_assignable_properties, get_manageable_users, users_with_access_q
from apps.usermanagement.users.services import send_welcome_again, suggest_username, toggle_active

FIELDS = ['email', 'username', 'first_name', 'last_name', 'display_name', 'job_title', 'phone_number']
LISTS = ['organizations', 'clusters', 'properties']


class UsersAPIView(AppAPIView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not can_manage_users(request.user):
            raise PermissionDenied('You do not have permission to manage users.')

    def managed(self, pk):
        user = get_manageable_users(self.request.user).filter(pk=pk).first()
        if user is None:
            raise NotFound('User not found, or not one you manage.')
        return user


def _access(user) -> list[dict]:
    rows = [{'kind': 'organization', 'name': a.organization.name} for a in user.organization_assignments.all() if a.is_active]
    rows += [{'kind': 'cluster', 'name': a.cluster.name} for a in user.cluster_assignments.all() if a.is_active]
    rows += [{'kind': 'property', 'name': a.property.name} for a in user.property_assignments.all() if a.is_active]
    return rows


def _user_row(u) -> dict:
    return {'id': u.pk, 'email': u.email, 'username': u.username or '', 'name': u.name_or_email, 'role': u.primary_role or '',
            'is_active': u.is_active, 'is_superuser': u.is_superuser, 'last_login': u.last_login, 'access': _access(u)}


class UsersView(UsersAPIView):
    PER_PAGE = 25

    def get(self, request):
        from apps.usermanagement.users.forms import UserFilterForm
        g = request.GET
        users = get_manageable_users(request.user)
        form = UserFilterForm(g or None, actor=request.user)
        if form.is_valid():
            c = form.cleaned_data
            if c.get('q'):
                q = c['q']
                users = users.filter(Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q))
            if c.get('role'):
                users = users.filter(groups__name=c['role'])
            if c.get('property'):
                users = users.filter(users_with_access_q([c['property'].pk]))
            if c.get('status') == 'active':
                users = users.filter(is_active=True)
            elif c.get('status') == 'inactive':
                users = users.filter(is_active=False)
        rows, page = page_of(users.distinct().order_by('email'), request, self.PER_PAGE)
        return Response({
            'filters': {k: g.get(k, '') for k in ('q', 'role', 'property', 'status')},
            'roles': list(ALL_ROLE_NAMES),
            'properties': [{'id': p.pk, 'name': p.name} for p in get_assignable_properties(request.user).order_by('name')],
            'can_send_welcome': user_is_site_owner(request.user),
            'page': page,
            'items': [_user_row(u) for u in rows],
        })

    def post(self, request):
        return save(request, None)


def save(request, instance):
    """Create (instance None) or edit through the Django page's form; the welcome e-mail on create if asked."""
    from apps.usermanagement.users.emails import send_welcome_email
    from apps.usermanagement.users.forms import UserCreateForm, UserUpdateForm
    d = request.data
    data = QueryDict(mutable=True)
    for f in FIELDS + (['password1', 'password2'] if instance is None else []):
        data[f] = d.get(f) or ''
    for f in LISTS:
        data.setlist(f, [str(x) for x in d.get(f) or []])
    data['role'] = d.get('role') or ''
    for f in ('is_active', 'is_site_team', 'send_welcome_email'):
        if d.get(f):
            data[f] = 'on'
    form = (UserCreateForm if instance is None else UserUpdateForm)(data=data, instance=instance, actor=request.user)
    if not form.is_valid():
        return Response({'errors': {k: [str(e) for e in v] for k, v in form.errors.items()}}, status=http.HTTP_400_BAD_REQUEST)
    user = form.save()
    notice, warning = ('User created.' if instance is None else 'User saved.'), ''
    if instance is None and form.cleaned_data.get('send_welcome_email'):
        if send_welcome_email(user, request._request, invited_by=request.user):
            notice += f' Welcome e-mail sent to {user.email}.'
        else:
            warning = f'The user was created, but the welcome e-mail to {user.email} could not be sent.'
    return Response({'id': user.pk, 'notice': notice, 'warning': warning},
                    status=http.HTTP_201_CREATED if instance is None else http.HTTP_200_OK)


class UserView(UsersAPIView):
    def get(self, request, pk):
        u = self.managed(pk)
        n = len(get_user_property_ids(u))
        return Response({**_user_row(u), 'phone_number': u.phone_number or '', 'job_title': u.job_title or '',
                         'date_joined': u.date_joined, 'property_count': n,
                         'can_send_welcome': user_is_site_owner(request.user)})

    def post(self, request, pk):
        return save(request, self.managed(pk))


class UserFormView(UsersAPIView):
    def get(self, request, pk=None):
        from apps.usermanagement.profiles.forms import job_title_groups
        from apps.usermanagement.users.forms import UserCreateForm, UserUpdateForm
        instance = self.managed(pk) if pk else None
        form = UserUpdateForm(instance=instance, actor=request.user) if instance else UserCreateForm(actor=request.user)
        f = form.fields

        def initial(name):
            value = form.initial.get(name, f[name].initial)
            return [int(x) for x in value] if value is not None and not isinstance(value, (str, bool)) else value

        return Response({
            'user': ({**{k: getattr(instance, k) or '' for k in FIELDS}, 'id': instance.pk, 'name': instance.name_or_email,
                      'is_active': instance.is_active, 'is_site_team': instance.is_superuser,
                      'role': instance.primary_role or '', **{k: initial(k) or [] for k in LISTS}} if instance else None),
            'roles': [v for v, _ in f['role'].choices if v],
            'organizations': [{'id': o.pk, 'label': f['organizations'].label_from_instance(o)} for o in f['organizations'].queryset.order_by('name')],
            'clusters': [{'id': c.pk, 'label': f['clusters'].label_from_instance(c), 'organization_id': c.organization_id}
                         for c in f['clusters'].queryset.order_by('organization__name', 'name')],
            'properties': [{'id': p.pk, 'name': p.name, 'resort': p.resort or '', 'organization': p.organization.name,
                            'organization_id': p.organization_id, 'cluster_id': p.cluster_id}
                           for p in f['properties'].queryset.select_related('organization').order_by('organization__name', 'name')],
            'job_titles': job_title_groups(instance.job_title if instance else ''),
            'can_site_team': 'is_site_team' in f,
            'must_give_access': not user_is_site_owner(request.user),
        })


class UserToggleActiveView(UsersAPIView):
    def post(self, request, pk):
        active = toggle_active(self.managed(pk))
        return Response({'is_active': active, 'notice': f'User {"activated" if active else "deactivated"}.'})


class UserSendWelcomeView(UsersAPIView):
    def post(self, request, pk):
        if not user_is_site_owner(request.user):
            raise PermissionDenied('Only the site owner can send the welcome e-mail again.')
        level, message = send_welcome_again(self.managed(pk), request._request, request.user)
        return Response({'level': level, 'message': message})


class UsernameSuggestionView(UsersAPIView):
    def get(self, request):
        return Response({'username': suggest_username(request.GET.get('email', ''))})
