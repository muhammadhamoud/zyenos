from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views import View
from django.views.generic import RedirectView, TemplateView

from apps.core.common.mixins import BreadcrumbMixin
from apps.usermanagement.profiles.forms import ProfilePreferencesForm, SelfProfileForm
from apps.usermanagement.profiles.models import Profile
from apps.usermanagement.users.forms import TailwindPasswordChangeForm


class ProfileView(LoginRequiredMixin, BreadcrumbMixin, TemplateView):
    """
    One page for your own profile: photo, details, preferences and password are shown and
    edited in place. POST `action=profile` saves details + preferences (+ photo); POST
    `action=password` changes the password. Role and properties are read-only here.
    """

    template_name = 'users/profile.html'

    def _forms(self, data=None, files=None, action=None):
        profile, _ = Profile.objects.get_or_create(user=self.request.user)
        bind = action == 'profile'
        return {
            'user_form': SelfProfileForm(data if bind else None, instance=self.request.user),
            'preferences_form': ProfilePreferencesForm(data if bind else None, files if bind else None, instance=profile),
            'password_form': TailwindPasswordChangeForm(self.request.user, data if action == 'password' else None),
        }

    def get(self, request, *args, **kwargs):
        return self.render_to_response(self.get_context_data(**self._forms()))

    def post(self, request, *args, **kwargs):
        action = request.POST.get('action')
        forms = self._forms(request.POST, request.FILES, action)
        if action == 'profile' and forms['user_form'].is_valid() and forms['preferences_form'].is_valid():
            forms['user_form'].save()
            forms['preferences_form'].save()
            messages.success(request, 'Profile saved.')
            return redirect('profiles:detail')
        if action == 'password' and forms['password_form'].is_valid():
            user = forms['password_form'].save()
            update_session_auth_hash(request, user)  # stay signed in
            messages.success(request, 'Password changed.')
            return redirect('profiles:detail')
        return self.render_to_response(self.get_context_data(**forms, password_open=(action == 'password')))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['profile'] = self.request.user.profile
        context['managed_user'] = self.request.user  # for users/partials/access_badges.html
        context['breadcrumbs'] = [('Dashboard', reverse('analytics:metrics')), ('My profile', '')]
        return context


class ProfileEditRedirectView(LoginRequiredMixin, RedirectView):
    """Old /profile/edit/ and /profile/password/ links: everything is on /profile/ now."""

    pattern_name = 'profiles:detail'


class ThemePreferenceView(LoginRequiredMixin, View):
    """POST theme=light|dark|system from the header toggle: saved on the profile so it follows the user."""

    http_method_names = ['post']

    def post(self, request, *args, **kwargs):
        theme = request.POST.get('theme')
        if theme == 'auto':
            theme = Profile.ThemePreference.SYSTEM
        if theme not in Profile.ThemePreference.values:
            return JsonResponse({'error': 'theme must be light, dark or system'}, status=400)
        profile, _ = Profile.objects.get_or_create(user=request.user)
        profile.theme_preference = theme
        profile.save(update_fields=['theme_preference'])
        return JsonResponse({'theme': theme})
