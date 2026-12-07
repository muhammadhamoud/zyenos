from __future__ import annotations

from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.cache import cache

from apps.core.common.access import get_accessible_properties

from apps.core.security.services import log_security_event
from apps.powerbi.embedded.models import PowerBIReport


class PowerBIServiceError(Exception):
    pass


@dataclass
class EmbedConfig:
    type: str
    token_type: str
    access_token: str
    embed_url: str
    report_id: str
    expires_at: str | None = None


class PowerBIEmbedService:
    token_endpoint_template = '{authority}/{tenant_id}/oauth2/v2.0/token'

    @classmethod
    def is_configured(cls) -> bool:
        return all([
            settings.POWERBI_TENANT_ID,
            settings.POWERBI_CLIENT_ID,
            settings.POWERBI_CLIENT_SECRET,
        ])

    AAD_TOKEN_CACHE_KEY = 'powerbi:aad-token'

    @classmethod
    def acquire_aad_token(cls) -> str:
        cached = cache.get(cls.AAD_TOKEN_CACHE_KEY)
        if cached:
            return cached
        if not cls.is_configured():
            raise PowerBIServiceError('Power BI environment variables are not configured.')
        token_endpoint = cls.token_endpoint_template.format(
            authority=settings.POWERBI_AUTHORITY_URL.rstrip('/'),
            tenant_id=settings.POWERBI_TENANT_ID,
        )
        response = requests.post(
            token_endpoint,
            data={
                'grant_type': 'client_credentials',
                'client_id': settings.POWERBI_CLIENT_ID,
                'client_secret': settings.POWERBI_CLIENT_SECRET,
                'scope': settings.POWERBI_SCOPE,
            },
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        # Keep a safety margin so a cached token never expires mid-request.
        cache.set(cls.AAD_TOKEN_CACHE_KEY, payload['access_token'], max(int(payload.get('expires_in', 3600)) - 300, 60))
        return payload['access_token']

    @classmethod
    def effective_identity(cls, report: PowerBIReport, user) -> list[dict]:
        """
        Row-level security: pass the user's resort codes so the dataset's RLS role can filter
        (DAX: PATHCONTAINS(CUSTOMDATA(), [resort]) after SUBSTITUTE(CUSTOMDATA(), ",", "|")).
        Without POWERBI_RLS_ROLE every viewer sees all properties in the dataset.
        """
        role = settings.POWERBI_RLS_ROLE
        if not role or not report.dataset_id or user is None:
            return []
        resorts = sorted(get_accessible_properties(user).values_list('resort', flat=True))
        return [{
            'username': user.email,
            'roles': [role],
            'datasets': [report.dataset_id],
            'customData': ','.join(resorts),
        }]

    @classmethod
    def generate_embed_token(cls, report: PowerBIReport, aad_token: str, user=None) -> dict:
        body = {'accessLevel': 'View'}
        identities = cls.effective_identity(report, user)
        if identities:
            body['identities'] = identities
        url = f"{settings.POWERBI_API_BASE_URL}/groups/{report.workspace_id}/reports/{report.powerbi_report_id}/GenerateToken"
        response = requests.post(
            url,
            headers={
                'Authorization': f'Bearer {aad_token}',
                'Content-Type': 'application/json',
            },
            json=body,
            timeout=20,
        )
        response.raise_for_status()
        return response.json()

    @classmethod
    def build_embed_config(cls, report: PowerBIReport, *, user=None, property_obj=None) -> EmbedConfig:
        if not (report.powerbi_report_id and report.workspace_id):   # in the catalog, Power BI setup still to come
            raise PowerBIServiceError('This report is being prepared and will be available soon.')
        try:
            aad_token = cls.acquire_aad_token()
            token_payload = cls.generate_embed_token(report, aad_token, user=user)
            return EmbedConfig(
                type='report',
                token_type='Embed',
                access_token=token_payload['token'],
                embed_url=report.embed_url,
                report_id=report.powerbi_report_id,
                expires_at=token_payload.get('expiration'),
            )
        except requests.RequestException as exc:
            log_security_event(
                category='powerbi',
                event_type='embed_token_generation_failed',
                severity='error',
                user=user,
                property_obj=property_obj,
                object_repr=report.name,
                details={'error': str(exc)},
            )
            raise PowerBIServiceError('Could not generate the report token. The error was logged.') from exc
