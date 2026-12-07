"""Django admin for finance (the backup: the site owner works in the app, /app/finance)."""

from django.contrib import admin

from .models import (BillingEvent, BillingSettings, Contract, ContractCharge, ContractLine, CreditNote, Fee, Invoice,
                     InvoiceLine, Payment, Plan, PlanItem)


@admin.register(BillingSettings)
class BillingSettingsAdmin(admin.ModelAdmin):
    list_display = ['company_name', 'currency', 'tax_rate', 'payment_terms_days', 'auto_issue']


@admin.register(Fee)
class FeeAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'kind', 'billing', 'amount', 'currency', 'is_active']
    list_filter = ['kind', 'billing', 'is_active']


class PlanItemInline(admin.TabularInline):
    model = PlanItem
    extra = 0
    autocomplete_fields = []


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'billing_months', 'price', 'currency', 'is_active']
    inlines = [PlanItemInline]


class ContractLineInline(admin.TabularInline):
    model = ContractLine
    extra = 0


class ContractChargeInline(admin.TabularInline):
    model = ContractCharge
    extra = 0


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ['number', 'organization', 'status', 'billing_months', 'starts_on', 'ends_on', 'next_invoice_on']
    list_filter = ['status', 'billing_months']
    search_fields = ['number', 'organization__name']
    inlines = [ContractLineInline, ContractChargeInline]
    readonly_fields = ['public_token']


class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ['number', 'organization', 'property', 'status', 'issue_date', 'due_date', 'total', 'amount_paid']
    list_filter = ['status', 'kind']
    search_fields = ['number', 'organization__name', 'bill_to_name']
    inlines = [InvoiceLineInline, PaymentInline]
    readonly_fields = ['public_token', 'seller']


@admin.register(CreditNote)
class CreditNoteAdmin(admin.ModelAdmin):
    list_display = ['number', 'invoice', 'issued_on', 'amount', 'reason']


@admin.register(BillingEvent)
class BillingEventAdmin(admin.ModelAdmin):
    list_display = ['created_at', 'kind', 'organization', 'contract', 'invoice', 'message']
    list_filter = ['kind']
