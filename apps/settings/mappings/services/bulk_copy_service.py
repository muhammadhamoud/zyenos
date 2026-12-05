"""Copy several mapping domains from one property to another in one transaction."""

from dataclasses import dataclass, field, fields

from django.db import transaction

from apps.settings.mappings.services.copy_service import CopyStats, MappingCopyService


@dataclass
class DomainCopyResult:
    domain_key: str
    stats: CopyStats


@dataclass
class BulkCopyResult:
    results: list[DomainCopyResult] = field(default_factory=list)

    def totals(self) -> dict[str, int]:
        out = {'created': 0, 'updated': 0, 'skipped': 0}
        for result in self.results:
            for f in fields(CopyStats):
                out[f.name.rsplit('_', 1)[1]] += getattr(result.stats, f.name)
        return out


class BulkMappingCopyService:
    def __init__(self, *, source_property, target_property, domain_keys, copy_groups=True, copy_categories=True,
                 copy_mappings=True, copy_details=False, mode='skip', user=None):
        self.domain_keys = domain_keys
        self.options = dict(
            source_property=source_property, target_property=target_property, copy_groups=copy_groups,
            copy_categories=copy_categories, copy_mappings=copy_mappings, copy_details=copy_details,
            mode=mode, user=user,
        )

    @transaction.atomic
    def execute(self) -> BulkCopyResult:
        result = BulkCopyResult()
        for domain_key in self.domain_keys:
            stats = MappingCopyService(domain_key=domain_key, **self.options).execute()
            result.results.append(DomainCopyResult(domain_key, stats))
        return result
