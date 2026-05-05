"""
Service for syncing owner contact data from a Google Sheets Drive file.

build_preview() reads the sheet, matches rows to owners via email / property_code / fuzzy name,
and returns a structured diff with exact_matches, fuzzy_matches, and no_matches.

apply_changes() writes confirmed changes back to the Owner records, reusing OwnerSerializer
validators so the same rules (RFC format, phone normalization) apply.
"""
from difflib import SequenceMatcher

from api.models import Owner, Property
from api.serializers import OwnerSerializer

SYNCABLE_FIELDS = {
    'telefono': 'Teléfono',
    'nacionalidad': 'Nacionalidad',
    'language': 'Idioma',
    'rfc': 'RFC',
}


def _col_index(col_letter: str) -> int:
    """Convert spreadsheet column letter(s) to 0-based index. 'A'→0, 'Z'→25, 'AA'→26."""
    col_letter = col_letter.strip().upper()
    idx = 0
    for ch in col_letter:
        idx = idx * 26 + (ord(ch) - ord('A') + 1)
    return idx - 1


def _cell(row: list, col_letter: str) -> str:
    idx = _col_index(col_letter)
    if idx < len(row):
        return str(row[idx]).strip()
    return ''


def _build_changes(owner: Owner, incoming: dict) -> list:
    """Return a list of {field, label, current, incoming} for fields that differ."""
    changes = []
    for field, label in SYNCABLE_FIELDS.items():
        if field not in incoming:
            continue
        current_val = getattr(owner, field, '') or ''
        new_val = incoming[field]
        if new_val and new_val != current_val:
            changes.append({
                'field': field,
                'label': label,
                'current': current_val,
                'incoming': new_val,
            })
    return changes


def _fuzzy_rank(identifier: str, owners) -> list:
    scored = [
        (o, SequenceMatcher(None, identifier.lower(), o.name.lower()).ratio())
        for o in owners
    ]
    return sorted(
        [(o, s) for o, s in scored if s >= 0.45],
        key=lambda x: -x[1],
    )[:4]


def build_preview(user, file_id: str, identifier_column: str, identifier_type: str, field_mappings: list) -> dict:
    """
    Read the sheet and cross-reference each row with Owner records.

    Returns:
        {
            "exact_matches": [...],
            "fuzzy_matches": [...],
            "no_matches": [...],
            "stats": {"exact": N, "fuzzy": N, "no_match": N}
        }
    """
    from users.services import GoogleSheetsService, GoogleSheetsError

    sheets_service = GoogleSheetsService(user)
    data = sheets_service.read_spreadsheet(file_id)

    # Collect all rows across all sheets
    all_rows = []
    for sheet in data.get('sheets', []):
        all_rows.extend(sheet.get('rows', []))

    # Pre-load owners once
    all_owners = list(Owner.objects.all())

    exact_matches = []
    fuzzy_matches = []
    no_matches = []

    for row_index, row in enumerate(all_rows):
        identifier_value = _cell(row, identifier_column)
        if not identifier_value:
            continue

        incoming = {}
        for mapping in field_mappings:
            col = mapping.get('column', '')
            field = mapping.get('field', '')
            if col and field in SYNCABLE_FIELDS:
                val = _cell(row, col)
                if val:
                    incoming[field] = val

        if not incoming:
            continue

        if identifier_type == 'email':
            matches = [o for o in all_owners if o.email and o.email.strip().lower() == identifier_value.lower()]
            if len(matches) == 1:
                owner = matches[0]
                changes = _build_changes(owner, incoming)
                if changes:
                    exact_matches.append({
                        'row_index': row_index,
                        'identifier_value': identifier_value,
                        'owner': {'id': owner.id, 'name': owner.name},
                        'changes': changes,
                    })
            elif len(matches) == 0:
                no_matches.append({'row_index': row_index, 'identifier_value': identifier_value})
            # multiple email matches → treat as no_match (data ambiguity)
            else:
                no_matches.append({'row_index': row_index, 'identifier_value': identifier_value})

        elif identifier_type == 'property_code':
            props = Property.objects.filter(property_id__iexact=identifier_value).select_related('owner')
            owner = None
            for p in props:
                if p.owner:
                    owner = p.owner
                    break
            if owner:
                changes = _build_changes(owner, incoming)
                if changes:
                    exact_matches.append({
                        'row_index': row_index,
                        'identifier_value': identifier_value,
                        'owner': {'id': owner.id, 'name': owner.name},
                        'changes': changes,
                    })
            else:
                no_matches.append({'row_index': row_index, 'identifier_value': identifier_value})

        elif identifier_type == 'name':
            ranked = _fuzzy_rank(identifier_value, all_owners)
            if not ranked:
                no_matches.append({'row_index': row_index, 'identifier_value': identifier_value})
            else:
                top_owner, top_score = ranked[0]
                # Perfect or near-perfect name match → treat as exact
                if top_score >= 0.90:
                    changes = _build_changes(top_owner, incoming)
                    if changes:
                        exact_matches.append({
                            'row_index': row_index,
                            'identifier_value': identifier_value,
                            'owner': {'id': top_owner.id, 'name': top_owner.name},
                            'changes': changes,
                        })
                else:
                    fuzzy_matches.append({
                        'row_index': row_index,
                        'identifier_value': identifier_value,
                        'suggestions': [
                            {'owner': {'id': o.id, 'name': o.name}, 'score': round(s, 2)}
                            for o, s in ranked
                        ],
                        'changes': [
                            _build_changes(o, incoming)
                            for o, _ in ranked
                        ],
                    })

    return {
        'exact_matches': exact_matches,
        'fuzzy_matches': fuzzy_matches,
        'no_matches': no_matches,
        'stats': {
            'exact': len(exact_matches),
            'fuzzy': len(fuzzy_matches),
            'no_match': len(no_matches),
        },
    }


def apply_changes(changes: list) -> int:
    """
    Apply confirmed changes to Owner records.

    Each entry: {"owner_id": <int>, "updates": {"telefono": "...", ...}}
    Validates via OwnerSerializer before saving.

    Returns:
        Number of owners actually updated.
    Raises:
        ValueError if an entry is invalid (owner not found or validation fails).
    """
    updated = 0
    for entry in changes:
        owner_id = entry.get('owner_id')
        updates = entry.get('updates', {})
        if not owner_id or not updates:
            continue

        try:
            owner = Owner.objects.get(pk=owner_id)
        except Owner.DoesNotExist:
            raise ValueError(f'Propietario con id={owner_id} no encontrado.')

        # Validate using the same serializer validators
        serializer = OwnerSerializer(owner, data=updates, partial=True)
        if not serializer.is_valid():
            raise ValueError(f'Datos inválidos para propietario {owner.name}: {serializer.errors}')

        serializer.save()
        updated += 1

    return updated
