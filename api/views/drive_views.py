"""
Views for Google Drive and Sheets integration.
"""
import concurrent.futures
import logging

logger = logging.getLogger(__name__)

from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import UserRateThrottle

from api.models import CategoryDriveFile
from users.services import (
    GoogleDriveService, GoogleSheetsService, GoogleDriveError, GoogleSheetsError,
    _full_sheet_sort_key, cell_matches_term, map_row_to_form, normalize_sheet_date,
)


class SpreadsheetListView(APIView):
    """List all Google Sheets files accessible to the user."""
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle]

    def get(self, request):
        try:
            drive_service = GoogleDriveService(request.user)
            query = request.query_params.get('q', None)
            spreadsheets = drive_service.list_spreadsheets(query=query)
            return Response(spreadsheets)

        except ValueError:
            return Response(
                {'detail': 'Google OAuth authentication required. Please complete the OAuth flow first.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        except GoogleDriveError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            return Response(
                {'detail': 'An unexpected error occurred'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class SpreadsheetDetailView(APIView):
    """Get metadata for a specific spreadsheet."""
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle]

    @method_decorator(cache_page(60 * 5))
    def get(self, request, spreadsheet_id):
        try:
            drive_service = GoogleDriveService(request.user)
            file_metadata = drive_service.get_file_metadata(spreadsheet_id)
            return Response(file_metadata)

        except ValueError:
            return Response(
                {'detail': 'Google OAuth authentication required. Please complete the OAuth flow first.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        except GoogleDriveError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            return Response(
                {'detail': 'An unexpected error occurred'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class SpreadsheetSearchView(APIView):
    """Search for a term within a specific Google Spreadsheet."""
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle]

    def get(self, request, spreadsheet_id):
        search_term = request.query_params.get('q')
        if not search_term:
            return Response(
                {'detail': 'Search term (q) is required'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            sheets_service = GoogleSheetsService(request.user)
            results = sheets_service.search_in_spreadsheet(spreadsheet_id, search_term)
            return Response(results)

        except ValueError:
            return Response(
                {'detail': 'Google OAuth authentication required. Please complete the OAuth flow first.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        except GoogleSheetsError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            return Response(
                {'detail': 'An unexpected error occurred'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class SpreadsheetRowsView(APIView):
    """
    Return rows of a spreadsheet for the full-file picker.

    Query params:
      ?q=<term>           Filter rows with date-aware matching; adds match_counts to response.
      ?category_id=<id>   Normalize date columns using the category's column_mapping.
    """
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle]

    def get(self, request, spreadsheet_id):
        q = request.query_params.get('q', '').strip()
        category_id = request.query_params.get('category_id')

        try:
            sheets_service = GoogleSheetsService(request.user)
            data = sheets_service.read_spreadsheet(spreadsheet_id)
        except ValueError:
            return Response(
                {'detail': 'Google OAuth authentication required.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        except GoogleSheetsError as e:
            error_msg = f'SpreadsheetRowsView 400 [{spreadsheet_id}] user={request.user.email}: {str(e)[:500]}'
            print(f'\n🔴 {error_msg}\n')
            logger.error(error_msg)
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception('SpreadsheetRowsView 500 [%s] user=%s', spreadsheet_id, request.user.email)
            return Response(
                {'detail': 'An unexpected error occurred'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        sheets = data['sheets']

        # Re-sort: regular sheets newest-first, "copia de…" sheets last
        sheets.sort(key=lambda s: _full_sheet_sort_key(s['name']))

        # Normalize date cells when category_id provided
        if category_id:
            try:
                drive_file = CategoryDriveFile.objects.filter(
                    category_id=int(category_id),
                ).first()
                if drive_file and drive_file.column_mapping:
                    date_cols_indices = {
                        ord(col.upper()) - 65
                        for col, field in drive_file.column_mapping.items()
                        if field == 'date'
                    }
                    for sheet in sheets:
                        for row in sheet['rows']:
                            for idx in date_cols_indices:
                                if idx < len(row) and row[idx]:
                                    parsed = normalize_sheet_date(row[idx])
                                    if parsed:
                                        row[idx] = parsed.isoformat()
            except (ValueError, TypeError):
                pass  # non-critical — proceed with un-normalized rows

        # Keyword filtering
        match_counts = {}
        if q:
            terms = [t for t in q.split() if t]
            filtered_sheets = []
            for sheet in sheets:
                matching_rows = [
                    row for row in sheet['rows']
                    if any(
                        cell_matches_term(term, cell)
                        for term in terms
                        for cell in row
                    )
                ]
                match_counts[sheet['name']] = len(matching_rows)
                if matching_rows:
                    filtered_sheets.append({**sheet, 'rows': matching_rows})
            sheets = filtered_sheets

        response_data = {
            'spreadsheet_name': data['spreadsheet_name'],
            'sheets': sheets,
        }
        if q:
            response_data['match_counts'] = match_counts

        return Response(response_data)


class SpreadsheetMapRowView(APIView):
    """
    Map a raw spreadsheet row to form fields using a category's column_mapping.

    POST body: { "row": [...], "category_id": <int> }
    Response:  { "date": "...", "payee": "...", "expense": "...", ... }
    """
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle]

    def post(self, request):
        row = request.data.get('row')
        category_id = request.data.get('category_id')

        if not isinstance(row, list):
            return Response({'detail': '"row" must be a list.'}, status=status.HTTP_400_BAD_REQUEST)
        if not category_id:
            return Response({'detail': '"category_id" is required.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            drive_file = CategoryDriveFile.objects.filter(category_id=category_id).first()
        except (ValueError, TypeError):
            return Response({'detail': 'Invalid category_id.'}, status=status.HTTP_400_BAD_REQUEST)

        if not drive_file or not drive_file.column_mapping:
            return Response({'detail': 'No column mapping found for this category.'}, status=status.HTTP_404_NOT_FOUND)

        mapped = map_row_to_form(row, drive_file.column_mapping)
        return Response(mapped)


class BulkSearchView(APIView):
    """
    Search a term across ALL spreadsheets in a single request.
    Uses a thread pool so N files don't mean N sequential round-trips.
    """
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle]

    MAX_WORKERS = 6

    def get(self, request):
        search_term = request.query_params.get('q', '').strip()
        if not search_term:
            return Response(
                {'detail': 'Search term (q) is required'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            drive_service = GoogleDriveService(request.user)
            spreadsheets = drive_service.list_spreadsheets()
        except ValueError as e:
            return Response({'detail': str(e)}, status=status.HTTP_403_FORBIDDEN)
        except GoogleDriveError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        sheets_service = GoogleSheetsService(request.user)

        def search_one(file):
            try:
                result = sheets_service.search_in_spreadsheet(file['id'], search_term)
                return {
                    'sheetId': file['id'],
                    'sheetName': file['name'],
                    'mimeType': file.get('mimeType', ''),
                    'webViewLink': file.get('webViewLink', ''),
                    'total_matches': result['total_matches'],
                    'sheets': result['sheets'],
                    'matches': result['matches'],
                }
            except Exception:
                return None

        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.MAX_WORKERS) as executor:
            futures = {executor.submit(search_one, f): f for f in spreadsheets}
            for future in concurrent.futures.as_completed(futures):
                result = future.result()
                if result is not None:
                    results.append(result)

        results.sort(key=lambda r: r['total_matches'], reverse=True)
        return Response(results)
