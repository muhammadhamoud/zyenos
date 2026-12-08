"""
Finance and invoicing: how the site team charges organizations and properties for the portal.

    Fee            the price list of one-time and recurring charges (setup, integration, invoicing fee, training ...)
    Plan           what a property subscribes to: a price per month and the report groups / single reports
                   it opens (PlanItem)
    Contract       an organization's agreement: properties on plans (ContractLine), extra fees (ContractCharge),
                   billing terms. Signing it (by the site team, or by the customer on the public link) grants the
                   reports and starts invoicing
    Invoice        with InvoiceLine, Payment and CreditNote; a public link (token) lets the customer view and
                   download it without signing in
    BillingEvent   the history of a contract / invoice (created, signed, issued, sent, viewed, paid, reminded ...)

Money is Decimal with 2 places; every amount on an invoice is stored, so an invoice never changes after it is issued
(the seller and bill-to details are copied onto it too). Rules live in services.py and engine.py, not here.
Portal tables must migrate on every engine (PostgreSQL, MySQL, SQL Server, SQLite): no partial or nulls-distinct
constraints, so numbers of drafts are '' and uniqueness of issued numbers is kept by NumberSequence.
"""

from __future__ import annotations

import builtins
import secrets
from decimal import Decimal

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone

from apps.core.common.models import ActivatableModel, AuditUserModel, SortableModel, TimeStampedModel

ZERO = Decimal('0.00')


def new_token() -> str:
    """The secret part of a public link: 32 random bytes, URL-safe (43 characters)."""
    return secrets.token_urlsafe(32)


def money(**kw):
    return models.DecimalField(max_digits=14, decimal_places=2, default=ZERO, **kw)


class BillingPeriod(models.IntegerChoices):
    MONTHLY = 1, 'Monthly'
    QUARTERLY = 3, 'Quarterly'
    SEMIANNUAL = 6, 'Every 6 months'
    ANNUAL = 12, 'Yearly'


class Pricing(models.TextChoices):
    PROPERTY = 'property', 'Per property'
    ROOM = 'room', 'Per room'


class ChargeKind(models.TextChoices):
    SUBSCRIPTION = 'subscription', 'Subscription'
    SETUP = 'setup', 'Setup fee'
    INTEGRATION = 'integration', 'Integration fee'
    INVOICING = 'invoicing', 'Invoicing fee'
    TRAINING = 'training', 'Training'
    SUPPORT = 'support', 'Support'
    CUSTOMIZATION = 'customization', 'Customization'
    OTHER = 'other', 'Other'


class Billing(models.TextChoices):
    ONE_TIME = 'one_time', 'One time'
    RECURRING = 'recurring', 'Recurring, per month'


