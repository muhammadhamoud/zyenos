from django import forms
from django.db import transaction
from django.db.models import Count, Q
from django.core.exceptions import ValidationError
from django.utils.text import slugify

from apps.core.common.access import get_accessible_properties, user_is_admin, user_is_site_owner
from apps.core.common.reference import (
    DEFAULT_COUNTRY,
    DEFAULT_CURRENCY,
    DEFAULT_TIMEZONE,
    country_choices,
    currency_choices,
    normalize_country,
    timezone_choices,
)
from apps.core.common.forms import StyledFormMixin
from apps.core.common.widgets import MultiPicker, SearchSelect
from apps.properties.core.attributes import clean_attribute_value
from apps.properties.core.models import (
    Cluster, Organization, Portfolio, Property, PropertyAttribute, PropertyAttributeValue,
)


def organizations_for(user):
    """Organizations a user may put properties in: all for the site team, otherwise those granted whole."""
    if user_is_site_owner(user):
        return Organization.objects.filter(is_active=True)
    if not user_is_admin(user):
        return Organization.objects.none()
    return Organization.objects.filter(is_active=True, user_access__user=user, user_access__is_active=True).distinct()


def can_create_properties(user) -> bool:
    """Properties are created (and deactivated) by the site owner only."""
    return user_is_site_owner(user)


# Property details only the site owner changes. Owners/Admins edit the rest (name, type, city, the
# cluster within its organization) and the attribute values.
SITE_OWNER_FIELDS = ('organization', 'code', 'resort', 'total_rooms', 'is_active')


def can_manage_organization(user, organization) -> bool:
    """Edit an organization's details and clusters: the site team, or an Owner/Admin holding the whole organization."""
    return organization is not None and organizations_for(user).filter(pk=organization.pk).exists()


# Property field -> Opera config.property_def column. Filled from Opera and locked when Opera has a value.
OPERA_LOCKED = {'resort': 'resort', 'country': 'country_code', 'currency': 'currency_code', 'timezone': 'timezone_region'}
# Prefilled from Opera on creation, still editable (the portal name can be shorter than Opera's). total_rooms is the
# sellable room count of the latest daily file (<KWARGS> NUMBER_ROOMS, config.extract_runs), not a property_def column.
OPERA_PREFILL = {'name': 'name', 'city': 'city', 'total_rooms': 'total_rooms'}
# Where a new property's mappings (groups, categories, standard codes per domain) come from.
# (The service also knows 'standard', USALI Standard whatever the organization uses: an organization now picks
# USALI Standard as its standard mapping instead, so the pages no longer offer it.)
MAPPING_SOURCES = [
    ('peers', 'Organization standard', "The mappings of the organization chosen as its standard (USALI Standard or a "
                                       "sister organization, set on the organization). Codes are mapped like its other properties map them."),
    ('property', 'Copy from a property', "One property's groups, categories and standard codes, "
                                          'and its codes mapped the same way.'),
    ('none', 'Start empty', 'Only the codes from the PMS; build the mappings later in Settings > Mappings.'),
]


def standard_mapping_label(organization) -> str:
    """What an organization's new properties copy, in words (the Mappings section of a new property)."""
    tmpl, std = getattr(organization, 'mapping_template', None), getattr(organization, 'standard_organization', None)
    if tmpl is not None:
        return f'{tmpl.name} ({tmpl.resort or tmpl.code})'
    if std is not None:
        return std.name
    from apps.settings.mappings.services.standard_org import standard_property
    usali = standard_property()
    return 'not chosen yet: its best-mapped property' + (f', else {usali.name}' if usali else '')


DETAIL_ROWS = [
    ('organization',), ('cluster',), ('name',), ('code',), ('resort',),
    ('property_type',), ('city',), ('country',), ('currency',), ('timezone',), ('total_rooms',), ('is_active',),
]


