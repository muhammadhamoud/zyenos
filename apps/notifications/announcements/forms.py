from django import forms

from apps.core.common.forms import StyledFormMixin
from apps.core.common.widgets import ChoiceChips, MultiPicker, RadioChips
from apps.notifications.announcements.models import Announcement
from apps.properties.core.models import Cluster, Organization
from apps.properties.core.selectors import get_accessible_properties
from apps.usermanagement.roles.services import ROLE_NAMES

A = Announcement.Audience
# audience -> the field holding its targets
TARGET_FIELD = {A.ORGANIZATIONS: 'organizations', A.CLUSTERS: 'clusters', A.PROPERTIES: 'properties'}


class AnnouncementForm(StyledFormMixin, forms.ModelForm):
    audience = forms.ChoiceField(choices=A.choices, initial=A.ALL, widget=RadioChips, label='Audience')
    target_roles = forms.MultipleChoiceField(
        required=False,
        choices=[(role, role) for role in ROLE_NAMES],
        widget=ChoiceChips,
        label='Roles',
        help_text='Only users with one of these roles. None selected: every role.',
    )

    class Meta:
        model = Announcement
        fields = ['title', 'body', 'level', 'is_published', 'starts_at', 'ends_at',
                  'audience', 'organizations', 'clusters', 'properties', 'target_roles', 'is_active']

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        properties = get_accessible_properties(actor)
        self.fields['properties'].queryset = properties
        self.fields['organizations'].queryset = Organization.objects.filter(properties__in=properties).distinct().order_by('name')
        self.fields['clusters'].queryset = (Cluster.objects.filter(properties__in=properties).distinct()
                                            .select_related('organization').order_by('organization__name', 'name'))
        for name, noun, label in (('organizations', 'organizations', None),
                                  ('clusters', 'clusters', lambda c: f'{c.organization.name} · {c.name}')):
            field = self.fields[name]
            field.widget = MultiPicker(search_placeholder=f'Search {noun}…', empty_text=f'No {noun} available.')
            if label:
                field.label_from_instance = label
            field.widget.choices = field.choices
        for name in TARGET_FIELD.values():
            self.fields[name].help_text = ''
        self.fields['audience'].help_text = 'Organizations and clusters include every property in them, also ones added later.'
        if self.instance.pk:
            self.fields['target_roles'].initial = self.instance.target_role_list

    def clean(self):
        cleaned = super().clean()
        starts, ends = cleaned.get('starts_at'), cleaned.get('ends_at')
        if starts and ends and ends <= starts:
            self.add_error('ends_at', 'The end must be after the start.')
        audience = cleaned.get('audience')
        target = TARGET_FIELD.get(audience)
        if target and not cleaned.get(target):
            self.add_error(target, 'Choose at least one, or set the audience to All users.')
        for field in TARGET_FIELD.values():  # only the chosen audience's targets are kept
            if field != target:
                cleaned[field] = self.fields[field].queryset.none()
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.target_roles = ','.join(self.cleaned_data.get('target_roles', []))
        if commit:
            instance.save()
            self.save_m2m()
        return instance
