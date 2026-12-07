"""
Sign-in and account pages of the Angular app (/app/login, /app/password-reset, /app/reset/<uid>/<token>, …).

The same rules as the Django pages (apps/usermanagement/users/auth_urls.py), with the same forms: the sign-in form
locks out after LOGIN_FAILURE_LIMIT failures per user and IP (TailwindAuthenticationForm), the reset form sends the
same e-mails (SitePasswordResetView's context), and a password link is checked with Django's token generator, so it
works once and expires after PASSWORD_RESET_TIMEOUT. These endpoints are open (AllowAny) but still need the CSRF token:
GET auth/ sets the cookie.
"""

from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.middleware.csrf import get_token
from django.utils.encoding import force_str
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_decode
from django.views.decorators.debug import sensitive_post_parameters
from django.utils.decorators import method_decorator
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from apps.api.app.views import AppAPIView

HOME = '/app/'


def site_json() -> dict:
    """What the account pages show around the box: logo, name, sign-in texts, footer (Django admin > Site information)."""
    from django.templatetags.static import static
    from apps.core.siteinfo.services import get_site_info
    s = get_site_info()
    return {
        'name': s.site_name, 'slogan': s.slogan,
        'logo_url': s.logo_url or None, 'logo_dark_url': s.logo_dark_url or None, 'logo_mark_url': static('img/logo-mark.svg'),
        'sign_in_title': s.sign_in_title, 'sign_in_text': s.sign_in_text, 'support_email': s.support_email,
        'security_notice': s.security_notice, 'legal_notice': s.legal_notice, 'monitoring_notice': s.monitoring_notice,
        'copyright_line': s.copyright_line,
        'terms': {'href': s.terms_link, 'external': bool(s.terms_url)},
        'privacy': {'href': s.privacy_link, 'external': bool(s.privacy_url)},
    }


def safe_next(request, value) -> str:
    """Where to go after signing in: a path on this site, else the app's start page (no open redirect)."""
    value = (value or '').strip()
    if value.startswith('/') and url_has_allowed_host_and_scheme(value, allowed_hosts={request.get_host()},
                                                                 require_https=request.is_secure()):
        return value
    return HOME


def _errors(form) -> dict:
    return {'errors': {k: [str(m) for m in v] for k, v in form.errors.items()}}


class OpenAPIView(AppAPIView):
    """Open to signed-out visitors. DRF checks CSRF only for a signed-in session, so a change is checked here too."""

    permission_classes = [AllowAny]

    def initial(self, request, *args, **kwargs):
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            SessionAuthentication().enforce_csrf(request)
        super().initial(request, *args, **kwargs)


class AuthStateView(OpenAPIView):
    """GET: signed in or not, the site texts, and the CSRF cookie for the forms."""

    def get(self, request):
        get_token(request)
        user = request.user
        return Response({
            'authenticated': bool(user.is_authenticated),
            'next': safe_next(request, request.GET.get('next')),
            'site': site_json(),
            'password_help': _password_help(),
        })


def _password_help() -> list[str]:
    from django.contrib.auth.password_validation import password_validators_help_texts
    return list(password_validators_help_texts())


@method_decorator(sensitive_post_parameters('password'), name='dispatch')
class LoginView(OpenAPIView):
    """POST {username, password, next}: signs in with the Django form (and its lock-out), answers {next}."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        from apps.usermanagement.users.forms import TailwindAuthenticationForm
        form = TailwindAuthenticationForm(request, data={'username': request.data.get('username', ''),
                                                         'password': request.data.get('password', '')})
        if not form.is_valid():
            return Response(_errors(form), status=400)
        login(request, form.get_user())
        get_token(request)   # a new CSRF token comes with the new session
        return Response({'next': safe_next(request, request.data.get('next'))})


class LogoutView(OpenAPIView):
    """POST: ends the session (Django's LogoutView does the same for the Django menu)."""

    def post(self, request):
        logout(request)
        return Response({'next': '/app/signed-out'})


class PasswordResetView(OpenAPIView):
    """POST {email}: sends the reset e-mail if an active account uses it. Always the same answer (no account probing)."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        from apps.core.siteinfo.services import get_site_info
        from apps.usermanagement.users.forms import TailwindPasswordResetForm
        form = TailwindPasswordResetForm(data={'email': request.data.get('email', '')})
        if not form.is_valid():
            return Response(_errors(form), status=400)
        site = get_site_info()
        form.save(
            request=request, use_https=request.is_secure(),
            from_email=None,
            subject_template_name='registration/password_reset_subject.txt',
            email_template_name='registration/password_reset_email.html',
            html_email_template_name='registration/password_reset_email_html.html',
            extra_email_context={'app_name': site.site_name, 'app_slogan': site.slogan, 'site': site},
        )
        return Response({'next': '/app/password-reset/sent'})


def _link_user(uidb64, token):
    """The user of a password link, or None when the link is wrong, used or expired."""
    User = get_user_model()
    try:
        user = User._default_manager.get(pk=force_str(urlsafe_base64_decode(uidb64)))
    except (TypeError, ValueError, OverflowError, User.DoesNotExist, ValidationError):
        return None
    return user if default_token_generator.check_token(user, token) else None


@method_decorator(sensitive_post_parameters('new_password1', 'new_password2'), name='dispatch')
class PasswordSetView(OpenAPIView):
    """GET: is the link still good. POST {new_password1, new_password2}: saves the password (Django's SetPasswordForm)."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def get(self, request, uidb64, token):
        get_token(request)
        return Response({'valid': _link_user(uidb64, token) is not None})

    def post(self, request, uidb64, token):
        from apps.usermanagement.users.forms import TailwindSetPasswordForm
        user = _link_user(uidb64, token)
        if user is None:
            return Response({'valid': False, 'errors': {'__all__': ['This link no longer works.']}}, status=400)
        form = TailwindSetPasswordForm(user, data={'new_password1': request.data.get('new_password1', ''),
                                                   'new_password2': request.data.get('new_password2', '')})
        if not form.is_valid():
            return Response({'valid': True, **_errors(form)}, status=400)
        form.save()
        if request.user.is_authenticated and request.user.pk == user.pk:
            update_session_auth_hash(request, user)
        return Response({'next': '/app/reset/complete'})
