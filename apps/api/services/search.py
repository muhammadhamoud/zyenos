from django.conf import settings


class SearchService:
    """OpenSearch/Elasticsearch facade with safe database fallback."""

    def __init__(self):
        self.enabled = bool(getattr(settings, 'OPENSEARCH_URL', '') or getattr(settings, 'ELASTICSEARCH_URL', ''))

    def autocomplete(self, query, user=None, limit=10):
        # Production hook: replace with opensearch-py / elasticsearch DSL query.
        from apps.properties.core.models import Property
        from apps.powerbi.embedded.models import PowerBIReport

        results = []
        if query:
            for prop in Property.objects.filter(name__icontains=query, is_active=True)[:limit]:
                results.append({'type': 'property', 'id': prop.id, 'label': prop.name, 'url': f'/properties/{prop.slug}'})
            remaining = max(limit - len(results), 0)
            for report in PowerBIReport.objects.filter(name__icontains=query, is_active=True)[:remaining]:
                results.append({'type': 'report', 'id': report.id, 'label': report.name, 'url': f'/reports/{report.slug}'})
        return results
