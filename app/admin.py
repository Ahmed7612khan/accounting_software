from django.contrib import admin
from django.http import HttpRequest , Http404
from .models import *
from django.shortcuts import redirect , HttpResponse
from rangefilter.filters import DateRangeFilter, DateTimeRangeFilter
from django.contrib import messages
from ibp.settings import ADMIN_LINK
from django.urls import resolve
from .serializer import *
from app.form import *
import json
from ibp.settings import ADMIN_LINK as ADMIN_URL

from ibp.settings import modal_code_gen as code_gen

from django.contrib.contenttypes.admin import GenericTabularInline

from django.utils.text import capfirst
from django.contrib.admin.models import LogEntry 
from admin_interface.models import Theme
from admin_interface.admin import ThemeAdmin
from django.contrib.auth.models import User , Group
from django.contrib.admin import AdminSite
from django.contrib.auth.admin import UserAdmin, GroupAdmin

from django.db.models.functions import Coalesce
from decimal import Decimal



from django.db.models.functions import TruncMonth
import calendar

from openpyxl import Workbook
import openpyxl
from django.db.models.fields.files import FileField, ImageField
from django.shortcuts import render , HttpResponse , redirect

from django.http import HttpResponseRedirect
from django.urls import path


def user_wise_has_delete_permission(self_obj , request , obj):
    # 🔹 Single object delete
    if obj is not None:
        return self_obj._has_obj_permission(request, obj)
    # 🔹 Bulk delete (no specific object)
    if not request.user.is_authenticated or not request.user.is_staff:
        return False
    try:
        emp = Employee.objects.get(user=request.user)
        # 🔥 Check if user has ANY deletable data
        qs = data_filter_user_wise(request, self_obj.model)
        return qs.exists()  # agar ek bhi record allowed hai → allow bulk action

    except Employee.DoesNotExist:
        return False

def user_wise_has_obj_permission(self_obj , request , obj):
    # 🔹 List page allow
    if obj is None:
        return True
    # 🔹 Basic auth check
    if not request.user.is_authenticated or not request.user.is_staff:
        return False
    try:
        # 🔥 SAME FILTER APPLY
        qs = data_filter_user_wise(
            request,
            obj.__class__,   # model pass karo
            id=obj.id        # specific object
        )

        # 🔹 Agar object queryset me exist karta hai → allow
        return qs.exists()

    except Exception:
        return False



def export_all_to_excel(modeladmin, request, queryset):


    # Get all fields except file/image fields
    model = modeladmin.model
    fields = [
        field for field in model._meta.fields
        if not isinstance(field, (FileField, ImageField))
    ]

    # Create Excel workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "All Data"

    # Write header
    headers = [field.name for field in fields]
    ws.append(headers)

    # Fetch **all objects**, ignoring queryset
    all_data = data_filter_user_wise(request, model)

    for obj in all_data:
        row = []
        for field in fields:
            value = getattr(obj, field.name)
            row.append(str(value) if value is not None else "")
        ws.append(row)
    
    now = datetime.today()

    # Prepare response
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename={model.__name__}_{now}_all_data.xlsx'
    wb.save(response)
    return response

export_all_to_excel.short_description = "Export All Data to Excel"

def export_to_excel(modeladmin, request, queryset):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"

    # Get only non-file fields
    model = modeladmin.model
    fields = [
        field for field in model._meta.fields
        if not isinstance(field, (FileField, ImageField))
    ]

    # Header row
    headers = [field.name for field in fields]
    ws.append(headers)

    # Data rows
    for obj in queryset:
        row = []
        for field in fields:
            value = getattr(obj, field.name)
            row.append(str(value) if value is not None else "")
        ws.append(row)

    now = datetime.today()
    # Return Excel file
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename={model.__name__}_{now}_selected_data.xlsx'
    wb.save(response)
    return response

export_to_excel.short_description = "Export selected to Excel"

def user_company_save(request, obj, form, change):
    if change: 
        return False
    else:
        try:
            user_profile = Employee.objects.get(user=request.user)
            obj.company = user_profile.branche.Branch_Company
            obj.user = request.user
            return True
        except :
            messages.set_level(request, messages.ERROR)
            messages.error(request, "User Profile Not Found")
            return False


def branch_company_save(request, obj, form, change):
    if change: 
        return False
    else:
        try:
            user_profile = Employee.objects.get(user=request.user)
            obj.Branch_Company = user_profile.branche.Branch_Company
            return True
        except :
            messages.set_level(request, messages.ERROR)
            messages.error(request, "User Profile Not Found")
            return False

def user_branch_save(request, obj, form, change):
    if change: 
        return False
    else:
        try:
            user_profile = Employee.objects.get(user=request.user)
            obj.branche = user_profile.branche
            obj.user = request.user
            return True
        except :
            messages.set_level(request, messages.ERROR)
            messages.error(request, "User Profile Not Found")
            return False




def transition_anilytics(year , request , voucher_filters , Voucher_type , color1 , border1 , color2 , border2):
    
    total_bank_chart_data = data_filter_user_wise(request , BankVoucherTransaction , voucher__Voucher_Method=Voucher_type).filter(**voucher_filters)

    total_cash_chart_data = data_filter_user_wise(request , CashVoucherTransaction  , voucher__Voucher_Method=Voucher_type).filter(**voucher_filters)

    year = int(year) if year else datetime.now().year

    # Get only data for the selected year
    bank_data = total_bank_chart_data.filter(date__year=year).annotate(
        month=TruncMonth('date')
    ).values('month').annotate(total=Sum('amount')).order_by('month')

    cash_data = total_cash_chart_data.filter(date__year=year).annotate(
        month=TruncMonth('date')
    ).values('month').annotate(total=Sum('amount')).order_by('month')

    # Convert querysets to dict: {'01': 1200.00, '02': 0.00, ...}
    def format_monthly_data(qs):
        return {entry['month'].month: float(entry['total']) for entry in qs}

    bank_dict = format_monthly_data(bank_data)
    cash_dict = format_monthly_data(cash_data)

    # Full 12 months
    all_months = list(range(1, 13))
    month_labels = [calendar.month_abbr[m] for m in all_months]  # ['Jan', 'Feb', ..., 'Dec']

    # Fill missing months with 0
    bank_totals = [bank_dict.get(m, 0) for m in all_months]
    cash_totals = [cash_dict.get(m, 0) for m in all_months]

 
    bank_label = f"Bank {Voucher_type}"
    cash_label = f"Cash {Voucher_type}"

    chart_data = {
        "labels": month_labels,
        "datasets": [
            {
                "label": bank_label,
                "data": bank_totals,
                'backgroundColor': color1,
                'borderColor': border1,
                'borderWidth': 2,
                'tension': 0.4,
                'fill': True
            },
            {
                "label": cash_label,
                "data": cash_totals,
                'backgroundColor': color2,
                'borderColor': border2,
                'borderWidth': 2,
                'tension': 0.4,
                'fill': True
            }
        ]
    }

    return chart_data


def invoice_total_filter_paid_or_unpaid(request , status , invoice_filters , voucher_filters , shipment_filter ):
    ##### SALE Invoice ###########

    filter_all_sale = filter_unpaid_invoice(SaleInvoice , "Sale" , request , status=status, **invoice_filters)
    Sale_with_sum_invoice  = filter_all_sale.filter(Invoice_Type="SALE").aggregate(sum_invoice_total=Coalesce(Sum('invoice_total') , Decimal(0)))
   
    shipment_all_invoice = filter_unpaid_shipment_invoice(Shipment  ,  request ,  status=status,  **shipment_filter)
    shipment_with_sum_invoice  = shipment_all_invoice.aggregate(sum_invoice_total=Coalesce(Sum('invoice_total') , Decimal(0)))

    ######## END SALE Invoice #########

    ##### SALE RETURN Invoice ###########
    filter_all_sale_return = filter_unpaid_invoice(SaleInvoice , "Sale" ,  request , status=status, **invoice_filters)
    Sale_return_with_sum_invoice  = filter_all_sale_return.filter(Invoice_Type="SALE RETURN").aggregate(sum_invoice_total=Coalesce(Sum('invoice_total') , Decimal(0)))

    ##### END SALE RETURN Invoice ###########

    #### PURCHASE INVOICE ##########

    filter_all_purchase = filter_unpaid_invoice(PurchaseInvoice , "Purchase" ,  request , status=status, **invoice_filters)
    Purchase_with_sum_invoice  = filter_all_purchase.filter(Invoice_Type="PURCHASE").aggregate(sum_invoice_total=Coalesce(Sum('invoice_total') , Decimal(0)))

    shipment_purchase_with_sum_invoice  = shipment_all_invoice.aggregate(sum_invoice_total=Coalesce(Sum('Third_Party_Delivery_charges') , Decimal(0)))

    #### END PURCHASE INVOICE ##########

    #### PURCHASE RETRUN INVOICE ##########
    filter_all_purchase_return = filter_unpaid_invoice(PurchaseInvoice , "Purchase" ,  request , status=status, **invoice_filters)
    Purchase_return_with_sum_invoice  = filter_all_purchase_return.filter(Invoice_Type="PURCHASE RETURN").aggregate(sum_invoice_total=Coalesce(Sum('invoice_total') , Decimal(0)))
    #### END PURCHASE RETRUN INVOICE ##########
    
    total_sale_amt = Decimal(Sale_with_sum_invoice['sum_invoice_total']) + Decimal(shipment_with_sum_invoice['sum_invoice_total'])
    total_sale_return_amt = Decimal(Sale_return_with_sum_invoice['sum_invoice_total'])
    total_purchase_amt = Decimal(Purchase_with_sum_invoice['sum_invoice_total']) + Decimal(shipment_purchase_with_sum_invoice['sum_invoice_total'])
    total_purchase_return_amt = Decimal(Purchase_return_with_sum_invoice['sum_invoice_total'])

    return {'total_sale_amt' : total_sale_amt , 'total_sale_return_amt':total_sale_return_amt , 'total_purchase_amt':total_purchase_amt , 'total_purchase_return_amt':total_purchase_return_amt}


def calc_sum_of_receivable_and_payable(request , invoice_filters , voucher_filters , shipment_filter):
    
    com = data_filter_user_wise(request , Company).last()

    all_invoice_amounts = invoice_total_filter_paid_or_unpaid(request , 'all' , invoice_filters , voucher_filters , shipment_filter)
    
    total_sale_amt = all_invoice_amounts['total_sale_amt']
    total_sale_return_amt = all_invoice_amounts['total_sale_return_amt']
    total_purchase_amt = all_invoice_amounts['total_purchase_amt']
    total_purchase_return_amt = all_invoice_amounts['total_purchase_return_amt']


    unpaid_invoice_amounts = invoice_total_filter_paid_or_unpaid(request , 'unpaid' , invoice_filters , voucher_filters , shipment_filter)
    
    unpaid_total_sale_amt = unpaid_invoice_amounts['total_sale_amt']
    unpaid_total_sale_return_amt = unpaid_invoice_amounts['total_sale_return_amt']
    unpaid_total_purchase_amt = unpaid_invoice_amounts['total_purchase_amt']
    unpaid_total_purchase_return_amt = unpaid_invoice_amounts['total_purchase_return_amt']

    # total receviable 
    total_bank_receivable = data_filter_user_wise(request , BankVoucherTransaction , voucher__Voucher_Method="Receipt Voucher").filter(**voucher_filters).aggregate(total_amount=Coalesce(Sum('amount'), Decimal(0)))

    total_cash_receivable = data_filter_user_wise(request , CashVoucherTransaction  , voucher__Voucher_Method="Receipt Voucher").filter(**voucher_filters).aggregate(total_amount=Coalesce(Sum('amount'), Decimal(0)))


    sum_of_receivable = total_bank_receivable['total_amount'] + total_cash_receivable['total_amount']
    
    

    if com and com.invoice_method == "Bill Adjust":
        final_receivable = unpaid_total_sale_amt + unpaid_total_purchase_return_amt
    else:
        final_receivable = total_sale_amt  + total_purchase_return_amt - sum_of_receivable 

    # end total receviable 


    # total payable 
    total_bank_payable = data_filter_user_wise(request , BankVoucherTransaction , voucher__Voucher_Method="Payment Voucher").filter(**voucher_filters).aggregate(total_amount=Coalesce(Sum('amount'), Decimal(0)))

    total_cash_payable = data_filter_user_wise(request , CashVoucherTransaction  , voucher__Voucher_Method="Payment Voucher").filter(**voucher_filters).aggregate(total_amount=Coalesce(Sum('amount'), Decimal(0)))


    sum_of_payable = total_bank_payable['total_amount'] + total_cash_payable['total_amount']

    if com and com.invoice_method == "Bill Adjust":
        final_payable = unpaid_total_purchase_amt + unpaid_total_sale_return_amt
    else:
        final_payable = total_purchase_amt  + total_sale_return_amt - sum_of_payable 

    return {'final_receivable':final_receivable , 'final_payable':final_payable , 'total_sale_amt':total_sale_amt, 'total_sale_return_amt':total_sale_return_amt , 'total_purchase_amt':total_purchase_amt , 'total_purchase_return_amt':total_purchase_return_amt}




