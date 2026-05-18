from django.urls import path

from apps.ingestion.views import RoiDailyIngestionRunView

app_name = "ingestion"

urlpatterns = [
    path(
        "roi-daily/run/",
        RoiDailyIngestionRunView.as_view(),
        name="roi_daily_ingestion_run",
    ),
]