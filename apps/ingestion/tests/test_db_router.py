from apps.ingestion.db_router import StagingRouter
from apps.ingestion.models import RoiReservationDailyStage, RoiReservationStage


def test_database_router_routes_staging_models_to_staging():
    router = StagingRouter()
    assert router.db_for_read(RoiReservationStage) == "staging"
    assert router.db_for_write(RoiReservationDailyStage) == "staging"
    assert router.allow_migrate("staging", "ingestion", "roireservationstage") is True
    assert router.allow_migrate("default", "ingestion", "roireservationstage") is False
