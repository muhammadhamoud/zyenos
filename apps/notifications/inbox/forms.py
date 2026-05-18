from django import forms

from apps.core.common.forms import StyledFormMixin
from apps.notifications.inbox.models import Notification
from apps.usermanagement.users.selectors import get_manageable_users


class NotificationForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Notification
        fields = ['recipient', 'title', 'message', 'level', 'link_url']

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['recipient'].queryset = get_manageable_users(actor)

