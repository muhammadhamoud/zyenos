"""
System forecast: what the machine-learning forecast expects, per property, day and standard segment.

- SystemForecastRun: one calculation for one property as of its last business date loaded: the
  method chosen per horizon (from the backtest), the backtest errors, what the model looked at.
- SystemForecastLine: one stay date and market code of a run (with its standard segment): on the books at the as-of date, the
  forecast (room nights and room revenue), its 10%-90% range, and what the ML model and the
  pickup method each said.

The user forecast (what the team commits to) is a BudgetVersion of kind *forecast* (apps.planning.budget);
"Apply system forecast" copies a run into a draft forecast version (services.apply_to_version).
"""

from django.conf import settings
from django.db import models


class SystemForecastRun(models.Model):
    class Status(models.TextChoices):
        RUNNING = 'running', 'Running'
        DONE = 'done', 'Done'
        FAILED = 'failed', 'Failed'

    property = models.ForeignKey('propertycore.Property', on_delete=models.CASCADE, related_name='system_forecasts')
    as_of = models.DateField(help_text='Last business date loaded: the forecast starts the day after.')
    horizon_days = models.PositiveSmallIntegerField(default=365)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING)
    is_latest = models.BooleanField(default=False, help_text="The property's current system forecast.")
    currency = models.CharField(max_length=3, blank=True)
    methods = models.JSONField(default=dict, blank=True, help_text='{horizon bucket: method} chosen from the backtest.')
    metrics = models.JSONField(default=dict, blank=True, help_text='Backtest: WAPE per method and horizon bucket.')
    importance = models.JSONField(default=list, blank=True, help_text='Top features of the ML model (gain share).')
    info = models.JSONField(default=dict, blank=True, help_text='Training rows, properties, model version, timings.')
    message = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'forecast_system_runs'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['property', 'is_latest'], name='forecast_run_latest_idx')]

    def __str__(self):
        return f'{self.property} as of {self.as_of}'


class SystemForecastLine(models.Model):
    run = models.ForeignKey(SystemForecastRun, on_delete=models.CASCADE, related_name='lines')
    stay_date = models.DateField()
    segment = models.ForeignKey('settingsmappings.SegmentMapping', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    market_code = models.CharField(max_length=40, help_text='The unit the model forecasts: a market code, or _OTHER for the small ones together.')
    segment_code = models.CharField(max_length=60, help_text='Standard segment code; _UNMAPPED for market codes not mapped.')
    otb_nights = models.FloatField(default=0)
    otb_revenue = models.FloatField(default=0)
    nights = models.FloatField(default=0, help_text='Forecast room nights (the chosen method).')
    revenue = models.FloatField(default=0, help_text='Forecast room revenue (the chosen method).')
    nights_low = models.FloatField(default=0, help_text='10% quantile.')
    nights_high = models.FloatField(default=0, help_text='90% quantile.')
    nights_ml = models.FloatField(default=0)
    nights_pickup = models.FloatField(default=0)
    ly_nights = models.FloatField(null=True, blank=True, help_text='Actual the same weekday last year (364 days before).')
    method = models.CharField(max_length=20, blank=True)

    class Meta:
        db_table = 'forecast_system_lines'
        ordering = ['stay_date', 'market_code']
        indexes = [models.Index(fields=['run', 'stay_date'], name='forecast_line_run_date_idx')]
