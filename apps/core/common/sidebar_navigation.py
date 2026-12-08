from __future__ import annotations

from typing import Callable, Optional

from django.urls import NoReverseMatch, reverse

from apps.core.common.access import can_manage_users, can_view_dataops, can_view_mappings, can_view_reports


def safe_reverse(url_name: str, **kwargs) -> str:
    try:
        return reverse(url_name, kwargs=kwargs)
    except NoReverseMatch:
        return "#"


def is_visible(check: Optional[Callable[[object], bool]], user) -> bool:
    if check is None:
        return True
    return check(user)


SIDEBAR_MENU = [
    {
        "title": "Main",
        "items": [
            {
                "label": "Dashboard",
                "icon": "fas fa-tachometer-alt",
                "url_name": "analytics:metrics",
                "active_names": [("analytics", "metrics")],
                "icon_classes": "bg-sky-100 text-sky-700 dark:bg-sky-500/10 dark:text-sky-400",
            },
            {
                "label": "Report Groups",
                "icon": "fas fa-file-alt",
                "url_name": "powerbi:group-list",
                "visible_if": can_view_reports,
                "active_names": [
                    ("powerbi", "group-list"),
                    ("powerbi", "group-detail"),
                ],
                "icon_classes": "bg-violet-100 text-violet-700 dark:bg-violet-500/10 dark:text-violet-400",
            },
            {
                # An Angular-only page (no Django URL): app_route instead of url_name. Same rule as the Reports menu's
                # AI Insights group (powerbi context_processors.ai_insights_group): everyone with reports.
                "label": "AI Insights",
                "icon": "fas fa-magic",
                "app_route": "/insights",
                "visible_if": can_view_reports,
                "icon_classes": "bg-indigo-100 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-400",
            },
            # {
            #     "label": "Metrics",
            #     "icon": "fas fa-chart-pie",
            #     "url_name": "analytics:metrics",
            #     "active_names": [("analytics", "metrics")],
            #     "icon_classes": "bg-violet-100 text-violet-700 dark:bg-violet-500/10 dark:text-violet-400",
            # },
            
        ],
    },
    # {
    #     "title": "Reports",
    #     "visible_if": can_view_reports,
    #     "items": [
    #         {
    #             "label": "Report Groups",
    #             "icon": "fas fa-file-alt",
    #             "url_name": "powerbi:group-list",
    #             "active_names": [
    #                 ("powerbi", "group-list"),
    #                 ("powerbi", "group-detail"),
    #             ],
    #             "icon_classes": "bg-violet-100 text-violet-700 dark:bg-violet-500/10 dark:text-violet-400",
    #         },
    #     ],
    # },
    {
        "title": "Budget & Forecast",
        "items": [
            {
                "label": "Forecast",
                "icon": "fas fa-chart-line",
                "url_name": "forecast:home",
                "active_names": [("forecast", "home")],
                "icon_classes": "bg-cyan-100 text-cyan-700 dark:bg-cyan-500/10 dark:text-cyan-400",
            },
            {
                "label": "Budget",
                "icon": "fas fa-wallet",
                "url_name": "budget:home",
                "active_names": [("budget", "home"), ("budget", "version"), ("budget", "editor")],
                "icon_classes": "bg-amber-100 text-amber-700 dark:bg-amber-500/10 dark:text-amber-400",
            },
            {
                "label": "Actual update",
                "icon": "fas fa-edit",
                "url_name": "actual:home",
                "active_names": [("actual", "home"), ("actual", "version"), ("actual", "editor")],
                "icon_classes": "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-400",
            },
        ],
        "card": True,
    },
    {
        # Same pages as the database menu in the navbar, kept here too so they are one tap away on a phone.
        "title": "Data management",
        "visible_if": can_view_dataops,
        "items": [
            {
                "label": "Data overview",
                "icon": "fas fa-database",
                "url_name": "dataops:dashboard",
                "active_names": [("dataops", "dashboard"), ("dataops", "day")],
                "icon_classes": "bg-cyan-100 text-cyan-700 dark:bg-cyan-500/10 dark:text-cyan-400",
            },
            {
                "label": "Reload requests",
                "icon": "fas fa-sync-alt",
                "url_name": "dataops:requests",
                "active_names": [("dataops", "requests")],
                "icon_classes": "bg-sky-100 text-sky-700 dark:bg-sky-500/10 dark:text-sky-400",
            },
            {
                "label": "Exchange rates",
                "icon": "fas fa-coins",
                "url_name": "exchange:home",
                "active_names": [("exchange", "home"), ("exchange", "table"), ("exchange", "currencies")],
                "icon_classes": "bg-teal-100 text-teal-700 dark:bg-teal-500/10 dark:text-teal-400",
            },
        ],
        "card": True,
    },
    {
        # Help center (apps/helpcenter), for everyone signed in. Also the ? menu in the navbar.
        "title": "Help and support",
        "items": [
            {
                "label": "Help center",
                "icon": "fas fa-life-ring",
                "url_name": "help:home",
                "active_names": [("help", "home"), ("help", "articles"), ("help", "article"), ("help", "manage"),
                                 ("help", "article-new"), ("help", "article-edit")],
                "icon_classes": "bg-violet-100 text-violet-700 dark:bg-violet-500/10 dark:text-violet-400",
            },
            {
                "label": "Support tickets",
                "icon": "fas fa-ticket-alt",
                "url_name": "help:tickets",
                "active_names": [("help", "tickets"), ("help", "ticket"), ("help", "ticket-new"), ("help", "chat")],
                "icon_classes": "bg-rose-100 text-rose-700 dark:bg-rose-500/10 dark:text-rose-400",
            },
        ],
        "card": True,
    },
    # {
    #     "title": "Administration",
    #     "items": [
    #         {
    #             "label": "User Management",
    #             "icon": "fas fa-users-cog",
    #             "url_name": "users:list",
    #             "active_names": [("users", "list")],
    #             "visible_if": can_manage_users,
    #             "icon_classes": "bg-blue-100 text-blue-700 dark:bg-blue-500/10 dark:text-blue-400",
    #         },
    #     ],
    # },
    # {
    #     "title": "Settings",
    #     "visible_if": can_view_mappings,
    #     "items": [
    #         {
    #             "label": "Mappings Overview",
    #             "icon": "fas fa-sitemap",
    #             "url_name": "settings_mappings:overview",
    #             "active_names": [("settings_mappings", "overview")],
    #             "icon_classes": "bg-indigo-100 text-indigo-700 dark:bg-indigo-500/10 dark:text-indigo-400",
    #         },
    #     ],
    #     "card": True,
    # },
]


def item_is_active(request, item: dict) -> bool:
    resolver_match = getattr(request, "resolver_match", None)
    if not resolver_match:
        return False

    current_namespace = resolver_match.namespace
    current_name = resolver_match.url_name

    for namespace, url_name in item.get("active_names", []):
        if current_namespace == namespace and current_name == url_name:
            return True

    return False


def build_sidebar_menu(request) -> list[dict]:
    user = request.user
    menu = []

    for section in SIDEBAR_MENU:
        if not is_visible(section.get("visible_if"), user):
            continue

        section_items = []

        for item in section.get("items", []):
            if not is_visible(item.get("visible_if"), user):
                continue

            section_items.append(
                {
                    "label": item["label"],
                    "icon": item.get("icon"),
                    "url": "/app" + item["app_route"] if item.get("app_route") else safe_reverse(item["url_name"]),
                    "active": item_is_active(request, item),
                    "icon_classes": item.get(
                        "icon_classes",
                        "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
                    ),
                }
            )

        if section_items:
            menu.append(
                {
                    "title": section["title"],
                    "items": section_items,
                    "card": section.get("card", False),
                }
            )

    return menu