class MyAdminSite(AdminSite):
    index_template = "admin/dashboard.html"

    def index(self, request, extra_context=None):
        # Create app_list manually

        try:
            get_emp = Employee.objects.get(user=request.user , status="Active")
        except:
            return HttpResponse("Not Allow For This User")

        date_from = request.GET.get('From_date')
        date_to = request.GET.get('To_date')
        get_branch = request.GET.get('branch_data')
        get_receivable_year = request.GET.get('receivable_year')
        payable_year = request.GET.get('payable_year')

        try:
            selected_id = int(get_branch)
        except:
            selected_id = "All"
    
        app_dict = {}
        for model, model_admin in self._registry.items():
            app_label = model._meta.app_label
            if app_label not in app_dict:
                app_dict[app_label] = {
                    "name": app_label.title(),
                    "app_label": app_label,
                    "models": [],
                }
            app_dict[app_label]["models"].append({
                "name": capfirst(model._meta.verbose_name_plural),
                "object_name": model._meta.object_name,
                "admin_url": f"/admin/{app_label}/{model._meta.model_name}/",
                "add_url": f"/admin/{app_label}/{model._meta.model_name}/add/",
            })

        app_list = sorted(app_dict.values(), key=lambda x: x["name"])

    
        now = datetime.now()

        all_branch = data_filter_branch_data(request)


        if get_branch and get_branch != "All":
            try:
                get_branch = Branche.objects.get(id=get_branch)
            except:
                get_branch = None
        else:
            get_branch = None

   
        invoice_filters = {}
        invoice_filters_as_of_date = {}

        POS_filters = {}

        je_filters = {}
        voucher_filters = {}
        je_filters_as_of_date = {}
        voucher_filters_as_of_date = {}
        openaccount_filters = {}
        recent_transaction_filter = {}
        sale_invoice_filter = {}
        shipment_filter = {}
        shipment_filter_as_of_date = {}

        if get_branch:
            invoice_filters['branche'] = get_branch
            je_filters['branche'] = get_branch
            voucher_filters['branche'] = get_branch
            openaccount_filters['branche'] = get_branch
            recent_transaction_filter['branche'] = get_branch
            POS_filters['branche'] = get_branch
            sale_invoice_filter['branche'] = get_branch
            shipment_filter['branche'] = get_branch

            invoice_filters_as_of_date['branche'] = get_branch
            je_filters_as_of_date['branche'] = get_branch
            voucher_filters_as_of_date['branche'] = get_branch
            shipment_filter_as_of_date['branche'] = get_branch
            


        if date_from and date_to:
            invoice_filters['invoice_date__gte'] = date_from
            invoice_filters['invoice_date__lte'] = date_to
            je_filters['created_at__date__gte'] = date_from
            je_filters['created_at__date__lte'] = date_to
            voucher_filters['date__gte'] = date_from
            voucher_filters['date__lte'] = date_to

            sale_invoice_filter['invoice_date__gte'] = date_from
            sale_invoice_filter['invoice_date__lte'] = date_to

            shipment_filter['Shipment_Date__date__gte'] = date_from
            shipment_filter['Shipment_Date__date__lte'] = date_to


            invoice_filters_as_of_date['invoice_date__lte'] = datetime.now()
            je_filters_as_of_date['created_at__date__lte'] = datetime.now()
            voucher_filters_as_of_date['date__lte'] = datetime.now()
            shipment_filter_as_of_date['Shipment_Date__date__lte'] = datetime.now()


        else:
            date_from = ''
            date_to = ''



        

        sum_of_cash_opening = data_filter_user_wise(request , OpenAccount , Nature__Account_Title="Cash in hand").aggregate(total_opening=Coalesce(Sum('Opening_Balance'), Decimal(0)))

   

        total_cash_in_hand = data_filter_user_wise(request , JournalEntry , account__Nature__Account_Title="Cash in hand").filter(**je_filters).aggregate(total_debit=Coalesce(Sum('debit') , Decimal(0)) , total_credit=Coalesce(Sum('credit'),Decimal(0)))

        final_cash_balance = total_cash_in_hand['total_debit'] - total_cash_in_hand['total_credit']

        
        total_cash_in_hand_with_opening = data_filter_user_wise(request , JournalEntry , account__Nature__Account_Title="Cash in hand").filter(**je_filters_as_of_date).aggregate(total_debit=Coalesce(Sum('debit') , Decimal(0)) , total_credit=Coalesce(Sum('credit'),Decimal(0)))

        
        sum_of_total_cash = Decimal(sum_of_cash_opening['total_opening']) + total_cash_in_hand_with_opening['total_debit'] - total_cash_in_hand_with_opening['total_credit']
        final_cash_balance_with_opening = sum_of_total_cash 

        # end cash in hand 

        # bank balance

        sum_of_bank_opening = data_filter_user_wise(request , OpenAccount , Nature__Account_Title="Bank").aggregate(total_opening=Coalesce(Sum('Opening_Balance'), Decimal(0)))

        total_bank_amount = data_filter_user_wise(request , JournalEntry , account__Nature__Account_Title="Bank").filter(**je_filters).aggregate(total_debit=Coalesce(Sum('debit') , Decimal(0)) , total_credit=Coalesce(Sum('credit'),Decimal(0)))

   
        final_bank_balance = total_bank_amount['total_debit'] - total_bank_amount['total_credit']


        total_bank_amount_with_opening = data_filter_user_wise(request , JournalEntry , account__Nature__Account_Title="Bank").filter(**je_filters_as_of_date).aggregate(total_debit=Coalesce(Sum('debit') , Decimal(0)) , total_credit=Coalesce(Sum('credit'),Decimal(0)))

        sum_of_total_bank = Decimal(sum_of_bank_opening['total_opening']) + total_bank_amount_with_opening['total_debit'] - total_bank_amount_with_opening['total_credit']

        final_bank_balance_with_opening = sum_of_total_bank
        # end bank balance
     
        total_je = data_filter_user_wise(request , JournalEntry).filter(**je_filters).aggregate(total_debit=Coalesce(Sum('debit') , Decimal(0)) , total_credit=Coalesce(Sum('credit'),Decimal(0)))
        
        total_debit = total_je['total_debit']
        total_credit = total_je['total_credit']


        # sale Total 
        # total_sale_amount = data_filter_user_wise(request , JournalEntry , account__Account_type="Sale").filter(**je_filters).aggregate(total_debit=Coalesce(Sum('debit') , Decimal(0)) , total_credit=Coalesce(Sum('credit'),Decimal(0)))

        # total_sale_opening_balance = data_filter_user_wise(request , OpenAccount , Account_type="Sale").filter(**openaccount_filters).aggregate(total_opening=Coalesce(Sum('Opening_Balance'), Decimal(0)))

        # sum_of_total_sale = total_sale_amount['total_debit'] - total_sale_amount['total_credit']

        # final_sale_balance = sum_of_total_sale + Decimal(total_sale_opening_balance['total_opening'])
        # end sale Total 

        # purchase Total
        # total_Purchase_amount = data_filter_user_wise(request , JournalEntry , account__Account_type="Purchase").filter(**je_filters).aggregate(total_debit=Coalesce(Sum('debit') , Decimal(0)) , total_credit=Coalesce(Sum('credit'),Decimal(0)))

        # total_Purchase_opening_balance = data_filter_user_wise(request , OpenAccount , Account_type="Purchase").filter(**openaccount_filters).aggregate(total_opening=Coalesce(Sum('Opening_Balance'), Decimal(0)))

        # sum_of_total_purchse = total_Purchase_amount['total_debit'] - total_Purchase_amount['total_credit']

        # final_purchase_balance = sum_of_total_purchse + Decimal(total_Purchase_opening_balance['total_opening'])
        # end purchase Total

        call_for_return = calc_sum_of_receivable_and_payable(request , invoice_filters, voucher_filters , shipment_filter)

        total_sale_amt = call_for_return['total_sale_amt']
        total_sale_return_amt = call_for_return['total_sale_return_amt']
        total_purchase_amt = call_for_return['total_purchase_amt']
        total_purchase_return_amt = call_for_return['total_purchase_return_amt']

        final_receivable = call_for_return['final_receivable']
        final_payable = call_for_return['final_payable']
        
        net_balance = final_receivable - final_payable


        sum_of_vendor_opening = data_filter_user_wise(request , OpenAccount , Account_type="Vendor").aggregate(total_opening=Coalesce(Sum('Opening_Balance'), Decimal(0)))

        sum_of_customer_opening = data_filter_user_wise(request , OpenAccount , Account_type="Customer").aggregate(total_opening=Coalesce(Sum('Opening_Balance'), Decimal(0)))

     

        call_for_return_with_opening =  calc_sum_of_receivable_and_payable(request , invoice_filters_as_of_date, voucher_filters_as_of_date , shipment_filter_as_of_date)

        final_receivable_with_opening =Decimal(sum_of_customer_opening['total_opening'])  + call_for_return_with_opening['final_receivable']
        final_payable_with_opening = abs(Decimal(sum_of_vendor_opening['total_opening'])) + call_for_return_with_opening['final_payable']

        net_balance_with_opening = final_receivable_with_opening - final_payable_with_opening


        total_active_POS = data_filter_user_wise(request, POSSession , status="Open").filter(**POS_filters)
        total_active_session = total_active_POS.count()

        total_active_purchase = data_filter_user_wise(request, PurchaseInvoice , Invoice_Type="PURCHASE").filter(**sale_invoice_filter).count()

        total_active_sale = data_filter_user_wise(request, SaleInvoice , Invoice_Type="SALE").filter(**sale_invoice_filter).count()

        total_active_shipment = data_filter_user_wise(request, Shipment).filter(**shipment_filter).count()

    

        total_pos_sale = 0 

        for i in total_active_POS:
            total_pos_sale += i.SUM_TOTAL_SALE()['total_sale']

    
        # end total payable 

    

        customer_summary = data_filter_user_wise(request , OpenAccount , Account_type="Customer").filter(**openaccount_filters)

        vendor_summary = data_filter_user_wise(request , OpenAccount , Account_type="Vendor").filter(**openaccount_filters)


        chart_Receivables_data = transition_anilytics(get_receivable_year , request, openaccount_filters , "Receipt Voucher" , "rgba(46, 204, 113, 0.2)" , "rgb(105 204 46)" , "rgba(46, 204, 113, 0.2)" , "rgba(46, 204, 113, 1)")

        chart_payable_data = transition_anilytics(payable_year , request, openaccount_filters , "Payment Voucher" , "#ff00003b" , "#ff0000", "#ff88004c" , "#ff8800")


        
        bank_transaction = data_filter_user_wise(request , BankVoucherTransaction).filter(**recent_transaction_filter).order_by('-id')[0:20]

        cash_transaction = data_filter_user_wise(request , CashVoucherTransaction).filter(**recent_transaction_filter).order_by('-id')[0:20]



        current_year = datetime.now().year
        year_list = [str(year) for year in range(current_year, current_year - 10, -1)]

        # Add app_list to extra_context
        if extra_context is None:
            extra_context = {}


        
        extra_context["app_list"] = app_list
        extra_context["dashboard_lock"] = get_emp.Dashboard_lock

        if get_emp.Dashboard_lock == "NO":

            extra_context["date_from"] = str(date_from)
            extra_context["date_to"] = str(date_to)
            extra_context["all_branch"] = all_branch
            extra_context["final_cash_balance"] = numberformet(final_cash_balance)
            extra_context["final_cash_balance_with_opening"] = numberformet(final_cash_balance_with_opening)
            extra_context["final_bank_balance"] = numberformet(final_bank_balance)
            extra_context["final_bank_balance_with_opening"] = numberformet(final_bank_balance_with_opening)
            
            extra_context["total_debit"] = numberformet(total_debit)
            extra_context["total_credit"] = numberformet(total_credit)
            extra_context["final_receivable"] = numberformet(final_receivable)
            extra_context["final_receivable_with_opening"] = numberformet(final_receivable_with_opening)
            extra_context["final_payable"] = numberformet(final_payable)
            extra_context["final_payable_with_opening"] = numberformet(final_payable_with_opening)
            
            extra_context["net_balance_with_opening"] = numberformet(net_balance_with_opening) 
            extra_context["net_balance"] = numberformet(net_balance) 
            extra_context["selected_id"] = selected_id 

            extra_context["customer_summary"] = customer_summary 
            extra_context["vendor_summary"] = vendor_summary 

            extra_context["chart_Receivables_data"] = chart_Receivables_data
            extra_context["chart_payable_data"] = chart_payable_data
            

            
            
            extra_context["year_list"] = year_list  
            extra_context["get_receivable_year"] = get_receivable_year  
            extra_context["payable_year"] = payable_year  

            extra_context["bank_transaction"] = bank_transaction  
            extra_context["cash_transaction"] = cash_transaction  

            extra_context["final_sale_balance"] = numberformet(total_sale_amt) 
            extra_context["final_sale_return_balance"] = numberformet(total_sale_return_amt)    
            extra_context["final_purchase_balance"] = numberformet(total_purchase_amt)
            extra_context["final_purchase_return_balance"] = numberformet(total_purchase_return_amt)    

            extra_context["total_active_session"] = total_active_session   
            
            extra_context["total_active_purchase"] = total_active_purchase   
            extra_context["total_active_sale"] = total_active_sale   
            extra_context["total_active_shipment"] = total_active_shipment
            
            extra_context["total_pos_sale"] = numberformet(total_pos_sale) 
        
            

        return super().index(request, extra_context=extra_context)

# Instantiate and use the custom admin site
custom_admin_site = MyAdminSite(name="myadmin")

custom_admin_site.register(Theme , ThemeAdmin)


custom_admin_site.register(User , UserAdmin)
custom_admin_site.register(Group , GroupAdmin)



