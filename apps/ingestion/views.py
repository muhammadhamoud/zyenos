from __future__ import annotations

from dataclasses import asdict
from django.conf import settings

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.shortcuts import render
from django.urls import reverse_lazy
from django.views.generic.edit import FormView

from apps.ingestion.forms import RoiDailyIngestionForm
from apps.ingestion.services.ingestion_service import RoiDailyIngestionService


class RoiDailyIngestionRunView(LoginRequiredMixin, PermissionRequiredMixin, FormView):
    template_name = "ingestion/roi_daily_ingestion_form.html"
    form_class = RoiDailyIngestionForm
    success_url = reverse_lazy("ingestion:roi_daily_ingestion_run")

    permission_required = "properties.view_dataops"
    raise_exception = True

    def get_initial(self):
        initial = super().get_initial()

        property_code = self.request.GET.get("property")
        if property_code:
            initial["property_code"] = property_code.strip().upper()
            initial["target_mode"] = "today"

        return initial

    def form_valid(self, form):
        target_date = form.resolve_target_date()
        property_code = form.cleaned_data["property_code"]

        service = RoiDailyIngestionService(
            batch_size=form.cleaned_data["batch_size"],
            dry_run=form.cleaned_data["dry_run"],
            staging_db_alias=getattr(settings, "STAGING_DATABASE_ALIAS", "staging"),
        )

        result = service.run(
            target_date=target_date,
            property_code=property_code,
            process_older_unloaded=not form.cleaned_data["no_older_unloaded"],
            force_reload=form.cleaned_data["force_reload"],
        )

        if result.files_failed:
            messages.warning(
                self.request,
                f"ROI ingestion completed with {result.files_failed} failed file(s).",
            )
        else:
            messages.success(
                self.request,
                "ROI ingestion completed successfully.",
            )

        return render(
            self.request,
            "ingestion/roi_daily_ingestion_result.html",
            {
                "form": form,
                "result": result,
                "result_dict": asdict(result),
                "target_date": target_date,
                "property_code": property_code,
            },
        )
    

    