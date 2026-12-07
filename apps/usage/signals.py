"""Record every sign-in and failed sign-in (apps.usage.models.SignIn). Never breaks signing in."""
import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.db.models import Q
from django.dispatch import receiver

log = logging.getLogger(__name__)


def _meta(request):
    if request is None:
        return None, ''
    # REMOTE_ADDR only (as the login throttle): X-Forwarded-For can be set by the client.
    return request.META.get('REMOTE_ADDR') or None, (request.META.get('HTTP_USER_AGENT') or '')[:255]


@receiver(user_logged_in, dispatch_uid='usage_sign_in')
def signed_in(sender, request, user, **kwargs):
    from .models import SignIn
    try:
        ip, ua = _meta(request)
        SignIn.objects.create(user=user, username=(user.email or user.get_username())[:254], success=True,
                              ip_address=ip, user_agent=ua)
    except Exception:
        log.exception('usage: sign-in not recorded')


@receiver(user_login_failed, dispatch_uid='usage_sign_in_failed')
def sign_in_failed(sender, credentials, request=None, **kwargs):
    from .models import SignIn
    try:
        credentials = credentials or {}
        name = str(credentials.get('username') or credentials.get('email') or '').strip()[:254]
        user = get_user_model().objects.filter(Q(email__iexact=name) | Q(username__iexact=name)).first() if name else None
        ip, ua = _meta(request)
        SignIn.objects.create(user=user, username=name, success=False, ip_address=ip, user_agent=ua)
    except Exception:
        log.exception('usage: failed sign-in not recorded')