class LogEntryAdmin(admin.ModelAdmin):
    list_display = ('action_time', 'user', 'content_type', 'object_repr', 'action_flag', 'change_message')
    search_fields = ('object_repr', 'change_message')
    list_filter = ('action_flag', 'content_type', 'user')
    actions = [export_all_to_excel , export_to_excel]
    

custom_admin_site.register(LogEntry, LogEntryAdmin)


class RateTemplateInline(admin.TabularInline):
    model = RateTemplate
    extra = 0
    fields = ('destination' , 'Zone' , 'Type' , 'Charge_Type' , 'Weight' , 'Rate')
    autocomplete_fields = ['Zone', 'destination' ]



class VendorRatingAdmin(admin.ModelAdmin):
    fields  = (
        ('Rating_Title' , 'Third_Party_Courier' , 'calculate_type'),
        ('Upload_Rating_CSV_File'),

    )

    list_display = ('Rating_Title' , 'Third_Party_Courier' , 'user' , 'branche' , 'No_of_Entry' , 'calculate_type' , 'date')
    list_filter = ('Rating_Title' , ('Third_Party_Courier' , admin.RelatedOnlyFieldListFilter) ,  ('user' ,  admin.RelatedOnlyFieldListFilter) , ('branche' ,  admin.RelatedOnlyFieldListFilter) , 'calculate_type' , ('date' , DateRangeFilter))
    search_fields = ('Rating_Title' , 'Third_Party_Courier__Account_Name')
    actions = [export_all_to_excel , export_to_excel]
    # inlines = [RateTemplateInline]

    def save_model(self,  request, obj, form, change):
        if change:
            super(VendorRatingAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user =  user_branch_save(request, obj, form, change)
            if set_com_user == True:
                super(VendorRatingAdmin, self).save_model(request, obj, form, change)


    def get_queryset(self, request):
        qs = super(VendorRatingAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , VendorRating)
        return data

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'Third_Party_Courier':
            data = data_filter_user_wise(request , OpenAccount)
            kwargs['queryset'] = data 

        return super(
            VendorRatingAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)


custom_admin_site.register(VendorRating, VendorRatingAdmin)

class AccountsAdmin(admin.ModelAdmin):
    fields  = (
        ('Code' , 'Control_Account' , 'Account_Title' ),
    )
    list_display = ('Code' , 'Account_Title' , 'Control_Account' , 'date')
    list_filter = ('Code' , ('Control_Account' , admin.RelatedOnlyFieldListFilter) , 'Account_Title' , ('date' , DateRangeFilter))
    search_fields = ('Control_Account' , 'Code' , 'Account_Title' , 'date')
    ordering = ('Code' ,)
    actions = [export_all_to_excel , export_to_excel]
    readonly_fields = ['Code',]
    

    change_list_template = 'admin/chart_of_account_ui.html'


    def get_queryset(self, request):
        qs = super(AccountsAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , Accounts)
        return data

    def save_model(self,  request, obj, form, change):
        if change:
            super(AccountsAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user =  user_company_save(request, obj, form, change)
            if obj.Control_Account:
                Accounts_obj = data_filter_user_wise(request , Accounts , Control_Account=obj.Control_Account).order_by('-Code').first()
                count_open_obj = data_filter_user_wise(request ,  OpenAccount , Nature=obj.Control_Account).order_by('-Code').first()
                obj.Code =  code_increment("CA-" , obj.Control_Account.Code , Accounts_obj , count_open_obj)
            else:
                Accounts_obj = data_filter_user_wise(request , Accounts , Control_Account=None).count()
                obj.Code =  settings.self_code_gen("CA-" , Accounts_obj)

            if set_com_user == True:
                super(AccountsAdmin, self).save_model(request, obj, form, change)

    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'Control_Account':
            data = data_filter_user_wise(request , Accounts)
            kwargs['queryset'] = data

        return super(
            AccountsAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

    
    def changelist_view(self, request, extra_context=None):
        #Here  we'll write ORM query, now test dict

        try:
            get_emp = Employee.objects.get(user=request.user)
        except:
            get_emp = None

        if get_emp:
            add_form = OpenAccountForm()
        
            data =  data_filter_user_wise(request , Accounts , Control_Account=None)
            
            get_query = request.GET.get('e')

            get_all_type = ACC_TYPE
            
            extra_context = {
                'get_query':get_query,
                'data':data,
                'openAccform':add_form,
                'get_emp':get_emp,
                'get_all_type':get_all_type
            }

            return super(AccountsAdmin , self).changelist_view(request, extra_context=extra_context)
        else:
            return super(AccountsAdmin , self).changelist_view(request, extra_context=extra_context)

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    
    # def get_queryset(self, request):
    #     qs = super(AccountsAdmin, self).get_queryset(request)
    #     if request.user.is_authenticated and request.user.is_staff and request.user.is_superuser == False:
    #         try:
    #             user_profile = UserProfile.objects.get(user=request.user)
    #             return qs.filter(company=user_profile.company)
    #         except:
    #             return qs.none()

    #     elif request.user.is_authenticated and request.user.is_staff and request.user.is_superuser == True:
    #         return qs.all()


custom_admin_site.register(Accounts , AccountsAdmin)



class OpeningBillsInline(admin.TabularInline):
    model = OpeningBills
    extra = 0
    fields = [
        'bill_no',
        'date',
        'tran_no',
        'book_type',
        'bill_type',
        'salesman',
        'commission',
        'credit_days',
        'bill_amount',
    ]


custom_admin_site.register(OpeningBills)

class OpenAccountAdmin(admin.ModelAdmin):
    fieldsets = [
        ("Personal Info", {
            "fields": (
                ('Code' , 'Nature' , 'Account_Name'  , 'Account_type'),
                ('Business_Name' , 'Phone' , 'Email'),
                ('Delivery_Charge_percentage' ,  'Status')
            ),
        }),
        ("Billing Info", {
            "fields": (
                ('Address'),
                ('City' , 'Country' , 'Website'),
                ('Postal_Code' , 'State'),
                ('NTN' , 'CNIC' , 'STN'),
                ('Tax_Type' , 'Tax_Percentage')

            ),
        }),
        ("Payment Terms", {
            "fields": (
                ('Payment_Term_days' , 'Credit_Limit'),
                ('Opening_Date' , 'Opening_Balance' , 'Closing_Balance'),
                ('Tax_236G' , 'Tax_236G_Percentage' , 'Tax_236H' , 'Tax_236H_Percentage')
               
            ),
        }),
         
    ]

    list_display = ('Account_Name' , 'Code' ,  'branche' , 'user' , 'Nature' , 'Account_type' , 'Opening_Balance' , 'current_balance' , 'Credit_Limit' ,  'Created_date' ,  'Status')
    list_filter = ('Account_Name' , 'Code' ,  'Business_Name' ,  ('Nature' , admin.RelatedOnlyFieldListFilter) , 'Account_type' , ('branche' , admin.RelatedOnlyFieldListFilter) ,  ('user' , admin.RelatedOnlyFieldListFilter) , 'Created_date' , 'Status' ,('Opening_Date' , DateRangeFilter))
    list_editable = ('Status',)
    readonly_fields = ['Code',]
    search_fields = ('Account_Name' , 'Code' , 'Business_Name'  , 'Phone' , 'Email' , 'City' , 'Country' , 'Opening_Balance' , 'Opening_Date' , 'Created_date' , 'Address' , 'Postal_Code' , 'NTN' , 'CNIC' , 'Payment_Term_days',  'Status')
    inlines = [OpeningBillsInline]
    actions = [export_all_to_excel , export_to_excel]

    

    def get_queryset(self, request):
        qs = super(OpenAccountAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , OpenAccount)
        # data =OpenAccount.objects.all()
        return data
    

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'Nature':
            data = data_filter_user_wise(request , Accounts)
            kwargs['queryset'] = data

        return super(
            OpenAccountAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

    def save_model(self,  request, obj, form, change):
        if change:
            super(OpenAccountAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user =  user_branch_save(request, obj, form, change)

            count_Acc_obj = data_filter_user_wise(request , Accounts , Control_Account=obj.Nature).order_by('-Code').first()
            count_open_obj = data_filter_user_wise(request , OpenAccount , Nature=obj.Nature).order_by('-Code').first()

            obj.Code = code_increment("CA-" , obj.Nature.Code , count_Acc_obj , count_open_obj)


            if set_com_user == True:
                super(OpenAccountAdmin, self).save_model(request, obj, form, change)
    

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)

        for obj in instances:
            is_new = obj.pk is None   # ya: obj._state.adding

            
            if is_new:
                set_com_user = user_branch_save(request, obj, form, False)
                # New record → always save
                obj.save()
            else:
                # Existing record → save only if condition true
                set_com_user = user_branch_save(request, obj, form, change)
                obj.save()

        formset.save_m2m()
        

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
        

custom_admin_site.register(OpenAccount , OpenAccountAdmin)


class CompanyAdmin(admin.ModelAdmin):
    list_display = ('Company_Name' , 'currency_type' , 'email' , 'contact_phone')
    search_fields = ('Company_Name' , 'currency_type' , 'email' , 'contact_phone' )
    list_filter = ('Company_Name' , 'currency_type', 'email' , 'contact_phone' )
    actions = [export_all_to_excel , export_to_excel]



custom_admin_site.register(Company , CompanyAdmin)
# custom_admin_site.register(Store)

custom_admin_site.register(CurrencyList)



class JournalEntryAdmin(admin.ModelAdmin):
    fields = (
        ('account' , 'party_account'),
        ('voucher_type' , 'voucher_id'),
        ('create_index' , 'description'),
        ('debit' , 'credit'),
        ('created_at' , 'updated_at'),
    )
    list_display = ('account', 'party_account' , 'voucher_type','description', 'user' , 'branche' , 'DEBIT','CREDIT','created_at')
    list_filter = (('account' ,  admin.RelatedOnlyFieldListFilter), ('voucher_type' ,  admin.RelatedOnlyFieldListFilter) ,  ('user' ,  admin.RelatedOnlyFieldListFilter) , ('branche' ,  admin.RelatedOnlyFieldListFilter) , ('created_at' , DateRangeFilter))
    search_fields = ('account__Account_Name','description')
    readonly_fields = ('updated_at' , )
    actions = [export_all_to_excel , export_to_excel]



    def save_model(self,  request, obj, form, change):
        if change:
            super(JournalEntryAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user =  user_branch_save(request, obj, form, change)
            if set_com_user == True:
                super(JournalEntryAdmin, self).save_model(request, obj, form, change)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'account' or db_field.name == 'party_account':
            data = data_filter_user_wise(request , OpenAccount)
            kwargs['queryset'] = data

        return super(
            JournalEntryAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)


    def get_queryset(self, request):
        qs = super(JournalEntryAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , JournalEntry)
        return data
    

    def has_add_permission(self, request):
        if request.user.is_superuser:
            return True
        return False

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        if request.user.is_superuser:
            return True
        return False

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    

custom_admin_site.register(JournalEntry , JournalEntryAdmin)


class ZoneCountryInline(admin.TabularInline):
    model = ZoneCountry
    extra = 0
    fields = ('country' ,'date')
    autocomplete_fields = ['country',]
    readonly_fields = ('date',)
    

class ZoneAdmin(admin.ModelAdmin):
    list_display = ('Zone_title' , 'No_of_Countries')
    search_fields = ['Zone_title' , ]
    ordering = ("Zone_title",)
    actions = [export_all_to_excel , export_to_excel]


    # inlines = [ZoneCountryInline]

custom_admin_site.register(Zone , ZoneAdmin)



class CustomerRatingListInline(admin.TabularInline):
    model = CustomerRatingList
    extra = 0
    fields = ('Courier' ,  'Delivery_Charge_percentage' , 'date')
    autocomplete_fields = ['Courier',]
    readonly_fields = ('date',)


    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'Courier':
            data = data_filter_user_wise(request , OpenAccount)
            kwargs['queryset'] = data

        return super(
            CustomerRatingListInline, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

class CustomerRatingAdmin(admin.ModelAdmin):
    fields = (
        ('Rating_Title' , 'Customer'),
    )
    list_filter = ('Customer' , )
    list_display = ('Rating_Title' , 'Customer' , 'branche' , 'user' , 'date')
    search_fields = ['Rating_Title' , ]
    ordering = ("Rating_Title",)
    inlines = [CustomerRatingListInline]
    actions = [export_all_to_excel , export_to_excel]


    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'Customer':
            data = data_filter_user_wise(request , OpenAccount)
            kwargs['queryset'] = data

        return super(
            CustomerRatingAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

    def get_queryset(self, request):
        qs = super(CustomerRatingAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , CustomerRating)
        return data

    def save_model(self,  request, obj, form, change):
        if change:
            super(CustomerRatingAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user =  user_branch_save(request, obj, form, change)
            if set_com_user == True:
                super(CustomerRatingAdmin, self).save_model(request, obj, form, change)

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    
custom_admin_site.register(CustomerRating , CustomerRatingAdmin)

class DestinationAdmin(admin.ModelAdmin):
    fields = ('name' , 'short_name', 'address'  ,'location' , 'Status')
    list_display = ('name' , 'short_name' , 'location' , 'date' , 'Status')
    list_editable = ("Status" ,)
    list_filter = ('name' , 'short_name' , 'date')
    search_fields = ['name' , 'short_name' , 'address']
    actions = [export_all_to_excel , export_to_excel]


custom_admin_site.register(Destination , DestinationAdmin)




class BrancheAdmin(admin.ModelAdmin):
    fields = (
        ('Branch_Company' ,  'Branche_Name') ,
        ('Branche_Code' , 'Loaction'),
        ('Branche_Address'),
    )


    list_display = ( 'Branche_Name' , 'Branche_Code' , 'Branch_Company' , 'Loaction' , 'date')

    search_fields = ('Branche_Name' , 'Branche_Code' , 'Loaction__name')
    actions = [export_all_to_excel , export_to_excel]

    # def save_model(self,  request, obj, form, change):
    #     if change:
    #         super(BrancheAdmin, self).save_model(request, obj, form, change)
    #     else:
    #         set_com_user =  branch_company_save(request, obj, form, change)
    #         if set_com_user == True:
    #             super(BrancheAdmin, self).save_model(request, obj, form, change)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'Branch_Company':
            data = data_filter_user_wise(request , Company)
            kwargs['queryset'] = data

        return super(
            BrancheAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)


    def get_queryset(self, request):
        qs = super(BrancheAdmin, self).get_queryset(request)
        data = data_filter_branch_data(request)
        return data

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)

custom_admin_site.register(Branche , BrancheAdmin)



class CityAdmin(admin.ModelAdmin):
    fields = ('name' , 'short_name', 'address'  ,'location' , 'Status')
    list_display = ('name' , 'short_name' , 'location' , 'date' , 'Status')
    list_editable = ("Status" ,)
    list_filter = ('name' , 'short_name' , 'date')
    search_fields = ('name' , 'short_name' , 'address')
    actions = [export_all_to_excel , export_to_excel]

    

custom_admin_site.register(City , CityAdmin)




class CNInputFilter(admin.SimpleListFilter):
    title = 'Filter By CN'
    parameter_name = 'CN_NUMBER'
    template = 'admin/input_filter.html'  # Custom template

    def lookups(self, request, model_admin):
        return [
            ('' , '')
        ]  # No dropdown, just input field

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(CN_NUMBER__icontains=self.value())  # Case-insensitive search
        return queryset


class AWBInputFilter(admin.SimpleListFilter):
    title = 'Filter By AWB'
    parameter_name = 'AWB_Number'
    template = 'admin/input_filter.html'  # Custom template

    def lookups(self, request, model_admin):
        return [
            ('' , '')
        ]  # No dropdown, just input field

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(AWB_Number__icontains=self.value())  # Case-insensitive search
        return queryset






class InvoiceInputFilter(admin.SimpleListFilter):
    title = 'Filter By Invoice'
    parameter_name = 'invoice_no'
    template = 'admin/input_filter.html'  # Custom template

    def lookups(self, request, model_admin):
        return [
            ('' , '')
        ]  # No dropdown, just input field

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(customerinvoiceparcellist__customerinvoice__invoice__icontains=self.value())  # Case-insensitive search
        return queryset

class PaymentInvoiceInputFilter(admin.SimpleListFilter):
    title = 'Filter By Invoice No'
    parameter_name = 'invoice_no'
    template = 'admin/input_filter.html'  # Custom template

    def lookups(self, request, model_admin):
        return [
            ('' , '')
        ]  # No dropdown, just input field

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(invoice__icontains=self.value())  # Case-insensitive search
        return queryset

class CNPaymentInvoiceInputFilter(admin.SimpleListFilter):
    title = 'Filter By CN'
    parameter_name = 'customer_parcel_CN_NUMBER'
    template = 'admin/input_filter.html'  # Custom template

    def lookups(self, request, model_admin):
        return [
            ('' , '')
        ]  # No dropdown, just input field

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(customerinvoiceparcellist__parcel__customer_parcel_CN_NUMBER__icontains=self.value())  # Case-insensitive search
        return queryset




class MFCodeInputFilter(admin.SimpleListFilter):
    title = 'Filter By Manifest'
    parameter_name = 'manifest'
    template = 'admin/input_filter.html'  # Custom template

    def lookups(self, request, model_admin):
        return [
            ('' , '')
        ]  # No dropdown, just input field

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(manifest__Code__icontains=self.value())  # Case-insensitive search
        return queryset



# class JournalEntryInline(GenericTabularInline):
#     model = JournalEntry
#     ct_field = "voucher_type"
#     ct_fk_field = "voucher_id"
#     extra = 1

class ShipmentAdmin(admin.ModelAdmin):
    fieldsets = [
        ("Parcel Details", {
            "classes": ("collapse"),
            "fields": (
                        
                        ('customer' , 'destination' , 'Type'),
                        ('AWB_Number' , 'Third_Party_Courier'),
                        ('sale_account' , 'purchase_account'),
                        ('Reference' , 'consignee_name' , 'consignee_phone'),
                        ('Product' ,'Instructions'),
                        ('Total_Weight' , 'Number_of_Pisces'),
                        ('Total_Delivery_charges' , 'Third_Party_Delivery_charges' , 'Net_Profit'),
                        ('Address'),
                        ('location'),
                        ('message_box'),
                        ('Active' , 'Delivery_Date' ),
                        ('Shipment_Date' , 'Last_Update')
       
                        
                ),
        }),
        
        ("Auto Fill", {
            "classes": ("collapse"),
            "fields": (
                        ('CN_NUMBER' , 'manifest' ),
                       
                        ('QR_code' , 'QR_CODE'),
                        ('Bar_code' , 'BAR_CODE'),
                ),
        }),
        
       
    ]
    
    
    readonly_fields = ('Last_Update' , 'QR_CODE' ,  'BAR_CODE')

    list_display = ('AWB_Number' , 'CN_NUMBER' ,    'customer' ,  'destination' , 'Third_Party_Courier' , 'consignee_name' ,   'Total_Weight' , 'Number_of_Pisces' ,  'cost' , 'Percentage' ,  'charge' ,  'net_profit' ,  'Shipment_Date' , 'Status' , 'user' , 'branche' , 'manifest' , 'Active' )

    # list_filter = (CNInputFilter ,)
    list_filter = (CNInputFilter  , AWBInputFilter  ,  MFCodeInputFilter , 'destination' , ('customer', admin.RelatedOnlyFieldListFilter), 'Shipment_Date' , ('Third_Party_Courier' , admin.RelatedOnlyFieldListFilter) , ('user' ,  admin.RelatedOnlyFieldListFilter) , ('branche' ,  admin.RelatedOnlyFieldListFilter) , ('sale_account' , admin.RelatedOnlyFieldListFilter) , ('purchase_account' , admin.RelatedOnlyFieldListFilter) , ('Shipment_Date' , DateRangeFilter))

    list_editable = ('Active', 'Status')

    search_fields =  ('CN_NUMBER' , 'AWB_Number' , 'customer__Account_Name', 'customer__Phone',  'Third_Party_Courier__Account_Name', 'Third_Party_Courier__Phone',  'consignee_name', 'consignee_phone', 'Last_Update' , 'Shipment_Date' , 'destination__name' , 'manifest__Code')
    actions = [export_all_to_excel , export_to_excel]
    # inlines = [JournalEntryInline]
   
    list_per_page = 100
    list_max_show_all = 500
 
    

    def get_queryset(self, request):
        qs = super(ShipmentAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , Shipment)
        return data
            
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'customer' or  db_field.name == 'purchase_account' or  db_field.name == 'Third_Party_Courier' or  db_field.name == 'sale_account':
            data = data_filter_user_wise(request , OpenAccount)
            kwargs['queryset'] = data

        elif db_field.name == 'manifest':
            data = data_filter_user_wise(request , Manifest)
            kwargs['queryset'] = data

        return super(
            ShipmentAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)

    
    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    

    class Media:
        js = ('app/js/cutomerparceljs.js',)

custom_admin_site.register(Shipment , ShipmentAdmin)





class EmployeeAdmin(admin.ModelAdmin):
    fields = (('user' , 'branche') , ('name' , 'department','designation') , ('cnic' , 'Email_address') , ('phone_number' , 'phone_number2') ,('date_of_joining' , 'date_of_release') ,('duty_timing_in' , 'duty_timing_out' ) , ('Photo') , ('status' , 'Data_Access' , 'Dashboard_lock' , 'Report_lock'))
    list_display = ('name' , 'user' , 'cnic', 'department' , 'designation' , 'phone_number' , 'status' , 'photo')
    list_editable = ('status',)
    list_filter = ('name' , ('department',  admin.RelatedOnlyFieldListFilter) , 'designation__designation_name' , ('branche' , admin.RelatedOnlyFieldListFilter) , 'phone_number' , 'status')
    search_fields = ('department__department_name' , 'designation__designation_name' , 'phone_number' , 'user__username' , 'name')
    # autocomplete_fields = ['user' ,'department','designation']
    actions = [export_all_to_excel , export_to_excel]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'branche':
            data = data_filter_branch_data(request)
            kwargs['queryset'] = data
 
        if db_field.name == 'department':
            data = data_filter_user_wise(request , Department)
            kwargs['queryset'] = data

        return super(
            EmployeeAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

    def get_queryset(self, request):
        qs = super(EmployeeAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , Employee)
        return data
            

    class Meta:
        model = Employee

    
    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    
custom_admin_site.register(Employee , EmployeeAdmin)


custom_admin_site.register(Designation)


class DepartmentAdmin(admin.ModelAdmin):
    fields = ('department_name' ,)
    list_display = ('department_name' , 'unit' , 'branche' , 'date')
    list_filter = ('unit' , ('branche' , admin.RelatedOnlyFieldListFilter) , 'date')
    search_fields = ('department_name', )

    def get_queryset(self, request):
        qs = super(DepartmentAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , Department)
  
        return data

    def save_model(self,  request, obj, form, change):
        if request.user.is_superuser:
            super(DepartmentAdmin, self).save_model(request, obj, form, change)      
        else:
            if change:
                super(DepartmentAdmin, self).save_model(request, obj, form, change)
            else:
                set_com_user =  user_branch_save(request, obj, form, change)
                if set_com_user == True:
                    super(DepartmentAdmin, self).save_model(request, obj, form, change)


    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)

custom_admin_site.register(Department , DepartmentAdmin)



class SheetCNInputFilter(admin.SimpleListFilter):
    title = 'Filter By CN'
    parameter_name = 'customer_parcel_CN_NUMBER'
    template = 'admin/input_filter.html'  # Custom template

    def lookups(self, request, model_admin):
        return [
            ('' , '')
        ]  # No dropdown, just input field

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(customerparcel__customer_parcel_CN_NUMBER__icontains=self.value())  # Case-insensitive search
        return queryset
    


class CodeInputFilter(admin.SimpleListFilter):
    title = 'Filter By Code'
    parameter_name = 'code'
    template = 'admin/input_filter.html'  # Custom template

    def lookups(self, request, model_admin):
        return [
            ('' , '')
        ]  # No dropdown, just input field

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(Code__icontains=self.value())  # Case-insensitive search
        return queryset
    

class ManifestAdmin(admin.ModelAdmin):
    add_form_template = 'admin/manifest_add.html' 
    # change_form_template = 'admin/manifest_update.html'
    list_display = ('Code' , 'user' , 'branche' ,  'Remarks', 'Total_Weight' , 'Total_Pcs' , 'Total_Parcel' ,   'date')

    list_filter = (CodeInputFilter ,  SheetCNInputFilter ,  ('branche' , admin.RelatedOnlyFieldListFilter) , 'user' , ('date' , DateRangeFilter) )

    search_fields = ('Code' , 'Remarks' )
    actions = [export_all_to_excel , export_to_excel]

    def get_queryset(self, request):
        qs = super(ManifestAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , Manifest)
        return data

    # def change_view(self, request, object_id: str, form_url='' , extra_context=None):
    #     try:
    #         get_manifest = Manifest.objects.get(id=object_id)
    #     except:
    #         messages.error(request , 'Sorry Manifest Not Exist')
    #         return redirect(f'/{ADMIN_URL}app/manifest/')
        
    #     all_parcel = Shipment.objects.filter(manifest=get_manifest)
    #     cities = Destination.objects.all()
    #     transport = []
        
    #     params = {
    #         'manifest':get_manifest,
    #         'cities': cities , 'transport': transport , 'ADMIN_URL':ADMIN_URL,
    #         'all_parcel':all_parcel
            
    #     }   
    #     return super(ManifestAdmin , self).change_view(request, object_id, form_url, params)

    def add_view(self, request, form_url='', extra_context=None):
        cities = Destination.objects.all()
        transport = []
        code = code_gen('MF' , Manifest)

        get_open_account = data_filter_user_wise(request , OpenAccount , Status="Active")

        # all_arrived = Shipment.objects.filter(parcelstatustracking__status="Arrival" , Active="Yes").exclude(Q(Status="Delivered") | Q(Status="RTS Parcel"))
        try:
            get_emp = Employee.objects.get(user=request.user)
        except:
            get_emp = None
     
        
        context = {'cities': cities , 'transport': transport , 'code':code , 'get_emp':get_emp , 'get_open_account':get_open_account , 'shipment_type':SHIPTYPE}

        return super(ManifestAdmin, self).add_view(
                request, form_url, context
        )


    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    


custom_admin_site.register(Manifest , ManifestAdmin)



class bankvoucherCodeInputFilter(admin.SimpleListFilter):
    title = 'Filter By Voucher Code'
    parameter_name = 'Bank_Voucher_code'
    template = 'admin/input_filter.html'  # Custom template

    def lookups(self, request, model_admin):
        return [
            ('' , '')
        ]  # No dropdown, just input field

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(Bank_Voucher_code__icontains=self.value())  # Case-insensitive search
        return queryset



class BankBookAdmin(admin.ModelAdmin):


    list_display = ('Bank_Voucher_code', 'Account' , 'user' , 'branche' , 'Voucher_Total' ,'Voucher_Method', 'Date', 'Exports' , 'Bar_Code')
    list_filter  = (bankvoucherCodeInputFilter ,'Voucher_Method', ('Account' , admin.RelatedOnlyFieldListFilter) , ('bankvouchertransaction__account' , admin.RelatedOnlyFieldListFilter) , ('user' , admin.RelatedOnlyFieldListFilter) , ('branche' , admin.RelatedOnlyFieldListFilter) ,('Date' , DateRangeFilter))
    search_fields = ('Bank_Voucher_code','Account__Account_Name','Voucher_Method' , 'Description')
    readonly_fields = ('Bank_Voucher_code',)
    actions = [export_all_to_excel , export_to_excel]
    add_form_template = 'admin/bank_book.html' 
    change_form_template = 'admin/bank_book_update.html'

    def get_queryset(self, request):
        qs = super(BankBookAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , BankBook)
        return data

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)

    def change_view(self, request, object_id: str, form_url='' , extra_context=None):
        if request.user.has_perm('app.change_bankbook'):
            try:
                get_voucher = BankBook.objects.get(id=object_id)
            except:
                messages.error(request , 'Voucher Not Found')
                return redirect(f'/app/bankbook/')
            

            
            get_bank = data_filter_user_wise(request , OpenAccount , Nature__Account_Title="Bank" , Status="Active")

            All_Account = data_filter_user_wise(request , OpenAccount , Status="Active")
            
            get_all_voucher_trans = BankVoucherTransaction.objects.filter(voucher=get_voucher)

            voucher_method = VOUCHER_METHOD
            voucher_id = get_voucher.Bank_Voucher_code
        

            context = {
                'all_bank':get_bank,
                'voucher_id':voucher_id,
                'voucher_method':voucher_method,
                'All_Account':All_Account,
                'voucher':get_voucher,
                'transaction':get_all_voucher_trans

            }
            
            return super(BankBookAdmin , self).change_view(request, object_id, form_url, context)
        else:
            messages.error(request , 'Voucher Changes Not Allow')
            return redirect(f'/app/bankbook/')


    def add_view(self, request, form_url='', extra_context=None):

        if request.user.has_perm('app.add_bankbook'):

            get_bank = data_filter_user_wise(request , OpenAccount , Nature__Account_Title="Bank" , Status="Active")

            All_Account = data_filter_user_wise(request , OpenAccount , Status="Active")
            voucher_method = VOUCHER_METHOD
            voucher_id = code_gen('BRV' , BankBook)
            context = {
                'all_bank':get_bank,
                'voucher_id':voucher_id,
                'voucher_method':voucher_method,
                'All_Account':All_Account,
            
            }
                

            return super(BankBookAdmin, self).add_view(
                    request, form_url, context
            )
        
        else:
            messages.error(request , 'Voucher Add Not Allow')
            return redirect(f'/app/bankbook/')

    
 
custom_admin_site.register(BankBook , BankBookAdmin)




class cashvoucherCodeInputFilter(admin.SimpleListFilter):
    title = 'Filter By Voucher Code'
    parameter_name = 'cash_Voucher_code'
    template = 'admin/input_filter.html'  # Custom template

    def lookups(self, request, model_admin):
        return [
            ('' , '')
        ]  # No dropdown, just input field

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(cash_Voucher_code__icontains=self.value())  # Case-insensitive search
        return queryset




class CashBookAdmin(admin.ModelAdmin):

    list_display = ('cash_Voucher_code',  'Account' , 'user' , 'branche' , 'Voucher_Total'  , 'Voucher_Method','Date', 'Exports' , 'Bar_Code')
    list_filter  = (cashvoucherCodeInputFilter , 'Voucher_Method', ('Account' , admin.RelatedOnlyFieldListFilter) , ('cashvouchertransaction__account' , admin.RelatedOnlyFieldListFilter) , ('user' , admin.RelatedOnlyFieldListFilter) , ('branche' , admin.RelatedOnlyFieldListFilter)  , ('Date' , DateRangeFilter))
    search_fields = ('cash_Voucher_code','Account__Account_Name','Voucher_Method' , 'Description')
    readonly_fields = ('cash_Voucher_code',)
    actions = [export_all_to_excel , export_to_excel]
    add_form_template = 'admin/cash_book.html' 
    change_form_template = 'admin/cash_book_update.html'


    def get_queryset(self, request):
        qs = super(CashBookAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , CashBook)
        return data

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)

    def change_view(self, request, object_id: str, form_url='' , extra_context=None):
        if request.user.has_perm('app.change_cashbook'):
            try:
                get_voucher = CashBook.objects.get(id=object_id)
            except:
                messages.error(request , 'Voucher Not Found')
                return redirect(f'/app/cashbook/')
            

            get_cash = data_filter_user_wise(request , OpenAccount , Nature__Account_Title="Cash in hand" , Status="Active")

            All_Account = data_filter_user_wise(request , OpenAccount , Status="Active")

            get_all_voucher_trans = CashVoucherTransaction.objects.filter(voucher=get_voucher)

            voucher_method = VOUCHER_METHOD
            voucher_id = get_voucher.cash_Voucher_code
        

            context = {
                'all_bank':get_cash,
                'voucher_id':voucher_id,
                'voucher_method':voucher_method,
                'All_Account':All_Account,
                'voucher':get_voucher,
                'transaction':get_all_voucher_trans

            }
            
            return super(CashBookAdmin , self).change_view(request, object_id, form_url, context)
        else:
            messages.error(request , 'Voucher Changes Not Allow')
            return redirect(f'/app/cashbook/')


    def add_view(self, request, form_url='', extra_context=None):

        if request.user.has_perm('app.add_cashbook'):

            get_cash = data_filter_user_wise(request , OpenAccount , Nature__Account_Title="Cash in hand" , Status="Active")

            All_Account = data_filter_user_wise(request , OpenAccount , Status="Active")
            voucher_method = VOUCHER_METHOD
            voucher_id = code_gen('CRV' , CashBook)
            context = {
                'all_bank':get_cash,
                'voucher_id':voucher_id,
                'voucher_method':voucher_method,
                'All_Account':All_Account,
            
            }
                
            return super(CashBookAdmin, self).add_view(
                    request, form_url, context
            )
        
        else:
            messages.error(request , 'Voucher Add Not Allow')
            return redirect(f'/app/cashbook/')

    


custom_admin_site.register(CashBook , CashBookAdmin)



# inventory admin 

class UnitListProductMasterInline(admin.TabularInline):
    fields = ('unit' , 'Opening_Balance_1' , 'Opening_Balance_2' , 'Opening_Amount' , 'Closing_Balance' , 'Closing_Amount')
    extra = 0
    model = UnitListProductMaster

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'unit':
            data = data_filter_user_wise(request , CompanyUnits)
            kwargs['queryset'] = data
        return super(
            UnitListProductMasterInline, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

class DepartmentListProductMasterInline(admin.TabularInline):
    fields = ('department' ,)
    extra = 0
    model = DepartmentListProductMaster

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'department':
            data = data_filter_user_wise(request , Department)
            kwargs['queryset'] = data
        return super(
            DepartmentListProductMasterInline, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)




class CategoryAdmin(admin.ModelAdmin):
    fields  = (
        ('Code' , 'Control_Account' , 'Account_Title'),
    )
    list_display = ('Code' , 'Account_Title' , 'Control_Account' , 'date')
    list_filter = ('Code' , 'Control_Account' , 'Account_Title' , ('date' , DateRangeFilter))
    search_fields = ('Control_Account' , 'Code' , 'Account_Title' , 'date')
    ordering = ('Code' ,)
    readonly_fields = ['Code',]

    change_list_template = 'admin/product_master_ui.html'


    def get_queryset(self, request):
        qs = super(CategoryAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , Category)
        return data
    

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'Control_Account':
            data = data_filter_user_wise(request , Category)
            kwargs['queryset'] = data

        return super(
            CategoryAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

    def save_model(self,  request, obj, form, change):
        if change:
            super(CategoryAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user =  user_branch_save(request, obj, form, change)

            if obj.Control_Account:
                category_obj =  data_filter_user_wise(request , Category , Control_Account=obj.Control_Account ).order_by('-Code').first()
                count_prodMaster_obj = data_filter_user_wise(request , ProductMaster , category=obj.Control_Account).order_by('-Code').first()
                obj.Code = code_increment("PM-" , obj.Control_Account.Code , category_obj ,  count_prodMaster_obj)
            else:
                category_obj = data_filter_user_wise(request , Category , Control_Account=None).count()
                obj.Code =  settings.self_code_gen("PM-" , category_obj)

            if set_com_user == True:
                super(CategoryAdmin, self).save_model(request, obj, form, change)


    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    
    
    def changelist_view(self, request, extra_context=None):
        #Here  we'll write ORM query, now test dict

        try:
            get_emp = Employee.objects.get(user=request.user)
        except:
            get_emp = None

        data = data_filter_user_wise(request , Category , Control_Account=None)
        all_unit = data_filter_user_wise(request , CompanyUnits)
        all_deparment = data_filter_user_wise(request , Department)
        all_uom = data_filter_user_wise(request, Units)
        all_currency = CurrencyList.objects.all()
        get_all_accounts = data_filter_user_wise(request , OpenAccount , Status="Active")

        get_query = request.GET.get('e')
               
        extra_context = {
            'get_emp':get_emp,
            'all_unit' : all_unit,
            'all_deparment':all_deparment,
            'get_query':get_query,
            'all_uom':all_uom,
            'data':data,
            'all_currency':all_currency,
            'get_all_accounts':get_all_accounts,
         
        
        }

        return super(CategoryAdmin , self).changelist_view(request, extra_context=extra_context)



custom_admin_site.register(Category , CategoryAdmin)



class ProductMasterAdmin(admin.ModelAdmin):
    list_display = ('Code' , 'item_name' , 'category' , 'price_list' , 'sales_tax' , 'discount' , 'status' , 'min_stock' , 'max_stock')
    fieldsets = [
        ("Item Details", {
            "fields": (
                ('Code'  , 'category'  , 'item_name'),
                ('pri_uom' , 'sec_uom' , 'territory_uom'),
                ('status' , 'price_list' , 'purchase_party'),
                ('Purchase_Price' , 'sales_Price' , 'sales_tax' , 'discount'),
                ('currency' , 'Expiry' , 'item_weight'),
                ('Item_Image',)
              
            ),
        }),
        ("Inventory", {
            "fields": (
                ('min_stock' , 'max_stock'),
                ('Opening_Balance' , 'Closing_Balance'),
                ('slow_moving' , 'dead'),
                ('re_order_level' , 'demand_order' ),
            ),
        }),
       
    ]


    list_editable = ('status',)
    search_fields = ('Code' , 'item_name' , 'status' , 'min_stock' , 'max_stock')
    list_filter = ( 'status' , ('date' , DateRangeFilter))
    readonly_fields = ['Code' ,]
    inlines = [UnitListProductMasterInline , DepartmentListProductMasterInline]

    def get_queryset(self, request):
        qs = super(ProductMasterAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , ProductMaster)
        return data
    

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'category':
            data = data_filter_user_wise(request , Category)
            kwargs['queryset'] = data

        if db_field.name == 'purchase_party':
            data = data_filter_user_wise(request , OpenAccount , Status="Active")
            kwargs['queryset'] = data

        
        if db_field.name == 'pri_uom':
            filtered_qs1= data_filter_user_wise(request , Units , unit_type='Primary UOM')
            kwargs['queryset'] = filtered_qs1 
               
        if db_field.name == 'sec_uom':
            filtered_qs2= data_filter_user_wise(request , Units , unit_type='Secondary UOM')
            kwargs['queryset'] = filtered_qs2

        if db_field.name == 'territory_uom':
            filtered_qs3= data_filter_user_wise(request , Units , unit_type='Territory UOM')
            kwargs['queryset'] = filtered_qs3

        return super(
            ProductMasterAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

    def save_model(self,  request, obj, form, change):
        if change:
            super(ProductMasterAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user =  user_branch_save(request, obj, form, change)

            count_cate_obj = data_filter_user_wise(request, Category , Control_Account=obj.category).order_by('-Code').first()
            count_prodMaster_obj = data_filter_user_wise(request,  ProductMaster , category=obj.category).order_by('-Code').first()
            # obj.Code = settings.self_code_gen(obj.category.Code , count_cate_obj+count_prodMaster_obj)
            obj.Code = code_increment("PM-" , obj.category.Code , count_cate_obj ,  count_prodMaster_obj)

            if set_com_user == True:
                super(ProductMasterAdmin, self).save_model(request, obj, form, change)

custom_admin_site.register(ProductMaster , ProductMasterAdmin)



def resave_entries(modeladmin, request, queryset):
    for obj in queryset:
        obj.save()
resave_entries.short_description = "Resave selected entries"

class PurchaseInvoiceAdmin(admin.ModelAdmin):

    list_display = ('Voucher_Number' , 'INVOICE_PRINT' , 'Party' , 'branche' , 'user' , 'Invoice_Amount' , 'invoice_date' , 'invoice_due_date' , 'INVOICE_TYPE' )
    list_filter = (('Party' , admin.RelatedOnlyFieldListFilter) ,  'Invoice_Type' , ('purchaseinvoiceitem__Product' , admin.RelatedOnlyFieldListFilter) , ('purchaseinvoiceitem__Store' , admin.RelatedOnlyFieldListFilter) , ('invoice_date' , DateRangeFilter) , ('invoice_due_date' , DateRangeFilter))
    search_fields = ('Voucher_Number' , 'Party__Account_Name' , 'Invoice_Type' )

    add_form_template = 'admin/purchase_invoice.html'
    change_form_template = 'admin/purchase_invoice_update.html'
    actions = [resave_entries]

    def get_queryset(self, request):
        qs = super(PurchaseInvoiceAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , PurchaseInvoice)
        return data

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    
    def add_view(self, request, form_url='', extra_context=None):

      
        all_stores =  data_filter_user_wise(request , CompanyUnits )
        # all_product = data_filter_user_wise(request , ProductMaster)
        all_vendors = data_filter_user_wise(request , OpenAccount , Account_type="Vendor" , Status="Active")
        all_purchase_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Purchase" , Status="Active")
        all_tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Tax" , Status="Active")
        all_further_Tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Further_Tax" , Status="Active")
        all_236_Tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="236_Tax" , Status="Active")
  
            
       
        get_invoice_type = request.GET.get("invoice_type" , '')
        if get_invoice_type == "Purchase":
            invoice_number =  settings.modal_code_gen("PI" , PurchaseInvoice)
        elif get_invoice_type == "Purchase_Return":
            invoice_number =  settings.modal_code_gen("PRI" , PurchaseInvoice)
        else:
            raise Http404
        

        extra_context = {
            "all_stores":all_stores,
            # "all_product":all_product,
            'all_tax_Ac':all_tax_Ac,
            "all_vendors":all_vendors,
            "all_purchase_Ac":all_purchase_Ac,
            "invoice_number":invoice_number,
            "get_invoice_type":get_invoice_type,
            "all_further_Tax_Ac":all_further_Tax_Ac,
            "all_236_Tax_Ac":all_236_Tax_Ac
           
        }
        return super(PurchaseInvoiceAdmin , self).add_view(request, form_url, extra_context)
    

    def change_view(self, request, object_id: str, form_url='' , extra_context=None):
   
        try:
            get_invoice = PurchaseInvoice.objects.get(id=object_id)
        except:
           raise Http404


        all_stores =  data_filter_user_wise(request , CompanyUnits )
        # all_product = data_filter_user_wise(request , ProductMaster)
        all_vendors = data_filter_user_wise(request , OpenAccount , Account_type="Vendor" , Status="Active")
        all_purchase_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Purchase" , Status="Active")
        all_tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Tax" , Status="Active")
        all_further_Tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Further_Tax" , Status="Active")
        all_236_Tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="236_Tax" , Status="Active")
        

        invoice_number = get_invoice.Voucher_Number
        
        
        extra_context = {
            "all_stores":all_stores,
            # "all_product":all_product,
            'all_tax_Ac':all_tax_Ac,
            "all_vendors":all_vendors,
            "all_purchase_Ac":all_purchase_Ac,
            "invoice_number":invoice_number,
            'get_invoice':get_invoice,
            'object_id':object_id,
            "all_further_Tax_Ac":all_further_Tax_Ac,
            'all_236_Tax_Ac':all_236_Tax_Ac
            # "get_invoice_type":get_invoice_type
           
        }

        return super(PurchaseInvoiceAdmin , self).change_view(request, object_id, form_url, extra_context)



custom_admin_site.register(PurchaseInvoice , PurchaseInvoiceAdmin)



# Define the custom action
def custom_action_with_modal(modeladmin, request, queryset):
    # Instead of processing form here, redirect to a custom view that handles the form
    selected = request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME)
    if not selected:
        modeladmin.message_user(request, "No items selected.")
        return

    # Pass selected items to the custom form view
    return redirect('admin:parcle_custom_action_form', selected_ids=','.join(selected))

custom_action_with_modal.short_description = 'Apply Bulk Action'




def custom_action_form_view(request, selected_ids):
    if request.user.has_perm('app.change_saleinvoice'):

        queryset = data_filter_user_wise(request , SaleInvoice , id__in=selected_ids.split(','))

        if request.method == "POST":
            selected_courier = request.POST.get('selected_courier')
            selected_3pl_pay_status = request.POST.get('selected_3pl_pay_status')
            selected_destination = request.POST.get('selected_destination')
            selected_api_sp_type = request.POST.get('selected_api_sp_type')
            selected_parcel_status = request.POST.get('selected_parcel_status')

            
            # # Perform some action with selected_option on queryset
            for obj in queryset:
                filter_single = SaleInvoice.objects.filter(id=obj.id)
         
                
                # Example: Updating a field based on the selected option
                if selected_courier:
                    try:
                        if selected_courier == None or selected_courier == "None":
                            filter_single.update(DELIVERY_RIDER=None , Api_Tracking_No=None , slip_link='' , PL_QR_code=None , PL_Bar_code=None , TPL_Payment_status="Unpaid"  , TPL_Delivery_charges=0 , TPL_Net_Total=0 , Api_Sp_Type="")
                        else:
                            get_cuorier = CourierServiceProvider.objects.get(id=selected_courier)
                            filter_single.update(DELIVERY_RIDER=get_cuorier)
                    except:
                        pass

                if selected_3pl_pay_status:
                    filter_single.update(TPL_Payment_status=selected_3pl_pay_status)

                if selected_destination:
                    try:
                        get_desti = Destination.objects.get(id=selected_destination)
                        filter_single.update(destination=get_desti)
                    except:
                        pass

                if selected_api_sp_type:
                    filter_single.update(Api_Sp_Type=selected_api_sp_type)


                if selected_parcel_status:
                    filter_single.update(Status=selected_parcel_status)

               
                SaleInvoice.objects.get(id=obj.id).save()

            messages.success(request, "Action applied to selected items!")

            return HttpResponseRedirect(f"/app/saleinvoice/parcle_custom_action_form/{selected_ids}/")


        all_courier_tpl = CourierServiceProvider.objects.all()
        tpl_pay_status = INVOICE_STATUS 
        all_destination = Destination.objects.all()
        api_shipment_type = API_SHIPMENT_TYPE
        parcel_status = PARCEL_STATUS



        params = {
            'queryset': queryset , 
            'all_courier_tpl':all_courier_tpl,
            'tpl_pay_status': tpl_pay_status,
            'all_destination': all_destination,
            'api_shipment_type': api_shipment_type,
            'parcel_status': parcel_status,
            'admin_link':ADMIN_URL,
            'selected_ids':selected_ids.split(','),
            'selected_ids_str':selected_ids
        }

        return render(request, 'admin/custom_action_form.html', params)
    else:
        messages.error(request , 'User does NOT have change permission.')
        return redirect(f"/app/saleinvoice/")




# Define the custom action
def custom_action_with_modal_label(modeladmin, request, queryset):
    # Instead of processing form here, redirect to a custom view that handles the form
    selected = request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME)
    if not selected:
        modeladmin.message_user(request, "No items selected.")
        return
    
    # Pass selected items to the custom form view
    return render(request , 'admin/bulk_label_redirect.html' , {"selected_list":selected , 'url':'without_tpl'})
    # return redirect(f'/api_address_lable/{selected_list}/')
custom_action_with_modal_label.short_description = 'Print Address Label'




class SaleInvoiceAdmin(admin.ModelAdmin):

    list_display = ('Voucher_Number', 'INVOICE_PRINT' , 'Info' , 'Party'  , 'Status' , 'DELIVERY_RIDER' , 'Api_Sp_Type' ,  'TPL_Parcel_Status' , 'API_TRACKING_NO'  , 'branche' , 'user' , 'Invoice_Amount' , 'invoice_date' , 'invoice_due_date' , 'INVOICE_TYPE')
    list_filter = (('Party' , admin.RelatedOnlyFieldListFilter) , 'DELIVERY_RIDER' , 'destination' ,  'Status', 'Invoice_Type' , ('saleinvoiceitem__Product' , admin.RelatedOnlyFieldListFilter) , ('saleinvoiceitem__Store' , admin.RelatedOnlyFieldListFilter) , ('invoice_date' , DateRangeFilter) , ('invoice_due_date' , DateRangeFilter))
    search_fields = ('Voucher_Number' , 'Party__Account_Name' , 'Invoice_Type' , 'Api_Tracking_No' )
    list_editable = ("DELIVERY_RIDER", "Api_Sp_Type")
    autocomplete_fields = ("destination" ,)
    add_form_template = 'admin/sale_invoice.html'
    change_form_template = 'admin/sale_invoice_update.html'

    actions  = [custom_action_with_modal , custom_action_with_modal_label  , export_all_to_excel , export_to_excel , resave_entries ]


    def get_queryset(self, request):
        qs = super(SaleInvoiceAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , SaleInvoice)
        return data

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    
    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('parcle_custom_action_form/<str:selected_ids>/', self.admin_site.admin_view(custom_action_form_view), name="parcle_custom_action_form"),
           
        ]
        return custom_urls + urls
    


    def add_view(self, request, form_url='', extra_context=None):

        
        all_stores =  data_filter_user_wise(request , CompanyUnits)
        all_product = data_filter_user_wise(request , ProductMaster)
        all_vendors = data_filter_user_wise(request , OpenAccount , Account_type="Customer" , Status="Active")
        all_sale_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Sale" , Status="Active")
        all_tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Tax" , Status="Active")
        all_further_Tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Further_Tax" , Status="Active")
        all_236_Tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="236_Tax" , Status="Active")

        all_desti =  Destination.objects.filter(Status="Active")
        all_courier = CourierServiceProvider.objects.filter(Status="Active")
        all_service_list = API_SHIPMENT_TYPE
            
     
        get_invoice_type = request.GET.get("invoice_type" , '')
        if get_invoice_type == "Sale":
            invoice_number =  settings.modal_code_gen("SI" , SaleInvoice)
        elif get_invoice_type == "Sale_Return":
            invoice_number =  settings.modal_code_gen("SRI" , SaleInvoice)
        else:
            raise Http404
        

        extra_context = {
            "all_stores":all_stores,
            "all_product":all_product,
            "all_vendors":all_vendors,
            "invoice_number":invoice_number,
            "get_invoice_type":get_invoice_type,
            'all_sale_Ac':all_sale_Ac,
            'all_tax_Ac':all_tax_Ac,
            "all_courier":all_courier,
            "all_desti":all_desti,
            "all_service_list":all_service_list,
            "all_further_Tax_Ac":all_further_Tax_Ac,
            'all_236_Tax_Ac':all_236_Tax_Ac

           
        }
        return super(SaleInvoiceAdmin , self).add_view(request, form_url, extra_context)
    

    def change_view(self, request, object_id: str, form_url='' , extra_context=None):
   
        try:
            get_invoice =  data_filter_user_wise(request , SaleInvoice , id=object_id).get(id=object_id)
        except:
           raise Http404


        all_stores =  data_filter_user_wise(request , CompanyUnits )
        all_product = data_filter_user_wise(request , ProductMaster)
        all_vendors = data_filter_user_wise(request , OpenAccount , Account_type="Customer" , Status="Active")
        all_sale_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Sale" , Status="Active")
        all_tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Tax" , Status="Active")
        all_236_Tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="236_Tax" , Status="Active")

        all_desti =  Destination.objects.filter(Status="Active")
        all_courier = CourierServiceProvider.objects.filter(Status="Active")
        all_service_list = API_SHIPMENT_TYPE
        all_further_Tax_Ac = data_filter_user_wise(request , OpenAccount , Account_type="Further_Tax" , Status="Active")
        invoice_number = get_invoice.Voucher_Number
        
        
        extra_context = {
            "all_stores":all_stores,
            "all_product":all_product,
            "all_vendors":all_vendors,
            'all_tax_Ac':all_tax_Ac,
            "invoice_number":invoice_number,
            'get_invoice':get_invoice,
            'object_id':object_id,
            'all_sale_Ac':all_sale_Ac,
            "all_courier":all_courier,
            "all_desti":all_desti,
            "all_service_list":all_service_list,
            "all_further_Tax_Ac":all_further_Tax_Ac,
            'all_236_Tax_Ac':all_236_Tax_Ac
            # "get_invoice_type":get_invoice_type
           
        }

        return super(SaleInvoiceAdmin , self).change_view(request, object_id, form_url, extra_context)



custom_admin_site.register(SaleInvoice , SaleInvoiceAdmin)



class CompanyUnitsAdmin(admin.ModelAdmin):
    fields = (
        ('unit_name' , 'branche'),
        ('Unit_Address'),
    )
    list_display = ('unit_name' , 'id' , 'branche' , 'Unit_Address' , 'date')
    search_fields = ('unit_name' , 'id' , 'branche__Branche_Name' , 'Unit_Address')
    readonly_fields = ('id' ,)


    def get_queryset(self, request):
        qs = super(CompanyUnitsAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , CompanyUnits)
        return data
    

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'branche':
            data = data_filter_branch_data(request)
            kwargs['queryset'] = data

        return super(
            CompanyUnitsAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    
    
    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    

    # def save_model(self,  request, obj, form, change):
    #     if change:
    #         super(CompanyUnitsAdmin, self).save_model(request, obj, form, change)
    #     else:
    #         set_com_user =  user_branch_save(request, obj, form, change)
    #         if set_com_user == True:
    #             super(CompanyUnitsAdmin, self).save_model(request, obj, form, change)

custom_admin_site.register(CompanyUnits , CompanyUnitsAdmin)




class UnitsAdmin(admin.ModelAdmin):
    fields = (
        ('id' , 'unit_type' , 'unit_value'),
    )
    list_display = ('unit_value' , 'id' , 'branche' , 'unit_type' , 'date')
    search_fields = ('unit_value' , 'id' , 'branche__Branche_Name' , 'unit_type')
    readonly_fields = ('id' ,)


    def get_queryset(self, request):
        qs = super(UnitsAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , Units)
        return data

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    

    def save_model(self,  request, obj, form, change):
        if change:
            super(UnitsAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user =  user_branch_save(request, obj, form, change)
            if set_com_user == True:
                super(UnitsAdmin, self).save_model(request, obj, form, change)

custom_admin_site.register(Units , UnitsAdmin)



class StockTransferLineItemInline(admin.TabularInline):
    model = StockTransferLineItem
    extra = 1
    fields = (
        'product', 'product_description',
        'quantity_pri', 'UOM_pri',
        'quantity_sec', 'UOM_sec',
        'created_at',
    )
    autocomplete_fields = ("product",)
    readonly_fields = ('created_at',)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'product':
            kwargs['queryset'] = data_filter_user_wise(request, ProductMaster)
        if db_field.name == 'UOM_pri' or db_field.name == 'UOM_sec':
            kwargs['queryset'] = data_filter_user_wise(request, Units)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)



class StoreFromFilter(admin.SimpleListFilter):
    title = 'From Store'
    parameter_name = 'store_from'

    def lookups(self, request, model_admin):
        # Data-filter stores the same way the admin does
        stores = data_filter_user_wise(request, CompanyUnits)
        return [(s.id, f"{s.unit_name} | {s.id}") for s in stores]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(Store_from_id=self.value())
        return queryset


class StoreToFilter(admin.SimpleListFilter):
    title = 'To Store'
    parameter_name = 'store_to'

    def lookups(self, request, model_admin):
        stores = data_filter_user_wise(request, CompanyUnits)
        return [(s.id, f"{s.unit_name} | {s.id}") for s in stores]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(Store_to_id=self.value())
        return queryset

class StockTransferAdmin(admin.ModelAdmin):
    list_display = (
        'Voucher_Code', 'date',
        'Store_from', 'Store_to',
        'branche', 'user',
        'Total_Items', 'Total_Qty',
        'created_at', 'export_option',
    )
    list_filter = (
        StoreFromFilter,
        StoreToFilter,
        ('branche', admin.RelatedOnlyFieldListFilter),
        ('date', DateRangeFilter),
    )
    search_fields = ('Voucher_Code', 'comment', 'Store_from__unit_name', 'Store_to__unit_name')
    readonly_fields = ('Voucher_Code', 'branche', 'user')
    inlines = [StockTransferLineItemInline]
    actions = [export_all_to_excel, export_to_excel]

    def get_queryset(self, request):
        return data_filter_user_wise(request, StockTransfer)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name in ('Store_from', 'Store_to'):
            kwargs['queryset'] = data_filter_user_wise(request, CompanyUnits)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        if change:
            super().save_model(request, obj, form, change)
        else:
            set_com_user = user_branch_save(request, obj, form, change)
            if set_com_user:
                super().save_model(request, obj, form, change)

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self, request, obj)

    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self, request, obj)

    add_form_template = 'admin/stock_transfer.html'

    change_list_template = 'admin/stock_transfer_list.html'

    change_form_template = 'admin/stock_transfer_update.html'


    def add_view(self, request, form_url='', extra_context=None):
        extra_context = extra_context or {}
        extra_context.update({
            'voucher_code': modal_code_gen("ST", StockTransfer),
            'all_stores':   data_filter_user_wise(request, CompanyUnits),
        })
        return super().add_view(request, form_url, extra_context)

    def change_view(self, request, object_id, form_url='', extra_context=None):
        transfer = data_filter_user_wise(
            request, StockTransfer, id=object_id
        ).first()
        if not transfer:
            raise Http404

        extra_context = extra_context or {}
        extra_context.update({
            'transfer':    transfer,
            'line_items':  transfer.line_items.select_related(
                'product', 'UOM_pri', 'UOM_sec'
            ).all(),
            'all_stores':  data_filter_user_wise(request, CompanyUnits),
        })
        return super().change_view(
            request, object_id, form_url, extra_context
        )

    


custom_admin_site.register(StockTransfer, StockTransferAdmin)


class  StockLadgerAdmin(admin.ModelAdmin):
    list_display = ('Store', 'department' , 'item','branche','user','voucher_type','Stock_in','Stock_out','date')
    list_filter = ( ('Store' , admin.RelatedOnlyFieldListFilter), ('department' , admin.RelatedOnlyFieldListFilter), ('item'  , admin.RelatedOnlyFieldListFilter), 'branche','user','voucher_type','date')
    search_fields = ('Store__unit_name', 'department__department_name', 'item__item_name','branche__Branche_Name','user__username','voucher_type','date')

    def get_queryset(self, request):
        qs = super(StockLadgerAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , StockLadger)
        return data
    

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'Store':
            data = data_filter_user_wise(request , CompanyUnits)
            kwargs['queryset'] = data
        
        if db_field.name == 'department':
            data = data_filter_user_wise(request , Department)
            kwargs['queryset'] = data

        if db_field.name == 'item':
            data = data_filter_user_wise(request , ProductMaster)
            kwargs['queryset'] = data

        return super(
            StockLadgerAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)


    def has_add_permission(self, request):
        if request.user.is_superuser:
            return True
        return False

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        if request.user.is_superuser:
            return True
        return False

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)

custom_admin_site.register(StockLadger , StockLadgerAdmin)




class  DepartmentStockLadgerAdmin(admin.ModelAdmin):
    list_display = ('department' , 'Store',  'item','branche','user','voucher_type','Stock_in','Stock_out','date')
    list_filter = (('department' , admin.RelatedOnlyFieldListFilter), ('Store' , admin.RelatedOnlyFieldListFilter), ('item'  , admin.RelatedOnlyFieldListFilter), 'branche','user','voucher_type','date')
    search_fields = ('Store__unit_name', 'department__department_name', 'item__item_name','branche__Branche_Name','user__username','voucher_type','date')

    def get_queryset(self, request):
        qs = super(DepartmentStockLadgerAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , DepartmentStockLadger)
        return data
    

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'Store':
            data = data_filter_user_wise(request , CompanyUnits)
            kwargs['queryset'] = data
        
        if db_field.name == 'department':
            data = data_filter_user_wise(request , Department)
            kwargs['queryset'] = data

        if db_field.name == 'item':
            data = data_filter_user_wise(request , ProductMaster)
            kwargs['queryset'] = data

        return super(
            DepartmentStockLadgerAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)


    def has_add_permission(self, request):
        if request.user.is_superuser:
            return True
        return False

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        if request.user.is_superuser:
            return True
        return False

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)

