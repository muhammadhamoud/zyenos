"""
The daily billing run: run_billing(). Safe to run any number of times a day (every step checks what was already
done), so it can be started by hand (Finance > Run billing now, a background job), by `manage.py run_billing`
(Windows task / cron), or later by Celery beat (tasks.py) without changes.

Steps, per contract or invoice:
1. Term: an active contract past its end is renewed for another term (auto_renew, prices raised by the contract's
   renewal uplift %) or ended (reports switched off).
   Before that, `renewal_notice_days` before the term ends, the customer's Owners / Admins, the billing contact and
   the site team are told whether it renews (and at what uplift) or ends.
2. Notice: `notice_days` before a billing date the customer's Owners / Admins get a notification and the billing
   contact an e-mail with what the next invoice will be, so they can review the cycle before it is issued.
3. Invoices: every period whose billing date has come is invoiced (catching up missed days), issued and e-mailed
   (or kept as drafts for review when *Issue invoices by themselves* is off). Due one-time fees too.
4. Reminders: `reminder_days_before` the due date, then every `overdue_reminder_every` days once overdue, at most
   `max_overdue_reminders` times.
5. Suspension (optional): a contract with an invoice `suspend_after_days` overdue is suspended (reports off) and
   resumes by itself once paid.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from django.db import transaction

from . import services as S
from .models import BillingSettings, Contract, Invoice

MAX_CATCH_UP = 36   # periods invoiced for one contract in one run (a monthly contract three years behind)


@dataclass
class RunResult:
    day: date
    dry_run: bool = False
    invoices: list = field(default_factory=list)
    notices: list = field(default_factory=list)
    renewal_notices: list = field(default_factory=list)
    reminders: list = field(default_factory=list)
    renewed: list = field(default_factory=list)
    ended: list = field(default_factory=list)
    suspended: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    def summary(self) -> str:
        parts = [f'{len(self.invoices)} invoice{"s" if len(self.invoices) != 1 else ""}',
                 f'{len(self.notices)} upcoming notice{"s" if len(self.notices) != 1 else ""}',
                 f'{len(self.reminders)} reminder{"s" if len(self.reminders) != 1 else ""}']
        if self.renewal_notices:
            parts.append(f'{len(self.renewal_notices)} renewal notice{"s" if len(self.renewal_notices) != 1 else ""}')
        if self.renewed:
            parts.append(f'{len(self.renewed)} renewed')
        if self.ended:
            parts.append(f'{len(self.ended)} ended')
        if self.suspended:
            parts.append(f'{len(self.suspended)} suspended')
        if self.errors:
            parts.append(f'{len(self.errors)} failed')
        return ('Dry run: would make ' if self.dry_run else '') + ', '.join(parts) + f' ({S.fmt_date(self.day)}).'

    def as_dict(self) -> dict:
        return {'day': self.day.isoformat(), 'dry_run': self.dry_run, 'summary': self.summary(),
                'invoices': self.invoices, 'notices': self.notices, 'renewal_notices': self.renewal_notices, 'reminders': self.reminders,
                'renewed': self.renewed, 'ended': self.ended, 'suspended': self.suspended, 'errors': self.errors}


def bill_contract(contract: Contract, *, upto: date, user=None, dry_run: bool = False) -> list[str]:
    """Invoice every period of this contract whose billing date is on or before `upto`. Returns the invoice labels."""
    s = BillingSettings.get()
    made = []
    for _ in range(MAX_CATCH_UP):
        period = S.next_period(contract)
        if not period or S.invoice_date_for(contract, period) > upto:
            break
        if dry_run:
            total = sum(d.amounts()[2] for lines in S.period_lines(contract, *period).values() for d in lines)
            made.append(f'{contract.number}: {S.fmt_date(period[0])} – {S.fmt_date(period[1])}, {S.fmt_money(total, contract.currency)}')
            contract.billed_until = period[1]
            continue
        with transaction.atomic():
            groups = S.period_lines(contract, *period)
            for prop_id, lines in groups.items():
                if not lines or sum(d.amounts()[2] for d in lines) <= 0:
                    continue
                prop = contract.organization.properties.filter(pk=prop_id).first() if prop_id else None
                inv = S.create_invoice(contract.organization, contract=contract, property=prop,
                                       kind=Invoice.Kind.SUBSCRIPTION, lines=lines, user=user, period=period)
                if s.auto_issue:
                    S.issue_invoice(inv, user=user, send=s.send_emails)   # dated today, also when catching up
                made.append(f'{inv.label} ({contract.organization.name}, {S.fmt_money(inv.total, inv.currency)})')
            contract.billed_until = period[1]
            S.refresh_schedule(contract, save=False)
            contract.save(update_fields=['billed_until', 'next_invoice_on', 'updated_at'])
    if not dry_run:
        made += [f'{i.label} (one-time fees)' for i in S.bill_one_time(contract, on=upto, user=user)]
    if made and not s.auto_issue and not dry_run:
        from . import notify
        transaction.on_commit(lambda: notify.drafts_to_review(contract.pk, len(made)))
    return made


def run_billing(day: date | None = None, *, dry_run: bool = False, user=None, progress=None) -> RunResult:
    day = day or S.today()
    s = BillingSettings.get()
    result = RunResult(day=day, dry_run=dry_run)
    from . import notify

    # 1. term ends: renew or end
    for c in Contract.objects.filter(status__in=Contract.LIVE, ends_on__lt=day).select_related('organization'):
        try:
            if dry_run:
                (result.renewed if c.auto_renew else result.ended).append(c.number)
                continue
            # the ending term's periods due by today are invoiced first, at its own prices (a run that missed days,
            # or an in-arrears contract whose last period is invoiced the day after the term ends)
            if c.auto_renew:
                while c.ends_on and c.ends_on < day:
                    result.invoices += bill_contract(c, upto=day, user=user)
                    S.renew_contract(c, user=user, uplift=True)
                result.renewed.append(c.number)
            else:   # end_contract sends the final invoice
                S.end_contract(c, ends_on=c.ends_on, reason='Term ended', user=user)
                result.ended.append(c.number)
        except Exception as exc:   # one contract must not stop the run
            result.errors.append(f'{c.number}: {exc}')

    live = list(Contract.objects.filter(status__in=Contract.LIVE).select_related('organization'))
    for i, c in enumerate(live, 1):
        if progress:
            progress(i, len(live), f'{c.number} {c.organization.name}')
        try:
            # 1b. renewal notice
            if (s.renewal_notice_days and c.ends_on and c.ends_on >= day
                    and c.ends_on - timedelta(days=s.renewal_notice_days) <= day and c.renewal_notice_sent_for != c.ends_on):
                result.renewal_notices.append(f'{c.number} ({"renews" if c.auto_renew else "ends"} {S.fmt_date(c.ends_on)})')
                if not dry_run:
                    c.renewal_notice_sent_for = c.ends_on
                    c.save(update_fields=['renewal_notice_sent_for', 'updated_at'])
                    notify.renewal_notice(c.pk)
            # 2. upcoming notice
            if c.next_invoice_on is None:
                S.refresh_schedule(c, save=not dry_run)
            if (s.notice_days and c.next_invoice_on and c.next_invoice_on > day
                    and c.next_invoice_on - timedelta(days=s.notice_days) <= day and c.notice_sent_for != c.next_invoice_on):
                result.notices.append(f'{c.number} ({S.fmt_date(c.next_invoice_on)})')
                if not dry_run:
                    c.notice_sent_for = c.next_invoice_on
                    c.save(update_fields=['notice_sent_for', 'updated_at'])
                    notify.upcoming_invoice(c.pk)
            # 3. invoices due
            result.invoices += bill_contract(c, upto=day, user=user, dry_run=dry_run)
        except Exception as exc:
            result.errors.append(f'{c.number}: {exc.__class__.__name__}: {exc}')

    # 4. reminders and 5. suspension (a contract once, however many invoices are late)
    suspended = set()
    for inv in Invoice.objects.filter(status__in=Invoice.OPEN, due_date__isnull=False).select_related('contract', 'organization'):
        try:
            kind = None
            if inv.due_date >= day:
                if (s.reminder_days_before and inv.due_date - timedelta(days=s.reminder_days_before) == day
                        and inv.last_reminder_on != day):
                    kind = 'before'
            else:
                late = (day - inv.due_date).days
                last = inv.last_reminder_on
                if (s.overdue_reminder_every and inv.reminders_sent < s.max_overdue_reminders + (1 if s.reminder_days_before else 0)
                        and (last is None or last <= inv.due_date or (day - last).days >= s.overdue_reminder_every)):
                    kind = 'overdue'
                if (s.suspend_after_days and late >= s.suspend_after_days and inv.contract
                        and inv.contract_id not in suspended and inv.contract.status == Contract.Status.ACTIVE):
                    suspended.add(inv.contract_id)
                    result.suspended.append(f'{inv.contract.number} ({inv.label} {late} days overdue)')
                    if not dry_run:
                        S.suspend_contract(inv.contract, f'Overdue invoice {inv.label} ({late} days)', user=user)
            if kind:
                result.reminders.append(f'{inv.label} ({kind})')
                if not dry_run:
                    notify.reminder(inv.pk, kind)
        except Exception as exc:
            result.errors.append(f'{inv.label}: {exc}')

    if not dry_run:
        S.log('run', result.summary(), user=user)
    return result
