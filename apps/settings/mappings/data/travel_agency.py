"""Built-in travel agent codes: the same hierarchy as the Source domain (see data/source.py): edit it there."""

from apps.settings.mappings.data.source import DEFAULT_SOURCE_STRUCTURE

DEFAULT_TRAVEL_AGENCY_STRUCTURE = [dict(row) for row in DEFAULT_SOURCE_STRUCTURE]


def get_default_travel_agency_structure():
    return list(DEFAULT_TRAVEL_AGENCY_STRUCTURE)
