"""Transactional e-mails for user management (HTML in the portal's theme, plus a text part)."""

import logging

from apps.usermanagement.users.selectors import access_summary
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

logger = logging.getLogger(__name__)


def send_welcome_email(user, request, invited_by=None, to=None, fail_silently=True) -> bool:
    """
    Welcome a newly created user: sign-in link, username, role, properties, and a one-time link
    to choose their own password (Django's reset token, valid PASSWORD_RESET_TIMEOUT).
    The password itself is never e-mailed. Returns False (and logs) when sending fails.
    """
    if not user.email:
        return False
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    from apps.core.siteinfo.services import get_site_info
    site = get_site_info()
    app_name = site.site_name
    context = {
        'app_name': app_name,
        'app_slogan': site.slogan,
        'site': site,
        'user': user,
        'first_name': user.first_name or user.display_name or user.username,
        'role': user.primary_role,
        'properties': access_summary(user),
        'login_url': request.build_absolute_uri(reverse('login')),
        'set_password_url': request.build_absolute_uri(reverse('password_reset_confirm', kwargs={'uidb64': uid, 'token': token})),
        'invited_by': (invited_by.name_or_email if invited_by else ''),
        'year': timezone.now().year,
    }
    subject = f'Welcome to {app_name}'
    message = EmailMultiAlternatives(
        subject=subject,
        body=render_to_string('emails/welcome.txt', context),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to or user.email],
    )
    message.attach_alternative(render_to_string('emails/welcome.html', context), 'text/html')
    try:
        message.send()
    except Exception:  # SMTP down or misconfigured: the user is still created.
        if not fail_silently:
            raise
        logger.exception('Welcome e-mail to %s failed', user.email)
        return False
    return True