custom_admin_site.register(DepartmentStockLadger , DepartmentStockLadgerAdmin)


class AdjustmentInvoiceInline(admin.ModelAdmin):
    list_display = ('voucher_number' , 'party_of_adjustment' , 'voucher_type' , 'date' , 'adjust_type' ,'Net_total' ,'Pay_Amount', 'Balance', )
    list_filter = (('party_of_adjustment' , admin.RelatedOnlyFieldListFilter) , 'voucher_type', 'adjust_type' , ("date" , DateRangeFilter))
    search_fields = ('voucher_number' , 'party_of_adjustment__Account_Name' , 'voucher_type' , 'adjust_type')


    def get_queryset(self, request):
        qs = super(AdjustmentInvoiceInline, self).get_queryset(request)
        data = data_filter_user_wise(request , AdjustmentInvoice)
        return data
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'party_voucher_for_bank':
            data = data_filter_user_wise(request , BankVoucherTransaction)
            kwargs['queryset'] = data
        
        if db_field.name == 'party_voucher_for_cash':
            data = data_filter_user_wise(request , CashVoucherTransaction)
            kwargs['queryset'] = data

        if db_field.name == 'party_of_adjustment' or db_field.name == 'income_tax_Ac' or db_field.name == 'short_payment_Ac' or db_field.name == 'excess_payment_Ac' :
            data = data_filter_user_wise(request , OpenAccount , Status="Active")
            kwargs['queryset'] = data

        return super(
            AdjustmentInvoiceInline, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

    
    def has_add_permission(self, request):
        if request.user.is_superuser:
            return True
        return False

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        if request.user.is_superuser:
            return True
        return False

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)



