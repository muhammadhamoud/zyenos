# apps/powerbi/embedded/context_processors.py
from apps.powerbi.embedded import menu_cache
from apps.powerbi.embedded.selectors import get_accessible_report_groups, get_accessible_reports, scope_property_ids

DEFAULT_GROUP_ICON = "fa-folder"
DEFAULT_GROUP_COLOR = "sky"
DEFAULT_REPORT_ICON = "fa-file-alt"


def report_menu(request):
    user = getattr(request, "user", None)

    if not user or not user.is_authenticated:
        return {
            "report_menu": [],
            "can_view_reports_menu": False,
        }

    menu = getattr(request, "_report_menu", None)
    if menu is None:
        property_ids = scope_property_ids(request)
        cache_key = menu_cache.key(user, property_ids) if menu_cache.enabled() else None
        menu = menu_cache.get(cache_key) if cache_key else None
        if menu is None:
            menu = _build_menu(request, user, property_ids)
            if cache_key:
                menu_cache.put(cache_key, menu)
        request._report_menu = menu

    return {
        "report_menu": [*menu, ai_insights_group()] if menu else [],
        "can_view_reports_menu": bool(menu),
    }


def ai_insights_group():
    """The AI Insights group, last in the Reports menu of everyone who has reports (an Angular page, apps/insights)."""
    return {
        "title": "AI Insights",
        "slug": "ai-insights",
        "icon": "fa-magic",
        "color": "violet",
        "url": "/app/insights",
        "items": [
            {"title": "AI Insights", "slug": "ai-insights-overview", "icon": "fa-lightbulb", "url": "/app/insights"},
        ],
    }


def _build_menu(request, user, property_ids):
    """The menu as plain data (cached by menu_cache): groups with at least one report, and their reports."""
    groups = getattr(request, "_accessible_report_groups", None)
    if groups is None:
        groups = list(get_accessible_report_groups(user, property_ids=property_ids))
        request._accessible_report_groups = groups

    reports = getattr(request, "_accessible_reports", None)
    if reports is None:
        reports = list(get_accessible_reports(user, property_ids=property_ids))
        request._accessible_reports = reports

    reports_by_group = {}
    for report in reports:
        reports_by_group.setdefault(report.report_group_id, []).append(report)

    menu = []
    for group in groups:
        group_reports = reports_by_group.get(group.id, [])
        if not group_reports:
            continue

        menu.append(
            {
                "title": group.name,
                "slug": group.slug,
                "icon": group.icon or DEFAULT_GROUP_ICON,
                "color": (group.color or DEFAULT_GROUP_COLOR).strip(),
                "url": group.get_absolute_url(),
                "items": [
                    {
                        "title": report.name,
                        "slug": report.slug,
                        "icon": DEFAULT_REPORT_ICON,
                        "url": report.get_absolute_url(),
                    }
                    for report in group_reports
                ],
            }
        )

    return menu
