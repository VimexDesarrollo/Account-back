from django.urls import path

from .views import (
    AccountStatementDetailView,
    OwnerSyncApplyView,
    OwnerSyncConfigView,
    OwnerSyncPreviewView,
    ExchangeRateDetailView,
    OwnerDetailView,
    ExchangeRateFetchBanxicoView,
    ExchangeRateListView,
    AccountStatementListView,
    AccountStatementPermanentDeleteView,
    AccountStatementRestoreView,
    AccountStatementTrashView,
    BulkSearchView,
    CategoryAutofillView,
    CategoryDriveFileManageView,
    CategoryStepSequenceView,
    ExpenseCategoryListView,
    FileCrossReferenceDetailView,
    FileCrossReferenceListView,
    OwnerListView,
    PropertyDetailView,
    PropertyImportView,
    PropertyListView,
    SpreadsheetDetailView,
    SpreadsheetListView,
    SpreadsheetMapRowView,
    SpreadsheetRowsView,
    SpreadsheetSearchView,
    StatementLineDetailView,
    StatementLineListView,
    StatementSectionDetailView,
    StatementSectionListView,
)

app_name = 'api'

urlpatterns = [
    # Google Sheets / Drive
    path('sheets/', SpreadsheetListView.as_view(), name='spreadsheet-list'),
    path('sheets/search/', BulkSearchView.as_view(), name='bulk-search'),
    path('sheets/map-row/', SpreadsheetMapRowView.as_view(), name='sheet-map-row'),
    path('sheets/<str:spreadsheet_id>/', SpreadsheetDetailView.as_view(), name='spreadsheet-detail'),
    path('sheets/<str:spreadsheet_id>/rows/', SpreadsheetRowsView.as_view(), name='spreadsheet-rows'),
    path('sheets/<str:spreadsheet_id>/search/', SpreadsheetSearchView.as_view(), name='spreadsheet-search'),

    # Properties
    path('properties/', PropertyListView.as_view(), name='property-list'),
    path('properties/import/', PropertyImportView.as_view(), name='property-import'),
    path('properties/<int:pk>/', PropertyDetailView.as_view(), name='property-detail'),

    # Owners
    path('owners/', OwnerListView.as_view(), name='owner-list'),
    path('owners/sync/config/', OwnerSyncConfigView.as_view(), name='owner-sync-config'),
    path('owners/sync/preview/', OwnerSyncPreviewView.as_view(), name='owner-sync-preview'),
    path('owners/sync/apply/', OwnerSyncApplyView.as_view(), name='owner-sync-apply'),
    path('owners/<int:pk>/', OwnerDetailView.as_view(), name='owner-detail'),

    # Expense categories
    path('expense-categories/', ExpenseCategoryListView.as_view(), name='expense-category-list'),
    path('expense-categories/<int:pk>/files/', CategoryDriveFileManageView.as_view(), name='expense-category-files'),
    path('expense-categories/<int:pk>/autofill/', CategoryAutofillView.as_view(), name='expense-category-autofill'),
    path('expense-categories/<int:pk>/step-sequence/', CategoryStepSequenceView.as_view(), name='expense-category-step-sequence'),

    # Exchange rates
    path('exchange-rates/', ExchangeRateListView.as_view(), name='exchange-rate-list'),
    path('exchange-rates/fetch-banxico/', ExchangeRateFetchBanxicoView.as_view(), name='exchange-rate-fetch-banxico'),
    path('exchange-rates/<int:pk>/', ExchangeRateDetailView.as_view(), name='exchange-rate-detail'),

    # Cross-references
    path('cross-refs/', FileCrossReferenceListView.as_view(), name='cross-ref-list'),
    path('cross-refs/<int:pk>/', FileCrossReferenceDetailView.as_view(), name='cross-ref-detail'),

    # Account statements
    path('statements/', AccountStatementListView.as_view(), name='statement-list'),
    path('statements/trash/', AccountStatementTrashView.as_view(), name='statement-trash'),
    path('statements/<int:pk>/', AccountStatementDetailView.as_view(), name='statement-detail'),
    path('statements/<int:pk>/restore/', AccountStatementRestoreView.as_view(), name='statement-restore'),
    path('statements/<int:pk>/permanent/', AccountStatementPermanentDeleteView.as_view(), name='statement-permanent-delete'),
    path('statements/<int:statement_pk>/sections/', StatementSectionListView.as_view(), name='statement-section-list'),
    path('sections/<int:pk>/', StatementSectionDetailView.as_view(), name='section-detail'),
    path('sections/<int:section_pk>/lines/', StatementLineListView.as_view(), name='section-line-list'),
    path('lines/<int:pk>/', StatementLineDetailView.as_view(), name='line-detail'),
]
