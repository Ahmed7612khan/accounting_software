from django.contrib import admin
from django.core.exceptions import ValidationError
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
from django.shortcuts import render , HttpResponse , redirect , get_object_or_404

from django.http import HttpResponseRedirect , JsonResponse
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
import types
custom_admin_site = MyAdminSite(name="myadmin")
def _myadmin_get_urls_with_ledger(self):
    from django.urls import path as _p
    base = [
        _p("ledger-report/",
           self.admin_view(ledger_report_view),
           name="purchase_sale_ledger"),
        _p("ledger-report/ajax/documents/",
           self.admin_view(ajax_document_options),
           name="purchase_sale_ledger_ajax_docs"),
        _p("ledger-report/export/excel/",
           self.admin_view(ledger_export_excel),
           name="purchase_sale_ledger_excel"),
        _p("ledger-report/export/pdf/",
           self.admin_view(ledger_export_pdf),
           name="purchase_sale_ledger_pdf"),
    ]
    return base + MyAdminSite.get_urls(self)

# Attach as instance attribute — no global class mutation, no monkey-patch.
custom_admin_site.get_urls = types.MethodType(_myadmin_get_urls_with_ledger, custom_admin_site)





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
    fieldsets = (
        ('Company Info', {'fields': ('Company_Name', 'email',)}),
        ('Module Access', {'fields': (
            'Purchase_module_is', 'direct_Purchase_module_is',
            'Sale_module_is', 'direct_Sale_module_is',
            'Inventory_module_is', 'Shipment_module_is',
            'Payment_module_is', 'POS_module_is', 'EpsonJob_module_is',
        )}),
        ('Purchase Workflow', {'fields': (
            ('purchase_request_is_enable',   'purchase_request_is_required'),
            ('purchase_order_is_enable',     'purchase_order_is_required'),
            ('purchase_receiving_is_enable', 'purchase_receiving_is_required'),
        )}),
        ('Sales Workflow', {'fields': (
            ('sale_order_is_enable',   'sale_order_is_required'),
            ('sale_challan_is_enable', 'sale_challan_is_required'),
        )}),
    )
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




# ============================================================
# Purchase Invoice — module helper (Step 5)
# ============================================================
def _purchase_receiving_required_for_invoice(request):
    """True if External Challan is required when is_stock=No for this company."""
    try:
        if request.user.is_authenticated:
            if request.user.is_superuser:
                emp = Employee.objects.filter(user=request.user).first()
                com = emp.branche.Branch_Company if (emp and emp.branche) else Company.objects.first()
            else:
                emp = Employee.objects.get(user=request.user)
                com = emp.branche.Branch_Company if emp.branche else None
            if com:
                # Defensive: if the module itself is disabled, it cannot be required
                if not bool(com.purchase_receiving_is_enable):
                    return False
                return bool(com.purchase_receiving_is_required)
    except Exception:
        pass
    return False


class PurchaseInvoiceAdmin(admin.ModelAdmin):

    list_display = ('Voucher_Number' , 'INVOICE_PRINT' , 'Party' , 'branche' , 'user' , 'Invoice_Amount' , 'invoice_date' , 'invoice_due_date' , 'INVOICE_TYPE' )
    list_filter = (('Party' , admin.RelatedOnlyFieldListFilter) ,  'Invoice_Type' , 'is_stock', ('purchaseinvoiceitem__Product' , admin.RelatedOnlyFieldListFilter) , ('purchaseinvoiceitem__Store' , admin.RelatedOnlyFieldListFilter) , ('invoice_date' , DateRangeFilter) , ('invoice_due_date' , DateRangeFilter))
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


    def _save_items(self, request, invoice, rows, receiving_required=False):
        PurchaseInvoiceItem.objects.filter(inovice=invoice).delete()
        for r in rows:
            try:
                if receiving_required and invoice.external_challan_id:
                    entered = float(r['qty'] or 0)
                    if entered <= 0:
                        messages.error(request, f"Qty must be > 0 for product {r['product_name']}.")
                        continue

                    challan_item = ExternalChallanItem.objects.filter(
                        challan=invoice.external_challan,
                        product_id=r['product_id'],
                    ).first()
                    challan_qty = float(challan_item.qty) if challan_item else 0

                    if entered > challan_qty + 1e-9:
                        messages.error(
                            request,
                            f"Qty for '{r['product_name']}' exceeds Challan qty. "
                            f"Challan Qty: {challan_qty}, Entered: {entered}."
                        )
                        continue

                item = PurchaseInvoiceItem(
                    user=invoice.user,
                    branche=invoice.branche,
                    inovice=invoice,
                    Store_id=r['store_id'],
                    Product_id=r['product_id'],
                    Quantity_Primary=r['qty'],
                    UOM_Primary_id=r['uom_id'],
                    Quantity_Sec=r['qty2'],
                    UOM_Sec_id=r['uom2_id'],
                    Rate=r['rate'],
                    Discount_Percentage=r['disc_perc'],
                    Discount_Amount=r['disc_amt'],
                    Sale_Tax_Percentage=r['tax_perc'],
                    further_Tax_Percentage=r.get('further_tax', 0),
                )
                item.save()
            except Exception as e:
                messages.error(request, f'Item save error: {e}')
    
    def add_view(self, request, form_url='', extra_context=None):

        all_stores = data_filter_user_wise(request, CompanyUnits)
        all_vendors = data_filter_user_wise(request, OpenAccount, Account_type="Vendor", Status="Active")
        all_purchase_Ac = data_filter_user_wise(request, OpenAccount, Account_type="Purchase", Status="Active")
        all_tax_Ac = data_filter_user_wise(request, OpenAccount, Account_type="Tax", Status="Active")
        all_further_Tax_Ac = data_filter_user_wise(request, OpenAccount, Account_type="Further_Tax", Status="Active")
        all_236_Tax_Ac = data_filter_user_wise(request, OpenAccount, Account_type="236_Tax", Status="Active")

        all_external_challans = data_filter_user_wise(request, ExternalChallan)

        get_invoice_type = request.GET.get("invoice_type", '')
        if get_invoice_type == "Purchase":
            invoice_number = settings.modal_code_gen("PI", PurchaseInvoice)
        elif get_invoice_type == "Purchase_Return":
            invoice_number = settings.modal_code_gen("PRI", PurchaseInvoice)
        else:
            raise Http404

        # ⬇️ KEY CHANGE: same template, but pass is_stock flag
        is_stock_param = request.GET.get("is_stock", "Yes")

        extra_context = {
            "all_stores": all_stores,
            'all_tax_Ac': all_tax_Ac,
            'is_add': True,
            "all_vendors": all_vendors,
            "all_purchase_Ac": all_purchase_Ac,
            "invoice_number": invoice_number,
            "get_invoice_type": get_invoice_type,
            "all_further_Tax_Ac": all_further_Tax_Ac,
            "all_236_Tax_Ac": all_236_Tax_Ac,
            "all_external_challans": all_external_challans,
            "is_stock_param": is_stock_param,       # ⬅️ NEW
            "is_normal_invoice": is_stock_param == "No",   # ⬅️ NEW
            'receiving_required': _purchase_receiving_required_for_invoice(request),
            'challan_enabled':    _purchase_receiving_module_enabled(request), 
        }

        return super(PurchaseInvoiceAdmin, self).add_view(request, form_url, extra_context)
    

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

        all_external_challans = data_filter_user_wise(request, ExternalChallan)

        invoice_number = get_invoice.Voucher_Number
        
        
        extra_context = {
            "all_stores":all_stores,
            'is_add': False,  
            # "all_product":all_product,
            'all_tax_Ac':all_tax_Ac,
            "all_vendors":all_vendors,
            "all_purchase_Ac":all_purchase_Ac,
            "invoice_number":invoice_number,
            'get_invoice':get_invoice,
            "is_stock_param": get_invoice.is_stock,
            "is_normal_invoice": get_invoice.is_stock == "No",
            'object_id':object_id,
            "all_further_Tax_Ac":all_further_Tax_Ac,
            'all_236_Tax_Ac':all_236_Tax_Ac,
            "all_external_challans": all_external_challans,
            "receiving_required": _purchase_receiving_required_for_invoice(request),
            'challan_enabled':    _purchase_receiving_module_enabled(request), 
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



# ============================================================
# Sale Invoice — module helper (Step 8)
# ============================================================
def _sale_challan_required_for_invoice(request):
    """True if Sale Challan is required when is_stock=No for this company."""
    try:
        if request.user.is_authenticated:
            if request.user.is_superuser:
                emp = Employee.objects.filter(user=request.user).first()
                com = emp.branche.Branch_Company if (emp and emp.branche) else Company.objects.first()
            else:
                emp = Employee.objects.get(user=request.user)
                com = emp.branche.Branch_Company if emp.branche else None
            if com:
                # Defensive: challan must itself be enabled to be "required"
                if not bool(com.sale_challan_is_enable):
                    return False
                return bool(com.sale_challan_is_required)
    except Exception:
        pass
    return False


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
    

    @staticmethod
    def _validate_challan_items(request, redirect_url, existing_invoice=None, challan_required=True):
        """
        When challan_required=True (is_stock=No), every row must map to a
        sale_challan_item, and qty must be ≤ remaining challan qty.
        """
        if not challan_required:
            return True, None

        sale_challan_id = (request.POST.get('sale_challan_id') or '').strip()
        ch = None
        if sale_challan_id:
            ch = data_filter_user_wise(request, SaleChallan, id=sale_challan_id).first()

        if not ch:
            messages.error(request, 'Sale Challan is required for this company.')
            return False, redirect(redirect_url)

        # Build per-challan-item remaining map
        remaining_map = {}
        for it in ch.items.all():
            already_qs = SaleInvoiceItem.objects.filter(sale_challan_item=it)
            if existing_invoice:
                already_qs = already_qs.exclude(inovice=existing_invoice)
            already = already_qs.aggregate(total=Sum('Quantity_Primary'))['total'] or 0
            remaining_map[str(it.id)] = {
                'remaining': float(it.qty or 0) - float(already),
                'name': it.product_name or (it.product.item_name if it.product else ''),
            }

        bad_rows      = []
        over_limit    = []
        missing_link  = []

        i = 0
        while True:
            product_id = request.POST.get(f'item_product_{i}')
            if product_id is None:
                break
            if product_id:
                name = request.POST.get(f'item_name_{i}') or f'Row {i + 1}'
                qty_raw = request.POST.get(f'item_qty_{i}', '0') or '0'
                try:
                    qty = float(qty_raw)
                except (ValueError, TypeError):
                    qty = 0
                scl_item_id = (request.POST.get(f'item_sale_challan_item_{i}') or '').strip()

                if qty <= 0:
                    bad_rows.append(name)
                elif not scl_item_id:
                    missing_link.append(name)
                elif scl_item_id in remaining_map:
                    rem = remaining_map[scl_item_id]['remaining']
                    if qty > rem + 1e-9:
                        over_limit.append(f"{name} — allowed: {rem:.3f}, entered: {qty:.3f}")
            i += 1

        if bad_rows:
            messages.error(request, 'Quantity must be greater than 0 for: ' + ', '.join(bad_rows))
            return False, redirect(redirect_url)

        if missing_link:
            messages.error(
                request,
                'Challan line is required for: ' + ', '.join(missing_link)
                + '. Please load items from a Sale Challan.'
            )
            return False, redirect(redirect_url)

        if over_limit:
            messages.error(
                request,
                'Quantity exceeds Sale Challan remaining balance for: '
                + '; '.join(over_limit)
                + '. Please reduce the quantity.'
            )
            return False, redirect(redirect_url)

        return True, None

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

        all_sale_orders = data_filter_user_wise(request, SaleOrder)
        first_store = data_filter_user_wise(request, CompanyUnits).first()

        all_sale_challans = data_filter_user_wise(request, SaleChallan)
            
     
        get_invoice_type = request.GET.get("invoice_type" , '')
        if get_invoice_type == "Sale":
            invoice_number =  settings.modal_code_gen("SI" , SaleInvoice)
        elif get_invoice_type == "Sale_Return":
            invoice_number =  settings.modal_code_gen("SRI" , SaleInvoice)
        else:
            raise Http404
        
        is_stock_param = request.GET.get("is_stock", "Yes")
        challan_required_val = _sale_challan_required_for_invoice(request)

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
            'all_236_Tax_Ac':all_236_Tax_Ac,
            "is_stock_param": is_stock_param,                 # ⬅️ NEW
            "is_normal_invoice": is_stock_param == "No",
            "all_sale_orders": all_sale_orders,             # ⬅️ NEW
            "first_store_id": first_store.id if first_store else "", 
            'all_sale_challans': all_sale_challans,
            "challan_required": challan_required_val,
            "manual_mode": (is_stock_param == "Yes") or (not challan_required_val),

        }
        return super(SaleInvoiceAdmin , self).add_view(request, form_url, extra_context)
    

    def change_view(self, request, object_id, form_url='', extra_context=None):
        try:
            get_invoice = data_filter_user_wise(request, SaleInvoice, id=object_id).get(id=object_id)
        except:
            raise Http404

        all_stores = data_filter_user_wise(request, CompanyUnits)
        all_product = data_filter_user_wise(request, ProductMaster)
        all_vendors = data_filter_user_wise(request, OpenAccount, Account_type="Customer", Status="Active")
        all_sale_Ac = data_filter_user_wise(request, OpenAccount, Account_type="Sale", Status="Active")
        all_tax_Ac = data_filter_user_wise(request, OpenAccount, Account_type="Tax", Status="Active")
        all_236_Tax_Ac = data_filter_user_wise(request, OpenAccount, Account_type="236_Tax", Status="Active")
        all_desti = Destination.objects.filter(Status="Active")
        all_courier = CourierServiceProvider.objects.filter(Status="Active")
        all_service_list = API_SHIPMENT_TYPE
        all_further_Tax_Ac = data_filter_user_wise(request, OpenAccount, Account_type="Further_Tax", Status="Active")
        invoice_number = get_invoice.Voucher_Number
        all_sale_orders = data_filter_user_wise(request, SaleOrder)
        first_store = data_filter_user_wise(request, CompanyUnits).first()
        challan_required_val = _sale_challan_required_for_invoice(request)

        extra_context = {
            "all_stores": all_stores,
            "all_product": all_product,
            "all_vendors": all_vendors,
            'all_tax_Ac': all_tax_Ac,
            "invoice_number": invoice_number,
            'get_invoice': get_invoice,
            'object_id': object_id,
            'all_sale_Ac': all_sale_Ac,
            "all_courier": all_courier,
            "all_desti": all_desti,
            "all_service_list": all_service_list,
            "all_further_Tax_Ac": all_further_Tax_Ac,
            'all_236_Tax_Ac': all_236_Tax_Ac,
            "is_stock_param": get_invoice.is_stock,           
            "is_normal_invoice": get_invoice.is_stock == "No",
            "all_sale_orders": all_sale_orders,            
            "first_store_id": first_store.id if first_store else "",
            'all_sale_challans': data_filter_user_wise(request, SaleChallan),
            "challan_required": _sale_challan_required_for_invoice(request),
            "manual_mode": (get_invoice.is_stock == "Yes") or (not challan_required_val),
        }
        return super(SaleInvoiceAdmin, self).change_view(request, object_id, form_url, extra_context)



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