class PropertyForm(StyledFormMixin, forms.ModelForm):
    """
    Create/edit a property. A property starts from its Opera resort (config.property_def): the resort
    code, country, currency and time zone come from Opera and cannot be changed here. Country,
    currency and time zone lists come from Opera (config.country, config.foreign_currency) and IANA.

    `user` limits the organizations: the site team picks any or creates one; an Owner/Admin picks
    among organizations granted to them whole. Others cannot use this form.
    """

    country = forms.ChoiceField(label='Country', required=False)
    currency = forms.ChoiceField(label='Currency')
    timezone = forms.ChoiceField(label='Time zone')
    class Meta:
        model = Property
        fields = ['organization', 'cluster', 'name', 'code', 'resort', 'property_type', 'city', 'country', 'currency', 'timezone',
                  'total_rooms', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Property name'}),
            'code': forms.TextInput(attrs={'placeholder': 'Unique code, e.g. DXBJV'}),
            'resort': forms.TextInput(attrs={'placeholder': 'PMS resort code'}),
            'city': forms.TextInput(attrs={'placeholder': 'City'}),
            'total_rooms': forms.NumberInput(attrs={'min': '0'}),
        }
        help_texts = {'resort': 'The RESORT code used in the PMS extract files.'}

    def __init__(self, *args, user=None, opera=None, manual=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.user, self.opera, self.manual = user, opera or {}, manual
        self.original_organization_id = self.instance.organization_id if self.instance.pk else None
        allowed = organizations_for(user)
        organization = self.fields['organization']
        organization.required = False
        organization.empty_label = 'Choose an organization'
        current_held = not self.instance.pk or allowed.filter(pk=self.instance.organization_id).exists()
        if self.instance.pk and not current_held:
            # Not this user's organization to move: organization and cluster stay as they are.
            organization.queryset = Organization.objects.filter(pk=self.instance.organization_id)
            organization.disabled = True
            organization.help_text = 'Only the site team or an Owner/Admin of the whole organization can change it.'
            clusters = Cluster.objects.filter(organization_id=self.instance.organization_id)
        else:
            organization.queryset = allowed
            clusters = Cluster.objects.filter(organization__in=allowed)
        if organization.disabled:
            self.fields['cluster'].disabled = True
        self.fields['cluster'].queryset = clusters.filter(is_active=True).select_related('organization')
        self.fields['cluster'].label_from_instance = lambda c: f'{c.name} · {c.organization.name}'
        self.fields['cluster'].empty_label = 'No cluster'
        self.site_owner_locked = []
        if self.instance.pk and not user_is_site_owner(user):
            # Owners/Admins: the property stays in its organization; its cluster may change within it.
            for name in SITE_OWNER_FIELDS:
                if name in self.fields:
                    self.fields[name].disabled = True
                    self.fields[name].help_text = 'Only the site owner can change this.'
                    self.site_owner_locked.append(name)
            organization.queryset = Organization.objects.filter(pk=self.instance.organization_id)
            if can_manage_organization(user, self.instance.organization):
                self.fields['cluster'].disabled = False
                self.fields['cluster'].queryset = (Cluster.objects.filter(organization_id=self.instance.organization_id, is_active=True)
                                                   .select_related('organization'))
            else:
                self.fields['cluster'].disabled = True
        self.can_add_organization = user_is_site_owner(user)
        self.can_add_cluster = not self.fields['cluster'].disabled and allowed.exists()
        for name, hint in (('organization', 'Search organizations…'), ('cluster', 'Search clusters…')):
            field = self.fields[name]
            field.widget = SearchSelect(attrs={'class': self.select_classes}, choices=field.choices, search_placeholder=hint)
        instance = self.instance
        country = normalize_country(instance.country) if instance.pk else DEFAULT_COUNTRY
        currency = (instance.currency or DEFAULT_CURRENCY) if instance.pk else DEFAULT_CURRENCY
        zone = (instance.timezone or DEFAULT_TIMEZONE) if instance.pk else DEFAULT_TIMEZONE
        for name, choices, initial, hint in (
            ('country', [('', 'Select a country')] + country_choices(country), country, 'Search countries…'),
            ('currency', currency_choices(currency), currency, 'Search currencies…'),
            ('timezone', timezone_choices(zone), zone, 'Search time zones…'),
        ):
            field = self.fields[name]
            field.choices = choices
            field.widget = SearchSelect(attrs={'class': self.select_classes}, choices=choices, search_placeholder=hint)
            self.initial[name] = initial
        self._lock_opera_fields()
        if not self.instance.pk:
            self._add_mapping_fields()
        if manual and not self.instance.pk:
            self.fields['resort'].help_text = ('The RESORT code its PMS extract files will use, if any. '
                                               'Once a file arrives, the loader fills its data under this code.')

    def _add_mapping_fields(self):
        """The Mappings section of a new property: a source, the property to copy from, the domains."""
        from apps.core.common.access import get_accessible_properties
        from apps.settings.mappings.services.standardize import hierarchy_domains

        self.mapping_sources = MAPPING_SOURCES
        self.fields['mapping_source'] = forms.ChoiceField(
            label='Mappings from', choices=[(k, label) for k, label, _ in MAPPING_SOURCES], initial='peers',
            required=False, widget=forms.RadioSelect)   # not sent: the organization standard, every domain
        props = get_accessible_properties(self.user).order_by('organization__name', 'name')
        self.fields['mapping_from'] = forms.ModelChoiceField(
            label='Property to copy from', queryset=props, required=False, empty_label='Choose a property')
        self.fields['mapping_from'].label_from_instance = lambda p: f'{p.name} ({p.resort or p.code}) · {p.organization.name}'
        self.fields['mapping_from'].widget = SearchSelect(attrs={'class': self.select_classes},
                                                          choices=self.fields['mapping_from'].choices,
                                                          search_placeholder='Search properties…')
        domains = [(d.key, d.label.strip()) for d in hierarchy_domains()]
        self.fields['mapping_domains'] = forms.MultipleChoiceField(
            label='Domains', choices=domains, initial=[k for k, _ in domains], required=False,
            widget=forms.CheckboxSelectMultiple(attrs={'class': self.checkbox_classes}))

    MAPPING_FIELDS = ('mapping_source', 'mapping_from', 'mapping_domains')

    def detail_fields(self):
        return [f for f in self.visible_fields() if f.name not in self.MAPPING_FIELDS]

    def mapping_choice(self) -> dict:
        """For onboard_property: source, template and domain keys (empty if the form has no Mappings section)."""
        if 'mapping_source' not in self.fields:
            return {}
        source = self.cleaned_data.get('mapping_source') or 'peers'
        return {'source': source, 'template': self.cleaned_data.get('mapping_from') if source == 'property' else None,
                'domain_keys': self.cleaned_data.get('mapping_domains') or None}

    def clean_resort(self):
        # Several properties may share a resort (the code tells them apart; code + resort are unique).
        resort = (self.cleaned_data.get('resort') or '').strip().upper()
        if not resort:
            return resort
        if self.manual and not self.instance.pk:
            from apps.properties.core.attributes import opera_resorts_to_set_up
            if any((r.get('resort') or '').upper() == resort for r in opera_resorts_to_set_up()):
                raise ValidationError(f'{resort} is in the PMS: set it up from the PMS list instead, so its country, '
                                      'currency and time zone follow the PMS.')
        return resort

    def clean_code(self):
        code = (self.cleaned_data.get('code') or '').strip()
        others = Property.objects.filter(code__iexact=code)
        if self.instance.pk:
            others = others.exclude(pk=self.instance.pk)
        if code and others.exists():
            raise ValidationError(f'Code {code} is already used by another property.')
        return code

    def _lock_opera_fields(self):
        """Resort is the Opera key: fixed once set. Country, currency and time zone follow Opera when it has them."""
        opera = self.opera
        if not self.instance.pk:
            for name, column in OPERA_PREFILL.items():
                if opera.get(column):
                    self.initial[name] = opera[column]
        for name, column in OPERA_LOCKED.items():
            value = opera.get(column)
            if name == 'resort' and (self.instance.pk or value):
                value = value or self.instance.resort
            elif not value:
                continue
            field = self.fields[name]
            if name == 'country':
                value = normalize_country(value)
            if name in ('country', 'currency', 'timezone'):
                choices = {'country': country_choices, 'currency': currency_choices, 'timezone': timezone_choices}[name](value)
                field.choices = ([('', 'Select a country')] if name == 'country' else []) + choices
                field.widget.choices = field.choices
            self.initial[name] = value
            field.disabled = True
            field.help_text = (f'From the PMS ({column}); the PMS key cannot change.' if name == 'resort'
                               else f'From the PMS ({column}); change it in the PMS.')

    def rows(self):
        """For the pen-to-edit layout: per row the bound fields, a display text and whether it is locked."""
        out = []
        for names in DETAIL_ROWS:
            names = [n for n in names if n in self.fields]
            if not names:
                continue
            bound = self[names[0]]
            out.append({
                'name': names[0], 'label': bound.label, 'fields': [self[n] for n in names],
                'display': self._display(bound), 'locked': bound.field.disabled,
                'errors': any(self[n].errors for n in names),
                'add': {'organization': 'organization', 'cluster': 'cluster'}.get(names[0]) if (
                    names[0] == 'organization' and self.can_add_organization or names[0] == 'cluster' and self.can_add_cluster) else None,
            })
        return out

    @staticmethod
    def _display(bound):
        value = bound.value()
        if isinstance(bound.field, forms.BooleanField):
            return 'Yes' if value else 'No'
        if value in (None, ''):
            return ''
        if isinstance(bound.field, forms.ChoiceField):  # also ModelChoiceField
            for key, label in bound.field.choices:
                if str(key) == str(value):
                    return str(label)
        return str(value)

    def clean(self):
        cleaned_data = super().clean()
        organization = cleaned_data.get('organization')
        cluster = cleaned_data.get('cluster')
        name = cleaned_data.get('name')

        if not organization:
            self.add_error('organization', 'Choose an organization, or add one with "Add organization".')
        source = cleaned_data.get('mapping_source')
        if source == 'property' and not cleaned_data.get('mapping_from'):
            self.add_error('mapping_from', 'Choose the property whose mappings to copy.')
        if source and source != 'none' and not cleaned_data.get('mapping_domains'):
            self.add_error('mapping_domains', 'Tick at least one domain, or choose "Start empty".')
        elif cluster and cluster.organization_id != organization.pk:
            self.add_error('cluster', f'{cluster.name} belongs to {cluster.organization.name}, not to the chosen organization.')

        if organization and name:
            slug = slugify(f'{organization.code}-{name}')
            qs = Property.objects.filter(slug=slug)

            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)

            if qs.exists():
                self.add_error(
                    'name',
                    f'A property with this generated slug already exists: "{slug}". Please change the property name.'
                )

        return cleaned_data

    @transaction.atomic
    def save(self, commit=True):
        organization = self.cleaned_data['organization']
        previous_org_id = self.original_organization_id  # the instance already carries the posted one
        if self.instance.cluster_id and self.instance.cluster.organization_id != organization.pk:  # cluster of the old organization
            self.instance.cluster = None
        instance = super().save(commit)
        if commit and previous_org_id and previous_org_id != organization.pk:
            self.moved = move_property_to_organization(instance, previous_org_id)
        return instance


