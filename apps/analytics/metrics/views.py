
# apps/analytics/views/metrics.py

from datetime import date
from django.utils.dateparse import parse_date
from django.utils.http import urlencode

from apps.analytics.metrics.services.metrics_reader import (
    build_chart_data,
    build_dashboard_groups,
)
from apps.analytics.metrics.services.periods import resolve_period_range


from apps.core.common.access import (
    get_user_property_ids,
    get_accessible_properties,
    get_current_property,
)
from apps.analytics.kpi.views import AnalyticsBaseView

class MetricsView(AnalyticsBaseView):
    template_name = "analytics/metrics.html"
    analytics_label = "Metrics"
    page_title = "Metrics"

    builder = staticmethod(lambda user, property_obj=None, start_date=None, end_date=None: {})

    period_options = ["MTD", "TM", "LM", "YTD", "YTG", "FY", "LY", "12M"]

    def get_requested_property_values(self):
        property_value = self.request.GET.get("property")
        if property_value and str(property_value).isdigit():
            return [int(property_value)]

        property_id = self.request.GET.get("property_id")
        if property_id and str(property_id).isdigit():
            return [int(property_id)]

        requested_property_ids = [
            int(value)
            for value in self.request.GET.getlist("property_ids")
            if str(value).isdigit()
        ]
        if requested_property_ids:
            return requested_property_ids

        return []

    def get_selected_property_ids(self):
        user = self.request.user

        accessible_property_ids = set(get_user_property_ids(user))

        if not accessible_property_ids:
            return []

        requested_property_ids = self.get_requested_property_values()

        if requested_property_ids:
            return [
                property_id
                for property_id in requested_property_ids
                if property_id in accessible_property_ids
            ]

        return list(accessible_property_ids)

    def get_resolved_period(self):
        active_period = self.request.GET.get("period", "FY")

        start_date_raw = self.request.GET.get("start_date", "")
        end_date_raw = self.request.GET.get("end_date", "")

        custom_start = parse_date(start_date_raw) if start_date_raw else None
        custom_end = parse_date(end_date_raw) if end_date_raw else None

        return resolve_period_range(
            period=active_period,
            today=date.today(),
            start_date=custom_start,
            end_date=custom_end,
        )

    def get_dashboard_groups(self):
        period_range = self.get_resolved_period()

        property_ids = self.get_selected_property_ids()

        if not property_ids:
            return []

        return build_dashboard_groups(
            property_ids=property_ids,
            start_date=period_range.start_date,
            end_date=period_range.end_date,
        )

    def get_chart_data(self):
        period_range = self.get_resolved_period()

        property_ids = self.get_selected_property_ids()

        if not property_ids:
            return {
                "categories": [],
                "series": {},
            }

        return build_chart_data(
            property_ids=property_ids,
            start_date=period_range.start_date,
            end_date=period_range.end_date,
        )

    def get_current_group(self, dashboard_groups):
        active_group = self.request.GET.get("group", "performance")

        if not dashboard_groups:
            return {
                "key": active_group,
                "label": "Performance",
                "cards": [],
            }

        groups_map = {group["key"]: group for group in dashboard_groups}
        return groups_map.get(active_group, dashboard_groups[0])

    def apply_active_card_options(self, current_group, current_state):
        for card in current_group["cards"]:
            if not card["options"]:
                continue

            param_name = f"{card['card_key']}_metric"
            default_option_key = card["options"][0]["key"]
            requested_option_key = self.request.GET.get(param_name, default_option_key)

            selected_option = next(
                (
                    option
                    for option in card["options"]
                    if option["key"] == requested_option_key
                ),
                card["options"][0],
            )

            card["active_option_key"] = selected_option["key"]
            card["active_option"] = selected_option
            current_state[param_name] = selected_option["key"]

    def apply_option_querystrings(self, current_group, current_state):
        for card in current_group["cards"]:
            param_name = f"{card['card_key']}_metric"

            for option in card["options"]:
                state_for_option = current_state.copy()
                state_for_option[param_name] = option["key"]
                option["querystring"] = urlencode(state_for_option)

    def get_period_links(self, current_state, active_period, is_custom_range):
        period_links = []

        for period in self.period_options:
            state_for_period = current_state.copy()
            state_for_period["period"] = period
            state_for_period["start_date"] = ""
            state_for_period["end_date"] = ""

            period_links.append(
                {
                    "label": period,
                    "querystring": urlencode(state_for_period),
                    "is_active": period == active_period and not is_custom_range,
                }
            )

        return period_links

    def get_metrics_context(self):
        # active_period = self.request.GET.get("period", "FY")
        # start_date = self.request.GET.get("start_date", "")
        # end_date = self.request.GET.get("end_date", "")

        # dashboard_groups = self.get_dashboard_groups()
        # current_group = self.get_current_group(dashboard_groups)

        # is_custom_range = bool(start_date and end_date)
        
        active_period = self.request.GET.get("period", "FY")

        requested_start_date = self.request.GET.get("start_date", "")
        requested_end_date = self.request.GET.get("end_date", "")

        period_range = self.get_resolved_period()

        start_date = period_range.start_date.isoformat()
        end_date = period_range.end_date.isoformat()

        dashboard_groups = self.get_dashboard_groups()
        current_group = self.get_current_group(dashboard_groups)

        is_custom_range = bool(requested_start_date and requested_end_date)

        current_state = {
            "group": current_group["key"],
            "period": active_period,
            "start_date": start_date,
            "end_date": end_date,
        }

        requested_property_ids = self.get_requested_property_values()
        if requested_property_ids:
            if len(requested_property_ids) == 1:
                current_state["property"] = requested_property_ids[0]
            else:
                current_state["property_ids"] = requested_property_ids

        self.apply_active_card_options(current_group, current_state)
        self.apply_option_querystrings(current_group, current_state)

        selected_property_id = None
        selected_property_ids = []
        if requested_property_ids:
            if len(requested_property_ids) == 1:
                selected_property_id = requested_property_ids[0]
            else:
                selected_property_ids = requested_property_ids

        return {
            "groups": dashboard_groups,
            "active_group": current_group["key"],
            "current_group": current_group,
            "active_period": active_period,
            "period_links": self.get_period_links(
                current_state=current_state,
                active_period=active_period,
                is_custom_range=is_custom_range,
            ),
            "calendar_querystring": urlencode(current_state),
            "start_date": start_date,
            "end_date": end_date,
            "is_custom_range": is_custom_range,
            "selected_property_id": selected_property_id,
            "selected_property_ids": selected_property_ids,
            "chart_data_json": self.get_chart_data(),
            "has_metrics_data": any(
                card["options"]
                for group in dashboard_groups
                for card in group["cards"]
            ),
        }

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(self.get_metrics_context())
        return context