custom_admin_site.register(AdjustmentInvoice , AdjustmentInvoiceInline)


class AdjustmentDetailAdmin(admin.ModelAdmin):
    list_display = ('adjustment' , 'purchase_invoice' , 'sales_invoice' , 'adjustment_invoice' , 'shipment_invoice' , 'adjust_amount')
    list_filter = (('adjustment' , admin.RelatedOnlyFieldListFilter) ,)
    search_fields = ('adjustment__voucher_number' , 'adjustment__party_of_adjustment__Account_Name' , 'adjustment__voucher_type' , 'adjustment__adjust_type')


    
    def get_queryset(self, request):
        qs = super(AdjustmentDetailAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , AdjustmentDetail)
        return data
    

    def has_add_permission(self, request):
        if request.user.is_superuser:
            return True
        return False
    
    def has_change_permission(self, request, obj=None):
        if request.user.is_superuser:
            return True
        return False
    
    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)


    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    

custom_admin_site.register(AdjustmentDetail , AdjustmentDetailAdmin)



class POSSessionAdmin(admin.ModelAdmin):
    list_display = ("session_code" , "user" , "branche" , "start_date" , "end_date" , "created_at" , "Total_invoices" , "opening_cash", "TOtal_Sales" , "TOtal_Sales_return" , "Total_Closing" , 'print_Report')
    list_filter = (("start_date" , DateRangeFilter) , ("end_date" , DateRangeFilter) , ("created_at" , DateRangeFilter))
    search_fields = ("session_code",)

    def get_queryset(self, request):
        qs = super(POSSessionAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , POSSession)
        return data

    def has_add_permission(self, request):
        if request.user.is_superuser:
            return True
        return False
    
    def has_change_permission(self, request, obj=None):
        if request.user.is_superuser:
            return True
        return False
    
    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)


    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)