# ---------------------------------------------------------------------------------------------- settings
class BillingSettings(TimeStampedModel):
    """One record (pk 1): who we are on invoices, bank details, numbering, tax, payment terms, reminders."""

    company_name = models.CharField(max_length=160, blank=True, help_text='Shown at the top of invoices.')
    logo = models.FileField('Logo on documents', upload_to='finance/', blank=True,
                            validators=[FileExtensionValidator(['png', 'jpg', 'jpeg'])],
                            help_text='PNG or JPG, on a white or transparent background. Empty: the site logo, else the built-in mark.')
    legal_name = models.CharField(max_length=200, blank=True)
    address = models.TextField(blank=True)
    country = models.CharField(max_length=80, blank=True)
    tax_number = models.CharField('Tax registration no. (TRN)', max_length=80, blank=True)
    registration_number = models.CharField('Trade licence / registration no.', max_length=80, blank=True)
    email = models.EmailField('Billing e-mail', blank=True)
    phone = models.CharField(max_length=40, blank=True)
    website = models.CharField(max_length=200, blank=True)

    bank_name = models.CharField(max_length=120, blank=True)
    bank_account_name = models.CharField(max_length=160, blank=True)
    bank_account_number = models.CharField(max_length=60, blank=True)
    iban = models.CharField('IBAN', max_length=60, blank=True)
    swift = models.CharField('SWIFT / BIC', max_length=20, blank=True)
    bank_address = models.CharField(max_length=255, blank=True)
    payment_link = models.URLField(blank=True, help_text='Optional "Pay online" address shown on every invoice.')
    card_payments = models.BooleanField('Card payments (Stripe)', default=True,
                                        help_text='Offer "Pay by card" on open invoices (needs STRIPE_SECRET_KEY on the server).')

    currency = models.CharField(max_length=3, default='USD')
    tax_name = models.CharField(max_length=20, default='VAT')
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('5.00'))
    invoice_prefix = models.CharField(max_length=10, default='INV')
    credit_note_prefix = models.CharField(max_length=10, default='CN')
    contract_prefix = models.CharField(max_length=10, default='CT')
    payment_terms_days = models.PositiveSmallIntegerField(default=30)

    notice_days = models.PositiveSmallIntegerField(
        default=7, help_text='Days before a billing date that the customer is told what the next invoice will be.')
    reminder_days_before = models.PositiveSmallIntegerField(
        default=3, help_text='Days before the due date for a friendly reminder (0 = none).')
    overdue_reminder_every = models.PositiveSmallIntegerField(
        default=7, help_text='Days between reminders once an invoice is overdue (0 = none).')
    max_overdue_reminders = models.PositiveSmallIntegerField(default=3)
    suspend_after_days = models.PositiveSmallIntegerField(
        default=0, help_text='Suspend the contract (reports switched off) when an invoice is this many days overdue. 0 = never.')
    auto_issue = models.BooleanField(
        default=True, help_text='Scheduled invoices are issued and sent by themselves; off = kept as drafts for review.')
    send_emails = models.BooleanField(default=True, help_text='E-mail invoices, notices and reminders to the billing contact.')
    renewal_notice_days = models.PositiveSmallIntegerField(
        default=30, help_text="Days before a contract's term ends that the customer and the site team are told (0 = none).")
    report_rate_table = models.ForeignKey(
        'planningexchange.RateTable', on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
        verbose_name='Overview conversion table',
        help_text="Exchange-rate table used to show the Finance overview's totals in one currency (its target).")

    invoice_notes = models.TextField(blank=True, default='Thank you for your business.')
    invoice_terms = models.TextField(
        blank=True, default='Payment is due within the terms shown above. Please quote the invoice number with your payment.')
    contract_terms = models.TextField(blank=True)

    class Meta:
        db_table = 'finance_settings'
        verbose_name = 'billing settings'
        verbose_name_plural = 'billing settings'

    @classmethod
    def get(cls) -> 'BillingSettings':
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return 'Billing settings'


class NumberSequence(models.Model):
    """Gapless numbers per prefix and year: INV-2026 -> 1, 2, 3 ... (taken under a row lock)."""
    key = models.CharField(max_length=30, unique=True)
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'finance_number_sequences'


# ---------------------------------------------------------------------------------------------- catalog
class Fee(TimeStampedModel, ActivatableModel, SortableModel):
    """A price-list entry the site team adds to contracts: setup, integration, invoicing fee, training ..."""
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=140)
    description = models.CharField(max_length=255, blank=True)
    kind = models.CharField(max_length=20, choices=ChargeKind.choices, default=ChargeKind.SETUP)
    billing = models.CharField(max_length=12, choices=Billing.choices, default=Billing.ONE_TIME)
    amount = money()
    currency = models.CharField(max_length=3, default='USD')
    taxable = models.BooleanField(default=True)
    per_property = models.BooleanField(default=True, help_text='Charged once per property (else once per contract).')

    class Meta:
        db_table = 'finance_fees'
        ordering = ['sort_order', 'name']

    def __str__(self):
        return self.name


class Plan(TimeStampedModel, ActivatableModel, SortableModel):
    """A subscription plan: a price per property (or per room) per month, and what it opens (PlanItem). Its billing
    period is how often it is invoiced by default (a contract's own setting decides): each invoice covers that many
    months of the monthly price."""
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    features = models.TextField(blank=True, help_text='One per line, shown on the contract.')
    billing_months = models.PositiveSmallIntegerField(choices=BillingPeriod.choices, default=BillingPeriod.MONTHLY)
    pricing = models.CharField(max_length=10, choices=Pricing.choices, default=Pricing.PROPERTY,
                               help_text="Per room: the price is per room, times the property's rooms.")
    price = money(help_text='Per property (or per room) per month.')
    currency = models.CharField(max_length=3, default='USD')
    setup_fee = money(help_text='Suggested one-time setup fee per property (added to the contract).')
    integration_fee = money(help_text='Suggested one-time integration fee per property (added to the contract).')
    trial_days = models.PositiveSmallIntegerField(default=0, help_text='Free days at the start of each property.')
    min_term_months = models.PositiveSmallIntegerField(default=12)

    class Meta:
        db_table = 'finance_plans'
        ordering = ['sort_order', 'name']

    def __str__(self):
        return self.name

    @property
    def per_room(self) -> bool:
        return self.pricing == Pricing.ROOM

    @property
    def unit(self) -> str:
        return 'room' if self.per_room else 'property'

    @property
    def monthly_price(self) -> Decimal:
        return self.price