def organization_code(name: str) -> str:
    """'The First Group' -> 'THE-FIRST-GROUP' (unique code, max 40)."""
    return slugify(name).upper()[:40] or 'ORG'


def move_property_to_organization(prop, previous_org_id) -> dict:
    """
    After a property changes organization: its attribute values move to the new organization's
    attribute with the same key (copied from the old definition when the new one has none), and
    it leaves portfolios of the old organization (a portfolio holds one organization's properties).
    """
    copied = 0
    for value in PropertyAttributeValue.objects.filter(property=prop).select_related('attribute'):
        old = value.attribute
        if old.organization_id == prop.organization_id:
            continue
        target = PropertyAttribute.objects.filter(organization_id=prop.organization_id, key=old.key).first()
        if target is None:
            target = PropertyAttribute.objects.create(
                organization_id=prop.organization_id, key=old.key, label=old.label, description=old.description,
                data_type=old.data_type, choices=old.choices, opera_column=old.opera_column,
                is_filterable=old.is_filterable, sort_order=old.sort_order, is_active=old.is_active,
            )
            copied += 1
        value.attribute = target
        value.save(update_fields=['attribute'])
    portfolios = list(prop.portfolios.exclude(organization_id=prop.organization_id))
    for portfolio in portfolios:
        portfolio.properties.remove(prop)
    return {'attributes_copied': copied, 'portfolios_left': len(portfolios)}


