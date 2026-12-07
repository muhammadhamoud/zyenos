from django.conf import settings
from django.db import models
from django.utils.text import slugify

from apps.core.common.models import ActivatableModel, NamedSlugModel, TimeStampedModel


class Organization(NamedSlugModel):
    class BusinessType(models.TextChoices):
        HOTEL_GROUP = 'hotel_group', 'Hotel Group'
        RESTAURANT_GROUP = 'restaurant_group', 'Restaurant Group'
        HOSPITALITY = 'hospitality', 'Hospitality'
        MERCHANT = 'merchant', 'Merchant'

    code = models.CharField(max_length=40, unique=True)
    business_type = models.CharField(max_length=40, choices=BusinessType.choices, default=BusinessType.HOSPITALITY)
    headquarters_city = models.CharField(max_length=80, blank=True)
    headquarters_country = models.CharField(max_length=80, blank=True)
    legal_name = models.CharField(max_length=200, blank=True, help_text='As on the trade licence.')
    registration_number = models.CharField('Trade licence / registration no.', max_length=80, blank=True)
    tax_number = models.CharField('Tax registration no. (TRN)', max_length=80, blank=True)
    owner_name = models.CharField('Owner', max_length=160, blank=True, help_text='The company or person who owns the organization.')
    signatory_name = models.CharField('Signatory', max_length=160, blank=True, help_text='Who signs contracts for the organization.')
    signatory_title = models.CharField('Signatory title', max_length=120, blank=True)
    signatory_email = models.EmailField('Signatory e-mail', blank=True)
    signatory_phone = models.CharField('Signatory phone', max_length=40, blank=True)
    contact_email = models.EmailField('Contact e-mail', blank=True)
    contact_phone = models.CharField('Contact phone', max_length=40, blank=True)
    address = models.TextField(blank=True)
    # The organization's standard mapping (organization form): the organization whose groups, categories and standard
    # codes its new properties copy. USALI Standard (its master property) or a sister organization (its standard
    # mapping property, else its best-mapped property per mapping type). See settings/mappings/services/standardize.py.
    standard_organization = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True, related_name='+', verbose_name='Standard mapping',
        help_text='The organization whose mappings new properties copy: USALI Standard, or a sister organization.',
    )
    # Optional: one of its own properties as the standard (Settings > Mappings > Standard mappings, "Make it the
    # organization's standard"). It comes before standard_organization. The USALI Standard organization keeps its
    # master property here.
    mapping_template = models.ForeignKey(
        'Property', on_delete=models.SET_NULL, null=True, blank=True, related_name='+', verbose_name='Standard mapping property',
        help_text='One of its own properties whose groups, categories and standard codes new properties copy.',
    )

    class Meta:
        db_table = 'organizations'
        ordering = ['name']


class Cluster(TimeStampedModel, ActivatableModel):
    """A group of an organization's properties (e.g. JVC, Business Bay). Users can be given access to a whole cluster."""

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='clusters')
    code = models.CharField(max_length=40, help_text='Short ID, unique in the organization, e.g. JVC.')
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'clusters'
        ordering = ['organization__name', 'name']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'name'], name='cluster_org_name_uniq'),
            models.UniqueConstraint(fields=['organization', 'code'], name='cluster_org_code_uniq'),
        ]

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = self.next_code(self.organization_id, self.name, exclude=self.pk)
        super().save(*args, **kwargs)

    @staticmethod
    def next_code(organization_id, name, exclude=None) -> str:
        """'Barsha Height' -> 'BARSHA-HEIGHT' (then -2, -3, ... when taken in the organization)."""
        from django.utils.text import slugify
        base = slugify(name).upper()[:36] or 'CLUSTER'
        taken = set(Cluster.objects.filter(organization_id=organization_id).exclude(pk=exclude).values_list('code', flat=True))
        code, n = base, 1
        while code in taken:
            n += 1
            code = f'{base}-{n}'
        return code

    def __str__(self):
        return self.name


