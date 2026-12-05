from django import forms
from django.db.models import Count, Q
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, PasswordResetForm, SetPasswordForm

from apps.core.common.access import ALL_ROLE_NAMES, user_is_site_owner
from apps.core.common.forms import StyledFormMixin
from apps.usermanagement.profiles.forms import JobTitleFieldMixin
from apps.core.common.widgets import MultiPicker
from apps.usermanagement.users.selectors import (
    get_assignable_clusters, get_assignable_organizations, get_assignable_properties, get_assignable_roles,
)
from apps.usermanagement.users import throttle
from apps.usermanagement.users.services import (
    suggest_username, sync_user_clusters, sync_user_organizations, sync_user_properties, sync_user_role,
)

User = get_user_model()


class TailwindAuthenticationForm(StyledFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = 'Email or username'

    def clean(self):
        username = self.cleaned_data.get('username') or ''
        if self.request is not None and throttle.is_locked_out(self.request, username):
            raise forms.ValidationError('Too many failed sign-in attempts. Please try again later.', code='locked')
        try:
            cleaned_data = super().clean()
        except forms.ValidationError:
            if self.request is not None:
                throttle.register_failure(self.request, username)
            raise
        if self.request is not None:
            throttle.reset_failures(self.request, username)
        return cleaned_data


class TailwindPasswordResetForm(StyledFormMixin, PasswordResetForm):
    pass


class TailwindSetPasswordForm(StyledFormMixin, SetPasswordForm):
    pass


class TailwindPasswordChangeForm(StyledFormMixin, PasswordChangeForm):
    pass


class UserFilterForm(StyledFormMixin, forms.Form):
    q = forms.CharField(required=False, label='Search')
    role = forms.ChoiceField(required=False, choices=[])
    property = forms.ModelChoiceField(required=False, queryset=None, empty_label='All properties')
    status = forms.ChoiceField(
        required=False,
        choices=[('', 'All statuses'), ('active', 'Active'), ('inactive', 'Inactive')],
    )

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['role'].choices = [('', 'All roles')] + [(role, role) for role in ALL_ROLE_NAMES]
        self.fields['property'].queryset = get_assignable_properties(actor)


class BaseUserManagementForm(JobTitleFieldMixin, StyledFormMixin, forms.ModelForm):
    """
    Role and properties for a managed user. The role list never contains superuser, and the
    property list is the actor's own properties. Owners and Admins must assign at least one
    property, otherwise the new user would fall outside their portfolio.
    """

    role = forms.ChoiceField(required=True)
    organizations = forms.ModelMultipleChoiceField(
        required=False, queryset=None, widget=MultiPicker(search_placeholder='Search organizations…', empty_text='No organization you can assign.'),
        help_text='Every property of the organization, including properties added later.',
    )
    clusters = forms.ModelMultipleChoiceField(
        required=False, queryset=None, widget=MultiPicker(search_placeholder='Search clusters…', empty_text='No cluster you can assign.'),
        help_text='Every property in the cluster, including properties added to it later.',
    )
    properties = forms.ModelMultipleChoiceField(required=False, queryset=None, help_text='Single properties.')

    def __init__(self, *args, actor=None, **kwargs):
        self.actor = actor
        super().__init__(*args, **kwargs)
        self.fields['role'].choices = [('', 'Select role')] + [(role, role) for role in get_assignable_roles(actor)]
        self.fields['organizations'].queryset = get_assignable_organizations(actor).annotate(n=Count('properties', filter=Q(properties__is_active=True)))
        self.fields['organizations'].label_from_instance = lambda o: f'{o.name} · {o.n} propert{"y" if o.n == 1 else "ies"}'
        self.fields['clusters'].queryset = get_assignable_clusters(actor).annotate(n=Count('properties', filter=Q(properties__is_active=True)))
        self.fields['clusters'].label_from_instance = lambda c: f'{c.name} · {c.organization.name} · {c.n} propert{"y" if c.n == 1 else "ies"}'
        self.fields['properties'].queryset = get_assignable_properties(actor)
        self.setup_job_title_field()
        if user_is_site_owner(actor):
            # Only the site team can make someone part of it (superuser: every property and user).
            self.fields['is_site_team'] = forms.BooleanField(
                required=False, label='Site team (superuser)', initial=bool(self.instance.pk and self.instance.is_superuser),
                widget=forms.CheckboxInput(attrs={'class': self.checkbox_classes}),
                help_text='For your own staff: sees and manages every organization, property and user. Role and access below are then not needed.',
            )
        if self.instance.pk:
            self.fields['role'].initial = self.instance.primary_role
            self.fields['organizations'].initial = self.instance.organization_assignments.values_list('organization_id', flat=True)
            self.fields['clusters'].initial = self.instance.cluster_assignments.values_list('cluster_id', flat=True)
            self.fields['properties'].initial = self.instance.property_assignments.values_list('property_id', flat=True)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('is_site_team'):
            self.errors.pop('role', None)  # the site team needs no role
            return cleaned
        if not user_is_site_owner(self.actor) and not any(cleaned.get(n) for n in ('organizations', 'clusters', 'properties')):
            self.add_error('properties', 'Give access to at least one organization, cluster or property.')
        return cleaned

    def _post_clean(self):
        super()._post_clean()
        if 'is_site_team' in self.fields:
            self.instance.is_superuser = bool(self.cleaned_data.get('is_site_team'))

    def save_access(self, instance):
        sync_user_role(instance, self.cleaned_data.get('role'))
        allowed = None if user_is_site_owner(self.actor) else self.fields['organizations'].queryset
        sync_user_organizations(instance, self.cleaned_data.get('organizations', []), assigned_by=self.actor, allowed=allowed)
        allowed = None if user_is_site_owner(self.actor) else self.fields['clusters'].queryset
        sync_user_clusters(instance, self.cleaned_data.get('clusters', []), assigned_by=self.actor, allowed=allowed)
        sync_user_properties(instance, self.cleaned_data.get('properties', []), assigned_by=self.actor)

    def save(self, commit=True):
        instance = super().save(commit)
        if commit:
            self.save_access(instance)
        return instance


class UserCreateForm(BaseUserManagementForm):
    password1 = forms.CharField(label='Password', widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
                                strip=False, help_text='At least 8 characters; not too common, not only numbers, not similar to the name or e-mail.')
    password2 = forms.CharField(label='Confirm password', widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}), strip=False)
    send_welcome_email = forms.BooleanField(
        required=False, initial=True, label='Send a welcome e-mail',
        help_text='Sign-in link, role, properties and a one-time link to choose their own password. The password is never e-mailed.',
    )

    class Meta:
        model = User
        fields = ['email', 'username', 'first_name', 'last_name', 'display_name', 'job_title', 'phone_number', 'is_active']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].required = False
        self.fields['username'].help_text = 'Leave empty to use the part of the e-mail before @ (a number is added if it is taken).'

    def clean_username(self):
        username = (self.cleaned_data.get('username') or '').strip().lower()
        return username or suggest_username(self.cleaned_data.get('email', ''))

    def clean(self):
        cleaned_data = super().clean()
        password1, password2 = cleaned_data.get('password1'), cleaned_data.get('password2')
        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'The two passwords do not match.')
        elif password1:
            try:
                password_validation.validate_password(password1, self.instance)
            except forms.ValidationError as error:
                self.add_error('password1', error)
        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.set_password(self.cleaned_data['password1'])
        if commit:
            instance.save()
            self.save_access(instance)
        return instance


class UserUpdateForm(BaseUserManagementForm):
    class Meta:
        model = User
        fields = ['email', 'username', 'first_name', 'last_name', 'display_name', 'job_title', 'phone_number', 'is_active']