class PortfolioForm(StyledFormMixin, forms.ModelForm):
    """Members are limited to the user's accessible properties, all in one organization."""

    properties = forms.ModelMultipleChoiceField(queryset=Property.objects.none(), widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Portfolio
        fields = ['name', 'description', 'properties', 'is_shared']
        labels = {'is_shared': 'Share with everyone in the organization'}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['properties'].queryset = (get_accessible_properties(user).select_related('organization', 'cluster')
                                              .order_by('organization__name', 'cluster__name', 'name'))
        self.fields['properties'].widget.attrs['class'] = 'h-4 w-4 rounded border-slate-300 text-blue-600'
        # For the picker's cluster filter (portfolio_form.html): clusters with properties the user can see.
        from apps.properties.core.scope import visible_clusters
        self.cluster_choices = list(visible_clusters(user)) if user is not None else []

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        owner = self.instance.owner if self.instance.pk else self.user
        if Portfolio.objects.filter(owner=owner, name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('You already have a portfolio with this name.')
        return name

    def clean_properties(self):
        properties = self.cleaned_data['properties']
        organizations = {p.organization_id for p in properties}
        if len(organizations) > 1:
            raise forms.ValidationError('All properties in a portfolio must belong to the same organization.')
        return properties

    def save(self, commit=True):
        portfolio = super().save(commit=False)
        properties = self.cleaned_data['properties']
        if not portfolio.pk:
            portfolio.owner = self.user
        if properties:
            portfolio.organization_id = properties[0].organization_id
        if commit:
            portfolio.save()
            # Keep members the editor cannot see (another user's shared portfolio edited by an admin).
            hidden = portfolio.properties.exclude(id__in=self.fields['properties'].queryset.values('id'))
            portfolio.properties.set([*properties, *hidden])
        return portfolio


class PropertyAttributeForm(StyledFormMixin, forms.ModelForm):
    """Define a profile column. Choices are typed one per line."""

    choices_text = forms.CharField(
        label='Choices', required=False, widget=forms.Textarea(attrs={'rows': 4}),
        help_text='Choice attributes only: one allowed value per line.',
    )

    class Meta:
        model = PropertyAttribute
        fields = ['organization', 'label', 'key', 'description', 'data_type', 'choices_text', 'opera_column',
                  'is_filterable', 'sort_order', 'is_active']
        labels = {'key': 'Key', 'opera_column': 'Default from PMS property_def', 'is_filterable': 'Use as filter'}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        org_ids = get_accessible_properties(user).values('organization_id')
        self.fields['organization'].queryset = Organization.objects.filter(id__in=org_ids)
        self.fields['key'].required = False
        self.fields['key'].help_text = 'Name used in SQL / Power BI. Leave empty to derive it from the label.'
        if self.instance.pk:
            self.fields['choices_text'].initial = '\n'.join(str(c) for c in self.instance.choices or [])
            self.fields['organization'].disabled = True

    def clean(self):
        cleaned = super().clean()
        choices = [line.strip() for line in (cleaned.get('choices_text') or '').splitlines() if line.strip()]
        if cleaned.get('data_type') == PropertyAttribute.DataType.CHOICE and not choices:
            self.add_error('choices_text', 'A choice attribute needs at least one value.')
        cleaned['choices'] = list(dict.fromkeys(choices))
        key = slugify(cleaned.get('key') or cleaned.get('label') or '').replace('-', '_')
        organization = cleaned.get('organization') or getattr(self.instance, 'organization', None)
        if key and organization and PropertyAttribute.objects.filter(
                organization=organization, key=key).exclude(pk=self.instance.pk).exists():
            self.add_error('key', f'The key "{key}" is already used in this organization.')
        cleaned['key'] = key
        return cleaned

    def save(self, commit=True):
        self.instance.choices = self.cleaned_data['choices']
        self.instance.key = self.cleaned_data['key']
        return super().save(commit)


class PropertyProfileForm(StyledFormMixin, forms.Form):
    """One field per active attribute of the property's organization. Empty = use the Opera default."""

    def __init__(self, *args, property_obj, attributes, opera=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.property_obj, self.attributes = property_obj, list(attributes)
        stored = {v.attribute_id: v.value for v in property_obj.attribute_values.all()}
        opera = opera or {}
        for attribute in self.attributes:
            field = self._field_for(attribute)
            field.required = False
            field.label = attribute.label
            field.initial = stored.get(attribute.id)
            hints = [attribute.description] if attribute.description else []
            if attribute.opera_column:
                opera_value = opera.get(attribute.opera_column)
                hints.append(f'PMS {attribute.opera_column}: {opera_value if opera_value not in (None, "") else "(empty)"}; used when left blank.')
            field.help_text = ' '.join(hints)
            self.fields[f'attr_{attribute.id}'] = field
        self.opera = opera
        self._apply_styles()  # fields are added after StyledFormMixin.__init__ styled the (empty) form

    def rows(self):
        """Per field: the bound field, the stored value as text, and the Opera value used when it is empty."""
        out = []
        for attribute in self.attributes:
            bound = self[f'attr_{attribute.id}']
            value = bound.value()
            if attribute.data_type == PropertyAttribute.DataType.BOOLEAN and value not in (None, ''):
                value = 'Yes' if str(value).lower() in ('true', '1', 'yes') else 'No'
            opera_value = self.opera.get(attribute.opera_column) if attribute.opera_column else None
            out.append({
                'field': bound,
                'attribute': attribute,
                'display': '' if value in (None, '') else str(value),
                'opera': '' if opera_value in (None, '') else str(opera_value),
            })
        return out

    @staticmethod
    def _field_for(attribute):
        kind = attribute.data_type
        if kind == PropertyAttribute.DataType.CHOICE:
            return forms.ChoiceField(choices=[('', '—')] + [(c, c) for c in attribute.choices or []])
        if kind == PropertyAttribute.DataType.BOOLEAN:
            return forms.ChoiceField(choices=[('', '—'), ('true', 'Yes'), ('false', 'No')])
        if kind == PropertyAttribute.DataType.NUMBER:
            return forms.DecimalField()
        if kind == PropertyAttribute.DataType.DATE:
            return forms.DateField(widget=forms.DateInput())
        return forms.CharField(max_length=255)

    def clean(self):
        cleaned = super().clean()
        self.values = {}
        for attribute in self.attributes:
            name = f'attr_{attribute.id}'
            try:
                self.values[attribute] = clean_attribute_value(attribute, cleaned.get(name))
            except ValidationError as exc:
                self.add_error(name, exc)
        return cleaned

    def save(self, user=None):
        for attribute, value in self.values.items():
            if value is None:
                PropertyAttributeValue.objects.filter(property=self.property_obj, attribute=attribute).delete()
            else:
                PropertyAttributeValue.objects.update_or_create(
                    property=self.property_obj, attribute=attribute,
                    defaults={'value': value, 'updated_by': user},
                )


class QuickAttributeForm(StyledFormMixin, forms.Form):
    """Add a profile column from a property's profile page (for the property's organization)."""

    label = forms.CharField(max_length=120, label='New attribute')
    data_type = forms.ChoiceField(choices=PropertyAttribute.DataType.choices, initial=PropertyAttribute.DataType.TEXT, label='Type')
    choices_text = forms.CharField(
        required=False, label='Choices', widget=forms.TextInput(attrs={'placeholder': 'Choice type: values separated by commas'}),
    )

    def __init__(self, *args, organization, **kwargs):
        super().__init__(*args, prefix='new', **kwargs)
        self.organization = organization

    def clean(self):
        cleaned = super().clean()
        choices = [c.strip() for c in (cleaned.get('choices_text') or '').split(',') if c.strip()]
        if cleaned.get('data_type') == PropertyAttribute.DataType.CHOICE and not choices:
            self.add_error('choices_text', 'A choice attribute needs at least one value.')
        cleaned['choices'] = list(dict.fromkeys(choices))
        key = slugify(cleaned.get('label') or '').replace('-', '_')[:60]
        if not key:
            self.add_error('label', 'Use letters or digits in the name.')
        elif PropertyAttribute.objects.filter(organization=self.organization, key=key).exists():
            self.add_error('label', f'"{cleaned.get("label")}" already exists in this organization.')
        cleaned['key'] = key
        return cleaned

    def save(self):
        last = PropertyAttribute.objects.filter(organization=self.organization).order_by('-sort_order').first()
        return PropertyAttribute.objects.create(
            organization=self.organization, key=self.cleaned_data['key'], label=self.cleaned_data['label'],
            data_type=self.cleaned_data['data_type'], choices=self.cleaned_data['choices'],
            sort_order=(last.sort_order + 1) if last else 0,
        )


class PropertyReportsForm(StyledFormMixin, forms.Form):
    """
    The report groups a property subscribes to (site team only). Everyone with access to the
    property sees those reports (still subject to each report's allowed roles).
    Removing a group deactivates its subscription, keeping its dates and notes.
    """

    report_groups = forms.ModelMultipleChoiceField(
        required=False, queryset=None, label='Reports',
        widget=MultiPicker(search_placeholder='Search report groups…', empty_text='No report groups yet.'),
    )

    def __init__(self, *args, property_obj, **kwargs):
        super().__init__(*args, prefix='reports', **kwargs)
        from apps.powerbi.embedded.models import ReportGroup
        self.property_obj = property_obj
        field = self.fields['report_groups']
        field.queryset = ReportGroup.objects.filter(is_active=True).annotate(
            n=Count('reports', filter=Q(reports__is_active=True))).order_by('sort_order', 'name')
        field.label_from_instance = lambda g: f'{g.name} · {g.n} report{"" if g.n == 1 else "s"}'
        field.initial = list(property_obj.report_group_subscriptions.filter(is_active=True).values_list('report_group_id', flat=True))

    def save(self):
        from apps.powerbi.embedded.models import PropertyReportGroupSubscription
        wanted = {g.id for g in self.cleaned_data['report_groups']}
        current = {s.report_group_id: s for s in PropertyReportGroupSubscription.objects.filter(property=self.property_obj)}
        for group_id, sub in current.items():
            if sub.is_active != (group_id in wanted):
                sub.is_active = group_id in wanted
                sub.save(update_fields=['is_active', 'updated_at'])
        PropertyReportGroupSubscription.objects.bulk_create([
            PropertyReportGroupSubscription(property=self.property_obj, report_group_id=i) for i in wanted - current.keys()
        ])


class OrganizationForm(StyledFormMixin, forms.ModelForm):
    """An organization: its ID (code), names, owner, signatory and contacts, and its standard mapping (the organization
    its new properties copy: USALI Standard, the default for a new organization, or a sister organization)."""

    class Meta:
        model = Organization
        fields = ['code', 'name', 'legal_name', 'business_type', 'standard_organization', 'registration_number', 'tax_number',
                  'owner_name', 'signatory_name', 'signatory_title', 'signatory_email', 'signatory_phone',
                  'contact_email', 'contact_phone', 'headquarters_city', 'headquarters_country', 'address',
                  'description', 'is_active']
        labels = {'code': 'Organization ID', 'name': 'Name', 'headquarters_city': 'City', 'headquarters_country': 'Country'}
        help_texts = {'code': 'Short unique ID, e.g. TFG. Leave empty to derive it from the name.'}
        widgets = {'address': forms.Textarea(attrs={'rows': 2}), 'description': forms.Textarea(attrs={'rows': 2})}

    def __init__(self, *args, user=None, **kwargs):
        from apps.settings.mappings.services.standard_org import standard_codes

        super().__init__(*args, **kwargs)
        self.fields['code'].required = False
        # Standard mapping = an organization: USALI Standard first, then the organizations the user manages
        usali = Organization.objects.filter(code=standard_codes()[0]).first()
        field = self.fields['standard_organization']
        if usali is not None and self.instance.pk == usali.pk:
            del self.fields['standard_organization']   # USALI Standard is the standard itself
            return
        wanted = Q(pk=getattr(usali, 'pk', 0)) | Q(pk=self.instance.standard_organization_id or 0)
        if user is not None:
            wanted |= Q(pk__in=organizations_for(user).values('pk'))
        orgs = Organization.objects.filter(wanted).exclude(pk=self.instance.pk or 0)
        ordered = sorted(orgs, key=lambda o: (o.pk != getattr(usali, 'pk', None), o.name.lower()))
        field.queryset = orgs
        field.empty_label = 'Automatic: its best-mapped property'
        field.choices = [('', field.empty_label)] + [
            (o.pk, f'{o.name} (recommended)' if usali and o.pk == usali.pk else o.name) for o in ordered]
        if self.instance.mapping_template_id:   # an own property set on Settings > Mappings comes first
            t = self.instance.mapping_template
            field.help_text = (f'New properties copy {t.name} ({t.resort or t.code}), chosen on Settings > Mappings > '
                               'Standard mappings; this organization is used where that property has no mappings.')
        if not self.instance.pk and usali is not None:
            self.initial.setdefault('standard_organization', usali.pk)

    def clean(self):
        cleaned = super().clean()
        name = (cleaned.get('name') or '').strip()
        code = (cleaned.get('code') or '').strip().upper() or organization_code(name)
        others = Organization.objects.exclude(pk=self.instance.pk)
        if others.filter(code=code).exists():
            self.add_error('code', f'The ID {code} is already used.')
        if name and others.filter(Q(name__iexact=name) | Q(slug=slugify(name))).exists():
            self.add_error('name', f'An organization called "{name}" already exists.')
        cleaned['code'] = code
        return cleaned

    def save(self, commit=True):
        self.instance.code = self.cleaned_data['code']
        return super().save(commit)


class ClusterForm(StyledFormMixin, forms.ModelForm):
    """A cluster inside one organization (chosen among the ones the user manages)."""

    class Meta:
        model = Cluster
        fields = ['organization', 'code', 'name', 'description', 'is_active']
        labels = {'code': 'Cluster ID'}
        help_texts = {'code': 'Short ID, unique in the organization, e.g. JVC. Leave empty to derive it from the name.'}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['organization'].queryset = organizations_for(user)
        self.fields['code'].required = False
        if self.instance.pk:
            self.fields['organization'].disabled = True

    def clean(self):
        cleaned = super().clean()
        organization = cleaned.get('organization') or getattr(self.instance, 'organization', None)
        name = (cleaned.get('name') or '').strip()
        code = (cleaned.get('code') or '').strip().upper()
        if organization:
            others = Cluster.objects.filter(organization=organization).exclude(pk=self.instance.pk)
            if name and others.filter(name__iexact=name).exists():
                self.add_error('name', f'{organization.name} already has a cluster called "{name}".')
            if code and others.filter(code=code).exists():
                self.add_error('code', f'{organization.name} already uses the ID {code}.')
        cleaned['code'] = code
        return cleaned

    def save(self, commit=True):
        self.instance.code = self.cleaned_data['code']  # empty: Cluster.save derives it
        return super().save(commit)


class SetupTemplateForm(StyledFormMixin, forms.Form):
    """Generate the property setup workbook (site owner)."""

    properties = forms.ModelMultipleChoiceField(
        queryset=Property.objects.none(), required=False, label='Existing properties',
        help_text='Pre-filled with what is stored: details, attributes, standards and code mappings.')
    new_count = forms.IntegerField(label='New properties', min_value=0, max_value=50, initial=0,
                                   help_text='Rows NEW-01, NEW-02 ... to create properties.')
    organization = forms.ModelChoiceField(queryset=Organization.objects.none(), required=False,
                                          label='Organization of the new properties', empty_label='Choose an organization')
    mapping_source = forms.ChoiceField(label='Standards for new properties', initial='peers', widget=forms.RadioSelect,
                                       choices=[(k, label) for k, label, _ in MAPPING_SOURCES])
    mapping_from = forms.ModelChoiceField(queryset=Property.objects.none(), required=False, label='Property to copy from')
    domains = forms.MultipleChoiceField(label='Mapping domains', required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, user=None, **kwargs):
        from apps.properties.core.setup_workbook import domain_choices

        super().__init__(*args, **kwargs)
        props = Property.objects.filter(is_active=True).select_related('organization').order_by('organization__name', 'name')
        self.fields['properties'].queryset = props
        self.fields['mapping_from'].queryset = props
        self.fields['organization'].queryset = Organization.objects.filter(is_active=True).order_by('name')
        self.fields['organization'].widget = SearchSelect(attrs={'class': self.select_classes},
                                                          choices=self.fields['organization'].choices,
                                                          search_placeholder='Search organizations…')
        choices = domain_choices()
        self.fields['domains'].choices = [(k, label + (' (large)' if not on else '')) for k, label, on in choices]
        self.fields['domains'].initial = [k for k, _, on in choices if on]
        self.fields['domains'].widget.attrs['class'] = self.checkbox_classes
        self.mapping_sources = MAPPING_SOURCES
        if not self.is_bound:
            orgs = list(self.fields['organization'].queryset[:2])
            if len(orgs) == 1:
                self.initial['organization'] = orgs[0].pk

    def clean(self):
        data = super().clean()
        new = data.get('new_count') or 0
        if not data.get('properties') and not new:
            raise ValidationError('Pick existing properties, or ask for rows for new properties, or both.')
        if new and not data.get('organization'):
            self.add_error('organization', 'New properties need an organization.')
        if new and data.get('mapping_source') == 'property' and not data.get('mapping_from'):
            self.add_error('mapping_from', 'Choose the property whose standards to copy.')
        if not data.get('domains'):
            self.add_error('domains', 'Tick at least one domain.')
        return data


class SetupUploadForm(forms.Form):
    """Load a filled setup workbook."""

    MAX_BYTES = 40 * 1024 * 1024
    file = forms.FileField(label='Filled template (.xlsx)')
    fill_gaps = forms.BooleanField(label='Fill gaps with the organization standard', required=False, initial=True,
                                   help_text='Domains the file leaves empty get the organization standard; unmapped codes are mapped like the other properties.')

    def clean_file(self):
        f = self.cleaned_data['file']
        if not f.name.lower().endswith('.xlsx'):
            raise ValidationError('Upload the .xlsx template generated on this page.')
        if f.size > self.MAX_BYTES:
            raise ValidationError('The file is larger than 40 MB.')
        return f


class AttributeFilterForm(StyledFormMixin, forms.Form):
    """Search and filters of the property attributes list (Properties > Attributes)."""

    q = forms.CharField(required=False, label='Search')
    organization = forms.ModelChoiceField(required=False, queryset=Organization.objects.none(), empty_label='All organizations')
    data_type = forms.ChoiceField(required=False, label='Type')
    filter = forms.ChoiceField(required=False, label='Used as filter',
                               choices=[('', 'All'), ('yes', 'Used as filter'), ('no', 'Not a filter')])
    status = forms.ChoiceField(required=False, choices=[('', 'All statuses'), ('active', 'Active'), ('inactive', 'Inactive')])

    def __init__(self, *args, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['organization'].queryset = organizations if organizations is not None else Organization.objects.none()
        self.fields['data_type'].choices = [('', 'All types')] + list(PropertyAttribute.DataType.choices)

    def apply(self, qs):
        if not self.is_valid():
            return qs
        d = self.cleaned_data
        if d.get('q'):
            q = d['q'].strip()
            qs = qs.filter(Q(label__icontains=q) | Q(key__icontains=q) | Q(description__icontains=q) | Q(organization__name__icontains=q))
        if d.get('organization'):
            qs = qs.filter(organization=d['organization'])
        if d.get('data_type'):
            qs = qs.filter(data_type=d['data_type'])
        if d.get('filter'):
            qs = qs.filter(is_filterable=d['filter'] == 'yes')
        if d.get('status'):
            qs = qs.filter(is_active=d['status'] == 'active')
        return qs
