"""
The job kinds. Each works one property at a time, in its own transaction, so a stopped or failed job
keeps what it finished and can simply be started again.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import transaction

from .runner import job_kind

MAX_NOTES = 20


def _user(ctx):
    uid = ctx.params.get('user_id') or ctx.job.created_by_id
    return get_user_model().objects.filter(pk=uid).first() if uid else None


def _properties(ctx):
    from apps.properties.core.models import Property
    ids = ctx.params.get('property_ids') or []
    by_id = Property.objects.select_related('organization', 'cluster').in_bulk(ids)
    return [by_id[i] for i in ids if i in by_id]


@job_kind('opera_sync', 'Sync codes from the database')
def opera_sync(ctx):
    """Settings > Mappings > Sync codes from Database: new source codes from Opera, then map them."""
    from apps.settings.mappings.services.opera_sync import sync_property
    from apps.settings.mappings.services.standardize import apply_standard_mappings

    domain = ctx.params.get('domain') or None
    domains = [domain] if domain else None
    user = _user(ctx)
    props = _properties(ctx)
    created = updated = auto_mapped = 0
    notes, failed = [], []
    ctx.progress(0, len(props), f'Starting: {len(props)} properties', force=True)
    for i, prop in enumerate(props, 1):
        ctx.check_cancel()
        try:
            with transaction.atomic():
                for result in sync_property(prop, domains, user=user):
                    created += result.created
                    updated += result.updated
                    if result.skipped_reason and len(notes) < MAX_NOTES:
                        notes.append(f'{prop.code}: {result.skipped_reason}')
                for result in apply_standard_mappings(prop, domain_keys=domains, user=user):
                    auto_mapped += result.codes_mapped
        except Exception as exc:
            failed.append(f'{prop.code}: {exc.__class__.__name__}: {exc}')
        ctx.progress(i, len(props), f'{i} of {len(props)} properties: {created} new codes, {auto_mapped} mapped')
    what = ctx.params.get('domain_label') or 'all domains'
    summary = (f'{what}, {ctx.params.get("scope_label", "")} ({len(props)} properties): {created} new codes to review, '
               f'{updated} refreshed, {auto_mapped} mapped like your other properties')
    if failed:
        summary += f'; {len(failed)} properties failed (first: {failed[0]})'
    return {'summary': summary + '.', 'created': created, 'updated': updated, 'auto_mapped': auto_mapped,
            'notes': notes, 'failed': failed[:MAX_NOTES], 'failed_count': len(failed)}


@job_kind('standard_apply', 'Apply standard mappings')
def standard_apply(ctx):
    """Settings > Mappings > Standard mappings > Apply: copy the standard hierarchy and map codes."""
    from apps.properties.core.models import Property
    from apps.settings.mappings.services.standardize import apply_standard_mappings

    user = _user(ctx)
    template = Property.objects.filter(pk=ctx.params.get('template_id')).first() if ctx.params.get('template_id') else None
    props = _properties(ctx)
    changed, failed = 0, []
    ctx.progress(0, len(props), f'Starting: {len(props)} properties', force=True)
    for i, prop in enumerate(props, 1):
        ctx.check_cancel()
        if template and prop.organization_id != template.organization_id:
            ctx.progress(i, len(props))
            continue
        try:
            with transaction.atomic():
                results = apply_standard_mappings(prop, template=template, user=user)
            changed += any(r.changed for r in results)
        except Exception as exc:
            failed.append(f'{prop.code}: {exc.__class__.__name__}: {exc}')
        ctx.progress(i, len(props), f'{i} of {len(props)} properties, {changed} changed')
    summary = f'Standard mappings applied to {changed} of {len(props)} properties'
    if failed:
        summary += f'; {len(failed)} failed (first: {failed[0]})'
    return {'summary': summary + '.', 'changed': changed, 'failed': failed[:MAX_NOTES], 'failed_count': len(failed)}


@job_kind('forecast_system', 'System forecast')
def forecast_system(ctx):
    """Budget & Forecast > Forecast > Run system forecast: train, backtest and forecast the scope's properties."""
    from apps.planning.forecast import services

    props = _properties(ctx)
    steps = {'Reading the booking history': 1, 'Backtest: forecasting the past': 2, 'Backtest 1 of 4': 3, 'Backtest 2 of 4': 4,
             'Backtest 3 of 4': 5, 'Backtest 4 of 4': 6, 'Training the models': 7, 'Forecasting': 9}

    def progress(message, *args):
        ctx.check_cancel()
        ctx.progress(steps.get(message, ctx.job.progress_done), 10, message, force=True)

    out = services.calculate(props, user=_user(ctx), progress=progress, backtest=not ctx.params.get('no_backtest'))
    done = ', '.join(f'{r.property.resort} (as of {r.as_of:%d %b})' for r in out['runs'])
    summary = f'System forecast ready for {len(out["runs"])} of {len(props)} properties: {done or "none"}'
    if out['skipped']:
        summary += f'; no booking history for {", ".join(out["skipped"])}'
    ctx.progress(10, 10, summary, force=True)
    return {'summary': summary + '.', 'runs': [r.pk for r in out['runs']], 'skipped': out['skipped'],
            'seconds': out['info'].get('seconds')}


