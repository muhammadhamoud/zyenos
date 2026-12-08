"""
Budget data.

- BudgetVersion: one budget for one year (e.g. "2027 Budget", "2027 Re-forecast Q2") of a whole
  organization, one cluster of it, or one property (`scope`). Draft (editable) -> Approved -> Locked.
  One version per target (organization, cluster or property) and year can be *active*. The budget *in
  force* for a property is its most specific active version: property, else cluster, else organization.
- BudgetLine: one value of one property in a version, by day or by month (`period` = the day, or the
  1st of the month). A segment line carries room nights and room revenue for one standard segment of
  the property's segmentation. A capacity line carries the rooms available (room nights) in
  `room_nights`. The other line types carry one signed amount that adjusts total revenue.
- BudgetUpload: every template file loaded, kept for the record.

`kind`: a version is a *budget*, a *forecast* (the user forecast of the Forecast page) or an *actual update*
(adjustments to past actuals: the four extra lines, by month, started months only; see actuals.py). They work
the same way (lines, approval, active version, currencies); names, the active version and the version in force
are per kind, and each kind is loaded into its own table: `dashboard.budget`, `dashboard.forecast`,
`dashboard.actual_adjustment`.

A property's lines in a version are all by month or all by day (`granularity`), never mixed.
Each line has a `currency` (the property's own by default). A property may have its budget in several
currencies: the same lines once per currency, room nights and rooms available equal in each (kept in step
by services.sync_nights), revenue in that currency.
The same (version, property, currency, line type, segment, period) can exist only once: no duplicates.
"""

from django.conf import settings
from django.db import models
from django.db.models import Case, Q, Value, When
from django.db.models.functions import Coalesce

from apps.core.common.models import TimeStampedModel


class BudgetVersion(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        APPROVED = 'approved', 'Approved'
        LOCKED = 'locked', 'Locked'

    class Kind(models.TextChoices):
        BUDGET = 'budget', 'Budget'
        FORECAST = 'forecast', 'Forecast'
        ACTUAL = 'actual', 'Actual update'

    class Scope(models.TextChoices):
        ORGANIZATION = 'organization', 'Organization'
        CLUSTER = 'cluster', 'Cluster'
        PROPERTY = 'property', 'Property'

    SPECIFICITY = {Scope.ORGANIZATION: 1, Scope.CLUSTER: 2, Scope.PROPERTY: 3}

    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.BUDGET, db_index=True)
    organization = models.ForeignKey('propertycore.Organization', on_delete=models.CASCADE, related_name='budget_versions')
    scope = models.CharField(max_length=12, choices=Scope.choices, default=Scope.ORGANIZATION)
    cluster = models.ForeignKey('propertycore.Cluster', on_delete=models.PROTECT, null=True, blank=True, related_name='budget_versions')
    single_property = models.ForeignKey('propertycore.Property', on_delete=models.CASCADE, null=True, blank=True,
                                        related_name='budget_versions', help_text='The property of a property budget.')
    year = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    is_active = models.BooleanField(default=False, help_text='The active version of its target (organization, cluster or property) and year.')
    based_on = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='copies')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    approved_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True, help_text='Draft submitted for approval (cleared when approved, sent back or withdrawn).')
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    submit_note = models.CharField(max_length=500, blank=True)
    review_note = models.CharField(max_length=500, blank=True, help_text='Why the last approver sent it back.')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    # Computed by the database, for the "one active version per target" unique constraint. It works the same on
    # PostgreSQL, MySQL/MariaDB, SQL Server and SQLite: no partial index and no NULLS NOT DISTINCT. The keys
    # turn the empty cluster/property into 0, so they compare equal. active_slot is 1 on the active version
    # and NULL on the others, and a unique constraint never matches NULLs, so inactive versions never clash.
    cluster_key = models.GeneratedField(expression=Coalesce('cluster', Value(0)), output_field=models.BigIntegerField(), db_persist=True)
    property_key = models.GeneratedField(expression=Coalesce('single_property', Value(0)), output_field=models.BigIntegerField(),
                                         db_persist=True)
    active_slot = models.GeneratedField(expression=Case(When(is_active=True, then=Value(1)), default=None),
                                        output_field=models.SmallIntegerField(null=True), db_persist=True)

    class Meta:
        db_table = 'budget_versions'
        ordering = ['-year', 'name']
        constraints = [
            models.UniqueConstraint(fields=['kind', 'organization', 'year', 'name'], name='budget_version_kind_name_uniq'),
            models.UniqueConstraint(fields=['kind', 'organization', 'year', 'scope', 'cluster_key', 'property_key', 'active_slot'],
                                    name='budget_version_one_active_per_target'),
            models.CheckConstraint(
                condition=Q(scope='organization', cluster__isnull=True, single_property__isnull=True)
                | Q(scope='cluster', cluster__isnull=False, single_property__isnull=True)
                | Q(scope='property', cluster__isnull=True, single_property__isnull=False),
                name='budget_version_scope_target'),
        ]

    def __str__(self):
        return f'{self.name} ({self.year})'

    @property
    def is_editable(self) -> bool:
        return self.status == self.Status.DRAFT

    @property
    def awaiting_approval(self) -> bool:
        return self.status == self.Status.DRAFT and self.submitted_at is not None

    @property
    def target_name(self) -> str:
        if self.scope == self.Scope.CLUSTER:
            return self.cluster.name
        if self.scope == self.Scope.PROPERTY:
            return f'{self.single_property.resort} · {self.single_property.name}'
        return self.organization.name

    @property
    def scope_label(self) -> str:
        return f'{self.get_scope_display()} · {self.target_name}'

    def covered_properties(self):
        """The properties this version budgets (cluster membership as it is now)."""
        from apps.properties.core.models import Property
        qs = Property.objects.filter(organization_id=self.organization_id)
        if self.scope == self.Scope.CLUSTER:
            return qs.filter(cluster_id=self.cluster_id)
        if self.scope == self.Scope.PROPERTY:
            return qs.filter(pk=self.single_property_id)
        return qs

    def covers(self, prop) -> bool:
        if prop.organization_id != self.organization_id:
            return False
        if self.scope == self.Scope.CLUSTER:
            return prop.cluster_id == self.cluster_id
        if self.scope == self.Scope.PROPERTY:
            return prop.pk == self.single_property_id
        return True


