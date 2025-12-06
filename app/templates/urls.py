
from django.urls import path , include
from .import views
urlpatterns = [

    path('', views.home),

    path('add_chart_of_account_api/', views.AccountCodeApi , name="add_chart_of_account_api"),
    path('openaccountupdateload/', views.updateopenaccountApi , name="openaccountupdateload"),
  

    path('shipment_add/', views.shipment_add , name="shipment_add"),
    path('shipment_add_complete/', views.shipment_add_complete , name="shipment_add_complete"),
    # path('purchaseinvoice_update/<int:id>/', views.purchaseinvoice_update , name="purchaseinvoice_update"),

    # path('saleinvoice_add/', views.saleinvoice_add , name="purchaseinvoice_add"),
    # path('saleinvoice_update/<int:id>/', views.saleinvoice_update , name="purchaseinvoice_update"),

    path('bank_voucher_add/', views.bank_voucher_add , name="bank_voucher_add"),
    path('bank_voucher_update/<int:id>/', views.bank_voucher_update , name="bank_voucher_update"),

    path('cash_voucher_add/', views.cash_voucher_add , name="cash_voucher_add"),
    path('cash_voucher_update/<int:id>/', views.cash_voucher_update , name="cash_voucher_update"),

    path('voucher_transaction_del_ajax/', views.voucher_transaction_del_ajax , name="voucher_transaction_del_ajax"),



    path('get-rate-api/', views.get_rate_api , name="get_rate_api"),

    path('check_function/', views.check_function , name="check_function"),

]