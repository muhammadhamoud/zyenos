from zoneinfo import available_timezones

from django import forms

from apps.core.common.forms import StyledFormMixin
from apps.usermanagement.profiles.avatars import delete_file, make_avatar_thumbnail
from apps.usermanagement.profiles.models import JobTitle, Profile
from apps.usermanagement.users.models import User

LOCALE_CHOICES = [('en', 'English'), ('ar', 'العربية (Arabic)')]


def job_title_choices(current: str = ''):
    """Dropdown choices grouped by department; a current value not in the list is kept."""
    groups: dict[str, list] = {}
    for department, name in JobTitle.objects.filter(is_active=True).values_list('department', 'name'):
        groups.setdefault(department or 'Other', []).append((name, name))
    choices = [('', 'Select a job title')] + list(groups.items())
    known = {name for options in groups.values() for name, _ in options}
    if current and current not in known:
        choices.append((current, f'{current} (not in the list)'))
    return choices



def job_title_groups(current: str = '') -> list[dict]:
    """The same choices for the Angular app: [{"group": "Front Office", "options": [..]}, ...]; a current title not in
    the list comes last with group ""."""
    out = []
    for value, label in job_title_choices(current)[1:]:
        if isinstance(label, (list, tuple)):
            out.append({'group': value, 'options': [name for name, _ in label]})
        else:
            out.append({'group': '', 'options': [value]})
    return out


class JobTitleFieldMixin:
    """Turns the User.job_title text field into a dropdown of JobTitle rows (Django admin: Job titles)."""

    def setup_job_title_field(self):
        if 'job_title' not in self.fields:
            return
        current = (getattr(self.instance, 'job_title', '') or '') if getattr(self, 'instance', None) else ''
        field = forms.ChoiceField(required=False, label='Job title', choices=job_title_choices(current))
        field.widget.attrs['class'] = self.select_classes
        self.fields['job_title'] = field


def _timezone_choices(current: str):
    zones = sorted(available_timezones()) or ['UTC', 'Asia/Dubai', 'Europe/London']
    if current and current not in zones:
        zones.insert(0, current)
    return [(zone, zone.replace('_', ' ')) for zone in zones]


class SelfProfileForm(JobTitleFieldMixin, StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'display_name', 'job_title', 'phone_number']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_job_title_field()


class ProfilePreferencesForm(StyledFormMixin, forms.ModelForm):
    avatar_upload = forms.FileField(required=False, label='Photo', widget=forms.FileInput(attrs={'accept': 'image/jpeg,image/png,image/webp,image/gif'}))
    remove_avatar = forms.BooleanField(required=False, label='Remove photo')
    timezone = forms.ChoiceField(choices=[])
    locale = forms.ChoiceField(choices=LOCALE_CHOICES, label='Language')

    class Meta:
        model = Profile
        fields = ['timezone', 'theme_preference', 'locale', 'bio', 'receive_email_notifications', 'receive_product_announcements']
        widgets = {'bio': forms.Textarea(attrs={'rows': 3})}
        labels = {'theme_preference': 'Theme', 'receive_email_notifications': 'E-mail notifications',
                  'receive_product_announcements': 'Product announcements'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['timezone'].choices = _timezone_choices(self.instance.timezone)
        if self.instance.locale and self.instance.locale not in dict(LOCALE_CHOICES):
            self.fields['locale'].choices = LOCALE_CHOICES + [(self.instance.locale, self.instance.locale)]

    def clean_avatar_upload(self):
        upload = self.cleaned_data.get('avatar_upload')
        return make_avatar_thumbnail(upload) if upload else None

    def save(self, commit=True):
        profile = super().save(commit=False)
        thumbnail = self.cleaned_data.get('avatar_upload')
        if thumbnail or self.cleaned_data.get('remove_avatar'):
            delete_file(profile.avatar)  # never keep orphaned originals or old thumbnails
            profile.avatar = None
        if thumbnail:
            profile.avatar.save(f'{profile.user_id}_{thumbnail.name}', thumbnail, save=False)
        if commit:
            profile.save()
        return profile
