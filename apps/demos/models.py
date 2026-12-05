"""One row per demo seed, benchmark or purge: what was asked, what was made, how long each step took."""

from django.conf import settings
from django.db import models


class DemoRun(models.Model):
    class Kind(models.TextChoices):
        SEED = 'seed', 'Seed'
        BENCHMARK = 'benchmark', 'Benchmark'
        PURGE = 'purge', 'Purge'

    class Status(models.TextChoices):
        RUNNING = 'running', 'Running'
        DONE = 'done', 'Done'
        FAILED = 'failed', 'Failed'

    kind = models.CharField(max_length=20, choices=Kind.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RUNNING)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    params = models.JSONField(default=dict, blank=True)
    counts = models.JSONField(default=dict, blank=True)       # rows made (seed), rows removed (purge)
    timings = models.JSONField(default=dict, blank=True)      # seconds per step
    results = models.JSONField(default=list, blank=True)      # benchmark rows
    message = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'demo_runs'
        ordering = ['-started_at']

    def __str__(self):
        return f'{self.get_kind_display()} {self.started_at:%Y-%m-%d %H:%M} ({self.status})'

    @property
    def seconds(self):
        return round((self.finished_at - self.started_at).total_seconds(), 1) if self.finished_at else None