# ===================== AHMEN CODE START ===========================





# ============================================================
# EPSON JOB ADMIN  —  fully custom views, manual HTML inputs
# ============================================================

from django.forms.models import inlineformset_factory
from django.template.loader import render_to_string
from django import forms

class JobNoInputFilter(admin.SimpleListFilter):
    title = 'Filter By Job No'
    parameter_name = 'JobNo'
    template = 'admin/input_filter.html'

    def lookups(self, request, model_admin):
        return [('', '')]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(JobNo__icontains=self.value())
        return queryset


def _epson_module_enabled(request):
    if request.user.is_authenticated and request.user.is_superuser:
        return True
    try:
        if request.user.is_authenticated:
            emp = Employee.objects.get(user=request.user)
            if emp.branche and emp.branche.Branch_Company:
                return bool(emp.branche.Branch_Company.EpsonJob_module_is)
        else:
            return False
    except Employee.DoesNotExist:
        pass
    return False


def _get_company_context(request):
    com = None
    try:
        emp = Employee.objects.get(user=request.user)
        com = emp.branche.Branch_Company if emp.branche else None
    except Employee.DoesNotExist:
        com = None
    if com is None:
        com = Company.objects.first()
    return {
        'company_name': com.Company_Name if com else 'Company',
        'company_logo': com.logo.url if (com and com.logo) else '/media/app/image/no_image.jpg',
        'company_color': com.Color if com else '#f0a800',
        'company_text_color': com.Text_Color if com else '#000000',
        'company_address': com.address if com else '',
        'company_email': com.email if com else '',
        'company_phone': com.contact_phone if com else '',
        'admin_url': ADMIN_URL,
    }


from django.forms.models import inlineformset_factory
from django.contrib.admin import widgets


# ---- Inline formsets ----
EpsonJobHistoryFormSet = inlineformset_factory(
    EpsonJob,
    EpsonJobHistory,
    fields=(
        'working_descriptions',
        'attachment',
        'vendor_sent_date',
        'vendor_received_date',
        'customer_sent_date',
        'customer_received_date',
        'date_of_line_history',
    ),
    widgets={
        'vendor_sent_date': forms.DateInput(
            attrs={'type': 'date'}
        ),
        'vendor_received_date': forms.DateInput(
            attrs={'type': 'date'}
        ),
        'customer_sent_date': forms.DateInput(
            attrs={'type': 'date'}
        ),
        'customer_received_date': forms.DateInput(
            attrs={'type': 'date'}
        ),
        'date_of_line_history': forms.DateInput(
            attrs={'type': 'date'}
        ),
    },
    extra=0,
    can_delete=True,
)

EpsonJobLayerFormSet = inlineformset_factory(
    EpsonJob,
    EpsonJobLayer,
    fields=('layer' ,'text', 'date'),
    widgets={
        'date': forms.DateInput(
            attrs={'type': 'date'}
        ),
    },
    extra=0,
    can_delete=True,
)