class Property(TimeStampedModel, ActivatableModel):
    class PropertyType(models.TextChoices):
        HOTEL = 'hotel', 'Hotel'
        RESTAURANT = 'restaurant', 'Restaurant'
        RESORT = 'resort', 'Resort'
        APARTMENT = 'apartment', 'Apartment'
        CLUSTER = 'cluster', 'Cluster'

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='properties')
    cluster = models.ForeignKey(
        Cluster, on_delete=models.SET_NULL, null=True, blank=True, related_name='properties',
        help_text="Optional group within the organization; users with access to the cluster see this property.",
    )
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    # The portal's own key: unique, chosen by the user. Files and workbooks name a property by its code.
    code = models.CharField(max_length=40, unique=True)
    # Opera RESORT code: the key used by every opera.* table (config, reservation, ...). Several properties may
    # share one resort (they read the same hotel data); code + resort together are unique.
    resort = models.CharField(max_length=40, db_index=True)
    property_type = models.CharField(max_length=40, choices=PropertyType.choices, default=PropertyType.HOTEL)
    city = models.CharField(max_length=80, blank=True)
    country = models.CharField(max_length=80, blank=True)
    currency = models.CharField(max_length=10, default='AED')
    timezone = models.CharField(max_length=80, default='Asia/Dubai')
    total_rooms = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'properties'
        ordering = ['organization__name', 'name']
        constraints = [models.UniqueConstraint(fields=['code', 'resort'], name='properties_code_resort_unique')]
        permissions = [
            ('view_dashboard', 'Can view business dashboards'),
            ('view_reports', 'Can view embedded reports'),
            ('view_dataops', 'Can view data operations'),
            ('manage_mappings', 'Can manage mapping settings'),
        ]

    def save(self, *args, **kwargs):
        if self.resort:
            self.resort = self.resort.strip().upper()
        if not self.slug:
            self.slug = slugify(f'{self.organization.code}-{self.name}')
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    @classmethod
    def by_ref(cls, ref, queryset=None):
        """The property a user names by its code, or by its resort when only one property has that resort.
        None when nothing matches or the resort is shared (then the code is needed)."""
        ref = (ref or '').strip()
        if not ref:
            return None
        qs = cls.objects.all() if queryset is None else queryset
        found = qs.filter(code__iexact=ref).first()
        if found is None:
            same = list(qs.filter(resort__iexact=ref)[:2])
            found = same[0] if len(same) == 1 else None
        return found


class Portfolio(TimeStampedModel):
    """
    A named set of properties (e.g. "Dubai cluster") so users can review and change settings
    for several properties at once. Personal by default; `is_shared` makes it visible to
    everyone in the organization. Members are always intersected with the viewer's own
    property access, so a portfolio never grants access by itself.
    """

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='portfolios')
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)
    properties = models.ManyToManyField(Property, related_name='portfolios', blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='portfolios')
    is_shared = models.BooleanField(default=False)

    class Meta:
        db_table = 'portfolios'
        ordering = ['name']
        constraints = [models.UniqueConstraint(fields=['owner', 'name'], name='portfolio_owner_name_uniq')]

    def __str__(self):
        return self.name


# Columns of opera config.property_def an attribute may take its default from.
OPERA_PROPERTY_DEF_COLUMNS = [
    ('name', 'Name'), ('legal_owner', 'Legal owner'), ('country_code', 'Country code'), ('post_code', 'Post code'),
    ('city', 'City'), ('state', 'State'), ('chain_code', 'Chain code'), ('resort_type', 'Resort type'),
    ('cro_code', 'CRO code'), ('begin_date', 'Begin date'), ('currency_code', 'Currency code'),
    ('timezone_region', 'Time zone'),
]


class PropertyAttribute(TimeStampedModel, ActivatableModel):
    """
    A column you add to the property profile (e.g. Region, Brand, Cluster), per organization.

    Values live in PropertyAttributeValue. An attribute can take its default from a column of
    Opera's config.property_def; a value set in the portal always wins over the Opera value.
    All of them are exposed per property in the SQL view portal.property_profile.
    """

    class DataType(models.TextChoices):
        TEXT = 'text', 'Text'
        CHOICE = 'choice', 'Choice (fixed list)'
        NUMBER = 'number', 'Number'
        BOOLEAN = 'boolean', 'Yes / No'
        DATE = 'date', 'Date'

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='property_attributes')
    key = models.SlugField(max_length=60, help_text='Name used in SQL/Power BI, e.g. region (lower case, no spaces).')
    label = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)
    data_type = models.CharField(max_length=20, choices=DataType.choices, default=DataType.TEXT)
    choices = models.JSONField(default=list, blank=True, help_text='Allowed values for a choice attribute.')
    opera_column = models.CharField(
        max_length=40, blank=True, choices=OPERA_PROPERTY_DEF_COLUMNS,
        help_text='Optional: use this Opera property_def column when no value is set in the portal.',
    )
    is_filterable = models.BooleanField(default=True, help_text='Offer this attribute as a filter.')
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'property_attributes'
        ordering = ['sort_order', 'label']
        constraints = [models.UniqueConstraint(fields=['organization', 'key'], name='property_attribute_org_key_uniq')]

    def __str__(self):
        return self.label

    def save(self, *args, **kwargs):
        self.key = slugify(self.key or self.label).replace('-', '_')
        super().save(*args, **kwargs)


class PropertyAttributeValue(TimeStampedModel):
    """One property's value for one attribute, stored as text (validated by the attribute's type)."""

    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='attribute_values')
    attribute = models.ForeignKey(PropertyAttribute, on_delete=models.CASCADE, related_name='values')
    value = models.CharField(max_length=255)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'property_attribute_values'
        constraints = [models.UniqueConstraint(fields=['property', 'attribute'], name='property_attribute_value_uniq')]

    def __str__(self):
        return f'{self.property} · {self.attribute}: {self.value}'
