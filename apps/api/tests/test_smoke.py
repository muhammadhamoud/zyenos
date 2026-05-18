import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_public_settings_endpoint(client):
    response = client.get('/api/v1/settings/')
    assert response.status_code == 200
    assert response.json()['success'] is True
