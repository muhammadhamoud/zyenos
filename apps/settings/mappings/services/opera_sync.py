"""
Create and refresh mapping detail rows from the Opera data the ROI loader keeps in `opera`.

For one property (matched on `Property.resort`) and one domain, the codes listed by the
domain's `OperaSource` are read and compared with the property's detail rows:

* a code that is new gets a detail row with no standard code and `is_review_required=True`,
  so it shows up as "unmapped" until someone maps it;
* a code that exists is touched only to fill empty fields, refresh `metadata['opera']` and
  set `synced_at`; names and mappings someone edited in the portal are never overwritten;
* nothing is ever deleted. Codes the portal has but Opera no longer lists are reported.

Rate codes are linked to their market segment and origin (via `rate_header.market_code` and
`source_code`) when those links are empty, so segmentations and origins are synced first.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db import transaction
from django.utils import timezone
from apps.core.common.dbvendor import opera_data_available, opera_cursor

from apps.settings.mappings.models import OriginDetail, SegmentDetail
from apps.settings.mappings.services.registry import DOMAINS, DOMAINS_BY_KEY, OperaSource

NAME_LENGTH = 160
# Rate codes link to segment and origin details, so they run after those domains.
SYNC_LAST = ('rate-codes',)


@dataclass
class SyncResult:
    domain: str
    property_code: str
    found: int = 0
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    linked: int = 0
    missing_in_opera: list[str] = field(default_factory=list)
    skipped_reason: str = ''

    def summary(self) -> str:
        if self.skipped_reason:
            return f'{self.domain}: skipped ({self.skipped_reason})'
        text = (f'{self.domain}: {self.found} in PMS, {self.created} new, {self.updated} updated, '
                f'{self.unchanged} unchanged')
        if self.linked:
            text += f', {self.linked} rate codes linked'
        if self.missing_in_opera:
            text += f', {len(self.missing_in_opera)} only in portal'
        return text


def syncable_domains():
    """Domain keys that have an Opera source, in a safe sync order."""
    keys = [d.key for d in DOMAINS if d.opera_source is not None]
    return [k for k in keys if k not in SYNC_LAST] + [k for k in keys if k in SYNC_LAST]


def read_opera_codes(source: OperaSource, resort: str) -> dict[str, dict]:
    """{code: {'name': ..., extra...}} for one resort, one row per (normalised) code."""
    extras = list(source.extra.items())
    select = [f'upper(trim(({source.code})::text)) as code', f'left(max(({source.name})::text), {NAME_LENGTH}) as name']
    select += [f'max({expr}) as "{name}"' for name, expr in extras]
    where = ['upper(resort) = upper(%s)', f'nullif(trim(({source.code})::text), \'\') is not null']
    if source.where:
        where.append(f'({source.where})')
    query = f'select {", ".join(select)} from {source.table} where {" and ".join(where)} group by 1'
    if not opera_data_available():
        return {}
    with opera_cursor() as cur:
        cur.execute(query, [resort])
        columns = [c.name for c in cur.description]
        return {row[0]: dict(zip(columns[1:], row[1:])) for row in cur.fetchall()}


def opera_source_available(source: OperaSource) -> bool:
    if not opera_data_available():
        return False
    with opera_cursor() as cur:
        cur.execute('select to_regclass(%s) is not null', [source.table])
        return cur.fetchone()[0]


def _json_safe(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def sync_domain(property_obj, domain_key: str, *, user=None, dry_run: bool = False) -> SyncResult:
    domain = DOMAINS_BY_KEY[domain_key]
    result = SyncResult(domain=domain_key, property_code=property_obj.code)
    source = domain.opera_source
    if source is None:
        result.skipped_reason = 'maintained manually'
        return result
    if not property_obj.resort:
        result.skipped_reason = 'property has no PMS resort code'
        return result
    if not opera_source_available(source):
        result.skipped_reason = f'{source.table} not found'
        return result

    opera = read_opera_codes(source, property_obj.resort)
    result.found = len(opera)
    model = domain.detail_model
    model_fields = {f.name for f in model._meta.concrete_fields}
    field_extras = [name for name in source.extra if name in model_fields]
    meta_extras = [name for name in source.extra if name not in model_fields]
    is_rate_code = domain_key == 'rate-codes'
    if is_rate_code:
        segments = dict(SegmentDetail.objects.filter(property=property_obj).values_list('code', 'id'))
        origins = dict(OriginDetail.objects.filter(property=property_obj).values_list('code', 'id'))

    from apps.settings.mappings.services.source_systems import default_source_system_id
    system_id = default_source_system_id(property_obj, source)   # Opera, else PMS (or the source's own system)
    has_system = 'source_system' in model_fields
    existing = {obj.code: obj for obj in model.objects.filter(property=property_obj)}
    result.missing_in_opera = sorted(set(existing) - set(opera))
    now = timezone.now()
    to_create, to_update = [], []

    for code, values in opera.items():
        opera_meta = {name: _json_safe(values.get(name)) for name in meta_extras if values.get(name) is not None}
        obj = existing.get(code)
        is_new = obj is None
        if is_new:
            obj = model(property=property_obj, code=code, is_review_required=True, metadata={}, created_by=user)
        changed = is_new
        if has_system and obj.source_system_id is None:   # never replaces a system someone chose
            obj.source_system_id = system_id
            changed = True
        if not obj.name and values.get('name'):
            obj.name = values['name']
            changed = True
        for name in field_extras:
            if getattr(obj, name) in (None, '') and values.get(name) not in (None, ''):
                setattr(obj, name, values[name])
                changed = True
        metadata = dict(obj.metadata or {})
        if metadata.get('opera') != opera_meta:
            metadata['opera'] = opera_meta
            obj.metadata = metadata
            changed = True
        if is_rate_code:
            market, origin = normalise(values.get('market_code')), normalise(values.get('source_code'))
            if obj.mapping_id is None and market in segments:
                obj.mapping_id = segments[market]
                result.linked += 1
                changed = True
            if obj.origin_id is None and origin in origins:
                obj.origin_id = origins[origin]
                changed = True
        obj.synced_at = now
        if is_new:
            to_create.append(obj)
            result.created += 1
        else:
            to_update.append(obj)
            if changed:
                obj.updated_by, obj.updated_at = user, now
                result.updated += 1
            else:
                result.unchanged += 1

    if not dry_run:
        update_fields = ['name', 'metadata', 'synced_at', 'updated_at', 'updated_by', *field_extras]
        if has_system:
            update_fields.append('source_system')
        if is_rate_code:
            update_fields += ['mapping', 'origin']
        with transaction.atomic():
            model.objects.bulk_create(to_create, batch_size=1000)
            model.objects.bulk_update(to_update, update_fields, batch_size=1000)
    return result


def normalise(value):
    return str(value).strip().upper() if value not in (None, '') else None


def sync_property(property_obj, domain_keys=None, *, user=None, dry_run: bool = False) -> list[SyncResult]:
    keys = [k for k in syncable_domains() if not domain_keys or k in domain_keys]
    results = [sync_domain(property_obj, key, user=user, dry_run=dry_run) for key in keys]
    if not dry_run and set(keys) >= set(syncable_domains()):
        record_full_sync(property_obj, sum(r.created for r in results))
    return results


# ---------------------------------------------------------------- after a load (sync_opera_codes --changed)

def latest_loads() -> dict[str, object]:
    """{RESORT: when the ROI loader last loaded it successfully}, from dashboard.property_status."""
    from django.conf import settings
    view = f'{settings.OPERA_DASHBOARD_SCHEMA}.property_status'
    if not opera_data_available():
        return {}
    with opera_cursor() as cur:
        cur.execute('select to_regclass(%s) is not null', [view])
        if not cur.fetchone()[0]:
            return {}
        cur.execute(f'select upper(resort), loaded_at from {view} where loaded_at is not null')
        return dict(cur.fetchall())


def record_full_sync(property_obj, new_codes: int = 0):
    from apps.settings.mappings.models import OperaSyncState
    loaded = latest_loads().get((property_obj.resort or '').upper())
    OperaSyncState.objects.update_or_create(
        property=property_obj, defaults={'synced_at': timezone.now(), 'loaded_at': loaded, 'new_codes': new_codes})


def loaded_since_last_sync(properties):
    """The properties the loader loaded after their last full sync (or that were never synced in full)."""
    from apps.settings.mappings.models import OperaSyncState
    loads = latest_loads()
    states = {s.property_id: s for s in OperaSyncState.objects.filter(property__in=properties)}
    out = []
    for prop in properties:
        loaded = loads.get((prop.resort or '').upper())
        if loaded is None:
            continue                      # nothing loaded for it (e.g. demo properties)
        state = states.get(prop.pk)
        if state is None or state.loaded_at is None or loaded > state.loaded_at:
            out.append(prop)
    return out


def start_sync(user, scope, domain_key=None) -> tuple[str, str]:
    """Queue the background job that pulls new codes from Opera for the working scope (one domain or all).
    ('success' | 'info' | 'warning', message): used by the Django page and the Angular API."""
    import hashlib
    from django.urls import reverse
    from apps.jobs.runner import submit
    from apps.settings.mappings.services import get_mapping_domain
    ids = sorted(p.pk for p in scope.properties) if scope else []
    if not ids:
        return 'warning', 'No property in your working scope.'
    what = get_mapping_domain(domain_key)['label'] if domain_key else 'all domains'
    n = len(ids)
    job, created = submit(
        'opera_sync',
        {'property_ids': ids, 'domain': domain_key, 'domain_label': what, 'scope_label': scope.label, 'user_id': user.pk},
        user=user,
        title=f'Sync codes ({what}), {scope.label}',
        dedupe_key=f'{user.pk}:{domain_key or "*"}:{hashlib.md5(",".join(map(str, ids)).encode()).hexdigest()}',
        link_url=reverse('settings_mappings:overview'),
    )
    if created:
        return 'success', (f'Sync started for {n} propert{"y" if n == 1 else "ies"} ({what}). '
                           'It runs in the background; the bell tells you when it is done.')
    return 'info', f'This sync is already running ({job.progress_done} of {job.progress_total or n}).'