class PlanItem(models.Model):
    """One thing a plan opens: a whole report group, or a single report."""
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name='items')
    report_group = models.ForeignKey('powerbiembedded.ReportGroup', on_delete=models.CASCADE, null=True, blank=True, related_name='+')
    report = models.ForeignKey('powerbiembedded.PowerBIReport', on_delete=models.CASCADE, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'finance_plan_items'
        constraints = [models.CheckConstraint(
            condition=(models.Q(report_group__isnull=False, report__isnull=True)
                       | models.Q(report_group__isnull=True, report__isnull=False)),
            name='finance_plan_item_one_target')]

    def __str__(self):
        return self.report_group.name if self.report_group_id else self.report.name


# ---------------------------------------------------------------------------------------------- contracts
class Contract(TimeStampedModel, AuditUserModel):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        SENT = 'sent', 'Sent for signature'
        ACTIVE = 'active', 'Signed (active)'
        SUSPENDED = 'suspended', 'Suspended'
        ENDED = 'ended', 'Ended'
        CANCELLED = 'cancelled', 'Cancelled'

    class Timing(models.TextChoices):
        ADVANCE = 'advance', 'In advance (at the start of each period)'
        ARREARS = 'arrears', 'In arrears (after each period)'

    LIVE = (Status.ACTIVE, Status.SUSPENDED)
    EDITABLE = (Status.DRAFT, Status.SENT)

    number = models.CharField(max_length=30, unique=True)
    organization = models.ForeignKey('propertycore.Organization', on_delete=models.PROTECT, related_name='contracts')
    title = models.CharField(max_length=160, default='Subscription agreement')
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)

    currency = models.CharField(max_length=3, default='USD')
    billing_months = models.PositiveSmallIntegerField(choices=BillingPeriod.choices, default=BillingPeriod.MONTHLY)
    billing_timing = models.CharField(max_length=8, choices=Timing.choices, default=Timing.ADVANCE)
    payment_terms_days = models.PositiveSmallIntegerField(default=30)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('5.00'))
    invoice_per_property = models.BooleanField(default=False, help_text='One invoice per property instead of one for the organization.')

    starts_on = models.DateField(null=True, blank=True)
    term_months = models.PositiveSmallIntegerField(default=12)
    ends_on = models.DateField(null=True, blank=True)
    auto_renew = models.BooleanField(default=True)
    renewal_uplift_pct = models.DecimalField(
        'Price uplift on renewal (%)', max_digits=5, decimal_places=2, default=Decimal('0'),
        help_text='Subscription and recurring fee prices rise by this % each time the term renews automatically.')
    renewal_notice_sent_for = models.DateField(null=True, blank=True, help_text='The term end the customer was last told about.')

    billed_until = models.DateField(null=True, blank=True, help_text='Last day already invoiced.')
    next_invoice_on = models.DateField(null=True, blank=True, db_index=True)
    notice_sent_for = models.DateField(null=True, blank=True, help_text='The billing date the customer was last told about.')

    billing_name = models.CharField(max_length=200, blank=True)
    billing_email = models.EmailField(blank=True)
    billing_cc = models.CharField(max_length=500, blank=True, help_text='More e-mail addresses, separated by commas.')
    billing_address = models.TextField(blank=True)
    billing_tax_number = models.CharField(max_length=80, blank=True)
    purchase_order = models.CharField('PO number', max_length=80, blank=True)

    sent_at = models.DateTimeField(null=True, blank=True)
    signed_on = models.DateField(null=True, blank=True)
    signed_by_name = models.CharField(max_length=160, blank=True)
    signed_by_title = models.CharField(max_length=120, blank=True)
    signed_by_email = models.EmailField(blank=True)
    signed_via = models.CharField(max_length=10, blank=True, choices=[('online', 'Online (public link)'), ('team', 'Recorded by the site team')])
    signed_ip = models.GenericIPAddressField(null=True, blank=True)
    signed_file = models.FileField(upload_to='finance/contracts/', blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)
    paused_properties = models.JSONField(default=list, blank=True,
                                         help_text='Properties this suspension switched off (switched on again on resume).')
    ended_on = models.DateField(null=True, blank=True)
    end_reason = models.CharField(max_length=255, blank=True)

    public_token = models.CharField(max_length=64, unique=True, default=new_token)
    terms = models.TextField(blank=True)
    notes = models.TextField(blank=True, help_text='Internal, never shown to the customer.')

    class Meta:
        db_table = 'finance_contracts'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.number} {self.organization.name}'

    @property
    def is_live(self) -> bool:
        return self.status in self.LIVE


