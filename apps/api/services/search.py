from apps.core.common.access import get_accessible_properties
from apps.powerbi.embedded.selectors import get_accessible_reports


class SearchService:
    """Autocomplete over the properties and reports the user may access."""

    def autocomplete(self, query: str, user, limit: int = 10) -> list[dict]:
        if not query:
            return []
        results = [
            {'type': 'property', 'id': prop.id, 'label': prop.name, 'url': f'/properties/{prop.slug}'}
            for prop in get_accessible_properties(user).filter(name__icontains=query)[:limit]
        ]
        remaining = limit - len(results)
        if remaining > 0:
            results += [
                {'type': 'report', 'id': report.id, 'label': report.name, 'url': report.get_absolute_url()}
                for report in get_accessible_reports(user).filter(name__icontains=query)[:remaining]
            ]
        return results
