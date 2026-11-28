
from django.urls import path , include
from .import views

from . import barcode_views


urlpatterns = [

    path('', views.home),

    path('add_chart_of_account_api/', views.AccountCodeApi , name="add_chart_of_account_api"),
    path('openaccountupdateload/', views.updateopenaccountApi , name="openaccountupdateload"),
    path('add_product_master_api/', views.ProductMasterCodeApi , name="add_product_master_api"),
    path('get_product_detail/', views.get_product_detail , name="get_product_detail"),
    
    path('purchaseinvoice_add/', views.purchaseinvoice_add , name="purchaseinvoice_add"),
    path('purchaseinvoice_update/<int:id>/', views.purchaseinvoice_update , name="purchaseinvoice_update"),

    path('saleinvoice_add/', views.saleinvoice_add , name="purchaseinvoice_add"),
    path('saleinvoice_update/<int:id>/', views.saleinvoice_update , name="purchaseinvoice_update"),

    path('internal_challan_add/', views.internal_challan_add , name="internal_challan_add"),
    path('internal_challan_update/<int:pk>/', views.internal_challan_update, name="internal_challan_update"),

    path('internal_challan_print/<int:pk>/', views.internal_challan_print, name="internal_challan_print"),
    path('internal_challan_export_excel/<int:pk>/', views.internal_challan_export_excel, name="internal_challan_export_excel"),

    path('shipment_add/', views.shipment_add , name="shipment_add"),
    path('shipment_add_complete/', views.shipment_add_complete , name="shipment_add_complete"),


    path('bank_voucher_add/', views.bank_voucher_add , name="bank_voucher_add"),
    path('bank_voucher_update/<int:id>/', views.bank_voucher_update , name="bank_voucher_update"),

    path('cash_voucher_add/', views.cash_voucher_add , name="cash_voucher_add"),
    path('cash_voucher_update/<int:id>/', views.cash_voucher_update , name="cash_voucher_update"),

    path('voucher_transaction_del_ajax/', views.voucher_transaction_del_ajax , name="voucher_transaction_del_ajax"),

    path('adjustment_voucher_add/<int:trans_id>/<str:v_id>/<str:v_type>/', views.adjustment_voucher_add , name="adjustment_voucher_add"),

    path('adjustment_voucher_delete/<str:v_id>/', views.adjustment_voucher_delete , name="adjustment_voucher_delete"),

    path('adjustment-invoice/<int:adjustment_id>/', views.adjustment_invoice_view, name='adjustment_invoice_view'),
    path('adjustment-invoice/<int:adjustment_id>/pdf/', views.adjustment_invoice_pdf, name='adjustment_invoice_pdf'),
    path('adjustment-invoice/print/<int:adjustment_id>/', views.adjustment_invoice_print, name='adjustment_invoice_print'),

    path('invoice_aging_reports/', views.invoice_aging_reports, name='invoice_aging_reports'),
    path('invoice-aging/excel/', views.export_invoice_aging_excel, name='invoice-aging-excel'),
    path('invoice-aging/pdf/', views.export_invoice_aging_pdf, name='invoice-aging-pdf'),
    

    path('get-rate-api/', views.get_rate_api , name="get_rate_api"),

    path('check_function/', views.check_function , name="check_function"),

    path('je-report/', views.je_report  , name='je_report'),
    path('get-destinations/', views.get_destinations_by_third_party, name='get_destinations'),

    path('check-awb-no/', views.check_awb_no , name="check_awb_no"),
    path('shipper_invoice/', views.shipper_invoice, name='shipper_invoice'),

    # path('trial-balance/', views.trial_balance_report, name='trial_balance_report'),
    # path('trial-balance/data/', views.trial_balance_data, name='trial_balance_data'),

    path('accounts-tree/', views.accounts_tree, name='accounts_tree'),
    path('api/accounts-tree/', views.accounts_tree_api, name='accounts_tree_api'),
    path('api/account-details/<int:account_id>/', views.account_details_api, name='account_details_api'),

    path('export-trail-balance/', views.export_trail_balance , name='export_trail_balance'),

    path('stock-accounts-tree/', views.stock_accounts_tree, name='stock_accounts_tree'),
    path('api/stock-accounts-tree/', views.stock_accounts_tree_api, name='stock_accounts_tree_api'),
    
    path('export-stock-balance/', views.export_stock_balance , name='export_stock_balance'),

    path("stock-report/", views.stock_report_view, name="stock_report"),



    # path("stock-report/pdf/", views.stock_report_pdf, name="stock_report_pdf"),

    # Trial Balance Report URLs
    # path('trial-balance/', views.trial_balance_report, name='trial_balance_report'),
    # path('trial-balance/data/', views.trial_balance_data, name='trial_balance_data'),


    path('pos/', views.pos_dashboard, name='pos_dashboard'),
    path('pos/start-session/', views.start_pos_session, name='start_pos_session'),
    path('pos/close-session/', views.close_pos_session, name='close_pos_session'),
    path('pos/process-sale/', views.process_pos_sale, name='process_pos_sale'),
    path('pos/product/<int:product_id>/', views.get_product_details, name='get_product_details'),
    path('pos/session-report/<int:session_id>/', views.pos_session_report, name='pos_session_report'),
    path('pos/get-pos-products/', views.get_pos_products, name='get_pos_products'),
    path('pos/recipt-print/<int:id>/', views.pos_recipt_print, name='pos_recipt_print'),

    path('multiply_address_label/' , views.multiply_address_label , name="multiply_address_label"),

    path('tracking/', views.tracking, name='tracking'),

    path('auto_status_mark/' , views.auto_update_status_fun , name="auto_update_status_fun"),
    path('auto_pay_mark/' , views.auto_update_payment_fun , name="auto_update_payment_fun"),

    # Profit & Loss Report
    path('reports/profit-loss/', views.profit_loss_report, name='profit_loss_report'),
    
    # Balance Sheet Report
    path('reports/balance-sheet/', views.balance_sheet_report, name='balance_sheet_report'),
    
    # Download Reports
    path('reports/download/<str:report_type>/', views.download_report, name='download_report'),


    path('ajax/get-store-products/', views.get_store_products, name='get_store_products'),
    path('ajax/get-product-stock/', views.ProductStockAPIView.as_view(), name='get_product_stock'),

    path("print-invoice/<int:pk>/<str:inv_type>/pdf/", views.print_invoice_pdf, name="print_invoice_pdf"),


    path("print-invoice/<int:pk>/<str:inv_type>/pdf/", views.print_invoice_pdf, name="print_invoice_pdf"),


    path('demand-order-report/', views.demand_order_report, name='demand_order_report'),
    path('demand-order-report/export/pdf/', views.export_demand_order_pdf, name='export_demand_order_pdf'),
    path('demand-order-report/export/excel/', views.export_demand_order_excel, name='export_demand_order_excel'),
    path('demand-order-report/update-demand-order/', views.update_demand_order, name='update_demand_order'),
    path('demand-order-report/get-stores/', views.get_stores_by_branch, name='get_stores_by_branch'),

    path('reports/stock-ledger/',views.stock_ledger_report, name='stock_ledger_report'),
    path('stock-ledger/ajax/', views.stock_ledger_ajax, name='stock_ledger_ajax'),

    path('stock-ledger/export/excel/', views.stock_ledger_export_excel, name='stock_ledger_export_excel'),
    path('stock-ledger/export/pdf/', views.stock_ledger_export_pdf, name='stock_ledger_export_pdf'),



    path(
        'reports/department-stock-ledger/',
        views.department_stock_ledger_report,
        name='department_stock_ledger_report',
    ),

    # ── Export endpoints ─────────────────────────────────────────────────────
    path(
        'reports/department-stock-ledger/export/excel/',
        views.department_stock_ledger_export_excel,
        name='department_stock_ledger_export_excel',
    ),
    path(
        'reports/department-stock-ledger/export/pdf/',
        views.department_stock_ledger_export_pdf,
        name='department_stock_ledger_export_pdf',
    ),


    # HTML report pages
    path('reports/cashbook/',        views.cashbook_report, name='cashbook_report'),
    path('reports/bankbook/',        views.bankbook_report, name='bankbook_report'),

    # PDF exports
    path('reports/cashbook/pdf/',    views.cashbook_pdf,    name='cashbook_pdf'),
    path('reports/bankbook/pdf/',    views.bankbook_pdf,    name='bankbook_pdf'),

    # Excel exports
    path('reports/cashbook/excel/',  views.cashbook_excel,  name='cashbook_excel'),
    path('reports/bankbook/excel/',  views.bankbook_excel,  name='bankbook_excel'),

    path(
        "reports/item-expiry/",
        views.item_expiry_report,
        name="item_expiry_report",
    ),

    path('upload_inventory_file/',  views.inventory_bulk_uploading,  name='inventory_bulk_uploading'),

    path('category-children/', views.get_category_children, name='category_children'),


    path('expense-popup/', views.expense_popup, name='expense_popup'),
    path('expense-accounts/', views.expense_accounts_api, name='expense_accounts_api'),
    path('save-expense/', views.save_expense_api, name='save_expense_api'),


    path('pos-sale-expense-popup/', views.pos_sale_expense_popup, name='pos_sale_expense_popup'),
    path('pos-session-details/', views.pos_session_details_api, name='pos_session_details_api'),


    # Barcode System
    path('barcode/', barcode_views.barcode_selector, name='barcode_selector'),
    path('barcode/search/', barcode_views.search_products_api, name='barcode_search'),
    path('barcode/products/', barcode_views.get_product_details, name='barcode_products'),

    path('stock_transfer_add/', views.stock_transfer_add, name='stock_transfer_add'),
    path('stock_transfer_update/<int:pk>/', views.stock_transfer_update, name='stock_transfer_update'),
    path('stock_transfer_delete/<int:pk>/', views.stock_transfer_delete, name='stock_transfer_delete'),
    path('stock_transfer_print/<int:pk>/', views.stock_transfer_print, name='stock_transfer_print'),

    path('ajax/stock-transfer-picker/',views.stock_transfer_picker_api, name='stock_transfer_picker_api'),
    


    # path('invoice_ledger_view_js/' , views.invoice_ledger_view , name="invoice_ledger_view"),



    # ============= Ahemed code start ==========================
    path('epson_job_print/<int:job_id>/', views.epson_job_print_html, name='epson_job_print_html'),
    path('cylinder_print/<int:cyl_id>/', views.cylinder_print_html, name='cylinder_print_html'),
    path('purchase_request_print/<int:pr_id>/', views.purchase_request_print_html, name='purchase_request_print_html'),
    path('purchase_order_print/<int:po_id>/', views.purchase_order_print_html, name='purchase_order_print_html'),
    path('pr_items_json/<int:pr_id>/', views.pr_items_json, name='pr_items_json'),
    path('get_po_items/<int:po_id>/', views.get_po_items_json, name='get_po_items_json'),
    path('external_challan_print/<int:ch_id>/', views.external_challan_print_html, name='external_challan_print_html'),
    path('add_quick_layer/', views.add_quick_layer_json, name='add_quick_layer_json'),
    path('get_external_challan_items/<int:ch_id>/',views.get_external_challan_items_json,name='get_external_challan_items_json'),
    path('get_po_items/<int:po_id>/',views.get_po_items_json,name='get_po_items_json'),
    path('pr_items/<int:pr_id>/',views.pr_items_json,name='pr_items_json'),
    path('epson_customer_search/', views.epson_customer_search, name='epson_customer_search'),
    path('po_vendor_search/', views.po_vendor_search, name='po_vendor_search'),
    path('pr_supplier_search/', views.pr_supplier_search, name='pr_supplier_search'),
    path('po_purchase_request_search/', views.po_purchase_request_search, name='po_purchase_request_search'),
    path('pr_product_search/', views.pr_product_search, name='pr_product_search'),
    path('po_product_search/', views.po_product_search, name='po_product_search'),
    path('sale_order_print/<int:pk>/', views.sale_order_print, name='sale_order_print'),
    path('sale_challan_print/<int:pk>/', views.sale_challan_print, name='sale_challan_print'),
    path('get_sale_challan_items/<int:ch_id>/', views.get_sale_challan_items_json, name='get_sale_challan_items_json'),
    path('po_Customer_search/', views.po_Customer_search, name='po_customer_search'),
    path('so_search/', views.so_search, name='so_search'),
    path('so_items_json/<int:so_id>/', views.so_items_json, name='so_items_json'),
    path('print-invoice/<int:pk>/<str:inv_type>/pdf/', views.print_invoice_pdf, name="print_invoice_pdf"),
    path('get_sale_order_items/<int:so_id>/', views.get_sale_order_items_json, name='get_sale_order_items_json'),
    path("store_wise_products/", views.store_wise_products_search, name="store_wise_products"),






    path('reports/purchase-request/', views.purchase_request_report, name='purchase_request_report'),
    path('reports/purchase-order/',   views.purchase_order_report,   name='purchase_order_report'),
    path('reports/purchase-challan/', views.purchase_challan_report, name='purchase_challan_report'),
    path('reports/sale-order/',       views.sale_order_report,       name='sale_order_report'),
    path('reports/sale-challan/',     views.sale_challan_report,     name='sale_challan_report'),
    # ============= Ahemed code start ==========================


]