def budgets_in_force(props, years, kind=BudgetVersion.Kind.BUDGET) -> dict:
    """{(property id, year): BudgetVersion}: per property the most specific active version (of this kind) that covers it."""
    props = list(props)
    if not props:
        return {}
    active = list(BudgetVersion.objects.filter(kind=kind, is_active=True, year__in=list(years),
                                               organization_id__in={p.organization_id for p in props}))
    out = {}
    for p in props:
        for v in active:
            if v.covers(p):
                k = (p.pk, v.year)
                if k not in out or BudgetVersion.SPECIFICITY[v.scope] > BudgetVersion.SPECIFICITY[out[k].scope]:
                    out[k] = v
    return out


class BudgetLine(models.Model):
    class LineType(models.TextChoices):
        SEGMENT = 'segment', 'Segment'
        SERVICE_CHARGE = 'service_charge', 'Service charges'
        ADJUSTMENT = 'adjustment', 'Adjustment'
        REBATE = 'rebate', 'Rebate'
        HEDGE = 'hedge', 'Hedge'
        CAPACITY = 'capacity', 'Rooms available'

    class Granularity(models.TextChoices):
        MONTH = 'month', 'By month'
        DAY = 'day', 'By day'

    version = models.ForeignKey(BudgetVersion, on_delete=models.CASCADE, related_name='lines')
    property = models.ForeignKey('propertycore.Property', on_delete=models.CASCADE, related_name='budget_lines')
    line_type = models.CharField(max_length=20, choices=LineType.choices, default=LineType.SEGMENT)
    segment = models.ForeignKey('settingsmappings.SegmentMapping', on_delete=models.PROTECT, null=True, blank=True, related_name='budget_lines')
    granularity = models.CharField(max_length=5, choices=Granularity.choices)
    period = models.DateField(help_text='The day, or the 1st of the month for a monthly budget.')
    currency = models.CharField(max_length=3, default='AED',
                                help_text='ISO code of the revenue. A version may hold the same lines in several currencies; '
                                          'room nights and rooms available are the same in each.')
    room_nights = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    revenue = models.DecimalField(max_digits=18, decimal_places=2, default=0,
                                  help_text='Room revenue for a segment; the signed amount for the other line types.')
    upload = models.ForeignKey('BudgetUpload', on_delete=models.SET_NULL, null=True, blank=True, related_name='lines')
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    # The segment, or 0 on lines without one, computed by the database: lets the unique constraint below treat
    # two segment-less lines as equal on every database (instead of NULLS NOT DISTINCT, which only PostgreSQL has).
    segment_key = models.GeneratedField(expression=Coalesce('segment', Value(0)), output_field=models.BigIntegerField(), db_persist=True)

    class Meta:
        db_table = 'budget_lines'
        ordering = ['property_id', 'period']
        constraints = [
            models.UniqueConstraint(fields=['version', 'property', 'currency', 'line_type', 'segment_key', 'period'],
                                    name='budget_line_unique_per_currency'),
            models.CheckConstraint(condition=Q(line_type='segment', segment__isnull=False) | (~Q(line_type='segment') & Q(segment__isnull=True)),
                                   name='budget_line_segment_only_on_segment_lines'),
        ]
        indexes = [models.Index(fields=['version', 'property', 'period'])]

    def adr(self):  # a method: the field `property` shadows the builtin inside this class
        return self.revenue / self.room_nights if self.room_nights else None


class BudgetPhasing(models.Model):
    """How a property's monthly budget was spread over its days in a version (its lines are then by day)."""

    class Method(models.TextChoices):
        EVEN = 'even', 'Even'
        WEEKDAY_LY = 'weekday_ly', "Last year's weekday mix"
        WEEKDAY = 'weekday', 'Own weekday weights'
        LAST_YEAR = 'last_year', 'Last year day by day'

    version = models.ForeignKey(BudgetVersion, on_delete=models.CASCADE, related_name='phasings')
    property = models.ForeignKey('propertycore.Property', on_delete=models.CASCADE, related_name='budget_phasings')
    method = models.CharField(max_length=12, choices=Method.choices)
    weights = models.JSONField(default=dict, blank=True,
                               help_text='{"nights": [Mon..Sun], "revenue": [Mon..Sun]} for the weekday methods (100 = average day).')
    edited_days = models.BooleanField(default=False, help_text='Single days were changed by hand after phasing.')
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'budget_phasing'
        constraints = [models.UniqueConstraint(fields=['version', 'property'], name='budget_phasing_one_per_property')]

    def __str__(self):
        return f'{self.version} · {self.property_id} · {self.method}'


class BudgetUpload(TimeStampedModel):
    version = models.ForeignKey(BudgetVersion, on_delete=models.CASCADE, related_name='uploads')
    file_name = models.CharField(max_length=255)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    rows = models.PositiveIntegerField(default=0)
    properties = models.CharField(max_length=500, blank=True, help_text='Resort codes in the file')
    granularity = models.CharField(max_length=5, blank=True)

    class Meta:
        db_table = 'budget_uploads'
        ordering = ['-created_at']

    def __str__(self):
        return self.file_name
