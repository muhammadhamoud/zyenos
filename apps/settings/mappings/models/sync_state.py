from django.db import models


class OperaSyncState(models.Model):
    """When a property's codes were last synced from Opera in full (every domain), and which load that covered.
    `sync_opera_codes --changed` syncs only properties loaded again since (dashboard.property_status.loaded_at)."""

    property = models.OneToOneField('propertycore.Property', on_delete=models.CASCADE, related_name='opera_sync_state')
    synced_at = models.DateTimeField()
    loaded_at = models.DateTimeField(null=True, blank=True, help_text='The latest successful load at the time of the sync.')
    new_codes = models.PositiveIntegerField(default=0, help_text='New codes the last sync added.')

    class Meta:
        db_table = 'settings_opera_sync_state'

    def __str__(self):
        return f'{self.property_id}: synced {self.synced_at:%Y-%m-%d %H:%M}'