custom_admin_site.register(POSSession , POSSessionAdmin)

class POSInvoiceItemAdmin(admin.ModelAdmin):
    list_display = ("product"  , 'store' , 'quantity' , 'unit_price' , 'Total_Gross_Amount' , 'discount_amount' , 'Total_Val_Excl_Sale_Tax_num' , 'Total_Sale_tax_Amount_num' , 'Total_Net_total_num' , 'create_at')
    search_fields = ("product__item_name" , "product__Code")
    readonly_fields = ('user' , 'branche')

    def get_queryset(self, request):
        qs = super(POSInvoiceItemAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , POSInvoiceItem)
        return data
    
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'invoice':
            data = data_filter_user_wise(request , POSInvoice)
            kwargs['queryset'] = data

        if db_field.name == 'store':
            data = data_filter_user_wise(request , CompanyUnits)
            kwargs['queryset'] = data


        if db_field.name == 'product':
            data = data_filter_user_wise(request , ProductMaster)
            kwargs['queryset'] = data

        return super(
            POSInvoiceItemAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)


    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    # autocomplete_fields = ("product" , )

custom_admin_site.register(POSInvoiceItem , POSInvoiceItemAdmin)


class POSInvoiceItemInline(admin.TabularInline):
    fields = ('store' , 'product' , 'quantity' , 'unit_price' , 'discount_amount' , 'tax_percentage' , 'create_at')
    model = POSInvoiceItem
    autocomplete_fields = ("product" ,)
    extra = 0
    readonly_fields = ('create_at' ,)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'store':
            data = data_filter_user_wise(request , CompanyUnits)
            kwargs['queryset'] = data


        if db_field.name == 'product' :
            data = data_filter_user_wise(request , ProductMaster)
            kwargs['queryset'] = data

        return super(
            POSInvoiceItemInline, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

class POSInvoiceAdmin(admin.ModelAdmin):

    # -----------------------
    # 1. FIELDS SHOW IN FORM
    # -----------------------
    fields = (
        ("invoice_number", "invoice_type"),
        ("status", "session"),
        ("customer", "customer_name" , "customer_phone"),
        ("Pos_Sale_Ac", "Pos_Bank_Ac" , "Pos_Cash_Ac",),
        ("discount_amount", "change_given"),
        ("payment_method" , "cash_received", "bank_received"),
        ("branche", "user" , "invoice_date"),

    )
   
    # -----------------------
    # 2. LIST DISPLAY
    # -----------------------
    list_display = (
        "invoice_number",
        "invoice_type",
        "customer",
        'print_receipt',
        "sum_of_gross",
        "sum_of_total_discount",
        "sum_of_tax",
        "sum_of_net_total",
        "payment_method",
        "cash_received",
        "bank_received",
        "status",
        "invoice_date",
    )

    # -----------------------
    # 3. FILTERS (INCLUDING FK)
    # -----------------------
    list_filter = (
        "invoice_type",
        "payment_method",
        "status",
        "invoice_date",
        ("branche",admin.RelatedOnlyFieldListFilter), 
        ("customer" , admin.RelatedOnlyFieldListFilter),       # FK
        ("Pos_Sale_Ac" , admin.RelatedOnlyFieldListFilter ),
        ("Pos_Cash_Ac",  admin.RelatedOnlyFieldListFilter ),
        ("Pos_Bank_Ac",  admin.RelatedOnlyFieldListFilter ),
        ("user", admin.RelatedOnlyFieldListFilter ),         # FK
        ("session", admin.RelatedOnlyFieldListFilter ),        # FK
        ('invoice_date' , DateRangeFilter),
    )

    # -----------------------
    # 4. SEARCH FIELDS
    # -----------------------
    search_fields = (
        "invoice_number",
        "customer_name",
        "customer_phone",
        "customer__Account_Name",     # Search inside FK
        "Pos_Sale_Ac__Account_Name",
        "Pos_Cash_Ac__Account_Name",
        "Pos_Bank_Ac__Account_Name",
    )

    # -----------------------
    # 5. READ ONLY FIELDS
    # -----------------------
    readonly_fields = ("invoice_number" , "invoice_date", "branche" , "user")

    inlines = [POSInvoiceItemInline]


    def get_queryset(self, request):
        qs = super(POSInvoiceAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , POSInvoice)
        return data
    

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'session':
            data = data_filter_user_wise(request , POSSession)
            kwargs['queryset'] = data


        if db_field.name == 'customer' or db_field.name == 'Pos_Sale_Ac' or db_field.name == 'Pos_Bank_Ac' or db_field.name == 'Pos_Cash_Ac' :
            data = data_filter_user_wise(request , OpenAccount , Status="Active")
            kwargs['queryset'] = data

        return super(
            POSInvoiceAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)



    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    

custom_admin_site.register(POSInvoice , POSInvoiceAdmin)




class CourierServiceProviderAdmin(admin.ModelAdmin):
    fields = (
        ('Company_Name' , 'Domain' , 'Company_Display_Name'),
        ('Account_No' , 'Account_Password' , 'Api_password') ,
        ('Api_Key' ,  'CallBack_URL'),
        ('Origin_Code' , 'Origin_City_Name' ,'get_origin_code'),
        ('Label_Show' , 'Auto_Update_Status' , 'Auto_Update_attempt_and_Return' , 'Auto_Update_Payment' , 'Extra_Domain'),
        ('Company_bank_name' , 'Company_Bank_title'),
        ('Company_Bank_AC' , 'Company_bank_IBN_Number'), 
        ('logo','Status'),
    
    )
    list_display = ('Company_Name', 'Date' , 'Label_Show' , 'Auto_Update_Status' , 'Auto_Update_attempt_and_Return' , 'Auto_Update_Payment' , 'Status' , 'LOGO')
    list_editable = ('Status', 'Label_Show' , 'Auto_Update_Status' , 'Auto_Update_Payment' , 'Auto_Update_attempt_and_Return')
    list_filter =  ('Company_Name', 'Date' ,'Status')
    search_fields = ('Company_Name', 'Date' ,'Status' , 'Head_OFFICE')
    readonly_fields = ('get_origin_code' ,)
    actions = [export_all_to_excel , export_to_excel]

   
    

custom_admin_site.register(CourierServiceProvider , CourierServiceProviderAdmin)






class ThirdPartyTrackingAdmin(admin.ModelAdmin):
    list_display = ('parcel' , 'status' , 'status_date' , 'date')
    list_filter = (('parcel__DELIVERY_RIDER' , admin.RelatedOnlyFieldListFilter) ,'status' , ('date' , DateRangeFilter))
    search_fields = ('parcel__Voucher_Number' , 'status' , 'status_date' , 'date')
    actions = [export_all_to_excel , export_to_excel]

    

custom_admin_site.register(ThirdPartyTracking , ThirdPartyTrackingAdmin)



# =========================
# Inline for Voucher Entries
# =========================
class JournalVoucherEntryInline(admin.TabularInline):
    model = JournalVoucherEntry
    extra = 0
    fields = (
        "party",
        "comment",
        "debit",
        "credit",
        "chq_No_or_inv_No",
        "chq_date_or_inv_date",

    )
    autocomplete_fields = ["party",]
    show_change_link = True

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'voucher':
            data = data_filter_user_wise(request , JournalVoucher)
            kwargs['queryset'] = data

        if db_field.name == 'party':
            data = data_filter_user_wise(request , OpenAccount , Status="Active")
            kwargs['queryset'] = data

        return super(
            JournalVoucherEntryInline, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)


# =========================
# Journal Voucher Admin
# =========================

class JournalVoucherAdmin(admin.ModelAdmin):

    list_display = (
        "Code",
        "date",
        "branche",
        "user",
        "comment",
    )

    list_filter = (
        "date",
        ("branche" , admin.RelatedOnlyFieldListFilter ),
        ("user", admin.RelatedOnlyFieldListFilter),
    )

    search_fields = (
        "Code",
        "comment",
        "branche__name",
        "user__username",
    )

    fieldsets = (
        ("Journal Voucher Info", {
            "fields": (
                ("Code", "comment", "date"),
                
            )
        }),
    )

    readonly_fields = ('Code' ,)

    inlines = [JournalVoucherEntryInline]
    date_hierarchy = "date"
    ordering = ("-date",)


    def save_model(self,  request, obj, form, change):
        if change:
            super(JournalVoucherAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user =  user_branch_save(request, obj, form, change)
            if set_com_user == True:
                super(JournalVoucherAdmin, self).save_model(request, obj, form, change)


    def get_queryset(self, request):
        qs = super(JournalVoucherAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , JournalVoucher)
        return data
    

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)

custom_admin_site.register(JournalVoucher , JournalVoucherAdmin)
# =========================
# Journal Voucher Entry Admin
# =========================

class JournalVoucherEntryAdmin(admin.ModelAdmin):

    list_display = (
        "voucher",
        "party",
        "debit",
        "credit",
        "date",
        "branche",
        "user",
    )

    list_filter = (
        "date",
        ("branche", admin.RelatedOnlyFieldListFilter),
        ("user", admin.RelatedOnlyFieldListFilter),
    )

    search_fields = (
        "voucher__Code",
        "party__name",
        "comment",
        "chq_No_or_inv_No",
    )

    fieldsets = (
        ("Entry Details", {
            "fields": (
                "voucher",
                "party",
                "comment",
            )
        }),
        ("Amounts", {
            "fields": (
                ("debit", "credit"),
            )
        }),
        ("Cheque / Invoice Info", {
            "fields": (
                ("chq_No_or_inv_No", "chq_date_or_inv_date"),
            )
        }),
       
    )

    date_hierarchy = "date"
    ordering = ("-date",)


    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'voucher':
            data = data_filter_user_wise(request , JournalVoucher)
            kwargs['queryset'] = data

        if db_field.name == 'party':
            data = data_filter_user_wise(request , OpenAccount , Status="Active")
            kwargs['queryset'] = data

        return super(
            JournalVoucherEntryAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)



    def save_model(self,  request, obj, form, change):
        if change:
            super(JournalVoucherEntryAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user =  user_branch_save(request, obj, form, change)
            if set_com_user == True:
                super(JournalVoucherEntryAdmin, self).save_model(request, obj, form, change)


    def get_queryset(self, request):
        qs = super(JournalVoucherEntryAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , JournalVoucherEntry)
        return data

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    
custom_admin_site.register(JournalVoucherEntry , JournalVoucherEntryAdmin)




class MachineMasterAdmin(admin.ModelAdmin):
    fields = (('name' , 'Code') , 'description')
    list_display = ('name' , 'Code' , 'description' , 'created_at' , 'branche' , 'user')
    search_fields = ('name' , 'Code' , 'description')
    readonly_fields = ('Code' , 'user' , 'branche')
    actions = [export_all_to_excel , export_to_excel]

    def save_model(self,  request, obj, form, change):
        if change:
            super(MachineMasterAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user = user_branch_save(request, obj, form, change)
            if set_com_user == True:
                super(MachineMasterAdmin, self).save_model(request, obj, form, change) 


    def get_queryset(self, request):
        qs = super(MachineMasterAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , MachineMaster)
        return data
    

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)

custom_admin_site.register(MachineMaster , MachineMasterAdmin)


class InternalChallanLineItemInline(admin.TabularInline):
    model = InternalChallanLineItem
    extra = 1
    fields = ('product' , 'product_description' , 'machine_no', 'lot_no', 'quantity_1', 'UOM_1', 'quantity_2', 'UOM_2', 'created_at',)
    autocomplete_fields = ("product" ,)
    readonly_fields = ('user' , 'branche' , 'created_at')

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        
        if db_field.name == 'product':
            data = data_filter_user_wise(request , ProductMaster)
            kwargs['queryset'] = data

        if db_field.name == 'machine_no':
            data = data_filter_user_wise(request , MachineMaster)
            kwargs['queryset'] = data
        
        if db_field.name == 'UOM_1' or db_field.name == 'UOM_2':
            data = data_filter_user_wise(request , Units)
            kwargs['queryset'] = data
        
        if db_field.name == 'challan':
            data = data_filter_user_wise(request , InternalChallan)
            kwargs['queryset'] = data

        return super(
            InternalChallanLineItemInline, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self,  request, obj, form, change):
        if change:
            super(InternalChallanLineItemInline, self).save_model(request, obj, form, change)
        else:
            set_com_user = user_branch_save(request, obj, form, change)
            if set_com_user == True:
                super(InternalChallanLineItemInline, self).save_model(request, obj, form, change)

class InternalChallanAdmin(admin.ModelAdmin):
    list_display = ('Code' , 'date' , 'department' , 'Store' , 'transfer_type' , 'branche' , 'user' , 'created_at' , 'voucher_type' , 'export_option')
    list_filter = (('department' , admin.RelatedOnlyFieldListFilter) , ('Store' , admin.RelatedOnlyFieldListFilter) , 'Voucher' , 'transfer_type' , ('date' , DateRangeFilter) )
    search_fields = ('Code' , 'Refrance_No' , 'comment' ,)
    readonly_fields = ('Code' , 'branche' , 'user'  )
    actions = [export_all_to_excel , export_to_excel]
    inlines = [InternalChallanLineItemInline]


    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'department':
            data = data_filter_user_wise(request , Department)
            kwargs['queryset'] = data

        if db_field.name == 'Store':
            data = data_filter_user_wise(request , CompanyUnits)
            kwargs['queryset'] = data

        return super(
            InternalChallanAdmin, self
        ).formfield_for_foreignkey(db_field, request, **kwargs)
    

    def save_model(self,  request, obj, form, change):
        if change:
            super(InternalChallanAdmin, self).save_model(request, obj, form, change)
        else:
            set_com_user = user_branch_save(request, obj, form, change)
            if set_com_user == True:
                super(InternalChallanAdmin, self).save_model(request, obj, form, change)

    def get_queryset(self, request):
        qs = super(InternalChallanAdmin, self).get_queryset(request)
        data = data_filter_user_wise(request , InternalChallan)
        return data
    

    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)
    
    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self , request , obj)
 
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self , request , obj)
    
    add_form_template = 'admin/internal_challan.html'

    def add_view(self, request, form_url='', extra_context=None):

      
        all_stores =  data_filter_user_wise(request , CompanyUnits )
        all_departments =  data_filter_user_wise(request , Department )
        all_products =  data_filter_user_wise(request , ProductMaster )
        all_machines =  data_filter_user_wise(request , MachineMaster )
    
        get_challan_type = request.GET.get("challan_type" , '')
        if get_challan_type == "Delivery":
            challan_number =  settings.modal_code_gen("IDC" , InternalChallan)
        elif get_challan_type == "Receive":
            challan_number =  settings.modal_code_gen("IRC" , InternalChallan)
        else:
            raise Http404
        
        trans_type = TRANS_TYPE

        extra_context = {
            "all_stores":all_stores,
            "all_departments":all_departments,
            'all_products':all_products,
            'all_machines':all_machines,
            "challan_number":challan_number,
            'get_challan_type':get_challan_type,
            'trans_type':trans_type
           
        }
        return super(InternalChallanAdmin , self).add_view(request, form_url, extra_context)
    
    change_form_template = 'admin/internal_challan_update.html'

    def change_view(self, request, object_id, form_url='', extra_context=None):
        try:
            challan = data_filter_user_wise(request, InternalChallan , id=object_id).get(id=object_id)
        except InternalChallan.DoesNotExist:
            return super().change_view(request, object_id, form_url, extra_context)
        
        # Get all the data for the form
        all_stores = data_filter_user_wise(request, CompanyUnits)
        all_departments = data_filter_user_wise(request, Department)
        all_products = data_filter_user_wise(request, ProductMaster)
        all_machines = data_filter_user_wise(request, MachineMaster)
        line_items = data_filter_user_wise(request, InternalChallanLineItem).filter(challan=challan)
        trans_type = TRANS_TYPE
        
        extra_context = {
            "all_stores": all_stores,
            "all_departments": all_departments,
            'all_products': all_products,
            'all_machines': all_machines,
            "challan_number": challan.Code,
            'get_challan_type': challan.Voucher,
            'trans_type': trans_type,
            'challan': challan,
            'line_items': line_items,

        }
        
        return super(InternalChallanAdmin, self).change_view(request, object_id, form_url, extra_context)
    
custom_admin_site.register(InternalChallan , InternalChallanAdmin)

# custom_admin_site.register(InternalChallanLineItem)


try:
    com  = Company.objects.all().first()
except:
    com = None

version = "v13.0"

if com:
    custom_admin_site.site_header = com.Company_Name
    custom_admin_site.site_title = f"{com.Company_Name} | Admin"
    custom_admin_site.index_title = f"Welcome to {com.Company_Name} - {version}"
else:
    custom_admin_site.site_header = f"Unnamed"
    custom_admin_site.site_title = f"Unnamed | Admin"
    custom_admin_site.index_title = f"Welcome to Unnamed - {version}"

custom_admin_site.search_fields="search"