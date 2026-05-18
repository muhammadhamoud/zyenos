from __future__ import annotations

from datetime import date

from django import forms

from apps.ingestion.services.model_resolver import get_property_model
from apps.ingestion.utils.dates import dubai_today


INPUT_CLASS = (
    "w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm "
    "text-slate-900 shadow-sm outline-none transition "
    "placeholder:text-slate-400 "
    "focus:border-blue-500 focus:ring-4 focus:ring-blue-500/10 "
    "dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 "
    "dark:placeholder:text-slate-500 dark:focus:border-blue-400 dark:focus:ring-blue-400/10"
)

SELECT_CLASS = (
    "w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm "
    "text-slate-900 shadow-sm outline-none transition "
    "focus:border-blue-500 focus:ring-4 focus:ring-blue-500/10 "
    "dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 "
    "dark:focus:border-blue-400 dark:focus:ring-blue-400/10"
)

CHECKBOX_CLASS = (
    "h-4 w-4 rounded border-slate-300 text-blue-600 "
    "focus:ring-blue-500 dark:border-slate-600 dark:bg-slate-900"
)

RADIO_CLASS = (
    "h-4 w-4 border-slate-300 text-blue-600 "
    "focus:ring-blue-500 dark:border-slate-600 dark:bg-slate-900"
)


class RoiDailyIngestionForm(forms.Form):
    target_mode = forms.ChoiceField(
        choices=[
            ("today", "Today"),
            ("date", "Specific date"),
            ("auto", "Auto"),
        ],
        initial="today",
        widget=forms.RadioSelect(
            attrs={
                "class": RADIO_CLASS,
            }
        ),
    )

    target_date = forms.DateField(
        required=False,
        widget=forms.DateInput(
            attrs={
                "type": "date",
                "class": INPUT_CLASS,
            }
        ),
    )

    property_code = forms.ChoiceField(
        required=True,
        label="Property",
        widget=forms.Select(
            attrs={
                "class": SELECT_CLASS,
            }
        ),
    )

    dry_run = forms.BooleanField(
        required=False,
        initial=False,
        widget=forms.CheckboxInput(
            attrs={
                "class": CHECKBOX_CLASS,
            }
        ),
    )

    force_reload = forms.BooleanField(
        required=False,
        initial=False,
        widget=forms.CheckboxInput(
            attrs={
                "class": CHECKBOX_CLASS,
            }
        ),
    )

    no_older_unloaded = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(
            attrs={
                "class": CHECKBOX_CLASS,
            }
        ),
    )

    batch_size = forms.IntegerField(
        required=True,
        min_value=100,
        initial=5000,
        widget=forms.NumberInput(
            attrs={
                "class": INPUT_CLASS,
                "min": "100",
                "step": "100",
            }
        ),
    )

    # database = forms.CharField(
    #     required=True,
    #     initial="staging",
    #     widget=forms.TextInput(
    #         attrs={
    #             "class": INPUT_CLASS,
    #             "placeholder": "staging",
    #         }
    #     ),
    # )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        Property = get_property_model()
        properties = (
            Property.objects.using("default")
            .filter(is_active=True)
            .order_by("name")
        )

        self.fields["property_code"].choices = [
            (
                str(property_obj.resort).strip().upper(),
                f"{property_obj.name} - {property_obj.resort}",
            )
            for property_obj in properties
            if getattr(property_obj, "resort", None)
        ]

        self.fields["target_mode"].label = "Target date mode"
        self.fields["dry_run"].label = "Dry run only"
        self.fields["force_reload"].label = "Force reload"
        self.fields["no_older_unloaded"].label = "Only selected date"

    def clean(self):
        cleaned_data = super().clean()

        if cleaned_data.get("target_mode") == "date" and not cleaned_data.get("target_date"):
            self.add_error("target_date", "Please select a date.")

        return cleaned_data

    def resolve_target_date(self) -> date | None:
        target_mode = self.cleaned_data["target_mode"]

        if target_mode == "today":
            return dubai_today()

        if target_mode == "date":
            return self.cleaned_data["target_date"]

        return None