@job_kind('plan_template', 'Template')
def plan_template(ctx):
    """Budget & Forecast > Download the template: build the Excel file, then the page (or the bell) downloads it."""
    from apps.planning.budget import template_job
    return template_job.run(ctx, [p for p in _properties(ctx) if p.resort])


@job_kind('plan_publish', 'Load into database')
def plan_publish(ctx):
    """Budget & Forecast > version > Load into database: rewrite the version's rows in dashboard.budget / .forecast."""
    from apps.planning.budget import publish
    from apps.planning.budget.models import BudgetVersion
    v = BudgetVersion.objects.get(pk=ctx.params['version_id'])
    table = publish.table(v.kind)
    ctx.progress(0, 1, f'Writing {v.name} into {table}', force=True)
    n = publish.publish(v)
    if n is None:
        raise RuntimeError(f'Not loaded: {table} is missing or out of date. Ask the site team to run scripts/dashboard_views.sql (again).')
    ctx.progress(1, 1, 'Done', force=True)
    return {'summary': f'{v.name}: {n:,} rows loaded into {table}.', 'rows': n}


@job_kind('plan_upload', 'Load a file')
def plan_upload(ctx):
    """Budget & Forecast > version > Load a file: check every row, then save them all or none."""
    from apps.planning.budget import uploads
    return uploads.run(ctx, _user(ctx))


@job_kind('mappings_export', 'Export mappings')
def mappings_export(ctx):
    """Settings > Mappings > Export to Excel: the scope's mappings in one workbook, downloaded by the progress card."""
    from apps.settings.mappings.services import workbook
    return workbook.run_export(ctx, [p for p in _properties(ctx) if p.resort], _user(ctx))


@job_kind('mappings_import', 'Import mappings')
def mappings_import(ctx):
    """Settings > Mappings > Import from Excel: check the whole file, then save it property by property."""
    from apps.settings.mappings.services import workbook
    return workbook.run_import(ctx, _user(ctx))


@job_kind('finance_billing', 'Billing run')
def finance_billing(ctx):
    """Finance > Run billing now: the daily billing run (apps/finance/engine.py), safe to repeat."""
    from datetime import date

    from apps.finance.engine import run_billing
    day = date.fromisoformat(ctx.params['day']) if ctx.params.get('day') else None
    result = run_billing(day, user=_user(ctx), progress=lambda i, n, msg: ctx.progress(i, n, msg))
    out = result.as_dict()
    out['failed'] = result.errors[:MAX_NOTES]
    out['failed_count'] = len(result.errors)
    return out
