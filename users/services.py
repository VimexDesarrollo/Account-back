import json
import secrets
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import jwt
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.exceptions import ImproperlyConfigured


class GoogleOAuthError(Exception):
    pass


@dataclass
class GoogleUserProfile:
    subject: str
    email: str
    email_verified: bool
    given_name: str
    family_name: str


def generate_oauth_state() -> str:
    return secrets.token_urlsafe(32)


def build_google_oauth_url(state: str) -> str:
    if not settings.GOOGLE_CLIENT_ID:
        raise ImproperlyConfigured('GOOGLE_CLIENT_ID is not configured.')

    query = urlencode(
        {
            'client_id': settings.GOOGLE_CLIENT_ID,
            'redirect_uri': settings.GOOGLE_REDIRECT_URI,
            'response_type': 'code',
            'scope': ' '.join(settings.GOOGLE_OAUTH_SCOPES),
            'access_type': 'offline',
            'include_granted_scopes': 'true',
            'prompt': 'consent',
            'state': state,
        },
    )
    return f'https://accounts.google.com/o/oauth2/v2/auth?{query}'


def exchange_google_code(code: str) -> dict[str, Any]:
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise ImproperlyConfigured('Google OAuth credentials are not fully configured.')

    payload = urlencode(
        {
            'code': code,
            'client_id': settings.GOOGLE_CLIENT_ID,
            'client_secret': settings.GOOGLE_CLIENT_SECRET,
            'redirect_uri': settings.GOOGLE_REDIRECT_URI,
            'grant_type': 'authorization_code',
        },
    ).encode('utf-8')

    request = Request(
        'https://oauth2.googleapis.com/token',
        data=payload,
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method='POST',
    )
    return _load_json_response(request, 'Unable to exchange authorization code with Google.')


def parse_google_id_token(id_token: str) -> GoogleUserProfile:
    try:
        payload = jwt.decode(
            id_token,
            options={
                'verify_signature': False,
                'verify_aud': False,
                'verify_iss': False,
            },
            algorithms=['RS256', 'HS256'],
        )
    except jwt.PyJWTError as exc:
        raise GoogleOAuthError('Unable to decode Google ID token.') from exc

    return GoogleUserProfile(
        subject=payload.get('sub', ''),
        email=payload.get('email', '').lower(),
        email_verified=bool(payload.get('email_verified')),
        given_name=payload.get('given_name', ''),
        family_name=payload.get('family_name', ''),
    )


def _load_json_response(request: Request, message: str) -> dict[str, Any]:
    try:
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise GoogleOAuthError(message) from exc


# Google Drive and Sheets Services

import io
import re
from datetime import date, timedelta
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload

MIME_NATIVE_SHEET = 'application/vnd.google-apps.spreadsheet'
MIME_EXCEL = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

_MONTH_KEYS = {
    'enero': 1, 'ene': 1,
    'febrero': 2, 'feb': 2,
    'marzo': 3, 'mar': 3,
    'abril': 4, 'abr': 4,
    'mayo': 5, 'may': 5,
    'junio': 6, 'jun': 6,
    'julio': 7, 'jul': 7,
    'agosto': 8, 'ago': 8,
    'septiembre': 9, 'sep': 9, 'set': 9,
    'octubre': 10, 'oct': 10,
    'noviembre': 11, 'nov': 11,
    'diciembre': 12, 'dic': 12,
}


def _sheet_date_sort_key(name: str) -> tuple:
    """
    Returns (year, month) for newest-first sorting of sheet tabs.
    Supports: 'Enero 2025', 'ENE25', 'ENE 25', '2025-01', numeric-only.
    Unparseable names get (0, 0) and sort last.
    """
    text = name.lower()
    year = 0
    month = 0

    # 4-digit year
    m = re.search(r'\b(20\d{2})\b', text)
    if m:
        year = int(m.group(1))
    else:
        # 2-digit year: ENE25 → 2025 (not preceded/followed by another digit)
        m2 = re.search(r'(?<!\d)(\d{2})(?!\d)', text)
        if m2:
            year = 2000 + int(m2.group(1))

    # ISO: 2025-01
    iso = re.search(r'(20\d{2})[/-](\d{1,2})', text)
    if iso:
        year = int(iso.group(1))
        month = int(iso.group(2))
        return (year, month)

    for token, num in _MONTH_KEYS.items():
        if token in text:
            month = num
            break

    return (year, month)


