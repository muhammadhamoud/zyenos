# apps/analytics/models/metrics_data.py

from django.db import models


class MetricsData(models.Model):
    property_id = models.IntegerField(db_index=True)
    reservation_date = models.DateField(db_index=True)

    cy_nights = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    cy_revenue = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    cy_capacity = models.DecimalField(max_digits=18, decimal_places=6, default=0)

    ly_nights = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    ly_revenue = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    ly_capacity = models.DecimalField(max_digits=18, decimal_places=6, default=0)

    st_nights = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    st_revenue = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    st_capacity = models.DecimalField(max_digits=18, decimal_places=6, default=0)

    bd_nights = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    bd_revenue = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    bd_capacity = models.DecimalField(max_digits=18, decimal_places=6, default=0)

    fc_nights = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    fc_revenue = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    fc_capacity = models.DecimalField(max_digits=18, decimal_places=6, default=0)

    class Meta:
        managed = False

        # If your staging DB has search_path=data,public,
        # this can simply be the view/table name:
        db_table = "metrics_data"

        # If you want to force schema explicitly instead, use:
        # db_table = '"data"."metrics_data"'

        ordering = ["property_id", "reservation_date"]

    def __str__(self):
        return f"{self.property_id} / {self.reservation_date}"