class ContractLine(TimeStampedModel, ActivatableModel):
    """A property (or the whole organization, property empty) on a plan, at a price per month (an invoice covers the
    contract's billing period: that many months)."""
    contract = models.ForeignKey(Contract, on_delete=models.CASCADE, related_name='lines')
    property = models.ForeignKey('propertycore.Property', on_delete=models.PROTECT, null=True, blank=True, related_name='contract_lines')
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name='contract_lines')
    price = money(help_text="Per month, in the contract's currency (per room for a per-room plan).")
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1'),
                                   help_text='Rooms, for a per-room plan (1 otherwise).')
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=ZERO)
    starts_on = models.DateField(null=True, blank=True, help_text='Empty = the contract start.')
    ends_on = models.DateField(null=True, blank=True)
    free_until = models.DateField(null=True, blank=True, help_text='Trial: days up to this one are not charged.')

    class Meta:
        db_table = 'finance_contract_lines'
        ordering = ['property__name', 'id']

    def __str__(self):
        return f'{self.property.name if self.property_id else "Whole organization"}: {self.plan.name}'

    @builtins.property
    def amount(self) -> Decimal:
        """Per month, before the discount: price x rooms (x 1 for a per-property plan)."""
        return (self.price * self.quantity).quantize(Decimal('0.01'))

    @builtins.property
    def rooms_label(self) -> str:
        return f'{self.quantity.normalize():f} rooms' if self.plan.per_room else ''