class EpsonJobAdmin(admin.ModelAdmin):
    list_display = (
        'JobNo', 'job_name', 'customer', 'vendor', 'branche', 'user',
        'status', 'date', 'print_pdf',
    )
    list_filter = (
        JobNoInputFilter,
        ('customer', admin.RelatedOnlyFieldListFilter),
        ('branche', admin.RelatedOnlyFieldListFilter),
        ('user', admin.RelatedOnlyFieldListFilter),
        'status',
        ('date', DateRangeFilter),
    )
    search_fields = ('JobNo', 'job_name', 'customer__Account_Name', 'vendor', 'Comments')
    actions = [export_all_to_excel, export_to_excel]

    def get_queryset(self, request):
        return data_filter_user_wise(request, EpsonJob)

    def has_module_permission(self, request):
        return _epson_module_enabled(request) and request.user.has_perm('app.view_epsonjob')

    def has_view_permission(self, request, obj=None):
        if not _epson_module_enabled(request): return False
        if not request.user.has_perm('app.view_epsonjob'): return False
        return user_wise_has_obj_permission(self, request, obj)

    def has_add_permission(self, request):
        return _epson_module_enabled(request) and request.user.has_perm('app.add_epsonjob')

    def has_change_permission(self, request, obj=None):
        if not _epson_module_enabled(request): return False
        if not request.user.has_perm('app.change_epsonjob'): return False
        return user_wise_has_obj_permission(self, request, obj)

    def has_delete_permission(self, request, obj=None):
        if not _epson_module_enabled(request): return False
        if not request.user.has_perm('app.delete_epsonjob'): return False
        return user_wise_has_delete_permission(self, request, obj)

    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self, request, obj)

    # ==================================================================
    # ADD VIEW
    # ==================================================================
    def add_view(self, request, form_url='', extra_context=None):
        if not _epson_module_enabled(request):
            messages.error(request, 'Epson Job module is disabled for this company.')
            return redirect(f'/{ADMIN_URL}/')

        if not self.has_add_permission(request):
            messages.error(request, 'You do not have permission to add Epson Jobs.')
            return redirect(f'/app/epsonjob/')

        FormClass = self.get_form(request)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES)
            formset = EpsonJobHistoryFormSet(request.POST, request.FILES, prefix='history')
            layer_formset = EpsonJobLayerFormSet(request.POST, request.FILES, prefix='layers')

            if form.is_valid() and formset.is_valid() and layer_formset.is_valid():
                job = form.save(commit=False)
                if user_branch_save(request, job, form, False):
                    job.save()
                    formset.instance = job
                    formset.save()
                    layer_formset.instance = job
                    layer_formset.save()
                    
                    messages.success(request, f'Epson Job {job.JobNo} created.')

                    if '_addanother' in request.POST:
                        return redirect(f'/app/epsonjob/add/')
                    if '_save_print' in request.POST:
                        return redirect(f'/api/epson_job_print/{job.id}/')
                    if '_continue' in request.POST:
                        return redirect(f'/app/epsonjob/{job.id}/change/')
                    return redirect(f'/app/epsonjob/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass()
            formset = EpsonJobHistoryFormSet(prefix='history')
            layer_formset = EpsonJobLayerFormSet(prefix='layers')

        context = {
            **_get_company_context(request),
            'form': form,
            'formset': formset,
            'layer_formset': layer_formset,
            'title': 'Add Epson Job',
            'is_add': True,
            'job': None,
            'next_job_no': modal_code_gen('TT', EpsonJob),
            'all_customers': data_filter_user_wise(request, OpenAccount, Status="Active"),
            'all_layers': Layer.objects.all().order_by('name'), 
            'cancel_url': f'/app/epsonjob/',
            'save_url': request.path,
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/epson_job.html', context)

    # ==================================================================
    # CHANGE VIEW
    # ==================================================================
    def change_view(self, request, object_id, form_url='', extra_context=None):
        if not _epson_module_enabled(request):
            messages.error(request, 'Epson Job module is disabled for this company.')
            return redirect(f'/{ADMIN_URL}/')

        job = data_filter_user_wise(request, EpsonJob, id=object_id).first()
        if not job:
            raise Http404

        if not self.has_change_permission(request, job):
            messages.error(request, 'You do not have permission to change this Epson Job.')
            return redirect(f'/app/epsonjob/')

        FormClass = self.get_form(request, job)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES, instance=job)
            formset = EpsonJobHistoryFormSet(request.POST, request.FILES, instance=job, prefix='history')
            layer_formset = EpsonJobLayerFormSet(request.POST, request.FILES, instance=job, prefix='layers')

            if form.is_valid() and formset.is_valid() and layer_formset.is_valid():
                form.save()
                formset.save()
                layer_formset.save()
                
                messages.success(request, f'Epson Job {job.JobNo} updated.')

                if '_addanother' in request.POST:
                    return redirect(f'/app/epsonjob/add/')
                if '_save_print' in request.POST:
                    return redirect(f'/api/epson_job_print/{job.id}/')
                if '_continue' in request.POST:
                    return redirect(f'/app/epsonjob/{job.id}/change/')
                return redirect(f'/app/epsonjob/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass(instance=job)
            formset = EpsonJobHistoryFormSet(instance=job, prefix='history')
            layer_formset = EpsonJobLayerFormSet(instance=job, prefix='layers')

        context = {
            **_get_company_context(request),
            'form': form,
            'formset': formset,
            'layer_formset': layer_formset,
            'title': f'Epson Job — {job.JobNo}',
            'is_add': False,
            'job': job,
            'all_customers': data_filter_user_wise(request, OpenAccount, Status="Active"),
            'all_layers': Layer.objects.all().order_by('name'), 
            'cancel_url': f'/app/epsonjob/',
            'save_url': request.path,
            'print_url': f'/api/epson_job_print/{job.id}/',
            'delete_url': f'/app/epsonjob/{job.id}/delete/',
            'can_delete': self.has_delete_permission(request, job),
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/epson_job_update.html', context)


custom_admin_site.register(EpsonJob, EpsonJobAdmin)
custom_admin_site.register(EpsonJobHistory)
custom_admin_site.register(EpsonJobLayer)



# ============================================================
# CYLINDER ADMIN
# ============================================================

class CylinderCodeInputFilter(admin.SimpleListFilter):
    title = 'Filter By Cylinder Code'
    parameter_name = 'cylinder_code'
    template = 'admin/input_filter.html'

    def lookups(self, request, model_admin):
        return [('', '')]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(cylinder_code__icontains=self.value())
        return queryset


class CylinderAdmin(admin.ModelAdmin):
    list_display = (
        'cylinder_code', 'epson_job', 'design_product', 'cylinder_no',
        'customer_name', 'print_media', 'quantity_color', 'quantity_pieces',
        'date', 'print_pdf',
    )
    list_filter = (
        CylinderCodeInputFilter,
        ('epson_job', admin.RelatedOnlyFieldListFilter),
        ('branche', admin.RelatedOnlyFieldListFilter),
        ('user', admin.RelatedOnlyFieldListFilter),
        ('date', DateRangeFilter),
    )
    search_fields = (
        'cylinder_code', 'design_product', 'cylinder_no',
        'customer_name', 'epson_job__JobNo',
    )
    readonly_fields = ('cylinder_code', 'user', 'branche', 'created_at')
    actions = [export_all_to_excel, export_to_excel]

    def get_queryset(self, request):
        return data_filter_user_wise(request, Cylinder)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'epson_job':
            kwargs['queryset'] = data_filter_user_wise(request, EpsonJob)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    # ------------------------------------------------------------------
    # Permissions
    # ------------------------------------------------------------------
    def has_module_permission(self, request):
        if not _epson_module_enabled(request): return False
        return request.user.has_perm('app.view_cylinder')

    def has_view_permission(self, request, obj=None):
        if not _epson_module_enabled(request): return False
        if not request.user.has_perm('app.view_cylinder'): return False
        return user_wise_has_obj_permission(self, request, obj)

    def has_add_permission(self, request):
        if not _epson_module_enabled(request): return False
        return request.user.has_perm('app.add_cylinder')

    def has_change_permission(self, request, obj=None):
        if not _epson_module_enabled(request): return False
        if not request.user.has_perm('app.change_cylinder'): return False
        return user_wise_has_obj_permission(self, request, obj)

    def has_delete_permission(self, request, obj=None):
        if not _epson_module_enabled(request): return False
        if not request.user.has_perm('app.delete_cylinder'): return False
        return user_wise_has_delete_permission(self, request, obj)

    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self, request, obj)

    # ==================================================================
    # Helper — parse grid from POST
    # ==================================================================
    @staticmethod
    def _extract_grid(request):
        return {
            'color':    [request.POST.get(f'grid_color_{i}', '')    for i in range(10)],
            'quantity': [request.POST.get(f'grid_quantity_{i}', '') for i in range(10)],
            'common':   [request.POST.get(f'grid_common_{i}', '')   for i in range(10)],
        }

    # ==================================================================
    # ADD VIEW
    # ==================================================================
    def add_view(self, request, form_url='', extra_context=None):
        if not _epson_module_enabled(request):
            messages.error(request, 'Cylinder module is disabled for this company.')
            return redirect(f'/{ADMIN_URL}/')

        if not self.has_add_permission(request):
            messages.error(request, 'You do not have permission to add Cylinders.')
            return redirect(f'/app/cylinder/')

        FormClass = self.get_form(request)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES)
            if form.is_valid():
                obj = form.save(commit=False)
                obj.grid_data = self._extract_grid(request)

                if user_branch_save(request, obj, form, False):
                    obj.save()
                    messages.success(request, f'Cylinder {obj.cylinder_code} created.')

                    if '_addanother' in request.POST:
                        return redirect(f'/app/cylinder/add/')
                    if '_save_print' in request.POST:
                        return redirect(f'/api/cylinder_print/{obj.id}/?print=1')
                    if '_continue' in request.POST:
                        return redirect(f'/app/cylinder/{obj.id}/change/')
                    return redirect(f'/app/cylinder/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass()

        context = {
            **_get_company_context(request),
            'form': form,
            'title': 'Add Cylinder',
            'is_add': True,
            'cyl': None,
            'next_code': modal_code_gen('CYL', Cylinder),
            'all_epson_jobs': data_filter_user_wise(request, EpsonJob),
            'cancel_url': f'/app/cylinder/',
            'save_url': request.path,
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/cylinder.html', context)

    # ==================================================================
    # CHANGE VIEW
    # ==================================================================
    def change_view(self, request, object_id, form_url='', extra_context=None):
        if not _epson_module_enabled(request):
            messages.error(request, 'Cylinder module is disabled for this company.')
            return redirect(f'/{ADMIN_URL}/')

        cyl = data_filter_user_wise(request, Cylinder, id=object_id).first()
        if not cyl:
            raise Http404

        if not self.has_change_permission(request, cyl):
            messages.error(request, 'You do not have permission to change this Cylinder.')
            return redirect(f'/app/cylinder/')

        FormClass = self.get_form(request, cyl)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES, instance=cyl)
            if form.is_valid():
                obj = form.save(commit=False)
                obj.grid_data = self._extract_grid(request)
                obj.save()

                messages.success(request, f'Cylinder {obj.cylinder_code} updated.')

                if '_addanother' in request.POST:
                    return redirect(f'/app/cylinder/add/')
                if '_save_print' in request.POST:
                    return redirect(f'/api/cylinder_print/{obj.id}/?print=1')
                if '_continue' in request.POST:
                    return redirect(f'/app/cylinder/{obj.id}/change/')
                return redirect(f'/app/cylinder/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass(instance=cyl)

        context = {
            **_get_company_context(request),
            'form': form,
            'title': f'Cylinder — {cyl.cylinder_code}',
            'is_add': False,
            'cyl': cyl,
            'all_epson_jobs': data_filter_user_wise(request, EpsonJob),
            'cancel_url': f'/app/cylinder/',
            'save_url': request.path,
            'print_url': f'/api/cylinder_print/{cyl.id}/',
            'delete_url': f'/app/cylinder/{cyl.id}/delete/',
            'can_delete': self.has_delete_permission(request, cyl),
            'grid_color_cells':    cyl.grid_color_cells(),
            'grid_quantity_cells': cyl.grid_quantity_cells(),
            'grid_common_cells':   cyl.grid_common_cells(),
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/cylinder_update.html', context)


custom_admin_site.register(Cylinder, CylinderAdmin)




# ============================================================
# PURCHASE REQUEST ADMIN
# ============================================================

# ============================================================
# Purchase Request — module-enabled helper (Step 2)
# ============================================================
def _purchase_request_module_enabled(request):
    if request.user.is_authenticated and request.user.is_superuser:
        return True
    try:
        if request.user.is_authenticated:
            emp = Employee.objects.get(user=request.user)
            if emp.branche and emp.branche.Branch_Company:
                return bool(emp.branche.Branch_Company.purchase_request_is_enable)
        else:
            return False
    except Employee.DoesNotExist:
        pass
    return False


class PRCodeInputFilter(admin.SimpleListFilter):
    title = 'Filter By Request #'
    parameter_name = 'request_id'
    template = 'admin/input_filter.html'

    def lookups(self, request, model_admin):
        return [('', '')]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(request_id__icontains=self.value())
        return queryset


def _build_products_with_uom(request):
    """ProductMaster ko dict list mein convert — UOM id + label ke saath."""
    products = data_filter_user_wise(request, ProductMaster).select_related(
        'pri_uom', 'sec_uom'
    )
    result = []
    for p in products:
        result.append({
            'id': p.id,
            'code': p.Code or '',
            'name': p.item_name or '',
            'discount':   float(p.discount   or 0),
            'sales_tax':  float(p.sales_tax  or 0),
            'pri_uom_id': p.pri_uom_id,
            'pri_uom_label': p.pri_uom.unit_value if p.pri_uom else '',
            'sec_uom_id': p.sec_uom_id,
            'sec_uom_label': p.sec_uom.unit_value if p.sec_uom else '',
        })
    return result


class PurchaseRequestAdmin(admin.ModelAdmin):
    list_display = (
        'request_id', 'department', 'requested_supplier',
        'req_type', 'trans_type', 'purchase_type', 'BALANCE',
        'date', 'status', 'user', 'branche', 'print_pdf',
    )
    list_filter = (
        PRCodeInputFilter,
        'req_type', 'trans_type', 'purchase_type', 'status',
        ('department', admin.RelatedOnlyFieldListFilter),
        ('requested_supplier', admin.RelatedOnlyFieldListFilter),
        ('branche', admin.RelatedOnlyFieldListFilter),
        ('user', admin.RelatedOnlyFieldListFilter),
        ('date', DateRangeFilter),
    )
    search_fields = ('request_id', 'reference', 'basis_of_purchase',
                     'remarks', 'requested_supplier__Account_Name')
    readonly_fields = ('request_id', 'user', 'branche', 'created_at')
    actions = [export_all_to_excel, export_to_excel]

    # ------------------------------------------------------------------
    def get_queryset(self, request):
        return data_filter_user_wise(request, PurchaseRequest)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'department':
            kwargs['queryset'] = data_filter_user_wise(request, Department)
        elif db_field.name == 'requested_supplier':
            kwargs['queryset'] = data_filter_user_wise(
                request, OpenAccount, Account_type='Vendor', Status='Active'
            )
        elif db_field.name == 'unit':
            kwargs['queryset'] = data_filter_user_wise(request, CompanyUnits)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    # ------------------------------------------------------------------
    # Permissions
    # ------------------------------------------------------------------
    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self, request, obj)

    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self, request, obj)

    # ------------------------------------------------------------------
    # Module-enabled guards (Step 2)
    # ------------------------------------------------------------------
    def has_module_permission(self, request):
        return _purchase_request_module_enabled(request) and request.user.has_perm('app.view_purchaserequest')

    def has_add_permission(self, request):
        return (
            _purchase_request_module_enabled(request)
            and request.user.has_perm('app.add_purchaserequest')
        )


    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                '<int:pk>/items-json/',
                self.admin_site.admin_view(self.items_json_view),
                name='purchase_request_items_json',
            ),
        ]
        return custom + urls

    def items_json_view(self, request, pk):
        pr = get_object_or_404(
            data_filter_user_wise(request, PurchaseRequest),
            id=pk
        )
        items = []
        total_qty = 0
        total_qty2 = 0
        for it in pr.items.select_related('product', 'uom', 'uom2').all():
            qty  = float(it.qty or 0)
            qty2 = float(it.qty2 or 0)
            total_qty  += qty
            total_qty2 += qty2
            items.append({
                'product':      it.product.item_name if it.product else '—',
                'product_code': it.product_code or (it.product.Code if it.product else ''),
                'description':  it.product_description or '',
                'qty':          f"{qty:.3f}",
                'uom':          it.uom.unit_value if it.uom else '',
                'qty2':         f"{qty2:.3f}" if qty2 else '',
                'uom2':         it.uom2.unit_value if it.uom2 else '',
                'balance':      {'qty1': float(it.balance_qty()['qty1']), 'qty2': float(it.balance_qty()['qty2'])},
            })
        return JsonResponse({
            'request_id': pr.request_id,
            'items':      items,
            'total_qty':  f"{total_qty:.3f}",
            'total_qty2': f"{total_qty2:.3f}" if total_qty2 else '',
        })

    # ==================================================================
    # Helpers
    # ==================================================================
    @staticmethod
    def _extract_items(request):
        """Read inline rows from POST."""
        rows = []
        i = 0
        while True:
            product_id = request.POST.get(f'item_product_{i}')
            if product_id is None:
                break
            # Skip completely blank rows
            if product_id:
                rows.append({
                    'product_id':    product_id,
                    'product_code':  request.POST.get(f'item_code_{i}', ''),
                    'qty':           request.POST.get(f'item_qty_{i}', '') or 0,
                    'uom_id':        request.POST.get(f'item_uom_{i}', '') or None,
                    'qty2':          request.POST.get(f'item_qty2_{i}', '') or 0,
                    'uom2_id':       request.POST.get(f'item_uom2_{i}', '') or None,
                    'description':   request.POST.get(f'item_desc_{i}', ''),
                })
            i += 1
        return rows

    def _save_items(self, request, pr, rows):
        """Replace all items for this PR with the submitted rows."""
        # Delete old items (simple strategy — replace-all)
        PurchaseRequestItem.objects.filter(request=pr).delete()

        for r in rows:
            try:
                item = PurchaseRequestItem(
                    user=pr.user,
                    branche=pr.branche,
                    request=pr,
                    product_id=r['product_id'],
                    product_code=r['product_code'],
                    qty=r['qty'],
                    uom_id=r['uom_id'],
                    qty2=r['qty2'],
                    uom2_id=r['uom2_id'],
                    product_description=r['description'],
                )
                item.save()
            except Exception as e:
                messages.error(request, f'Item save error: {e}')

    # ==================================================================
    # ADD VIEW
    # ==================================================================
    def add_view(self, request, form_url='', extra_context=None):
        FormClass = self.get_form(request)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES)
            if form.is_valid():
                obj = form.save(commit=False)
                if user_branch_save(request, obj, form, False):
                    try:
                        obj.save()
                        self._save_items(request, obj, self._extract_items(request))
                        messages.success(request, f'Purchase Request {obj.request_id} created.')

                        if '_addanother' in request.POST:
                            return redirect(f'/app/purchaserequest/add/')
                        if '_save_print' in request.POST:
                            return redirect(f'/api/purchase_request_print/{obj.id}/?print=1')
                        if '_continue' in request.POST:
                            return redirect(f'/app/purchaserequest/{obj.id}/change/')
                        return redirect(f'/app/purchaserequest/')
                    except Exception as e:
                        messages.error(request, f'Database Error: {e}. Please try saving again.')
                    except Exception as e:
                        messages.error(request, f'Error: {e}')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass()

        # ✅ SAFE NEXT CODE GENERATION (Loop to ensure 100% unique)
        base_code = modal_code_gen('PR', PurchaseRequest)
        next_code = base_code
        counter = 1
        while PurchaseRequest.objects.filter(request_id=next_code).exists():
            next_code = f"{base_code}-{counter}"
            counter += 1

        context = {
            **_get_company_context(request),
            'form': form,
            'title': 'New Purchase Requisition',
            'is_add': True,
            'pr': None,
            'next_code': next_code,   # 👈 Safe unique code passed here
            'all_departments': data_filter_user_wise(request, Department),
            'all_vendors': data_filter_user_wise(request, OpenAccount,
                                                 Account_type='Vendor',
                                                 Status='Active'),
            'all_units': data_filter_user_wise(request, CompanyUnits),
            'all_products': _build_products_with_uom(request),
            'req_type_choices':    PURCHASE_REQUEST_TYPE,
            'trans_type_choices':  PURCHASE_TRANS_TYPE,
            'purchase_type_choices': PURCHASE_OPEN_TYPE,
            'cancel_url': f'/app/purchaserequest/',
            'save_url': request.path,
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/purchase_request.html', context)
    
    # ==================================================================
    # CHANGE VIEW
    # ==================================================================
    def change_view(self, request, object_id, form_url='', extra_context=None):
        pr = data_filter_user_wise(request, PurchaseRequest, id=object_id).first()
        if not pr:
            raise Http404

        if not self.has_change_permission(request, pr):
            messages.error(request, 'You do not have permission to change this Purchase Request.')
            return redirect(f'/app/purchaserequest/')

        FormClass = self.get_form(request, pr)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES, instance=pr)
            if form.is_valid():
                form.save()
                self._save_items(request, pr, self._extract_items(request))
                messages.success(request, f'Purchase Request {pr.request_id} updated.')

                if '_addanother' in request.POST:
                    return redirect(f'/app/purchaserequest/add/')
                if '_save_print' in request.POST:
                    return redirect(f'/api/purchase_request_print/{pr.id}/?print=1')
                if '_continue' in request.POST:
                    return redirect(f'/app/purchaserequest/{pr.id}/change/')
                return redirect(f'/app/purchaserequest/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass(instance=pr)

        context = {
            **_get_company_context(request),
            'form': form,
            'title': f'Purchase Requisition — {pr.request_id}',
            'is_add': False,
            'pr': pr,
            'items': pr.items.select_related('product', 'uom', 'uom2').all(),
            'all_departments': data_filter_user_wise(request, Department),
            'all_vendors': data_filter_user_wise(request, OpenAccount,
                                                 Account_type='Vendor',
                                                 Status='Active'),
            'all_units': data_filter_user_wise(request, CompanyUnits),
            'all_products': _build_products_with_uom(request),
            'req_type_choices':    PURCHASE_REQUEST_TYPE,
            'trans_type_choices':  PURCHASE_TRANS_TYPE,
            'purchase_type_choices': PURCHASE_OPEN_TYPE,
            'cancel_url': f'/app/purchaserequest/',
            'save_url': request.path,
            'print_url': f'/api/purchase_request_print/{pr.id}/',
            'delete_url': f'/app/purchaserequest/{pr.id}/delete/',
            'can_delete': self.has_delete_permission(request, pr),
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/purchase_request_update.html', context)


custom_admin_site.register(PurchaseRequest, PurchaseRequestAdmin)
custom_admin_site.register(PurchaseRequestItem)





# ============================================================
# PURCHASE ORDER ADMIN
# ============================================================

class POCodeInputFilter(admin.SimpleListFilter):
    title = 'Filter By PO #'
    parameter_name = 'po_no'
    template = 'admin/input_filter.html'

    def lookups(self, request, model_admin):
        return [('', '')]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(po_no__icontains=self.value())
        return queryset




class ChallanStatusFilter(admin.SimpleListFilter):
    title = 'Challan Status'
    parameter_name = 'challan_status'

    def lookups(self, request, model_admin):
        return (
            ('Open', 'Open'),
            ('Partial', 'Partial'),
            ('Closed', 'Closed'),
        )

    def queryset(self, request, queryset):
        if self.value() == 'Open':
            # POs with 0 challan qty
            return queryset.filter(externalchallanitem__isnull=True)
        elif self.value() == 'Partial':
            # POs with some qty, but < 95% (needs complex filtering)
            # Easiest is to filter in Python, but for small DBs it works.
            ids = [po.id for po in queryset if po.challan_status() == 'Partial']
            return queryset.filter(id__in=ids)
        elif self.value() == 'Closed':
            # POs with >= 95% qty
            ids = [po.id for po in queryset if po.challan_status() == 'Closed']
            return queryset.filter(id__in=ids)
        return queryset





# ============================================================
# Purchase Order — module-enabled helper (Step 3)
# ============================================================
def _purchase_order_module_enabled(request):
    if request.user.is_authenticated and request.user.is_superuser:
        return True
    try:
        if request.user.is_authenticated:
            emp = Employee.objects.get(user=request.user)
            if emp.branche and emp.branche.Branch_Company:
                return bool(emp.branche.Branch_Company.purchase_order_is_enable)
        else:
            return False
    except Employee.DoesNotExist:
        pass
    return False


def _purchase_request_required_for_po(request):
    """True if current user's company requires a PR to create a PO."""
    try:
        if request.user.is_authenticated:
            if request.user.is_superuser:
                # superuser respects the company they're acting under — fall
                # back to first company when unaffiliated
                emp = Employee.objects.filter(user=request.user).first()
                com = emp.branche.Branch_Company if (emp and emp.branche) else Company.objects.first()
            else:
                emp = Employee.objects.get(user=request.user)
                com = emp.branche.Branch_Company if emp.branche else None
            if com:
                return bool(com.purchase_request_is_required)
    except Exception:
        pass
    return False


class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = (
        'po_no', 'party_account', 'party_ref',
        'order_type', 'purchase_request',
        'date', 'close_date', 'status',
        'challan_status',
        'user', 'branche', 'print_pdf',
    )
    list_filter = (
        POCodeInputFilter,
        'order_type', 'status',
        ChallanStatusFilter,
        ('party_account', admin.RelatedOnlyFieldListFilter),
        ('purchase_request', admin.RelatedOnlyFieldListFilter),
        ('branche', admin.RelatedOnlyFieldListFilter),
        ('user', admin.RelatedOnlyFieldListFilter),
        ('date', DateRangeFilter),
        ('close_date', DateRangeFilter),
    )
    search_fields = ('po_no', 'party_ref', 'comments',
                     'party_account__Account_Name',
                     'purchase_request__request_id')
    readonly_fields = ('po_no', 'user', 'branche', 'created_at')
    actions = [export_all_to_excel, export_to_excel]

    # ------------------------------------------------------------------
    def get_queryset(self, request):
        return data_filter_user_wise(request, PurchaseOrder)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'party_account':
            kwargs['queryset'] = data_filter_user_wise(
                request, OpenAccount, Account_type='Vendor', Status='Active'
            )
        elif db_field.name == 'purchase_request':
            kwargs['queryset'] = data_filter_user_wise(request, PurchaseRequest)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    # ------------------------------------------------------------------
    # Permissions
    # ------------------------------------------------------------------
    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self, request, obj)

    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self, request, obj)

    # ------------------------------------------------------------------
    # Module-enabled guards (Step 3)
    # ------------------------------------------------------------------
    def has_module_permission(self, request):
        return _purchase_order_module_enabled(request) and request.user.has_perm('app.view_purchaseorder')

    def has_view_permission(self, request, obj=None):
        if not _purchase_order_module_enabled(request):
            return False
        if not request.user.has_perm('app.view_purchaseorder'):
            return False
        return self._has_obj_permission(request, obj)

    def has_add_permission(self, request):
        return (
            _purchase_order_module_enabled(request)
            and request.user.has_perm('app.add_purchaseorder')
        )

    def has_change_permission(self, request, obj=None):
        if not _purchase_order_module_enabled(request):
            return False
        if not request.user.has_perm('app.change_purchaseorder'):
            return False
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if not _purchase_order_module_enabled(request):
            return False
        if not request.user.has_perm('app.delete_purchaseorder'):
            return False
        return user_wise_has_delete_permission(self, request, obj)


    def save_model(self, request, obj, form, change):
        obj.address = (request.POST.get('address') or '').strip()
        super().save_model(request, obj, form, change)

    # ==================================================================
    # Helpers — parse/save inline item rows
    # ==================================================================
    @staticmethod
    def _extract_items(request):
        rows = []
        i = 0
        while True:
            product_id = request.POST.get(f'item_product_{i}')
            if product_id is None:
                break
            if product_id:
                rows.append({
                    'request_no':   request.POST.get(f'item_reqno_{i}', ''),
                    'product_id':   product_id,
                    'product_code': request.POST.get(f'item_code_{i}', ''),
                    'product_name': request.POST.get(f'item_name_{i}', ''),
                    'description':  request.POST.get(f'item_desc_{i}', ''),
                    'qty':          request.POST.get(f'item_qty_{i}', '') or 0,
                    'uom_id':       request.POST.get(f'item_uom_{i}', '') or None,
                    'qty2':         request.POST.get(f'item_qty2_{i}', '') or 0,
                    'uom2_id':      request.POST.get(f'item_uom2_{i}', '') or None,
                    'rate':         request.POST.get(f'item_rate_{i}', '') or 0,
                    # New financial fields
                    'disc_perc':    request.POST.get(f'item_disc_perc_{i}', '') or 0,
                    'tax_perc':     request.POST.get(f'item_tax_perc_{i}', '') or 18,
                })
            i += 1
        return rows

    def _save_items(self, request, po, rows):
        PurchaseOrderItem.objects.filter(order=po).delete()
        for r in rows:
            try:
                if po.purchase_request_id:
                    entered = float(r['qty'] or 0)
                    if entered <= 0:
                        messages.error(
                            request,
                            f"Qty must be greater than 0 for product "
                            f"'{r['product_name'] or r['product_id']}'."
                        )
                        continue

                    already_qty = PurchaseOrderItem.objects.filter(
                        order__purchase_request=po.purchase_request,
                        product_id=r['product_id'],
                    ).exclude(order=po).aggregate(
                        total=Sum('qty')
                    )['total'] or 0

                    pr_item_qty = (
                        PurchaseRequestItem.objects
                        .filter(request=po.purchase_request, product_id=r['product_id'])
                        .aggregate(total=Sum('qty'))['total'] or 0
                    )

                    remaining = float(pr_item_qty) - float(already_qty)

                    if entered > remaining + 1e-9:
                        messages.error(
                            request,
                            f"Qty for '{r['product_name'] or r['product_id']}' "
                            f"exceeds PR remaining. PR Qty: {pr_item_qty}, "
                            f"Already Ordered: {already_qty}, "
                            f"Remaining: {remaining}, Entered: {entered}."
                        )
                        continue

                # ── Create item ──
                item = PurchaseOrderItem(
                    user=po.user,
                    branche=po.branche,
                    order=po,
                    request_no=r['request_no'],
                    product_id=r['product_id'],
                    product_code=r['product_code'],
                    product_name=r['product_name'],
                    product_description=r['description'],
                    qty=r['qty'],
                    uom_id=r['uom_id'],
                    qty2=r['qty2'],
                    uom2_id=r['uom2_id'],
                    rate=r['rate'],
                    discount_percentage=r['disc_perc'],
                    sales_tax_percentage=r['tax_perc'],
                )
                item.save()

            except Exception as e:
                messages.error(request, f'Item save error: {e}')

    # ==================================================================
    # ADD VIEW
    # ==================================================================
    def add_view(self, request, form_url='', extra_context=None):
        FormClass = self.get_form(request)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES)
            pr_required = _purchase_request_required_for_po(request)

            # ── Server-side PR validation ──
            pr_id = (request.POST.get('purchase_request') or '').strip()
            if pr_required:
                if not pr_id:
                    messages.error(request, 'Purchase Request is required for this company.')
                    return redirect('/app/purchaseorder/add/')
                valid_pr = data_filter_user_wise(
                    request, PurchaseRequest, id=pr_id
                ).exists()
                if not valid_pr:
                    messages.error(request, 'Selected Purchase Request is invalid or unauthorized.')
                    return redirect('/app/purchaseorder/add/')
            else:
                # PR not required → drop any stale value
                if 'purchase_request' in request.POST:
                    request.POST = request.POST.copy()
                    request.POST['purchase_request'] = ''

            if form.is_valid():
                obj = form.save(commit=False)
                obj.address = (request.POST.get('address') or '').strip() 
                if user_branch_save(request, obj, form, False):
                    obj.save()
                    self._save_items(request, obj, self._extract_items(request))
                    messages.success(request, f'Purchase Order {obj.po_no} created.')

                    if '_addanother' in request.POST:
                        return redirect(f'/app/purchaseorder/add/')
                    if '_save_print' in request.POST:
                        return redirect(f'/api/purchase_order_print/{obj.id}/?print=1')
                    if '_continue' in request.POST:
                        return redirect(f'/app/purchaseorder/{obj.id}/change/')
                    return redirect(f'/app/purchaseorder/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass()

        pr_required = _purchase_request_required_for_po(request)
        pr_enabled  = _purchase_request_module_enabled(request)

        context = {
            **_get_company_context(request),
            'form': form,
            'title': 'New Purchase Order',
            'is_add': True,
            'po': None,
            'pr_required': pr_required,
            'pr_enabled':  pr_enabled,   # ⬅️ important for template condition
            'next_code': modal_code_gen('PO', PurchaseOrder),
            'all_vendors': data_filter_user_wise(request, OpenAccount,
                                                 Account_type='Vendor',
                                                 Status='Active'),
            'all_prs': data_filter_user_wise(request, PurchaseRequest),
            'all_units': data_filter_user_wise(request, CompanyUnits),
            'all_products': _build_products_with_uom(request),
            'order_type_choices': PURCHASE_ORDER_TYPE,
            'status_choices': PURCHASE_ORDER_STATUS,
            'cancel_url': f'/app/purchaseorder/',
            'save_url': request.path,
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/purchase_order.html', context)

    # ==================================================================
    # CHANGE VIEW
    # ==================================================================
    def change_view(self, request, object_id, form_url='', extra_context=None):
        po = data_filter_user_wise(request, PurchaseOrder, id=object_id).first()
        if not po:
            raise Http404

        if not self.has_change_permission(request, po):
            messages.error(request, 'You do not have permission to change this Purchase Order.')
            return redirect(f'/app/purchaseorder/')

        FormClass = self.get_form(request, po)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES, instance=po)
            pr_required = _purchase_request_required_for_po(request)

            # ── Server-side PR validation ──
            pr_id = (request.POST.get('purchase_request') or '').strip()
            if pr_required:
                if not pr_id:
                    messages.error(request, 'Purchase Request is required for this company.')
                    return redirect(f'/app/purchaseorder/{po.id}/change/')
                valid_pr = data_filter_user_wise(
                    request, PurchaseRequest, id=pr_id
                ).exists()
                if not valid_pr:
                    messages.error(request, 'Selected Purchase Request is invalid or unauthorized.')
                    return redirect(f'/app/purchaseorder/{po.id}/change/')
            else:
                if 'purchase_request' in request.POST:
                    request.POST = request.POST.copy()
                    request.POST['purchase_request'] = ''

            if form.is_valid():
                form.save()
                po.address = (request.POST.get('address') or '').strip()
                po.save(update_fields=['address'])  
                self._save_items(request, po, self._extract_items(request))
                messages.success(request, f'Purchase Order {po.po_no} updated.')

                if '_addanother' in request.POST:
                    return redirect(f'/app/purchaseorder/add/')
                if '_save_print' in request.POST:
                    return redirect(f'/api/purchase_order_print/{po.id}/?print=1')
                if '_continue' in request.POST:
                    return redirect(f'/app/purchaseorder/{po.id}/change/')
                return redirect(f'/app/purchaseorder/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass(instance=po)

        pr_required = _purchase_request_required_for_po(request)
        pr_enabled  = _purchase_request_module_enabled(request)

        # ── Compute per-item max_qty for JS (PR remaining EXCLUDING this PO) ──
        items = list(
            po.items.select_related('product', 'uom', 'uom2').all()
        )
        if po.purchase_request_id:
            pr_remaining_map = {}
            for pr_item in PurchaseRequestItem.objects.filter(
                request_id=po.purchase_request_id
            ):
                already_qty = PurchaseOrderItem.objects.filter(
                    order__purchase_request_id=po.purchase_request_id,
                    product_id=pr_item.product_id,
                ).exclude(order=po).aggregate(
                    total=Sum('qty')
                )['total'] or 0

                # remaining excluding this PO
                remaining = float(pr_item.qty) - float(already_qty)
                pr_remaining_map[pr_item.product_id] = remaining

            # Attach max_qty to each item
            for it in items:
                it.max_qty = pr_remaining_map.get(it.product_id, 0)
        else:
            for it in items:
                it.max_qty = 0

        context = {
            **_get_company_context(request),
            'form': form,
            'title': f'Purchase Order — {po.po_no}',
            'is_add': False,
            'po': po,
            'pr_required': pr_required,
            'pr_enabled':  pr_enabled,
            'items': items,
            'all_vendors': data_filter_user_wise(request, OpenAccount,
                                                 Account_type='Vendor',
                                                 Status='Active'),
            'all_prs': data_filter_user_wise(request, PurchaseRequest),
            'all_units': data_filter_user_wise(request, CompanyUnits),
            'all_products': _build_products_with_uom(request),
            'order_type_choices': PURCHASE_ORDER_TYPE,
            'status_choices': PURCHASE_ORDER_STATUS,
            'cancel_url': f'/app/purchaseorder/',
            'save_url': request.path,
            'print_url': f'/api/purchase_order_print/{po.id}/',
            'delete_url': f'/app/purchaseorder/{po.id}/delete/',
            'can_delete': self.has_delete_permission(request, po),
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/purchase_order_update.html', context)


custom_admin_site.register(PurchaseOrder, PurchaseOrderAdmin)
custom_admin_site.register(PurchaseOrderItem)





# ============================================================
# Purchase Receiving (External Challan) — module helpers (Step 4)
# ============================================================
def _purchase_receiving_module_enabled(request):
    if request.user.is_authenticated and request.user.is_superuser:
        return True
    try:
        if request.user.is_authenticated:
            emp = Employee.objects.get(user=request.user)
            if emp.branche and emp.branche.Branch_Company:
                return bool(emp.branche.Branch_Company.purchase_receiving_is_enable)
        else:
            return False
    except Employee.DoesNotExist:
        pass
    return False


def _purchase_order_required_for_receiving(request):
    """True if current user's company requires a PO when creating External Challan items."""
    try:
        if request.user.is_authenticated:
            if request.user.is_superuser:
                emp = Employee.objects.filter(user=request.user).first()
                com = emp.branche.Branch_Company if (emp and emp.branche) else Company.objects.first()
            else:
                emp = Employee.objects.get(user=request.user)
                com = emp.branche.Branch_Company if emp.branche else None
            if com:
                return bool(com.purchase_order_is_required)
    except Exception:
        pass
    return False

# ============================================================
# EXTERNAL CHALLAN ADMIN
# ============================================================

class ExternalChallanAdmin(admin.ModelAdmin):
    list_display = (
        'challan_id', 'party_account', 'date', 'type1', 'type2', 'print_pdf',
    )
    list_filter = (
        'type1', 'type2',
        ('party_account', admin.RelatedOnlyFieldListFilter),
        ('branche', admin.RelatedOnlyFieldListFilter),
        ('user', admin.RelatedOnlyFieldListFilter),
        ('date', DateRangeFilter),
    )
    search_fields = ('challan_id', 'reference', 'party_account__Account_Name', 'comments')
    readonly_fields = ('challan_id', 'user', 'branche', 'created_at')
    actions = [export_all_to_excel, export_to_excel]

    def get_queryset(self, request):
        return data_filter_user_wise(request, ExternalChallan)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'party_account':
            kwargs['queryset'] = data_filter_user_wise(
                request, OpenAccount, Account_type='Vendor', Status='Active'
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    # Permissions
    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self, request, obj)

    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self, request, obj)

    # Module-enabled guards
    def has_module_permission(self, request):
        return (
            _purchase_receiving_module_enabled(request)
            and request.user.has_perm('app.view_externalchallan')
        )

    def has_view_permission(self, request, obj=None):
        if not _purchase_receiving_module_enabled(request):
            return False
        if not request.user.has_perm('app.view_externalchallan'):
            return False
        return self._has_obj_permission(request, obj)

    def has_add_permission(self, request):
        return (
            _purchase_receiving_module_enabled(request)
            and request.user.has_perm('app.add_externalchallan')
        )

    def has_change_permission(self, request, obj=None):
        if not _purchase_receiving_module_enabled(request):
            return False
        if not request.user.has_perm('app.change_externalchallan'):
            return False
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if not _purchase_receiving_module_enabled(request):
            return False
        if not request.user.has_perm('app.delete_externalchallan'):
            return False
        return user_wise_has_delete_permission(self, request, obj)

    # ==================================================================
    # Helpers
    # ==================================================================
    @staticmethod
    def _extract_items(request):
        rows = []
        i = 0
        while True:
            product_id = request.POST.get(f'item_product_{i}')
            if product_id is None:
                break
            if product_id:
                rows.append({
                    'store_id':      request.POST.get(f'item_store_{i}', '') or None,
                    'po_id':         request.POST.get(f'item_po_{i}', '') or None,
                    'gatepass_no':   request.POST.get(f'item_gatepass_{i}', ''),
                    'product_id':    product_id,
                    'product_code':  request.POST.get(f'item_code_{i}', ''),
                    'product_name':  request.POST.get(f'item_name_{i}', ''),
                    'description':   request.POST.get(f'item_desc_{i}', ''),
                    'qty':           request.POST.get(f'item_qty_{i}', '') or 0,
                    'uom_id':        request.POST.get(f'item_uom_{i}', '') or None,
                    'qty2':          request.POST.get(f'item_qty2_{i}', '') or 0,
                    'uom2_id':       request.POST.get(f'item_uom2_{i}', '') or None,
                })
            i += 1
        return rows

    def _save_items(self, request, ch, rows, po_required=False):
        existing_po_by_product = {}
        for ei in ExternalChallanItem.objects.filter(challan=ch):
            if ei.product_id and ei.purchase_order_id:
                existing_po_by_product.setdefault(ei.product_id, ei.purchase_order_id)

        ExternalChallanItem.objects.filter(challan=ch).delete()

        for r in rows:
            try:
                po_id = r['po_id']

                if po_required:
                    if not po_id:
                        messages.error(
                            request,
                            f"Purchase Order is required for line "
                            f"'{r['product_name'] or r['product_id']}'."
                        )
                        continue

                    valid_po = data_filter_user_wise(
                        request, PurchaseOrder, id=po_id
                    ).first()
                    if not valid_po:
                        messages.error(
                            request,
                            f"Invalid or unauthorized PO for line "
                            f"'{r['product_name'] or r['product_id']}'."
                        )
                        continue
                    if valid_po.is_challan_closed():
                        messages.error(
                            request,
                            f"PO {valid_po.po_no} is already closed — cannot receive."
                        )
                        continue
                    resolved_po_id = valid_po.id

                    # ── QTY validation ──
                    entered = float(r['qty'] or 0)
                    if entered <= 0:
                        messages.error(
                            request,
                            f"Qty must be greater than 0 for "
                            f"'{r['product_name'] or r['product_id']}'."
                        )
                        continue

                    already_billed = (
                        ExternalChallanItem.objects
                        .filter(purchase_order=valid_po, product_id=r['product_id'])
                        .exclude(challan=ch)
                        .aggregate(total=Sum('qty'))['total'] or 0
                    )

                    po_item_qty = (
                        PurchaseOrderItem.objects
                        .filter(order=valid_po, product_id=r['product_id'])
                        .aggregate(total=Sum('qty'))['total'] or 0
                    )

                    remaining = float(po_item_qty) - float(already_billed)
                    if entered > remaining + 1e-9:
                        messages.error(
                            request,
                            f"Qty for '{r['product_name'] or r['product_id']}' "
                            f"exceeds PO remaining. PO Qty: {po_item_qty}, "
                            f"Already Billed: {already_billed}, "
                            f"Remaining: {remaining}, Entered: {entered}."
                        )
                        continue

                else:
                    if po_id:
                        valid_po = data_filter_user_wise(
                            request, PurchaseOrder, id=po_id
                        ).first()
                        resolved_po_id = valid_po.id if valid_po else None
                    else:
                        resolved_po_id = existing_po_by_product.get(r['product_id'])

                item = ExternalChallanItem(
                    user=ch.user,
                    branche=ch.branche,
                    challan=ch,
                    store_id=r['store_id'],
                    purchase_order_id=resolved_po_id,
                    gatepass_no=r['gatepass_no'],
                    product_id=r['product_id'],
                    product_code=r['product_code'],
                    product_name=r['product_name'],
                    product_description=r['description'],
                    qty=r['qty'],
                    uom_id=r['uom_id'],
                    qty2=r['qty2'],
                    uom2_id=r['uom2_id'],
                )
                item.save()
            except Exception as e:
                messages.error(request, f'Item save error: {e}')

    # ==================================================================
    # ADD VIEW
    # ==================================================================
    def add_view(self, request, form_url='', extra_context=None):
        FormClass = self.get_form(request)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES)
            if form.is_valid():
                po_required = _purchase_order_required_for_receiving(request)
                obj = form.save(commit=False)
                if user_branch_save(request, obj, form, False):
                    obj.save()
                    self._save_items(request, obj, self._extract_items(request), po_required=po_required)
                    messages.success(request, f'Challan {obj.challan_id} created.')

                    if '_addanother' in request.POST:
                        return redirect('/app/externalchallan/add/')
                    if '_save_print' in request.POST:
                        return redirect(f'/api/external_challan_print/{obj.id}/?print=1')
                    if '_continue' in request.POST:
                        return redirect(f'/app/externalchallan/{obj.id}/change/')
                    return redirect('/app/externalchallan/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass()

        all_po = [
            po for po in data_filter_user_wise(request, PurchaseOrder)
            if not po.is_challan_closed()
        ]

        context = {
            **_get_company_context(request),
            'form': form,
            'title': 'New External Challan',
            'is_add': True,
            'ch': None,
            'po_required': _purchase_order_required_for_receiving(request),
            'po_enabled':  _purchase_receiving_module_enabled(request),
            'next_code': modal_code_gen('CH', ExternalChallan),
            'all_vendors': data_filter_user_wise(request, OpenAccount, Account_type='Vendor', Status='Active'),
            'all_stores': data_filter_user_wise(request, CompanyUnits),
            'all_po': all_po,
            'all_products': data_filter_user_wise(request, ProductMaster),
            'all_units': data_filter_user_wise(request, Units),
            'type1_choices': CHALLAN_TYPE_1,
            'type2_choices': CHALLAN_TYPE_2,
            'cancel_url': '/app/externalchallan/',
            'save_url': request.path,
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/external_challan.html', context)

    # ==================================================================
    # CHANGE VIEW
    # ==================================================================
    def change_view(self, request, object_id, form_url='', extra_context=None):
        ch = data_filter_user_wise(request, ExternalChallan, id=object_id).first()
        if not ch:
            raise Http404

        if not self.has_change_permission(request, ch):
            messages.error(request, 'You do not have permission to change this Challan.')
            return redirect('/app/externalchallan/')

        FormClass = self.get_form(request, ch)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES, instance=ch)
            if form.is_valid():
                po_required = _purchase_order_required_for_receiving(request)
                form.save()
                self._save_items(request, ch, self._extract_items(request), po_required=po_required)
                messages.success(request, f'Challan {ch.challan_id} updated.')

                if '_addanother' in request.POST:
                    return redirect('/app/externalchallan/add/')
                if '_save_print' in request.POST:
                    return redirect(f'/api/external_challan_print/{ch.id}/?print=1')
                if '_continue' in request.POST:
                    return redirect(f'/app/externalchallan/{ch.id}/change/')
                return redirect('/app/externalchallan/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass(instance=ch)

        # ── Compute max_qty per item (PO remaining EXCLUDING this challan) ──
        items = list(ch.items.select_related('product', 'uom', 'uom2').all())

        if ch.items.exists():
            for it in items:
                if not it.purchase_order_id:
                    it.max_qty = 0
                    continue

                po = it.purchase_order

                already_billed = (
                    ExternalChallanItem.objects
                    .filter(purchase_order=po, product_id=it.product_id)
                    .exclude(challan=ch)
                    .aggregate(total=Sum('qty'))['total'] or 0
                )

                po_item_qty = (
                    PurchaseOrderItem.objects
                    .filter(order=po, product_id=it.product_id)
                    .aggregate(total=Sum('qty'))['total'] or 0
                )

                remaining = float(po_item_qty) - float(already_billed)
                it.max_qty = max(0, remaining)
        else:
            for it in items:
                it.max_qty = 0

        context = {
            **_get_company_context(request),
            'form': form,
            'title': f'External Challan — {ch.challan_id}',
            'is_add': False,
            'ch': ch,
            'po_required': _purchase_order_required_for_receiving(request),
            'po_enabled':  _purchase_receiving_module_enabled(request),
            'items': items,
            'all_vendors': data_filter_user_wise(request, OpenAccount, Account_type='Vendor', Status='Active'),
            'all_stores': data_filter_user_wise(request, CompanyUnits),
            'all_po': [
                po for po in data_filter_user_wise(request, PurchaseOrder)
                if not po.is_challan_closed()
            ],
            'all_products': data_filter_user_wise(request, ProductMaster),
            'all_units': data_filter_user_wise(request, Units),
            'type1_choices': CHALLAN_TYPE_1,
            'type2_choices': CHALLAN_TYPE_2,
            'cancel_url': '/app/externalchallan/',
            'save_url': request.path,
            'print_url': f'/api/external_challan_print/{ch.id}/',
            'delete_url': f'/app/externalchallan/{ch.id}/delete/',
            'can_delete': self.has_delete_permission(request, ch),
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/external_challan_update.html', context)


custom_admin_site.register(ExternalChallan, ExternalChallanAdmin)
custom_admin_site.register(ExternalChallanItem)


class LayerAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'date')
    search_fields = ('name',)

custom_admin_site.register(Layer, LayerAdmin)





# ============================================================
# Sale Order — module-enabled helper (Step 6)
# ============================================================
def _sale_order_module_enabled(request):
    if request.user.is_authenticated and request.user.is_superuser:
        return True
    try:
        if request.user.is_authenticated:
            emp = Employee.objects.get(user=request.user)
            if emp.branche and emp.branche.Branch_Company:
                return bool(emp.branche.Branch_Company.sale_order_is_enable)
        else:
            return False
    except Employee.DoesNotExist:
        pass
    return False

# ============================================================
# SALE ORDER ADMIN
# ============================================================

class SOCodeInputFilter(admin.SimpleListFilter):
    title = 'Filter By SO #'
    parameter_name = 'so_no'
    template = 'admin/input_filter.html'

    def lookups(self, request, model_admin):
        return [('', '')]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(so_no__icontains=self.value())
        return queryset


def get_available_stock(product_id, branche_id):
    if not product_id or not branche_id:
        return None
    try:
        stock = item_store_wise_current_stock(
            product_id=int(product_id),
            branche_id=int(branche_id),
        )
        return float(stock or 0)
    except Exception:
        return None


class SaleOrderAdmin(admin.ModelAdmin):
    list_display = (
        'so_no', 'customer', 'customer_ref',
        'order_type', 'date', 'delivery_date', 'close_date',
        'status', 'user', 'branche', 'print_pdf',
    )
    list_filter = (
        SOCodeInputFilter,
        'order_type', 'status',
        ('customer', admin.RelatedOnlyFieldListFilter),
        ('branche', admin.RelatedOnlyFieldListFilter),
        ('user', admin.RelatedOnlyFieldListFilter),
        ('date', DateRangeFilter),
    )
    search_fields = ('so_no', 'customer_ref', 'comments',
                     'customer__Account_Name')
    readonly_fields = ('so_no', 'user', 'branche', 'created_at')
    actions = [export_all_to_excel, export_to_excel]

    # ------------------------------------------------------------------
    def get_queryset(self, request):
        return data_filter_user_wise(request, SaleOrder)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'customer':
            kwargs['queryset'] = data_filter_user_wise(
                request, OpenAccount, Account_type='Customer', Status='Active'
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    # ------------------------------------------------------------------
    # Permissions
    # ------------------------------------------------------------------
    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self, request, obj)

    def has_module_permission(self, request):
        return (
            _sale_order_module_enabled(request)
            and request.user.has_perm('app.view_saleorder')
        )

    def has_view_permission(self, request, obj=None):
        if not _sale_order_module_enabled(request):
            return False
        if not request.user.has_perm('app.view_saleorder'):
            return False
        return self._has_obj_permission(request, obj)

    def has_add_permission(self, request):
        return (
            _sale_order_module_enabled(request)
            and request.user.has_perm('app.add_saleorder')
        )

    def has_change_permission(self, request, obj=None):
        if not _sale_order_module_enabled(request):
            return False
        if not request.user.has_perm('app.change_saleorder'):
            return False
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if not _sale_order_module_enabled(request):
            return False
        if not request.user.has_perm('app.delete_saleorder'):
            return False
        return user_wise_has_delete_permission(self, request, obj)

    # ==================================================================
    # Helpers — user branch, parse/save inline item rows
    # ==================================================================
    def _user_branch_id(self, request):
        """Branch id of the logged-in employee (used by JS for stock checks)."""
        try:
            return Employee.objects.get(user=request.user).branche_id
        except Employee.DoesNotExist:
            return None

    @staticmethod
    def _extract_items(request):
        rows = []
        i = 0
        while True:
            product_id = request.POST.get(f'item_product_{i}')
            if product_id is None:
                break
            if product_id:
                rows.append({
                    'product_id':   product_id,
                    'product_code': request.POST.get(f'item_code_{i}', ''),
                    'product_name': request.POST.get(f'item_name_{i}', ''),
                    'description':  request.POST.get(f'item_desc_{i}', ''),
                    'qty':          request.POST.get(f'item_qty_{i}', '') or 0,
                    'uom_id':       request.POST.get(f'item_uom_{i}', '') or None,
                    'qty2':         request.POST.get(f'item_qty2_{i}', '') or 0,
                    'uom2_id':      request.POST.get(f'item_uom2_{i}', '') or None,
                    'rate':         request.POST.get(f'item_rate_{i}', '') or 0,
                    'disc_perc':    request.POST.get(f'item_disc_perc_{i}', '') or 0,
                    'tax_perc':     request.POST.get(f'item_tax_perc_{i}', '') or 18,
                })
            i += 1
        return rows

    def _save_items(self, request, so, rows):
        is_manufacturing = (so.order_type == 'Manufacturing Based')

        # ---- Validate BEFORE touching the DB ----
        if not is_manufacturing:
            problems = []
            for r in rows:
                try:
                    qty = float(r['qty'] or 0)
                except (TypeError, ValueError):
                    qty = 0
                if qty < 0:
                    problems.append(f"{r['product_name']}: qty cannot be negative.")
                    continue

                avail = get_available_stock(r['product_id'], so.branche_id)
                if avail is not None and qty > avail:
                    problems.append(
                        f"{r['product_name']}: requested {qty:g}, "
                        f"available {avail:g}."
                    )

            if problems:
                raise ValidationError(
                    "Insufficient stock for Inventory-Based Sale Order: "
                    + " | ".join(problems)
                )

        # ---- Safe to recreate ----
        SaleOrderItem.objects.filter(order=so).delete()
        for r in rows:
            try:
                item = SaleOrderItem(
                    user=so.user,
                    branche=so.branche,
                    order=so,
                    product_id=r['product_id'],
                    product_code=r['product_code'],
                    product_name=r['product_name'],
                    product_description=r['description'],
                    qty=r['qty'],
                    uom_id=r['uom_id'],
                    qty2=r['qty2'],
                    uom2_id=r['uom2_id'],
                    rate=r['rate'],
                    discount_percentage=r['disc_perc'],
                    sales_tax_percentage=r['tax_perc'],
                )
                item.save()
            except Exception as e:
                messages.error(request, f'Item save error: {e}')

    # ==================================================================
    # SHARED CONTEXT BUILDER
    # ==================================================================
    def _base_context(self, request):
        return {
            **_get_company_context(request),
            'all_customers': data_filter_user_wise(
                request, OpenAccount, Account_type='Customer', Status='Active'
            ),
            'all_units': data_filter_user_wise(request, CompanyUnits),
            'all_products': _build_products_with_uom(request),
            'order_type_choices': SALE_ORDER_TYPE,
            'status_choices': SALE_ORDER_STATUS,
            'cancel_url': '/app/saleorder/',
            'save_url': request.path,
            'all_stores': data_filter_user_wise(request, CompanyUnits),
            'user_branch_id': self._user_branch_id(request),
            'so_usage_json': json.dumps(self._so_product_usage(getattr(self, '_current_so', None))),
        }

    # helper — put near _user_branch_id
    def _so_product_usage(self, so):
        if not so:
            return {}
        used = {}
        try:
            # Example — REPLACE with your actual model:
            # SaleChallanItem.objects.filter(order=so).values('product_id').annotate(total=Sum('qty'))
            from django.db.models import Sum
            rows = (SaleChallanItem.objects
                    .filter(order=so)
                    .values('product_id')
                    .annotate(total=Sum('qty')))
            for r in rows:
                used[r['product_id']] = float(r['total'] or 0)
        except Exception:
            pass

        result = {}
        for it in so.items.all():
            so_qty  = float(it.qty or 0)
            used_q = used.get(it.product_id, 0.0)
            result[it.product_id] = {
                'so_qty':        so_qty,
                'used_qty':      used_q,
                'remaining_qty': max(so_qty - used_q, 0),
            }
        return result

    # ==================================================================
    # ADD VIEW
    # ==================================================================
    def add_view(self, request, form_url='', extra_context=None):
        FormClass = self.get_form(request)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES)
            if form.is_valid():
                obj = form.save(commit=False)
                if user_branch_save(request, obj, form, False):
                    try:
                        obj.save()
                        self._save_items(request, obj, self._extract_items(request))
                    except ValidationError as ve:
                        # Roll back the header we just created
                        try:
                            obj.delete()
                        except Exception:
                            pass

                        err = getattr(ve, 'message', None) or '; '.join(ve.messages)
                        messages.error(request, err)

                        # Re-render the add form with the user's POSTed data
                        context = {
                            **self._base_context(request),
                            'form': form,
                            'title': 'New Sale Order',
                            'is_add': True,
                            'so': None,
                            'next_code': modal_code_gen('SO', SaleOrder),
                        }
                        context.update(self.admin_site.each_context(request))
                        return render(request, 'admin/sale_order.html', context)

                    messages.success(request, f'Sale Order {obj.so_no} created.')

                    if '_addanother' in request.POST:
                        return redirect('/app/saleorder/add/')
                    if '_save_print' in request.POST:
                        return redirect(f'/api/sale_order_print/{obj.id}/?print=1')
                    if '_continue' in request.POST:
                        return redirect(f'/app/saleorder/{obj.id}/change/')
                    return redirect('/app/saleorder/')
                else:
                    messages.error(request, 'User profile not found for this account.')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass()

        def _so_product_usage(self, so):
            if not so:
                return {}
            used = {}
            try:
                # Example — REPLACE with your actual model:
                # SaleChallanItem.objects.filter(order=so).values('product_id').annotate(total=Sum('qty'))
                from django.db.models import Sum
                rows = (SaleChallanItem.objects
                        .filter(order=so)
                        .values('product_id')
                        .annotate(total=Sum('qty')))
                for r in rows:
                    used[r['product_id']] = float(r['total'] or 0)
            except Exception:
                pass

            result = {}
            for it in so.items.all():
                so_qty  = float(it.qty or 0)
                used_q = used.get(it.product_id, 0.0)
                result[it.product_id] = {
                    'so_qty':        so_qty,
                    'used_qty':      used_q,
                    'remaining_qty': max(so_qty - used_q, 0),
                }
            return result

        context = {
            **self._base_context(request),
            'form': form,
            'title': 'New Sale Order',
            'is_add': True,
            'so': None,
            'next_code': modal_code_gen('SO', SaleOrder),
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/sale_order.html', context)

    # ==================================================================
    # CHANGE VIEW
    # ==================================================================
    def change_view(self, request, object_id, form_url='', extra_context=None):
        so = data_filter_user_wise(request, SaleOrder, id=object_id).first()
        if not so:
            raise Http404

        if not self.has_change_permission(request, so):
            messages.error(request, 'You do not have permission to change this Sale Order.')
            return redirect('/app/saleorder/')

        FormClass = self.get_form(request, so)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES, instance=so)
            if form.is_valid():
                form.save()

                try:
                    self._save_items(request, so, self._extract_items(request))
                except ValidationError as ve:
                    err = getattr(ve, 'message', None) or '; '.join(ve.messages)
                    messages.error(request, err)

                    # Re-render with submitted values; existing items remain
                    context = {
                        **self._base_context(request),
                        'form': form,
                        'title': f'Sale Order — {so.so_no}',
                        'is_add': False,
                        'so': so,
                        'items': so.items.select_related('product', 'uom', 'uom2').all(),
                        'print_url': f'/api/sale_order_print/{so.id}/',
                        'delete_url': f'/app/saleorder/{so.id}/delete/',
                        'can_delete': self.has_delete_permission(request, so),
                    }
                    context.update(self.admin_site.each_context(request))
                    return render(request, 'admin/sale_order_update.html', context)

                messages.success(request, f'Sale Order {so.so_no} updated.')

                if '_addanother' in request.POST:
                    return redirect('/app/saleorder/add/')
                if '_save_print' in request.POST:
                    return redirect(f'/api/sale_order_print/{so.id}/?print=1')
                if '_continue' in request.POST:
                    return redirect(f'/app/saleorder/{so.id}/change/')
                return redirect('/app/saleorder/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass(instance=so)

        context = {
            **self._base_context(request),
            'form': form,
            'title': f'Sale Order — {so.so_no}',
            'is_add': False,
            'so': so,
            'items': so.items.select_related('product', 'uom', 'uom2').all(),
            'print_url': f'/api/sale_order_print/{so.id}/',
            'delete_url': f'/app/saleorder/{so.id}/delete/',
            'can_delete': self.has_delete_permission(request, so),
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/sale_order_update.html', context)


custom_admin_site.register(SaleOrder, SaleOrderAdmin)
custom_admin_site.register(SaleOrderItem)





# ============================================================
# Sale Challan — module helpers (Step 7)
# ============================================================
def _sale_challan_module_enabled(request):
    if request.user.is_authenticated and request.user.is_superuser:
        return True
    try:
        if request.user.is_authenticated:
            emp = Employee.objects.get(user=request.user)
            if emp.branche and emp.branche.Branch_Company:
                return bool(emp.branche.Branch_Company.sale_challan_is_enable)
        else:
            return False
    except Employee.DoesNotExist:
        pass
    return False


def _sale_order_required_for_challan(request):
    """True if current user's company requires an SO when creating Sale Challans."""
    try:
        if request.user.is_authenticated:
            if request.user.is_superuser:
                emp = Employee.objects.filter(user=request.user).first()
                com = emp.branche.Branch_Company if (emp and emp.branche) else Company.objects.first()
            else:
                emp = Employee.objects.get(user=request.user)
                com = emp.branche.Branch_Company if emp.branche else None
            if com:
                # Defensive: SO must itself be enabled for it to be "required"
                if not bool(com.sale_order_is_enable):
                    return False
                return bool(com.sale_order_is_required)
    except Exception:
        pass
    return False


# ============================================================
# SALE CHALLAN ADMIN  — per-row store + per-row stock check
# ============================================================

class SCCodeInputFilter(admin.SimpleListFilter):
    title = 'Filter By Challan #'
    parameter_name = 'challan_id'
    template = 'admin/input_filter.html'

    def lookups(self, request, model_admin):
        return [('', '')]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(challan_id__icontains=self.value())
        return queryset


class SaleChallanAdmin(admin.ModelAdmin):
    list_display = (
        'challan_id', 'customer', 'sale_order', 'store',
        'date', 'type1', 'type2',
        'gross_total', 'discount_total', 'tax_total', 'net_total',
        'user', 'branche', 'print_pdf',
    )
    list_filter = (
        SCCodeInputFilter,
        'type1', 'type2',
        ('customer', admin.RelatedOnlyFieldListFilter),
        ('sale_order', admin.RelatedOnlyFieldListFilter),
        ('store', admin.RelatedOnlyFieldListFilter),
        ('branche', admin.RelatedOnlyFieldListFilter),
        ('user', admin.RelatedOnlyFieldListFilter),
        ('date', DateRangeFilter),
    )
    search_fields = ('challan_id', 'reference', 'comments',
                     'customer__Account_Name',
                     'sale_order__so_no')
    readonly_fields = ('challan_id', 'user', 'branche',
                       'gross_total', 'discount_total',
                       'tax_total', 'net_total', 'created_at')
    actions = [export_all_to_excel, export_to_excel]

    def get_queryset(self, request):
        return data_filter_user_wise(request, SaleChallan)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'customer':
            kwargs['queryset'] = data_filter_user_wise(
                request, OpenAccount, Account_type='Customer', Status='Active'
            )
        elif db_field.name == 'sale_order':
            kwargs['queryset'] = data_filter_user_wise(request, SaleOrder)
        elif db_field.name == 'store':
            kwargs['queryset'] = data_filter_user_wise(request, CompanyUnits)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    # Permissions
    def has_view_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return user_wise_has_delete_permission(self, request, obj)

    def _has_obj_permission(self, request, obj):
        return user_wise_has_obj_permission(self, request, obj)

    def has_module_permission(self, request):
        return (
            _sale_challan_module_enabled(request)
            and request.user.has_perm('app.view_salechallan')
        )

    def has_view_permission(self, request, obj=None):
        if not _sale_challan_module_enabled(request):
            return False
        if not request.user.has_perm('app.view_salechallan'):
            return False
        return self._has_obj_permission(request, obj)

    def has_add_permission(self, request):
        return (
            _sale_challan_module_enabled(request)
            and request.user.has_perm('app.add_salechallan')
        )

    def has_change_permission(self, request, obj=None):
        if not _sale_challan_module_enabled(request):
            return False
        if not request.user.has_perm('app.change_salechallan'):
            return False
        return self._has_obj_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if not _sale_challan_module_enabled(request):
            return False
        if not request.user.has_perm('app.delete_salechallan'):
            return False
        return user_wise_has_delete_permission(self, request, obj)

    # ============================================================
    # Validation helpers — store is PER-ROW now
    # ============================================================
    @staticmethod
    def _validate_header(request, redirect_url, so_required=True):
        """
        Header validation:
          - SO required ONLY if so_required=True
          - Header 'store' is NOT checked anymore (store is per-row now)
        """
        sale_order_id = (request.POST.get('sale_order') or '').strip()

        if so_required:
            if not sale_order_id:
                messages.error(request, 'Sale Order is required for this company.')
                return False, redirect(redirect_url)

        return True, None

    @staticmethod
    def _validate_items(request, redirect_url,
                        existing_challan=None, so_required=True):
        """
        Per-row validation:
          1. store must be selected
          2. product must exist
          3. qty > 0
          4. if SO-linked row → qty ≤ SO line remaining
          5. per-row stock check: qty ≤ current stock at selected store
             (only for SALE OUT — challan reduces stock)
        """
        sale_order_id = (request.POST.get('sale_order') or '').strip()
        so = None
        if sale_order_id:
            so = data_filter_user_wise(request, SaleOrder, id=sale_order_id).first()

        # Remaining SO qty per SO-line
        so_remaining = {}
        if so:
            for it in so.items.all():
                already = SaleChallanItem.objects.filter(sale_order_item=it)
                if existing_challan:
                    already = already.exclude(challan=existing_challan)
                already = already.aggregate(total=Sum('qty'))['total'] or 0
                remaining = float(it.qty) - float(already)
                so_remaining[str(it.id)] = {
                    'remaining': remaining,
                    'product_name': it.product_name or (it.product.item_name if it.product else ''),
                    'so_qty': float(it.qty),
                }

        bad_rows            = []
        over_limit          = []
        missing_so_item     = []
        missing_store_rows  = []
        stock_shortages     = []
        product_missing     = []

        i = 0
        while True:
            product_id = request.POST.get(f'item_product_{i}')
            if product_id is None:
                break

            if product_id:
                name = request.POST.get(f'item_name_{i}') or f'Row {i + 1}'

                # 1) Store check
                store_id = (request.POST.get(f'item_store_{i}') or '').strip()
                if not store_id:
                    missing_store_rows.append(f"Row {i + 1}")
                    i += 1
                    continue

                # 2) Qty parse
                qty_raw = request.POST.get(f'item_qty_{i}', '0') or '0'
                try:
                    qty = float(qty_raw)
                except (ValueError, TypeError):
                    qty = 0

                # 3) SO line check
                so_item_id = (request.POST.get(f'item_so_item_{i}') or '').strip()

                if qty <= 0:
                    bad_rows.append(name)
                    i += 1
                    continue

                if so_required and not so_item_id:
                    missing_so_item.append(name)
                    i += 1
                    continue

                if so_item_id and so_item_id in so_remaining:
                    rem = so_remaining[so_item_id]['remaining']
                    if qty > rem + 1e-9:
                        over_limit.append(
                            f"{name} — allowed: {rem:.3f}, entered: {qty:.3f}"
                        )

                # 4) Stock check at selected store
                product = data_filter_user_wise(
                    request, ProductMaster, id=product_id
                ).first()
                store = data_filter_user_wise(
                    request, CompanyUnits, id=store_id
                ).first()

                if not product:
                    product_missing.append(f"Row {i + 1}")
                    i += 1
                    continue

                if store:
                    try:
                        available = float(item_store_wise_current_stock(
                            request, product, store_filter=store.id
                        ) or 0)
                    except Exception:
                        available = 0.0

                    if qty > available + 1e-9:
                        uom = (
                            product.pri_uom.unit_value
                            if getattr(product, 'pri_uom', None) else ''
                        )
                        stock_shortages.append(
                            f"{name} @ {store.unit_name} — "
                            f"available: {available:.3f} {uom}, "
                            f"entered: {qty:.3f}"
                        )

            i += 1

        # ── Error report (order matters — most useful first) ──
        if missing_store_rows:
            messages.error(
                request,
                'Store is required for: ' + ', '.join(missing_store_rows)
                + '. Please select a Store in each item row.'
            )
            return False, redirect(redirect_url)

        if product_missing:
            messages.error(
                request,
                'Product not found / not authorized for: '
                + ', '.join(product_missing) + '.'
            )
            return False, redirect(redirect_url)

        if bad_rows:
            messages.error(
                request,
                'Quantity must be greater than 0 for: ' + ', '.join(bad_rows)
            )
            return False, redirect(redirect_url)

        if missing_so_item:
            messages.error(
                request,
                'Sale Order line is required for: '
                + ', '.join(missing_so_item)
                + '. Please load items from a Sale Order.'
            )
            return False, redirect(redirect_url)

        if over_limit:
            messages.error(
                request,
                'Quantity exceeds Sale Order remaining balance for: '
                + '; '.join(over_limit)
                + '. Please reduce the quantity.'
            )
            return False, redirect(redirect_url)

        if stock_shortages:
            messages.error(
                request,
                'Insufficient stock for: ' + '; '.join(stock_shortages)
                + '. Please reduce qty or select another store.'
            )
            return False, redirect(redirect_url)

        return True, None

    # ============================================================
    # Extract rows (per-row store included)
    # ============================================================
    @staticmethod
    def _extract_items(request):
        rows = []
        i = 0
        while True:
            product_id = request.POST.get(f'item_product_{i}')
            if product_id is None:
                break
            if product_id:
                so_item_id = (request.POST.get(f'item_so_item_{i}') or '').strip()
                store_id   = (request.POST.get(f'item_store_{i}') or '').strip()
                rows.append({
                    'so_item_id':  so_item_id or None,
                    'store_id':    store_id or None,     # ⬅️ per-row store
                    'product_id':  product_id,
                    'description': request.POST.get(f'item_desc_{i}', ''),
                    'qty':         request.POST.get(f'item_qty_{i}', '') or 0,
                    'qty2':        request.POST.get(f'item_qty2_{i}', '') or 0,
                })
            i += 1
        return rows

    def _save_items(self, request, ch, rows, so_required=True):
        SaleChallanItem.objects.filter(challan=ch).delete()

        # Fallback store_id at header (last valid row) — kept for legacy display
        last_valid_store_id = None

        for r in rows:
            try:
                so_item = None
                if r['so_item_id']:
                    so_item = SaleOrderItem.objects.filter(id=r['so_item_id']).first()
                    if not so_item and so_required:
                        messages.error(
                            request,
                            f"SO line for item {r['product_id']} not found — row skipped."
                        )
                        continue

                product = data_filter_user_wise(
                    request, ProductMaster, id=r['product_id']
                ).first()
                if not product:
                    continue

                store = None
                if r['store_id']:
                    store = data_filter_user_wise(
                        request, CompanyUnits, id=r['store_id']
                    ).first()
                    if store:
                        last_valid_store_id = store.id

                # Fallback rate/disc/tax
                rate     = so_item.rate                if so_item else (product.sales_Price or 0)
                disc_pct = so_item.discount_percentage if so_item else (product.discount or 0)
                tax_pct  = so_item.sales_tax_percentage if so_item else (product.sales_tax or 0)

                item = SaleChallanItem(
                    user=ch.user,
                    branche=ch.branche,
                    challan=ch,
                    sale_order_item=so_item,
                    product=product,
                    product_code=product.Code or '',
                    product_name=product.item_name or '',
                    product_description=r['description'],
                    qty=r['qty'],
                    uom=product.pri_uom,
                    qty2=r['qty2'],
                    uom2=product.sec_uom,
                    rate=rate,
                    discount_percentage=disc_pct,
                    sales_tax_percentage=tax_pct,
                )
                item.save()
            except Exception as e:
                messages.error(request, f'Item save error: {e}')

        # Header store (kept for backward-compatible list_display)
        if last_valid_store_id:
            SaleChallan.objects.filter(pk=ch.pk).update(store_id=last_valid_store_id)
            ch.refresh_from_db(fields=['store'])

        ch.recalc_totals()

    # ==================================================================
    # ADD VIEW
    # ==================================================================
    def add_view(self, request, form_url='', extra_context=None):
        FormClass = self.get_form(request)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES)
            if form.is_valid():
                so_required = _sale_order_required_for_challan(request)

                # ── Header validation ────────────────────────────────
                ok, resp = self._validate_header(
                    request, '/app/salechallan/add/', so_required=so_required
                )
                if not ok:
                    return resp

                # ── Per-row validation (store + qty + stock + SO cap) ──
                ok, resp = self._validate_items(
                    request, '/app/salechallan/add/', so_required=so_required
                )
                if not ok:
                    return resp

                so_id        = request.POST.get('sale_order')
                customer_id  = request.POST.get('customer')

                if so_id:
                    so = data_filter_user_wise(request, SaleOrder, id=so_id).first()

                    # Customer ↔ SO mismatch
                    if so and customer_id:
                        try:
                            cust_id_int = int(customer_id)
                        except (TypeError, ValueError):
                            cust_id_int = None
                        if cust_id_int is not None and so.customer_id != cust_id_int:
                            messages.error(
                                request,
                                f"Customer mismatch — Sale Order {so.so_no} customer is "
                                f"{so.customer.Account_Name if so.customer else '—'}."
                            )
                            return redirect('/app/salechallan/add/')

                obj = form.save(commit=False)
                if user_branch_save(request, obj, form, False):
                    # keep a header store for legacy (first row's store)
                    first_row_store_id = (request.POST.get('item_store_0') or '').strip()
                    if first_row_store_id:
                        try:
                            obj.store_id = int(first_row_store_id)
                        except (TypeError, ValueError):
                            pass

                    obj.save()
                    self._save_items(
                        request, obj, self._extract_items(request),
                        so_required=so_required,
                    )
                    messages.success(request, f'Sale Challan {obj.challan_id} created.')

                    if '_addanother' in request.POST:
                        return redirect('/app/salechallan/add/')
                    if '_save_print' in request.POST:
                        return redirect(f'/api/sale_challan_print/{obj.id}/?print=1')
                    if '_continue' in request.POST:
                        return redirect(f'/app/salechallan/{obj.id}/change/')
                    return redirect('/app/salechallan/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass()

        context = {
            **_get_company_context(request),
            'form': form,
            'title': 'New Sale Challan',
            'is_add': True,
            'ch': None,
            'next_code': modal_code_gen('SC', SaleChallan),
            'all_customers': data_filter_user_wise(
                request, OpenAccount,
                Account_type='Customer', Status='Active',
            ),
            'all_sale_orders': data_filter_user_wise(request, SaleOrder),
            'all_stores': data_filter_user_wise(request, CompanyUnits),
            'all_units': data_filter_user_wise(request, Units),
            'all_products': _build_products_with_uom(request),
            'type1_choices': SALE_CHALLAN_TYPE_1,
            'type2_choices': SALE_CHALLAN_TYPE_2,
            'cancel_url': '/app/salechallan/',
            'save_url': request.path,
            'so_required': _sale_order_required_for_challan(request),
            'store_required_hint': not _sale_order_required_for_challan(request),
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/sale_challan.html', context)

    # ==================================================================
    # CHANGE VIEW
    # ==================================================================
    def change_view(self, request, object_id, form_url='', extra_context=None):
        ch = data_filter_user_wise(request, SaleChallan, id=object_id).first()
        if not ch:
            raise Http404

        if not self.has_change_permission(request, ch):
            messages.error(request, 'You do not have permission to change this Challan.')
            return redirect('/app/salechallan/')

        FormClass   = self.get_form(request, ch)
        so_required = _sale_order_required_for_challan(request)

        if request.method == 'POST':
            form = FormClass(request.POST, request.FILES, instance=ch)
            if form.is_valid():
                ok, resp = self._validate_header(
                    request, f'/app/salechallan/{ch.id}/change/',
                    so_required=so_required,
                )
                if not ok:
                    return resp

                ok, resp = self._validate_items(
                    request, f'/app/salechallan/{ch.id}/change/',
                    existing_challan=ch, so_required=so_required,
                )
                if not ok:
                    return resp

                so_id       = request.POST.get('sale_order')
                customer_id = request.POST.get('customer')

                if so_id:
                    so = data_filter_user_wise(request, SaleOrder, id=so_id).first()
                    if so and customer_id:
                        try:
                            cust_id_int = int(customer_id)
                        except (TypeError, ValueError):
                            cust_id_int = None
                        if cust_id_int is not None and so.customer_id != cust_id_int:
                            messages.error(
                                request,
                                f"Customer mismatch — Sale Order {so.so_no} customer is "
                                f"{so.customer.Account_Name if so.customer else '—'}."
                            )
                            return redirect(f'/app/salechallan/{ch.id}/change/')

                form.save()

                # keep header store = first row store (legacy)
                first_row_store_id = (request.POST.get('item_store_0') or '').strip()
                if first_row_store_id:
                    try:
                        SaleChallan.objects.filter(pk=ch.pk).update(
                            store_id=int(first_row_store_id)
                        )
                        ch.refresh_from_db(fields=['store'])
                    except (TypeError, ValueError):
                        pass

                self._save_items(
                    request, ch, self._extract_items(request),
                    so_required=so_required,
                )
                messages.success(request, f'Sale Challan {ch.challan_id} updated.')

                if '_addanother' in request.POST:
                    return redirect('/app/salechallan/add/')
                if '_save_print' in request.POST:
                    return redirect(f'/api/sale_challan_print/{ch.id}/?print=1')
                if '_continue' in request.POST:
                    return redirect(f'/app/salechallan/{ch.id}/change/')
                return redirect('/app/salechallan/')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = FormClass(instance=ch)
            if not so_required and ch.sale_order_id:
                request.POST = request.POST.copy()
                request.POST['sale_order'] = str(ch.sale_order_id)

        # Per-SO-line remaining meta for template max attr
        so_item_meta = {}
        if ch.sale_order:
            for it in ch.sale_order.items.all():
                already_qty = SaleChallanItem.objects.filter(
                    sale_order_item=it
                ).exclude(challan=ch).aggregate(total=Sum('qty'))['total'] or 0

                remaining = float(it.qty) - float(already_qty)

                so_item_meta[it.id] = {
                    'remaining':      round(remaining, 3),
                    'so_qty':         float(it.qty),
                    'used_elsewhere': round(float(already_qty), 3),
                }

        context = {
            **_get_company_context(request),
            'form': form,
            'title': f'Sale Challan — {ch.challan_id}',
            'is_add': False,
            'ch': ch,
            'items': ch.items.select_related('product', 'uom', 'uom2').all(),
            'all_customers': data_filter_user_wise(
                request, OpenAccount,
                Account_type='Customer', Status='Active',
            ),
            'all_sale_orders': data_filter_user_wise(request, SaleOrder),
            'all_stores': data_filter_user_wise(request, CompanyUnits),
            'all_units': data_filter_user_wise(request, Units),
            'all_products': _build_products_with_uom(request),
            'type1_choices': SALE_CHALLAN_TYPE_1,
            'type2_choices': SALE_CHALLAN_TYPE_2,
            'cancel_url': '/app/salechallan/',
            'save_url': request.path,
            'print_url': f'/api/sale_challan_print/{ch.id}/',
            'delete_url': f'/app/salechallan/{ch.id}/delete/',
            'can_delete': self.has_delete_permission(request, ch),
            'so_required': so_required,
            'so_item_meta': so_item_meta,
            'so_required': _sale_order_required_for_challan(request),
            'store_required_hint': not _sale_order_required_for_challan(request),
        }
        context.update(self.admin_site.each_context(request))
        return render(request, 'admin/sale_challan_update.html', context)


custom_admin_site.register(SaleChallan, SaleChallanAdmin)
custom_admin_site.register(SaleChallanItem)







# ============================================================================
# Purchase & Sale Ledger Report — additive registration only
# ============================================================================
from .ledger_report import (
    ledger_report_view,
    ajax_document_options,
    ledger_export_excel,
    ledger_export_pdf,
)


class LedgerReportAdmin(admin.ModelAdmin):

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "ledger-report/",
                self.admin_site.admin_view(ledger_report_view),
                name="purchase_sale_ledger",
            ),
            path(
                "ledger-report/ajax/documents/",
                self.admin_site.admin_view(ajax_document_options),
                name="purchase_sale_ledger_ajax_docs",
            ),
            path(
                "ledger-report/export/excel/",
                self.admin_site.admin_view(ledger_export_excel),
                name="purchase_sale_ledger_excel",
            ),
            path(
                "ledger-report/export/pdf/",
                self.admin_site.admin_view(ledger_export_pdf),
                name="purchase_sale_ledger_pdf",
            ),
        ]
        return custom + urls

    def changelist_view(self, request, extra_context=None):
        return redirect("admin:purchase_sale_ledger")


# Register on an unregistered model to obtain a *distinct* URL namespace.
# LogEntry is already registered with LogEntryAdmin — do not double-register.
# `OpeningBills` is registered as a plain `custom_admin_site.register(OpeningBills)`.
# Re-registering it with our custom class is safe AND gives us our own URLs
# without touching any existing registration.
try:
    custom_admin_site.unregister(OpeningBills)
except admin.sites.NotRegistered:
    pass
custom_admin_site.register(OpeningBills, LedgerReportAdmin)


# ======================= AHMED CODE END ===============================