def _full_sheet_sort_key(name: str) -> tuple:
    """Sort key: regular sheets newest-first, 'copia de…' sheets last."""
    is_copy = 1 if name.lower().startswith('copia de ') else 0
    year, month = _sheet_date_sort_key(name)
    # Negate year/month so reverse=True gives newest-first within each group
    return (is_copy, -year, -month)


# ──────────────────────────────────────────────────────────────────────────────
# Sheet cell matching & row mapping utilities
# ──────────────────────────────────────────────────────────────────────────────

def col_letter_to_index(col: str) -> int:
    """Convert Excel column letter(s) (A, B, AA…) to 0-based index."""
    idx = 0
    for c in col.upper():
        idx = idx * 26 + (ord(c) - 64)
    return idx - 1


def normalize_sheet_date(raw: str):
    """
    Parse a raw cell value into a date. Returns date or None.
    Handles Excel serials, ISO, DD/MM/YYYY, Spanish month names, etc.
    """
    if not raw:
        return None
    raw = raw.strip()
    if not raw:
        return None

    # Excel serial date (e.g. 44926)
    if re.match(r'^\d{5}$', raw):
        try:
            n = int(raw)
            if 25000 <= n <= 60000:
                return date(1899, 12, 30) + timedelta(days=n)
        except (ValueError, OverflowError):
            pass

    # ISO 8601 with optional time: 2026-04-15 or 2026-04-15T...
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})', raw)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass

    # YYYY/MM/DD or YYYY.MM.DD
    m = re.match(r'^(\d{4})[/.](\d{1,2})[/.](\d{1,2})$', raw)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass

    # Replace Spanish/English month names with their numeric month
    text = raw.lower()
    month_num = 0
    for name, num in sorted(_MONTH_KEYS.items(), key=lambda x: -len(x[0])):
        if re.search(r'\b' + re.escape(name) + r'\b', text):
            text = re.sub(r'\b' + re.escape(name) + r'\b', f'__M{num:02d}__', text)
            month_num = num
            break

    if month_num:
        nums = [int(n) for n in re.findall(r'\d+', text)]
        years = [n for n in nums if 2000 <= n <= 2100]
        days = [n for n in nums if 1 <= n <= 31 and n not in years]
        if years and days:
            try:
                return date(years[0], month_num, days[0])
            except ValueError:
                pass
        elif years:
            try:
                return date(years[0], month_num, 1)  # month-year only → first day
            except ValueError:
                pass

    # DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY
    m = re.match(r'^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})$', raw)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            pass

    # DD/MM/YY → 20YY
    m = re.match(r'^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2})$', raw)
    if m:
        try:
            return date(2000 + int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            pass

    return None


def parse_sheet_date_range(raw: str):
    """
    Parse date-range strings into (from_date, to_date). Returns None if not a range.
    Handles:
      - "1-7-03-2025"  (day_start-day_end-MM-YYYY)
      - "01-07 mar 2025" / "01–07 marzo 2025"
      - "1 al 7 de marzo 2025" / "1 a 7 marzo 2025"
      - "01/03/2025 - 07/03/2025"
    """
    if not raw:
        return None
    raw = raw.strip()

    # "1-7-03-2025"
    m = re.match(r'^(\d{1,2})-(\d{1,2})-(\d{2})-(\d{4})$', raw)
    if m:
        d1, d2, mm, yyyy = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
        try:
            return date(yyyy, mm, d1), date(yyyy, mm, d2)
        except ValueError:
            pass

    # "1 al 7 de marzo 2025" / "1 a 7 marzo 2025"
    m = re.match(
        r'^(\d{1,2})\s+(?:al?|a)\s+(\d{1,2})(?:\s+de)?\s+(.+)$',
        raw, re.IGNORECASE,
    )
    if m:
        d1, d2, rest = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        anchor = normalize_sheet_date(rest)
        if anchor:
            try:
                return date(anchor.year, anchor.month, d1), date(anchor.year, anchor.month, d2)
            except ValueError:
                pass

    # "01-07 mar 2025" / "01–07 marzo 2025" (two days with dash/en-dash)
    m = re.match(r'^(\d{1,2})\s*[–-]\s*(\d{1,2})\s+(.+)$', raw)
    if m:
        d1, d2, rest = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        if d1 <= 31 and d2 <= 31:
            anchor = normalize_sheet_date(rest)
            if anchor:
                try:
                    return date(anchor.year, anchor.month, d1), date(anchor.year, anchor.month, d2)
                except ValueError:
                    pass

    # Two full dates separated by " - " or " al "
    for pattern in (r'^(.+?)\s*-\s*(.+)$', r'^(.+?)\s+al\s+(.+)$'):
        m = re.match(pattern, raw)
        if m:
            da = normalize_sheet_date(m.group(1).strip())
            db = normalize_sheet_date(m.group(2).strip())
            if da and db and da != db:
                return min(da, db), max(da, db)

    return None


def cell_matches_term(term: str, cell_value: str) -> bool:
    """
    Date-aware search: match a search term against a spreadsheet cell value.
    Mirrors the frontend's cellMatchesTerm() in dates.ts.
    """
    if not cell_value:
        return False
    if term.lower() in cell_value.lower():
        return True
    term_date = normalize_sheet_date(term)
    if term_date is None:
        return False
    date_range = parse_sheet_date_range(cell_value)
    if date_range:
        from_d, to_d = date_range
        return from_d <= term_date <= to_d
    cell_date = normalize_sheet_date(cell_value)
    return cell_date == term_date if cell_date else False


def map_row_to_form(row: list, mapping: dict) -> dict:
    """
    Apply a column mapping to a spreadsheet row, normalizing dates.
    Mirrors the frontend's mapRowToForm().
    Returns a dict with any of: date, payee, expense, income, category, memo.
    """
    result = {}
    for col, field in mapping.items():
        idx = col_letter_to_index(col)
        value = row[idx] if idx < len(row) else ''
        if not value:
            continue
        value = str(value).strip()
        if not value:
            continue

        if field in ('expense', 'income', 'payee', 'category'):
            result[field] = value
        elif field == 'date':
            date_range = parse_sheet_date_range(value)
            if date_range:
                result['date'] = date_range[0].isoformat()
            else:
                parsed = normalize_sheet_date(value)
                result['date'] = parsed.isoformat() if parsed else value
        elif field in ('memo', 'notes'):
            if 'memo' in result:
                result['memo'] = f"{result['memo']} | {value}"
            else:
                result['memo'] = value
    return result


class GoogleDriveService:
    """Service for interacting with Google Drive API."""

    SCOPES = [
        'https://www.googleapis.com/auth/drive.readonly',
        'https://www.googleapis.com/auth/spreadsheets.readonly',
    ]

    def __init__(self, user):
        self.user = user
        self._credentials = None

    @property
    def credentials(self):
        """Build OAuth2 credentials from the user's stored Google tokens."""
        if self._credentials is None:
            if not self.user.google_access_token:
                raise ValueError(
                    "No se encontraron tokens de Google para este usuario. "
                    "Cierra sesión y vuelve a iniciar sesión con Google."
                )
            self._credentials = self._get_user_credentials()

        return self._credentials

    @staticmethod
    def _naive_utc(dt) -> 'datetime | None':
        """Strip tzinfo so google-auth can compare datetimes (it uses naive UTC internally)."""
        if dt is None:
            return None
        return dt.replace(tzinfo=None)

    def _get_user_credentials(self) -> Credentials:
        """Build Credentials from the user's stored tokens, refreshing if needed.

        Two cases trigger a refresh:
        (a) Token is known to be expired (creds.expired is True).
        (b) google_token_expiry is NULL — legacy accounts that pre-date the
            expiry field; expiry is unknown so we refresh once to populate it.
        After refresh, both access_token and token_expiry are persisted so
        subsequent requests only refresh when the token actually expires.

        Django stores DateTimeField values as timezone-aware (USE_TZ=True), but
        google-auth uses naive UTC datetimes internally.  _naive_utc() strips
        tzinfo on read; we restore UTC tzinfo before writing back to the DB.
        """
        creds = Credentials(
            token=self.user.google_access_token,
            refresh_token=self.user.google_refresh_token or None,
            token_uri='https://oauth2.googleapis.com/token',
            client_id=settings.GOOGLE_CLIENT_ID,
            client_secret=settings.GOOGLE_CLIENT_SECRET,
            scopes=self.SCOPES,
            expiry=self._naive_utc(self.user.google_token_expiry),
        )

        needs_refresh = creds.refresh_token and (
            self.user.google_token_expiry is None or creds.expired
        )
        if needs_refresh:
            try:
                creds.refresh(GoogleRequest())
                self.user.google_access_token = creds.token
                # creds.expiry is naive UTC — add tzinfo before saving to Django
                raw_expiry = creds.expiry
                if raw_expiry is not None:
                    from datetime import timezone as _tz
                    raw_expiry = raw_expiry.replace(tzinfo=_tz.utc)
                self.user.google_token_expiry = raw_expiry
                self.user.save(update_fields=['google_access_token', 'google_token_expiry'])
            except Exception:
                pass  # use stored token; let the API call surface the error

        # If the token changed in memory (e.g. googleapiclient auto-refreshed it),
        # persist the new token so it's available for subsequent requests.
        if creds.token and creds.token != self.user.google_access_token:
            self.user.google_access_token = creds.token
            if creds.expiry:
                from datetime import timezone as _tz
                self.user.google_token_expiry = creds.expiry.replace(tzinfo=_tz.utc)
            self.user.save(update_fields=['google_access_token', 'google_token_expiry'])

        return creds

    def list_spreadsheets(self, query: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        List all Google Sheets files in Drive.

        Args:
            query: Optional search query to filter files

        Returns:
            List of spreadsheet file metadata
        """
        # Raises ValueError (no tokens) before entering Drive-specific error handling
        creds = self.credentials
        try:
            service = build('drive', 'v3', credentials=creds)

            mime_filter = (
                f"(mimeType='{MIME_NATIVE_SHEET}' or mimeType='{MIME_EXCEL}')"
                " and trashed=false"
            )
            if query:
                mime_filter += f" and name contains '{query}'"

            common_params = dict(
                corpora='allDrives',
                spaces='drive',
                fields='nextPageToken,files(id,name,mimeType,modifiedTime,owners,webViewLink)',
                orderBy='modifiedTime desc',
                pageSize=100,
                includeItemsFromAllDrives=True,
                supportsAllDrives=True,
            )

            def _fetch_all(q: str) -> List[Dict[str, Any]]:
                results: List[Dict[str, Any]] = []
                page_token = None
                while True:
                    params = {**common_params, 'q': q}
                    if page_token:
                        params['pageToken'] = page_token
                    resp = service.files().list(**params).execute()
                    results.extend(resp.get('files', []))
                    page_token = resp.get('nextPageToken')
                    if not page_token:
                        break
                return results

            # 1. Files accessible in all drives
            all_files = _fetch_all(mime_filter)
            seen_ids = {f['id'] for f in all_files}

            # 2. Files inside folders shared with this user
            shared_folders = service.files().list(
                q="mimeType='application/vnd.google-apps.folder' and sharedWithMe=true",
                fields='files(id)',
                pageSize=50,
            ).execute().get('files', [])

            for folder in shared_folders:
                folder_q = (
                    f"'{folder['id']}' in parents"
                    f" and (mimeType='{MIME_NATIVE_SHEET}' or mimeType='{MIME_EXCEL}')"
                    " and trashed=false"
                )
                if query:
                    folder_q += f" and name contains '{query}'"
                for f in _fetch_all(folder_q):
                    if f['id'] not in seen_ids:
                        all_files.append(f)
                        seen_ids.add(f['id'])

            return all_files

        except HttpError as e:
            raise GoogleDriveError(f"Failed to list spreadsheets: {e}")
        except Exception as e:
            raise GoogleDriveError(f"Unexpected error listing spreadsheets: {e}")

    def get_file_metadata(self, file_id: str) -> Dict[str, Any]:
        """
        Get metadata for a specific file.

        Args:
            file_id: Google Drive file ID

        Returns:
            File metadata
        """
        creds = self.credentials
        try:
            service = build('drive', 'v3', credentials=creds)

            file_metadata = service.files().get(
                fileId=file_id,
                fields='id,name,modifiedTime,size,owners,webViewLink,mimeType',
                supportsAllDrives=True,
            ).execute()

            return file_metadata

        except HttpError as e:
            if e.resp.status == 404:
                raise GoogleDriveError(f"File not found: {file_id}")
            raise GoogleDriveError(f"Failed to get file metadata: {e}")
        except Exception as e:
            raise GoogleDriveError(f"Unexpected error getting file metadata: {e}")


class GoogleSheetsService:
    """Service for interacting with Google Sheets API."""

    def __init__(self, user):
        self.user = user
        self._drive_service = GoogleDriveService(user)

    @property
    def credentials(self):
        return self._drive_service.credentials

    def search_in_spreadsheet(self, spreadsheet_id: str, search_term: str) -> Dict[str, Any]:
        """Search for a term within a spreadsheet (native Sheet or Excel)."""
        creds = self.credentials
        drive_service = build('drive', 'v3', credentials=creds)

        # Detect file type
        try:
            meta = drive_service.files().get(
                fileId=spreadsheet_id,
                fields='id,name,mimeType',
                supportsAllDrives=True,
            ).execute()
        except HttpError as e:
            raise GoogleSheetsError(f"Could not read file metadata: {e}")

        mime = meta.get('mimeType', '')
        name = meta.get('name', 'Unknown')

        if mime == MIME_NATIVE_SHEET:
            return self._search_native_sheet(spreadsheet_id, name, search_term, creds)
        elif mime == MIME_EXCEL:
            return self._search_excel_file(spreadsheet_id, name, search_term, drive_service)
        else:
            raise GoogleSheetsError(f"Unsupported file type: {mime}")

    def _search_native_sheet(self, spreadsheet_id: str, name: str, search_term: str, creds) -> Dict[str, Any]:
        """Search inside a native Google Sheet using the Sheets API."""
        try:
            service = build('sheets', 'v4', credentials=creds)
            spreadsheet = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
            sheets = spreadsheet.get('sheets', [])

            results: Dict[str, Any] = {
                'spreadsheet_id': spreadsheet_id,
                'spreadsheet_name': name,
                'matches': [],
                'total_matches': 0,
                'sheets': [],
            }

            for sheet in sheets:
                props = sheet.get('properties', {})
                sheet_name = props.get('title', 'Sheet1')
                gid = props.get('sheetId', 0)
                sheet_results = self._search_in_sheet(service, spreadsheet_id, sheet_name, search_term)
                if sheet_results['matches']:
                    results['sheets'].append({
                        'name': sheet_name,
                        'gid': gid,
                        'matches': sheet_results['matches'],
                    })
                    results['matches'].extend(sheet_results['matches'])
                    results['total_matches'] += sheet_results['total_matches']

            return results

        except HttpError as e:
            raise GoogleSheetsError(f"Failed to search spreadsheet: {e}")
        except Exception as e:
            raise GoogleSheetsError(f"Unexpected error searching spreadsheet: {e}")

    def _search_excel_file(self, file_id: str, name: str, search_term: str, drive_service) -> Dict[str, Any]:
        """Download an Excel file from Drive and search inside it using openpyxl."""
        import openpyxl

        # Fetch sheet GIDs via the Sheets API — Drive can open .xlsx files in
        # Sheets compatibility mode and exposes the same sheetId (GID) used in URLs.
        gid_map: Dict[str, int] = {}
        try:
            sheets_svc = build('sheets', 'v4', credentials=self._drive_service.credentials)
            meta = sheets_svc.spreadsheets().get(spreadsheetId=file_id).execute()
            for s in meta.get('sheets', []):
                props = s.get('properties', {})
                gid_map[props.get('title', '')] = props.get('sheetId', 0)
        except Exception:
            pass  # GIDs are optional — navigation will fall back to the file URL

        try:
            request = drive_service.files().get_media(fileId=file_id, supportsAllDrives=True)
            buffer = io.BytesIO()
            downloader = MediaIoBaseDownload(buffer, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        except HttpError as e:
            raise GoogleSheetsError(f"Could not download Excel file: {e}")

        buffer.seek(0)
        try:
            wb = openpyxl.load_workbook(buffer, read_only=True, data_only=True)
        except Exception as e:
            raise GoogleSheetsError(f"Could not parse Excel file: {e}")

        term_upper = search_term.upper()
        results: Dict[str, Any] = {
            'spreadsheet_id': file_id,
            'spreadsheet_name': name,
            'matches': [],
            'total_matches': 0,
            'sheets': [],
        }

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            sheet_matches = []
            for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
                for col_idx, cell_value in enumerate(row, start=1):
                    if cell_value is not None and term_upper in str(cell_value).upper():
                        sheet_matches.append({
                            'row': row_idx,
                            'column': col_idx,
                            'value': str(cell_value),
                            'sheet': sheet_name,
                        })
            if sheet_matches:
                sheet_entry: Dict[str, Any] = {'name': sheet_name, 'matches': sheet_matches}
                if sheet_name in gid_map:
                    sheet_entry['gid'] = gid_map[sheet_name]
                results['sheets'].append(sheet_entry)
                results['matches'].extend(sheet_matches)
                results['total_matches'] += len(sheet_matches)

        wb.close()
        return results

    def _search_in_sheet(self, service, spreadsheet_id: str, sheet_name: str, search_term: str) -> Dict[str, Any]:
        """Search within a specific sheet."""
        try:
            # Get all values from the sheet
            range_name = f'{sheet_name}!A:Z'  # Read columns A to Z
            result = service.spreadsheets().values().get(
                spreadsheetId=spreadsheet_id,
                range=range_name
            ).execute()

            values = result.get('values', [])
            matches = []
            total_matches = 0

            # Search for the term in all cells
            for row_idx, row in enumerate(values):
                for col_idx, cell_value in enumerate(row):
                    if cell_value and search_term.upper() in str(cell_value).upper():
                        matches.append({
                            'row': row_idx + 1,  # 1-based indexing
                            'column': col_idx + 1,
                            'value': cell_value,
                            'sheet': sheet_name
                        })
                        total_matches += 1

            return {
                'matches': matches,
                'total_matches': total_matches
            }

        except HttpError as e:
            # Log error but continue with other sheets
            print(f"Error searching in sheet {sheet_name}: {e}")
            return {'matches': [], 'total_matches': 0}
        except Exception as e:
            print(f"Unexpected error in sheet {sheet_name}: {e}")
            return {'matches': [], 'total_matches': 0}

    # ------------------------------------------------------------------
    # Read all rows (no filter) — used for full-file preview
    # ------------------------------------------------------------------

    ROW_LIMIT = 500  # max rows per sheet returned to the frontend

    def read_spreadsheet(self, spreadsheet_id: str) -> Dict[str, Any]:
        """Return all rows for every sheet in a spreadsheet."""
        creds = self.credentials
        drive_service = build('drive', 'v3', credentials=creds)

        try:
            meta = drive_service.files().get(
                fileId=spreadsheet_id,
                fields='id,name,mimeType',
                supportsAllDrives=True,
            ).execute()
        except HttpError as e:
            raise GoogleSheetsError(f"Could not read file metadata: {e}")

        mime = meta.get('mimeType', '')
        name = meta.get('name', 'Unknown')

        if mime == MIME_NATIVE_SHEET:
            return self._read_native_sheet(spreadsheet_id, name, creds)
        elif mime == MIME_EXCEL:
            return self._read_excel_file(spreadsheet_id, name, drive_service)
        else:
            raise GoogleSheetsError(f"Unsupported file type: {mime}")

    def _read_native_sheet(self, spreadsheet_id: str, name: str, creds) -> Dict[str, Any]:
        try:
            service = build('sheets', 'v4', credentials=creds)
            spreadsheet = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()

            # Build list of all ranges + metadata in ONE pass (not N separate API calls)
            ranges = []
            sheet_info = []
            for sheet in spreadsheet.get('sheets', []):
                props = sheet.get('properties', {})
                sheet_name = props.get('title', 'Sheet1')
                gid = props.get('sheetId', 0)
                ranges.append(f'{sheet_name}!A:Z')
                sheet_info.append({'name': sheet_name, 'gid': gid})

            # Fetch all ranges in a SINGLE batchGet call (not 25 sequential get() calls)
            batch_result = service.spreadsheets().values().batchGet(
                spreadsheetId=spreadsheet_id,
                ranges=ranges,
            ).execute()

            result_sheets = []
            for i, range_data in enumerate(batch_result.get('valueRanges', [])):
                rows = range_data.get('values', [])
                result_sheets.append({
                    'name': sheet_info[i]['name'],
                    'gid': sheet_info[i]['gid'],
                    'rows': rows[:self.ROW_LIMIT],
                })

            result_sheets.sort(key=lambda s: _sheet_date_sort_key(s['name']), reverse=True)
            return {'spreadsheet_name': name, 'sheets': result_sheets}
        except HttpError as e:
            raise GoogleSheetsError(f"Failed to read spreadsheet: {e}")

    def _read_excel_file(self, file_id: str, name: str, drive_service) -> Dict[str, Any]:
        import openpyxl

        gid_map: Dict[str, int] = {}
        try:
            sheets_svc = build('sheets', 'v4', credentials=self._drive_service.credentials)
            meta = sheets_svc.spreadsheets().get(spreadsheetId=file_id).execute()
            for s in meta.get('sheets', []):
                props = s.get('properties', {})
                gid_map[props.get('title', '')] = props.get('sheetId', 0)
        except Exception:
            pass

        try:
            request = drive_service.files().get_media(fileId=file_id, supportsAllDrives=True)
            buffer = io.BytesIO()
            downloader = MediaIoBaseDownload(buffer, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        except HttpError as e:
            raise GoogleSheetsError(f"Could not download Excel file: {e}")

        buffer.seek(0)
        try:
            wb = openpyxl.load_workbook(buffer, read_only=True, data_only=True)
        except Exception as e:
            raise GoogleSheetsError(f"Could not parse Excel file: {e}")

        result_sheets = []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = []
            for row in ws.iter_rows(values_only=True):
                rows.append([str(v) if v is not None else '' for v in row])
                if len(rows) >= self.ROW_LIMIT:
                    break
            entry: Dict[str, Any] = {'name': sheet_name, 'rows': rows}
            if sheet_name in gid_map:
                entry['gid'] = gid_map[sheet_name]
            result_sheets.append(entry)

        wb.close()
        result_sheets.sort(key=lambda s: _sheet_date_sort_key(s['name']), reverse=True)
        return {'spreadsheet_name': name, 'sheets': result_sheets}

    def get_pm_fee_mxn(self, file_id: str, unit_code: str, period_date) -> str:
        """
        Read an Excel PM fee file from Drive and return the PM FEE MXN value
        for the given unit_code and month/year derived from period_date.

        Raises GoogleSheetsError if the sheet, unit, or column is not found.
        """
        import openpyxl
        from calendar import month_abbr, month_name

        drive_service = build('drive', 'v3', credentials=self.credentials)
        try:
            request = drive_service.files().get_media(fileId=file_id, supportsAllDrives=True)
            buffer = io.BytesIO()
            downloader = MediaIoBaseDownload(buffer, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        except HttpError as e:
            raise GoogleSheetsError(f'No se pudo descargar el archivo: {e}')

        buffer.seek(0)
        try:
            wb = openpyxl.load_workbook(buffer, read_only=True, data_only=True)
        except Exception as e:
            raise GoogleSheetsError(f'No se pudo leer el archivo Excel: {e}')

        # Build candidate strings for the target month/year
        # e.g. period_date = 2026-03-01 → ["Mar 2026", "Mar. 2026", "Marzo 2026", "March 2026", ...]
        month_idx = period_date.month
        year = period_date.year

        # Spanish month names (abbreviated and full)
        ES_ABBR = ['', 'Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun',
                   'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
        ES_FULL = ['', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
                   'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']

        candidates = {
            f'{ES_ABBR[month_idx]} {year}',
            f'{ES_FULL[month_idx]} {year}',
            f'{month_abbr[month_idx]} {year}',
            f'{month_name[month_idx]} {year}',
        }
        candidates_upper = {c.upper() for c in candidates}

        target_sheet = None
        for sheet_name in wb.sheetnames:
            if sheet_name.strip().upper() in candidates_upper:
                target_sheet = sheet_name
                break

        if target_sheet is None:
            wb.close()
            searched = ', '.join(sorted(candidates))
            raise GoogleSheetsError(
                f'No se encontró una hoja para el periodo {period_date:%B %Y}. '
                f'Se buscaron: {searched}'
            )

        ws = wb[target_sheet]
        rows = list(ws.iter_rows(values_only=True))
        wb.close()

        if not rows:
            raise GoogleSheetsError(f'La hoja "{target_sheet}" está vacía.')

        # Find header row: the first row that contains "UNIT"
        header_row_idx = None
        unit_col = None
        fee_col = None

        for row_idx, row in enumerate(rows):
            row_upper = [str(c).strip().upper() if c is not None else '' for c in row]
            if 'UNIT' in row_upper:
                header_row_idx = row_idx
                unit_col = row_upper.index('UNIT')
                # Find "PM FEE MXN" column (exact or partial match)
                for col_idx, header in enumerate(row_upper):
                    if 'PM FEE MXN' in header:
                        fee_col = col_idx
                        break
                break

        if header_row_idx is None or unit_col is None:
            raise GoogleSheetsError(f'No se encontró la columna UNIT en la hoja "{target_sheet}".')
        if fee_col is None:
            raise GoogleSheetsError(f'No se encontró la columna PM FEE MXN en la hoja "{target_sheet}".')

        unit_upper = unit_code.strip().upper()
        for row in rows[header_row_idx + 1:]:
            cell_unit = str(row[unit_col]).strip().upper() if row[unit_col] is not None else ''
            if cell_unit == unit_upper:
                fee_value = row[fee_col]
                if fee_value is None:
                    raise GoogleSheetsError(
                        f'El valor PM FEE MXN para "{unit_code}" está vacío en la hoja "{target_sheet}".'
                    )
                try:
                    return str(round(float(fee_value), 2))
                except (ValueError, TypeError):
                    raise GoogleSheetsError(
                        f'El valor PM FEE MXN para "{unit_code}" no es numérico: {fee_value!r}'
                    )

        raise GoogleSheetsError(
            f'No se encontró la unidad "{unit_code}" en la hoja "{target_sheet}".'
        )

    def extract_headers(self, spreadsheet_id: str) -> List[str]:
        """
        Return the non-empty values from the first row of the first sheet.
        Works for both native Google Sheets and .xlsx files.
        """
        creds = self.credentials
        drive_svc = build('drive', 'v3', credentials=creds)

        try:
            meta = drive_svc.files().get(
                fileId=spreadsheet_id,
                fields='id,name,mimeType',
                supportsAllDrives=True,
            ).execute()
        except HttpError as e:
            raise GoogleSheetsError(f"Could not read file metadata: {e}")

        mime = meta.get('mimeType', '')

        if mime == MIME_NATIVE_SHEET:
            return self._headers_from_native_sheet(spreadsheet_id, creds)
        elif mime == MIME_EXCEL:
            return self._headers_from_excel(spreadsheet_id, drive_svc)
        else:
            raise GoogleSheetsError(f"Unsupported file type: {mime}")

    def _headers_from_native_sheet(self, spreadsheet_id: str, creds) -> List[str]:
        """Read headers from first row of a native Google Sheet."""
        try:
            service = build('sheets', 'v4', credentials=creds)
            # Get the first sheet name
            spreadsheet = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
            first_sheet = spreadsheet['sheets'][0]['properties']['title']

            result = service.spreadsheets().values().get(
                spreadsheetId=spreadsheet_id,
                range=f'{first_sheet}!1:1',
            ).execute()
            row = result.get('values', [[]])[0]
            return [str(cell).strip() for cell in row if str(cell).strip()]
        except HttpError as e:
            raise GoogleSheetsError(f"Failed to read headers: {e}")

    def _headers_from_excel(self, file_id: str, drive_service) -> List[str]:
        """Read headers from first row of an Excel file."""
        import openpyxl

        try:
            request = drive_service.files().get_media(fileId=file_id, supportsAllDrives=True)
            buffer = io.BytesIO()
            downloader = MediaIoBaseDownload(buffer, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        except HttpError as e:
            raise GoogleSheetsError(f"Could not download Excel file: {e}")

        buffer.seek(0)
        try:
            wb = openpyxl.load_workbook(buffer, read_only=True, data_only=True)
            ws = wb.worksheets[0]
            first_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), ())
            wb.close()
            return [str(cell).strip() for cell in first_row if cell is not None and str(cell).strip()]
        except Exception as e:
            raise GoogleSheetsError(f"Could not parse Excel headers: {e}")


class GoogleDriveError(Exception):
    """Custom exception for Google Drive API errors."""
    pass


class GoogleSheetsError(Exception):
    """Custom exception for Google Sheets API errors."""
    pass