class ContractCharge(TimeStampedModel):
    """A fee on a contract: one time (billed once, on signing or on bill_on) or every billing period."""
    contract = models.ForeignKey(Contract, on_delete=models.CASCADE, related_name='charges')
    fee = models.ForeignKey(Fee, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    property = models.ForeignKey('propertycore.Property', on_delete=models.PROTECT, null=True, blank=True, related_name='+')
    kind = models.CharField(max_length=20, choices=ChargeKind.choices, default=ChargeKind.SETUP)
    billing = models.CharField(max_length=12, choices=Billing.choices, default=Billing.ONE_TIME)
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1'))
    amount = money(help_text='Unit price (per month when recurring).')
    taxable = models.BooleanField(default=True)
    bill_on = models.DateField(null=True, blank=True, help_text='One time: when to bill it (empty = on signing).')
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    invoice = models.ForeignKey('Invoice', on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
                                help_text='One time: the invoice that billed it.')

    class Meta:
        db_table = 'finance_contract_charges'
        ordering = ['billing', 'id']

    def __str__(self):
        return self.description


# ---------------------------------------------------------------------------------------------- invoices
class Invoice(TimeStampedModel, AuditUserModel):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        ISSUED = 'issued', 'Issued'
        PARTIAL = 'partial', 'Partly paid'
        PAID = 'paid', 'Paid'
        VOID = 'void', 'Void'

    class Kind(models.TextChoices):
        SUBSCRIPTION = 'subscription', 'Subscription'
        ONE_TIME = 'one_time', 'Setup and fees'
        MANUAL = 'manual', 'Manual'

    OPEN = (Status.ISSUED, Status.PARTIAL)

    number = models.CharField(max_length=30, blank=True, db_index=True, help_text='Given when issued.')
    organization = models.ForeignKey('propertycore.Organization', on_delete=models.PROTECT, related_name='invoices')
    property = models.ForeignKey('propertycore.Property', on_delete=models.PROTECT, null=True, blank=True, related_name='invoices')
    contract = models.ForeignKey(Contract, on_delete=models.PROTECT, null=True, blank=True, related_name='invoices')
    kind = models.CharField(max_length=14, choices=Kind.choices, default=Kind.MANUAL)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)

    currency = models.CharField(max_length=3, default='USD')
    issue_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True, db_index=True)
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)

    subtotal = money()
    discount_total = money()
    tax_total = money()
    total = money()
    amount_paid = money()
    amount_credited = money()

    bill_to_name = models.CharField(max_length=200, blank=True)
    bill_to_address = models.TextField(blank=True)
    bill_to_tax_number = models.CharField(max_length=80, blank=True)
    bill_to_email = models.EmailField(blank=True)
    bill_to_cc = models.CharField(max_length=500, blank=True)
    purchase_order = models.CharField('PO number', max_length=80, blank=True)
    seller = models.JSONField(default=dict, blank=True, help_text='Our details as they were when it was issued.')

    notes = models.TextField(blank=True)
    terms = models.TextField(blank=True)
    public_token = models.CharField(max_length=64, unique=True, default=new_token)
    sent_at = models.DateTimeField(null=True, blank=True)
    first_viewed_at = models.DateTimeField(null=True, blank=True)
    last_viewed_at = models.DateTimeField(null=True, blank=True)
    view_count = models.PositiveIntegerField(default=0)
    reminders_sent = models.PositiveSmallIntegerField(default=0)
    last_reminder_on = models.DateField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'finance_invoices'
        ordering = ['-issue_date', '-id']

    def __str__(self):
        return self.number or f'Draft #{self.pk}'

    @builtins.property   # the field "property" hides the built-in here
    def balance(self) -> Decimal:
        return max(self.total - self.amount_paid - self.amount_credited, ZERO)

    @builtins.property   # the field "property" hides the built-in here
    def is_overdue(self) -> bool:
        return self.status in self.OPEN and bool(self.due_date) and self.due_date < timezone.localdate()

    @builtins.property   # the field "property" hides the built-in here
    def days_overdue(self) -> int:
        return (timezone.localdate() - self.due_date).days if self.is_overdue else 0

    @builtins.property   # the field "property" hides the built-in here
    def display_status(self) -> str:
        return 'overdue' if self.is_overdue else self.status

    @builtins.property   # the field "property" hides the built-in here
    def label(self) -> str:
        return self.number or f'Draft {self.pk}'


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='lines')
    sort_order = models.PositiveIntegerField(default=0)
    kind = models.CharField(max_length=20, choices=ChargeKind.choices, default=ChargeKind.OTHER)
    description = models.CharField(max_length=255)
    detail = models.CharField(max_length=255, blank=True, help_text='Period, property, proration.')
    property = models.ForeignKey('propertycore.Property', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1'))
    unit_price = money()
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=ZERO)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=ZERO)
    net = money()
    tax = money()
    total = money()
    contract_line = models.ForeignKey(ContractLine, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    contract_charge = models.ForeignKey(ContractCharge, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'finance_invoice_lines'
        ordering = ['sort_order', 'id']


class Payment(TimeStampedModel):
    class Method(models.TextChoices):
        BANK = 'bank', 'Bank transfer'
        CARD = 'card', 'Card'
        CHEQUE = 'cheque', 'Cheque'
        CASH = 'cash', 'Cash'
        ONLINE = 'online', 'Online payment'
        OTHER = 'other', 'Other'

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='payments')
    paid_on = models.DateField(default=timezone.localdate)
    amount = money()
    method = models.CharField(max_length=10, choices=Method.choices, default=Method.BANK)
    reference = models.CharField(max_length=120, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'finance_payments'
        ordering = ['-paid_on', '-id']


class OnlinePayment(TimeStampedModel):
    """One card checkout (Stripe Checkout Session) started from the public invoice page; when paid, the Payment it
    recorded. session_id is unique, so a payment is never recorded twice (webhook and return both try)."""
    class Status(models.TextChoices):
        OPEN = 'open', 'Started'
        PAID = 'paid', 'Paid'
        EXPIRED = 'expired', 'Expired'
        FAILED = 'failed', 'Failed'

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='online_payments')
    provider = models.CharField(max_length=20, default='stripe')
    session_id = models.CharField(max_length=255, unique=True)
    payment_intent = models.CharField(max_length=255, blank=True)
    amount = money()
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    payment = models.OneToOneField(Payment, on_delete=models.SET_NULL, null=True, blank=True, related_name='online')

    class Meta:
        db_table = 'finance_online_payments'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.invoice.label}: {self.get_status_display()}'


class CreditNote(TimeStampedModel):
    """Takes an amount (tax included) off an issued invoice: a mistake, a goodwill credit, a cancelled service."""
    number = models.CharField(max_length=30, unique=True)
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name='credit_notes')
    issued_on = models.DateField(default=timezone.localdate)
    amount = money(help_text='Tax included.')
    tax = money()
    reason = models.CharField(max_length=255)
    public_token = models.CharField(max_length=64, unique=True, default=new_token)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'finance_credit_notes'
        ordering = ['-issued_on', '-id']


class BillingEvent(models.Model):
    """The history shown on a contract and an invoice."""
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    organization = models.ForeignKey('propertycore.Organization', on_delete=models.CASCADE, null=True, blank=True, related_name='+')
    contract = models.ForeignKey(Contract, on_delete=models.CASCADE, null=True, blank=True, related_name='events')
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, null=True, blank=True, related_name='events')
    kind = models.CharField(max_length=30)
    message = models.CharField(max_length=500)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'finance_events'
        ordering = ['-created_at', '-id']
