from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailOrUsernameModelBackend(ModelBackend):
    """Authenticate with either the e-mail address or the username (case-insensitive)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = (username or kwargs.get('email') or '').strip()
        if not identifier or not password:
            return None
        UserModel = get_user_model()
        # E-mail wins over username so one person's username can never shadow another's e-mail.
        user = (
            UserModel._default_manager.filter(email__iexact=identifier).first()
            or UserModel._default_manager.filter(username__iexact=identifier).first()
        )
        if user is None:
            UserModel().set_password(password)  # same hashing cost as a real check (timing)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
