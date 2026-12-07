"""
Data-only modules for the built-in mapping defaults (seeded through services/default_registry.py).

Each module declares its hierarchy as small tables and turns them into seed rows with
`hierarchy()` (group -> category -> standard code) or `flat()` (category -> standard code).
Descriptions follow USALI (Uniform System of Accounts for the Lodging Industry, 11th edition)
where USALI defines the term; the rest are plain definitions.

Codes are short: 2 to 4 capital letters or digits, unique within their level. The helpers
refuse anything else, so a typo fails at import instead of in a property's mappings.
"""

from __future__ import annotations

import re

CODE_RE = re.compile(r'^[A-Z0-9]{2,4}$')


def check_codes(label: str, codes) -> None:
    seen = set()
    for code in codes:
        if not CODE_RE.match(code):
            raise ValueError(f'{label}: code {code!r} must be 2 to 4 capital letters or digits.')
        if code in seen:
            raise ValueError(f'{label}: code {code!r} is used twice.')
        seen.add(code)


def hierarchy(groups: dict, categories: dict, codes: list, *, label: str,
              code_key: str = 'mapping_code', name_key: str = 'mapping_name') -> list[dict]:
    """
    groups:     {code: (name, description)}
    categories: {code: (name, group code, description)}
    codes:      [(code, name, category code, description), ...]
    """
    check_codes(f'{label} groups', groups)
    check_codes(f'{label} categories', categories)
    check_codes(f'{label} codes', [c[0] for c in codes])
    rows = []
    for code, name, category_code, description in codes:
        category_name, group_code, category_description = categories[category_code]
        group_name, group_description = groups[group_code]
        rows.append({
            'group_code': group_code, 'group_name': group_name, 'group_description': group_description,
            'category_code': category_code, 'category_name': category_name,
            'category_description': category_description,
            code_key: code, name_key: name, 'description': description,
        })
    return rows


def flat(groups: dict, codes: list, *, label: str,
         code_key: str = 'mapping_code', name_key: str = 'mapping_name') -> list[dict]:
    """
    groups: {code: (name, description)}   (the category level of a two-level domain)
    codes:  [(code, name, group code, description), ...]
    """
    check_codes(f'{label} categories', groups)
    check_codes(f'{label} codes', [c[0] for c in codes])
    rows = []
    for code, name, group_code, description in codes:
        group_name, group_description = groups[group_code]
        rows.append({
            'group_code': group_code, 'group_name': group_name, 'group_description': group_description,
            code_key: code, name_key: name, 'description': description,
        })
    return rows
