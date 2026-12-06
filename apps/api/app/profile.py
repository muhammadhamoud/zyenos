"""
My profile for the Angular app (the Django page profiles:detail). Same forms as apps/usermanagement/profiles/views.py:
SelfProfileForm (details), ProfilePreferencesForm (preferences + photo), the password change form.

    GET  /api/app/profile/            details, preferences, access and the dropdown choices
    POST /api/app/profile/            multipart: the details and preference fields, avatar_upload, remove_avatar
    POST /api/app/profile/password/   {"old_password", "new_password1", "new_password2"}: stays signed in
"""

from django.contrib.auth import update_session_auth_hash
from rest_framework import status as http
from rest_framework.response import Response

from apps.api.app.views import AppAPIView, user_json
from apps.usermanagement.profiles.forms import (LOCALE_CHOICES, ProfilePreferencesForm, SelfProfileForm,
                                                job_title_choices, _timezone_choices)
from apps.usermanagement.profiles.models import Profile

USER_FIELDS = ['first_name', 'last_name', 'display_name', 'job_title', 'phone_number']
PREF_FIELDS = ['timezone', 'theme_preference', 'locale', 'bio', 'receive_email_notifications', 'receive_product_announcements']


def _errors(*forms) -> dict:
    out = {}
    for form in forms:
        for name, errors in form.errors.items():
            out.setdefault(name, []).extend(str(e) for e in errors)
    return out


def _access(user) -> list[dict]:
    """Organizations (all their properties), clusters and single properties the user is assigned to."""
    rows = [{'kind': 'organization', 'name': a.organization.name}
            for a in user.organization_assignments.select_related('organization') if a.is_active]
    rows += [{'kind': 'cluster', 'name': a.cluster.name} for a in user.cluster_assignments.select_related('cluster') if a.is_active]
    rows += [{'kind': 'property', 'name': a.property.name} for a in user.property_assignments.select_related('property') if a.is_active]
    return rows


def _job_titles(current: str) -> list[dict]:
    """[{"group": "Front Office", "options": [..]}, ...]; a current title not in the list is kept (group "")."""
    out = []
    for value, label in job_title_choices(current)[1:]:
        if isinstance(label, (list, tuple)):
            out.append({'group': value, 'options': [name for name, _ in label]})
        else:
            out.append({'group': '', 'options': [value]})
    return out


def _payload(user) -> dict:
    profile, _ = Profile.objects.get_or_create(user=user)
    return {
        'user': user_json(user),
        'details': {f: getattr(user, f) or '' for f in USER_FIELDS},
        'preferences': {f: getattr(profile, f) for f in PREF_FIELDS},
        'has_avatar': bool(profile.avatar),
        'account': {
            'is_active': user.is_active,
            'is_superuser': user.is_superuser,
            'date_joined': user.date_joined,
            'last_login': user.last_login,
            'access': _access(user),
        },
        'choices': {
            'job_titles': _job_titles(user.job_title or ''),
            'timezones': [z for z, _ in _timezone_choices(profile.timezone)],
            'locales': [{'value': v, 'label': l} for v, l in LOCALE_CHOICES],
            'themes': [{'value': v, 'label': l} for v, l in Profile.ThemePreference.choices],
        },
    }


class ProfileView(AppAPIView):
    def get(self, request):
        return Response(_payload(request.user))

    def post(self, request):
        user = request.user
        profile, _ = Profile.objects.get_or_create(user=user)
        d = request.data
        data = {f: d.get(f, '') for f in USER_FIELDS + PREF_FIELDS}
        for f in ('receive_email_notifications', 'receive_product_announcements', 'remove_avatar'):
            data[f] = str(d.get(f, '')).lower() in ('1', 'true', 'on')
        user_form = SelfProfileForm(data, instance=user)
        prefs_form = ProfilePreferencesForm(data, request.FILES, instance=profile)
        if not (user_form.is_valid() and prefs_form.is_valid()):
            return Response({'errors': _errors(user_form, prefs_form)}, status=http.HTTP_400_BAD_REQUEST)
        user_form.save()
        prefs_form.save()
        user.refresh_from_db()
        return Response(_payload(user))


class ProfilePasswordView(AppAPIView):
    def post(self, request):
        from apps.usermanagement.users.forms import TailwindPasswordChangeForm
        d = request.data
        form = TailwindPasswordChangeForm(request.user, {k: d.get(k, '') for k in ('old_password', 'new_password1', 'new_password2')})
        if not form.is_valid():
            return Response({'errors': _errors(form)}, status=http.HTTP_400_BAD_REQUEST)
        update_session_auth_hash(request._request, form.save())  # stay signed in
        return Response({'changed': True})
