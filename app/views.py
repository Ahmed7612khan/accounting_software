from django.shortcuts import render 

from django.http import HttpResponse , JsonResponse
from decimal import Decimal, InvalidOperation

from rest_framework.response import Response 
from django.http import HttpRequest , Http404
from django.shortcuts import redirect , render
from rest_framework import status , generics
from rest_framework.views import APIView
from .serializer import *
from .models import *
from ibp import settings
from django.forms.models import model_to_dict
from django.contrib import messages
from django.core.files.storage import FileSystemStorage
from django.http import HttpResponseRedirect
import itertools
from django.contrib.contenttypes.models import ContentType

from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import permission_required

from django.core.paginator import Paginator
from datetime import datetime , timedelta

from .filters import *
from django.db.models.functions import Coalesce, Cast

import math
from itertools import chain
from app.cron import my_scheduled_job , my_scheduled_job_payment

# Add these imports at the top if not already present
from django.db.models import Sum, Q, F, Value, DecimalField, Case, When, OuterRef, Subquery
from decimal import Decimal , ROUND_DOWN

from django.template.loader import render_to_string
from xhtml2pdf import pisa
import io
import json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from django.db import transaction


from django.core.paginator import Paginator, PageNotAnInteger, EmptyPage



def home(request):
    return render(request , 'app/index.html')
# Create your views here.

# Create API:


def check_function(request):
    rates = rate_calulate()
    print(rates)
    return HttpResponse(f'{rates}')


@csrf_exempt  # Remove this if you're using CSRF token in AJAX
@require_POST
def get_rate_api(request):
    courier_id = request.POST.get('courier_id')
    customer_id = request.POST.get('customer_id')
    destination_id = request.POST.get('destination_id')
    weight = request.POST.get('weight')
    shipment_type = request.POST.get('shipment_type')

    rates = rate_calulate(courier_id , customer_id , destination_id , shipment_type , weight)
    return JsonResponse(rates)



def AccountCodeApi(request):
    
    if request.user.is_authenticated:
        acc_id =  request.GET.get('id')
        try:
            get_acc = Accounts.objects.get(id=acc_id)
        except:
            return JsonResponse({"reponse_type":'error' , 'msg':'Account Not Found'})
        
        count_Acc_obj = data_filter_user_wise(request, Accounts , Control_Account=get_acc).order_by('-Code').first()
        try:
            last_id = data_filter_user_wise(request , Accounts).last().id + 1
        except:
            last_id =  1

        try:
            openacc_last_id = data_filter_user_wise(request , OpenAccount).last().id + 1
        except:
            openacc_last_id =  1
        count_open_obj = data_filter_user_wise(request , OpenAccount , Nature=get_acc).order_by('-Code').first()


        get_Code = code_increment("CA-" , get_acc.Code ,  count_Acc_obj , count_open_obj)


        return JsonResponse({'reponse_type':'success' ,  'data':{'id':get_acc.id , 'gencode':get_Code , 'nature_name':get_acc.Account_Title , 'parent_code':get_acc.Code , 'last_id':last_id , 'openacc_last_id':openacc_last_id} , 'msg':f'Request Success'})
    else:
        return JsonResponse({"reponse_type":'error' , 'msg':'login_not'})




def updateopenaccountApi(request):
    if request.user.is_authenticated:
        get_id = request.GET.get('child_id')
        try:
            get_pro = Employee.objects.get(user=request.user)
            get_openacc = OpenAccount.objects.get(company=get_pro.company , id=get_id)
        except:
            return JsonResponse({"reponse_type":'error' , 'msg':'Account Not Found'})
        
        filter_openacc = OpenAccount.objects.filter(company=get_pro.company , id=get_id)
        serialize = OpenAccountSerializer(filter_openacc , many=True)

      

        return JsonResponse({'reponse_type':'success' ,  'data':serialize.data , 'msg':f'Request Success'})
    else:
        return JsonResponse({"reponse_type":'error' , 'msg':'login_not'})




def shipment_add(request):
    if request.user.is_authenticated and request.user.is_staff:
        if request.method == "POST":

            try:
                get_emp = Employee.objects.get(user=request.user)
            except:
                messages.error(request , 'Employee Profile Not Found')
                return redirect(f'/app/manifest/add/')

            # Create a new manifest
            manifest = Manifest.objects.create(
                user=request.user,
                branche=get_emp.branche,
            )

            # Get lists of all fields for each row
            awb_numbers = request.POST.getlist('awb_number')
            weights = request.POST.getlist('weight')
            pcs_list = request.POST.getlist('pcs')
            shipment_types = request.POST.getlist('shipment_type')
            references = request.POST.getlist('reference')
            countries = request.POST.getlist('country')
            shippers = request.POST.getlist('shipper')
            tpl_cost = request.POST.getlist('tpl_cost')
            delivery_charges = request.POST.getlist('delivery_charges')
            consignees = request.POST.getlist('consignee')
            vendors = request.POST.getlist('vendor')
            sale_accounts = request.POST.getlist('sale_account')
            purchase_accounts = request.POST.getlist('purchase_account')
            ship_date = request.POST.getlist('ship_date')

            total_entries = 0

            success_list = []
            success_count = 0

            error_list = []
            error_count = 0

            
            # Loop through rows and create shipments
            for i in range(len(awb_numbers)):
                if awb_numbers[i]:
                    try:

                        check_awb_already = Shipment.objects.filter(AWB_Number=awb_numbers[i]).exists()

                        if check_awb_already == False:

                            get_vendor = OpenAccount.objects.get(id=vendors[i])
                            get_customer = OpenAccount.objects.get(id=shippers[i])
                            get_sale_account = OpenAccount.objects.get(id=sale_accounts[i])
                            get_purchase_account = OpenAccount.objects.get(id=purchase_accounts[i])

                            get_destination = Destination.objects.get(id=countries[i])

                            get_rate = rate_calulate(vendors[i] , shippers[i] , countries[i] , shipment_types[i]  , weight=weights[i] , tpl_charges=tpl_cost[i])

                            if get_rate['status'] == "success":
                            
                                create_obj = Shipment.objects.create(
                                    user=request.user,
                                    branche=get_emp.branche,
                                    AWB_Number=awb_numbers[i],
                                    Total_Weight=weights[i],
                                    Number_of_Pisces=pcs_list[i],
                                    Type=shipment_types[i],
                                    Reference=references[i],
                                    destination=get_destination,
                                    Third_Party_Courier=get_vendor,
                                    Third_Party_Delivery_charges=float(tpl_cost[i]),
                                    Total_Delivery_charges=float(delivery_charges[i]),
                                    customer=get_customer,
                                    consignee_name=consignees[i],
                                    sale_account=get_sale_account,
                                    purchase_account=get_purchase_account,
                                    manifest=manifest,
                                    Active="Yes",
                                    Shipment_Date=ship_date[i]
                                )


                                log_action(
                                    user=create_obj.user,
                                    obj=create_obj,
                                    action_flag=ADDITION,
                                    message=f"Added By {create_obj.user}"
                                )


                                success_list.append({'awb':awb_numbers[i] , 'msg':'Successfully Added.'})
                                success_count += 1

                            else:
                                get_msg = get_rate['msg']
                                error_list.append({'awb':awb_numbers[i] , 'msg':f'{get_msg}'})
                                error_count += 1

                        else:
                            error_list.append({'awb':awb_numbers[i] , 'msg':f'Awb Already Exists'})
                            error_count += 1

                            
                    except Exception as e:
                        error_list.append({'awb':awb_numbers[i] , 'msg':f'{e}'})
                        error_count += 1

                    total_entries +=1

            
            psrams = {
                'success_list':success_list,
                'success_count':success_count,
                'error_list':error_list,
                'error_count':error_count,
                'total_entries':total_entries,
            }
            return render(request, 'admin/shipment_add_complete.html' , psrams)
        
            # return redirect(f'/app/manifest/add/')  # Redirect after successful submission
      
        else:
            messages.error(request , 'Invalid Request')
            return redirect(f'/app/manifest/add/')
    
    else:
        messages.error(request , 'Sorry User is Not Authenticated')
        return redirect(f'/')



def shipment_add_complete(request):

    total_entries = 4

    success_list = [{'awb':'0232320323' , 'msg':'Successfully Added.'} , {'awb':'0232320323' , 'msg':'Successfully Added.'}]
    success_count = 2

    error_list = [{'awb':'0232320323' , 'msg':'Error asdasdas  Added.'} , {'awb':'0232320323' , 'msg':'Error asdasdas  Added.'}]
    error_count = 2

    psrams = {
        'success_list':success_list,
        'success_count':success_count,
        'error_list':error_list,
        'error_count':error_count,
        'total_entries':total_entries,
    }

    return render(request, 'admin/shipment_add_complete.html' , psrams)


# from django.db.models import Sum, F, FloatField
# from django.db.models.functions import Coalesce

# # Filter shipments where (total_charges - sum of payments) > 0
# shipments_with_balance = Shipment.objects.annotate(
#     total_payments=Coalesce(Sum('shipmentpayment__amount'), 0.0, output_field=FloatField()),
#     balance=F('total_charges') - F('total_payments')
# ).filter(balance__gt=0)



def voucher_add(request , Obj , ObjTrans):
    if request.user.is_authenticated and request.user.is_staff:
        try:
            with transaction.atomic():
                try:
                    get_emp = Employee.objects.get(user=request.user)
                except:
                    return {"call_type":"error" , 'msg': "Employee Profile Not Found"}
                    

                voucher_account = request.POST['voucher_account']
                voucher_method = request.POST['voucher_method']
                description = request.POST['description']
                contractdata = request.POST['contractdata']
                voucher_date = request.POST['date']

                # party_list
                Account = request.POST.getlist('Account') 
                narr = request.POST.getlist('narr')
                account_amount = request.POST.getlist('account_amount')
                acc_chqno = request.POST.getlist('acc_chqno')
                acc_chqdate = request.POST.getlist('acc_chqdate')
                formula_method = request.POST.getlist('formula_method')

                # voucher_account

                try:
                    get_voucher_account = OpenAccount.objects.get(id=voucher_account , Status="Active")
                except:
                    return {"call_type":"error" , 'msg': "Voucher Account Not Found"}

                create_voucher = Obj.objects.create(
                    user=request.user,
                    branche=get_emp.branche,
                    Account=get_voucher_account,
                    Description=description,
                    Signature_image=contractdata,
                    Voucher_Method=voucher_method,
                    Date=voucher_date,
                )

                log_action(
                    user=request.user,
                    obj=create_voucher,
                    action_flag=ADDITION,
                    message=f"Added by {request.user}",
                )

                for a , n , aa , ac , acd , fm in itertools.zip_longest(Account , narr , account_amount , acc_chqno , acc_chqdate , formula_method , fillvalue=""):
                    try:
                        get_account = OpenAccount.objects.get(id=a , Status="Active")
                        create_obj_trans = ObjTrans.objects.create(
                            user=request.user,
                            branche=get_emp.branche,
                            voucher=create_voucher,
                            account=get_account,
                            amount=aa,
                            description=n,
                            ChequeNo=ac,
                            ChequeDate=acd,
                            Method=fm,
                            date=voucher_date
                        )
                        log_action(
                            user=request.user,
                            obj=create_obj_trans,
                            action_flag=ADDITION,
                            message=f"Added by {request.user}",
                        )
                    except:
                        pass

                
                return {"call_type":"success" , 'msg': f"Voucher Saved Successfully Voucher No.{create_voucher}" , 'id':create_voucher.id}
        
        except Exception as e:
            return {"call_type":"error" , 'msg': f"Error Occured: {e}"}
        
    else:
        return {"call_type":"error" , 'msg': "Login Error"}



def voucher_update(request , Obj , ObjTrans , id):
    if request.user.is_authenticated and request.user.is_staff:
        try:
            with transaction.atomic():

                try:
                    get_emp = Employee.objects.get(user=request.user)
                except:
                    return {"call_type":"error" , 'msg': "Employee Profile Not Found"}
                

                try:
                    voucher_obj = Obj.objects.get(id=id)
                except:
                    return {"call_type":"error" , 'msg': "Voucher Not Found"}
                
                    

                voucher_account = request.POST['voucher_account']
                voucher_method = request.POST['voucher_method']
                description = request.POST['description']
                contractdata = request.POST['contractdata']
                voucher_date = request.POST['date']

                # party_list
                transaction_Id = request.POST.getlist('transaction_id') 
                Account = request.POST.getlist('Account') 
                narr = request.POST.getlist('narr')
                account_amount = request.POST.getlist('account_amount')
                acc_chqno = request.POST.getlist('acc_chqno')
                acc_chqdate = request.POST.getlist('acc_chqdate')
                formula_method = request.POST.getlist('formula_method')

                # voucher_account

                try:
                    get_voucher_account = OpenAccount.objects.get(id=voucher_account , Status="Active")
                except:
                    return {"call_type":"error" , 'msg': "Voucher Account Not Found"}

                voucher_old_obj = Obj.objects.get(id=id)
                voucher_obj.Account=get_voucher_account
                voucher_obj.Description=description
                voucher_obj.Signature_image=contractdata
                voucher_obj.Voucher_Method=voucher_method
                voucher_obj.Date=voucher_date
                voucher_obj.save()
            
                change_msg = get_change_message(voucher_old_obj, voucher_obj)

                log_action(
                    user=request.user,
                    obj=voucher_obj,
                    action_flag=CHANGE,
                    message=change_msg,
                )

                for vid ,a , n , aa , ac , acd , fm in itertools.zip_longest(transaction_Id , Account , narr , account_amount , acc_chqno , acc_chqdate , formula_method , fillvalue=""):
                    try:
                        get_account = OpenAccount.objects.get(id=a , Status="Active")

                        if vid != "None":
                            try:
                                old_voucher_trans = ObjTrans.objects.get(id=vid)
                            except:
                                old_voucher_trans = None
                        else:
                            vid = None
                            old_voucher_trans = None
                            
                        create_obj_trans , update_obj_trans = ObjTrans.objects.update_or_create(
                            id=vid,
                            voucher=voucher_obj,
                            defaults={
                                'voucher':voucher_obj,
                                'account':get_account,
                                'amount':aa,
                                'description':n,
                                'ChequeNo':ac,
                                'ChequeDate':acd,
                                'Method':fm,
                                'date':voucher_date
                            }
                        )
                                    
                        if create_obj_trans:
                            log_action(
                                user=request.user,
                                obj=create_obj_trans,
                                action_flag=ADDITION,
                                message=f"Added by {request.user}",
                            )
                        else:
                            if old_voucher_trans:
                                new_voucher_obj = ObjTrans.objects.get(id=vid)
                                change_msg = get_change_message(old_voucher_trans, new_voucher_obj)
                            else:
                                change_msg = "Changes"
                            log_action(
                                user=request.user,
                                obj=update_obj_trans,
                                action_flag=CHANGE,
                                message=change_msg,
                            )
                    except:
                        pass

                
                return {"call_type":"success" , 'msg': f"Voucher Changes Successfully Voucher No.{voucher_obj}" , 'id':voucher_obj.id}
        except Exception as e:
            return {"call_type":"error" , 'msg': f"Error Occured: {e}"}
    
    else:
        return {"call_type":"error" , 'msg': "Login Error"}



def bank_voucher_add(request):
    
    if request.user.has_perm('app.add_bankbook'):
        if request.method == "POST":
            _save = request.POST.get('_save','')
            _addanother = request.POST.get('_addanother','')
            _continue = request.POST.get('_continue','')


            save_finction = voucher_add(request , BankBook , BankVoucherTransaction)
            if save_finction['call_type'] == "success":
                get_id = save_finction['id']
                messages.success(request , save_finction['msg'])

                if _save == "Save":
                    return redirect('/app/bankbook/')
                elif _addanother == "Save and add another":
                    return redirect('/app/bankbook/add/')
                elif _continue == "Save and continue editing":
                    return redirect(f'/app/bankbook/{get_id}/change/')

                
            else:
                messages.error(request , save_finction['msg'])
                return redirect(f'/app/bankbook/add/')
        else:
            messages.error(request , "Invalid Request POST")
            return redirect(f'/app/bankbook/add/')
        
    else:
        messages.error(request , 'Voucher Add Not Allow')
        return redirect(f'/app/bankbook/')





def bank_voucher_update(request, id):
    if request.user.has_perm('app.change_bankbook'):
        if request.method == "POST":

            _save = request.POST.get('_save','')
            _addanother = request.POST.get('_addanother','')
            _continue = request.POST.get('_continue','')

            save_finction = voucher_update(request , BankBook , BankVoucherTransaction , id)
            if save_finction['call_type'] == "success":
                get_id = save_finction['id']
                messages.success(request , save_finction['msg'])

                if _save == "Save":
                    return redirect('/app/bankbook/')
                elif _addanother == "Save and add another":
                    return redirect('/app/bankbook/add/')
                elif _continue == "Save and continue editing":
                    return redirect(f'/app/bankbook/{get_id}/change/')
                
            else:
                messages.error(request , save_finction['msg'])
                return redirect(f'/app/bankbook/add/')
        else:
            messages.error(request , "Invalid Request POST")
            return redirect(f'/app/bankbook/add/')
        
    else:
        messages.error(request , 'Voucher Changes Not Allow')
        return redirect(f'/app/bankbook/')  




def cash_voucher_add(request):
    if request.user.has_perm('app.add_cashbook'):
        if request.method == "POST":
            _save = request.POST.get('_save','')
            _addanother = request.POST.get('_addanother','')
            _continue = request.POST.get('_continue','')

            save_finction = voucher_add(request , CashBook , CashVoucherTransaction)
            if save_finction['call_type'] == "success":
                get_id = save_finction['id']
                messages.success(request , save_finction['msg'])

                if _save == "Save":
                    return redirect('/app/cashbook/')
                elif _addanother == "Save and add another":
                    return redirect('/app/cashbook/add/')
                elif _continue == "Save and continue editing":
                    return redirect(f'/app/cashbook/{get_id}/change/')
                
            else:
                messages.error(request , save_finction['msg'])
                return redirect(f'/app/cashbook/add/')
        else:
            messages.error(request , "Invalid Request POST")
            return redirect(f'/app/cashbook/add/')
        
    else:
        messages.error(request , 'Voucher Add Not Allow')
        return redirect(f'/app/cashbook/')



def cash_voucher_update(request , id):
    if request.user.has_perm('app.change_cashbook'):
        if request.method == "POST":
            _save = request.POST.get('_save','')
            _addanother = request.POST.get('_addanother','')
            _continue = request.POST.get('_continue','')

            save_finction = voucher_update(request , CashBook , CashVoucherTransaction , id)
            if save_finction['call_type'] == "success":
                get_id = save_finction['id']
                messages.success(request , save_finction['msg'])

                if _save == "Save":
                    return redirect('/app/cashbook/')
                elif _addanother == "Save and add another":
                    return redirect('/app/cashbook/add/')
                elif _continue == "Save and continue editing":
                    return redirect(f'/app/cashbook/{get_id}/change/')
                
            else:
                messages.error(request , save_finction['msg'])
                return redirect(f'/app/cashbook/add/')
        else:
            messages.error(request , "Invalid Request POST")
            return redirect(f'/app/cashbook/add/')

    else:
        messages.error(request , 'Voucher Changes Not Allow')
        return redirect(f'/app/cashbook/')


def voucher_transaction_del_ajax(request):
    if request.user.is_authenticated and request.user.is_staff:
        if request.method == "POST":
            get_trans_id = request.POST['trans_id']
            get_call_for = request.POST['get_call_for']

            if get_call_for == "Bank":
                if request.user.has_perm('app.delete_bankvouchertransaction'):
                    OBJ = BankVoucherTransaction
                else:
                    return JsonResponse({'response':'error' , 'msg':'Not Allow Bank Transaction Delete'})
            else:
                if request.user.has_perm('app.delete_cashvouchertransaction'):
                    OBJ = CashVoucherTransaction
                else:
                    return JsonResponse({'response':'error' , 'msg':'Not Allow Cash Transaction Delete'})

            try:

                get_obj = OBJ.objects.get(id=get_trans_id)
                get_obj.delete()
                return JsonResponse({'response':'success' , 'msg':f'Transaction Deleted ID:{get_trans_id}'})
            except:
                return JsonResponse({'response':'error' , 'msg':'Transaction Not found'})
            
        else:
            return JsonResponse({'response':'error' , 'msg':'Invalid Request Method'})
    else:
        return JsonResponse({'response':'error' , 'msg':'Authentcation Error'})
    




def adjustment_voucher_add(request , trans_id , v_id , v_type):
    if request.user.has_perm('app.add_adjustmentinvoice'):

        try:
            get_emp = Employee.objects.get(user=request.user)
        except:
            return HttpResponse("Employee Profile Not Found")
        
        if v_type == "bank":
            try:
                get_trans = BankVoucherTransaction.objects.get(id=trans_id , voucher__id=v_id)
                get_Adj_inv = AdjustmentInvoice.objects.filter(party_voucher_for_bank=get_trans , party_of_adjustment=get_trans.account).last()
            except:
                messages.error(request , 'Bank Voucher Transaction not Found')
                return redirect(f'/app/bankbook/{v_id}/change/')
            
        elif v_type == "cash":
            try:
                get_trans = CashVoucherTransaction.objects.get(id=trans_id , voucher__id=v_id)
                get_Adj_inv = AdjustmentInvoice.objects.filter(party_voucher_for_cash=get_trans , party_of_adjustment=get_trans.account).last()
            except:
                messages.error(request , 'Cash Voucher Transaction not Found')
                return redirect(f'/app/cashbook/{v_id}/change/')
        else:
            messages.error(request , 'Voucher Type Wrong Please Fix This')
            return redirect(f'/')
        


        get_all_open_acc = data_filter_user_wise(request , OpenAccount , Status="Active") 

        if get_trans.account.Account_type  == "Vendor":
            all_unpaid_invoice = filter_unpaid_invoice(PurchaseInvoice , "Purchase" ,  request ,  Party=get_trans.account)
            invo_type = "PurchaseInvoice"

        elif get_trans.account.Account_type  == "Customer":
            all_unpaid_invoice = filter_unpaid_invoice(SaleInvoice , "Sale",  request , Party=get_trans.account)
            invo_type = "SaleInvoice"

        else:
            all_unpaid_invoice = None
            invo_type = ""


        get_all_unpaid_adjustment = filter_unpaid_adjustment_invoice(request ,  status="unpaid",party_of_adjustment=get_trans.account , adjust_type="Advance")

        get_all_unpaid_shipemt = filter_unpaid_shipment_invoice(Shipment ,  request ,  status="unpaid", customer=get_trans.account)

        get_all_opening_inv = filter_unpaid_Openinig_invoice(OpeningBills ,  request ,  status="unpaid", Party=get_trans.account)



        all_unpaid_invoice = all_unpaid_invoice.annotate(sort_date=F('invoice_date'))
        get_all_unpaid_adjustment = get_all_unpaid_adjustment.annotate(sort_date=F('date'))
        get_all_unpaid_shipemt = get_all_unpaid_shipemt.annotate(sort_date=F('Shipment_Date'))
        get_all_opening_inv = get_all_opening_inv.annotate(sort_date=F('date'))

    
        def normalize_date(d):
            if isinstance(d, date) and not isinstance(d, datetime):
                return datetime.combine(d, datetime.min.time())
            return d


        combined_invoices = sorted(
            chain(
                all_unpaid_invoice,
                get_all_unpaid_adjustment,
                get_all_unpaid_shipemt,
                get_all_opening_inv
            ),
            key=lambda x: normalize_date(x.sort_date),
            reverse=False
        )
        



        # print("unpaid invoice" , get_all_unpaid_adjustment)

        if request.method == "POST":
            
            try:
                with transaction.atomic():
                    adjust_type = request.POST.get('adjust_type')
                    income_tax_acc = request.POST.get('income_tax_acc')
                    income_tax_val = request.POST.get('income_tax_val' , 0)
                    short_payment_acc = request.POST.get('short_payment_acc')
                    short_payment_val = request.POST.get('short_payment_val' , 0)
                    excess_payment_acc = request.POST.get('excess_payment_acc')
                    excess_payment_val = request.POST.get('excess_payment_val' , 0)
                    adjust_date = request.POST.get('adjust_date')

                    

                    adjust_select = request.POST.getlist('adjust_select')
                    inv_id_val = request.POST.getlist('inv_id_val')
                    adjust_amount = request.POST.getlist('adjust_amount')
                    adjust_module = request.POST.getlist('adjust_module')

                
                

                    if v_type == "bank":
                        _party_voucher_for_bank = get_trans
                        _party_voucher_for_cash = None
                        ad_v_type = "Bank"

                    elif v_type == "cash":
                        _party_voucher_for_bank = None
                        _party_voucher_for_cash = get_trans 
                        ad_v_type = "Cash"
                    else:
                        messages.error(request , 'Voucher Type Wrong Please Fix This')
                        return redirect(f'/')
                    
                    try:
                        get_income_tax_acc = OpenAccount.objects.get(id=income_tax_acc , Status="Active")
                    except Exception as e:
                        get_income_tax_acc = None
                    
                    try:
                        get_short_pay_acc = OpenAccount.objects.get(id=short_payment_acc , Status="Active")
                    except Exception as e:
                        get_short_pay_acc = None
                    
                    try:
                        get_excess_acc = OpenAccount.objects.get(id=excess_payment_acc , Status="Active")
                    except Exception as e:
                        get_excess_acc = None


                
                    create_invoice = AdjustmentInvoice.objects.create(
                        user=request.user,
                        branche=get_emp.branche,
                        party_voucher_for_bank=_party_voucher_for_bank,
                        party_voucher_for_cash=_party_voucher_for_cash,
                        party_of_adjustment=get_trans.account,
                        income_tax_Ac=get_income_tax_acc,
                        short_payment_Ac=get_short_pay_acc,
                        excess_payment_Ac=get_excess_acc,
                        voucher_type=ad_v_type,
                        date=adjust_date,
                        income_tax=income_tax_val,
                        short_payment=short_payment_val,
                        excess_payment=excess_payment_val,
                        adjust_type=adjust_type,

                    )

                    log_action(
                        user=request.user,
                        obj=create_invoice,
                        action_flag=ADDITION,
                        message=f"Added By {request.user}"
                    )

                

                    if adjust_type == "Against Invoice":

                        for ac , i_id , a_amt , a_mod in itertools.zip_longest(adjust_select , inv_id_val , adjust_amount , adjust_module):

                            if a_mod == "purchaseinvoice" or a_mod == "saleinvoice":
                                if get_trans.account.Account_type  == "Vendor":
                                    try:
                                        get_adjust_inv_p = PurchaseInvoice.objects.get(id=i_id ,  Party=get_trans.account)
                                        get_adjust_inv_s = None
                                    except:
                                        get_adjust_inv_p = None
                                        get_adjust_inv_s = None

                                elif  get_trans.account.Account_type  == "Customer":
                                    try:
                                        get_adjust_inv_s = SaleInvoice.objects.get(id=i_id ,  Party=get_trans.account)
                                        get_adjust_inv_p = None
                                    except:
                                        get_adjust_inv_s = None
                                        get_adjust_inv_p = None
                                else:
                                    get_adjust_inv_s = None
                                    get_adjust_inv_p = None
                                
                

                                if get_adjust_inv_p:
                                    inv_bal = get_adjust_inv_p.Balance_num()
                                elif get_adjust_inv_s:
                                    inv_bal = get_adjust_inv_s.Balance_num()
                                else:
                                    inv_bal = 0
                                
                                if get_adjust_inv_p or get_adjust_inv_s:
                               
                                    if float(a_amt) > 0 and inv_bal > 0:

                                        create_adjustment_payment = AdjustmentDetail.objects.create(
                                            user=request.user,
                                            branche=get_emp.branche,
                                            adjustment=create_invoice,
                                            purchase_invoice=get_adjust_inv_p,
                                            sales_invoice=get_adjust_inv_s,
                                            adjust_amount=float(a_amt),
                                        )
                                        log_action(
                                            user=request.user,
                                            obj=create_adjustment_payment,
                                            action_flag=ADDITION,
                                            message=f"Added By {request.user}"
                                        )


                            elif a_mod == "shipment":
                            
                                if  get_trans.account.Account_type  == "Customer":
                                    try:
                                        get_adjust_inv_s = Shipment.objects.get(id=i_id ,  customer=get_trans.account)
                                        inv_bal = get_adjust_inv_s.Balance_num()
                                    except:
                                        inv_bal = 0
                                        get_adjust_inv_s = None
                                else:
                                    inv_bal = 0
                                    get_adjust_inv_s = None
                                

                                if get_adjust_inv_s:
                                    if float(a_amt) > 0 and inv_bal > 0:
                                        create_adjustment_payment = AdjustmentDetail.objects.create(
                                            user=request.user,
                                            branche=get_emp.branche,
                                            adjustment=create_invoice,
                                            shipment_invoice=get_adjust_inv_s,
                                            adjust_amount=float(a_amt),
                                        )
                                        log_action(
                                            user=request.user,
                                            obj=create_adjustment_payment,
                                            action_flag=ADDITION,
                                            message=f"Added By {request.user}"
                                        )


                            elif a_mod == "adjustmentinvoice":
                        
                                try:
                                    ad_invo = AdjustmentInvoice.objects.get(id=i_id)
                                    inv_bal = ad_invo.Balance_num()
                                except:
                                    inv_bal = 0
                                    ad_invo = None
                                

                                if ad_invo:
                                    if float(a_amt) > 0 and inv_bal > 0:

                                        create_adjustment_to_be_payment = AdjustmentDetail.objects.create(
                                            user=request.user,
                                            branche=get_emp.branche,
                                            adjustment=create_invoice,
                                            adjustment_invoice=ad_invo,
                                            adjust_amount=float(a_amt),
                                        )

                                        log_action(
                                            user=request.user,
                                            obj=create_adjustment_to_be_payment,
                                            action_flag=ADDITION,
                                            message=f"Added By {request.user}"
                                        )


                            elif a_mod == "openaccount":
                                try:
                                    ad_invo = OpeningBills.objects.get(id=i_id , Party=get_trans.account)
                                    inv_bal = ad_invo.Balance_num()
                                except:
                                    inv_bal = 0
                                    ad_invo = None
                                

                                if ad_invo:
                                    if float(a_amt) > 0 and inv_bal > 0:

                                        create_adjustment_to_be_payment = AdjustmentDetail.objects.create(
                                            user=request.user,
                                            branche=get_emp.branche,
                                            adjustment=create_invoice,
                                            openingbills=ad_invo,
                                            adjust_amount=float(a_amt),
                                        )

                                        log_action(
                                            user=request.user,
                                            obj=create_adjustment_to_be_payment,
                                            action_flag=ADDITION,
                                            message=f"Added By {request.user}"
                                        )


                    save_type = request.POST.get('save_type','')
                    
                    if save_type == "Save":
                        return JsonResponse({"success": True , 'msg':'Adjustment Saved Successfully'})
                    elif save_type == "Save & Print":
                        return JsonResponse({"success": True , 'msg':'Print' , 'inv_id':create_invoice.id})
                    else:
                        return JsonResponse({"success": True , 'msg':'Adjustment Saved Successfully'})

            except Exception as e:
                return JsonResponse({"success": False , 'msg':f"Error Occured: {e}"})

        params = {
            'get_all_open_acc':get_all_open_acc,
            'all_unpaid_invoice':all_unpaid_invoice,
            'get_all_unpaid_adjustment':get_all_unpaid_adjustment,
            'get_all_unpaid_shipemt':get_all_unpaid_shipemt ,
            'get_trans':get_trans,
            'invo_type':invo_type,
            'combined_invoices':combined_invoices
        }
        return render(request , "admin/adjustment_add.html" , params)
    
        
    else:
        messages.error(request , 'Voucher Add Not Allow')
        return redirect(f'/app/bankbook/')




def invoice_aging_reports(request):
    if not request.user.is_authenticated:
        messages.error(request , 'Sorry User is Not Authenticated')
        return redirect(f'/')
    
    try:
        get_emp = Employee.objects.get(user=request.user)
    except:
        return HttpResponse("Employee Profile Not Found")
    
    skip_keys = ["is_download", "format", "page"]

    query_string = "&".join([
        f"{key}={value}" 
        for key, value in request.GET.items() 
        if key not in skip_keys
    ])
    
    party_id = request.GET.get('party_id','')
    Branche_id = request.GET.get('branche', '')
    date_from = request.GET.get('date_from','')
    date_to = request.GET.get('date_to','')
    search_query = request.GET.get('search_query','')
    invoice_status = request.GET.get('invoice_status','all')
    is_download = request.GET.get('is_download' , 'No')

   

    get_party = OpenAccount.objects.filter(id=party_id).first() if party_id else None
    get_brance = Branche.objects.filter(id=Branche_id).first() if Branche_id else None


   
    invoice_filters = {}
    adjustment_filters = {}
    shipment_filters = {}
    opening_bill_filter = {}

    # Branch filter
    if get_brance:
        invoice_filters['branche'] = get_brance
        adjustment_filters['branche'] = get_brance
        shipment_filters['branche'] = get_brance
        opening_bill_filter['branche']  = get_brance

    # Party filter
    if get_party:
        invoice_filters['Party'] = get_party
        adjustment_filters['party_of_adjustment'] = get_party
        shipment_filters['customer'] = get_party  # apne model ke hisaab se change karein
        opening_bill_filter['Party'] = get_party



    if date_from:
        date_from = datetime.strptime(date_from, "%Y-%m-%d")
        invoice_filters['invoice_date__gte'] = date_from
        adjustment_filters['date__gte'] = date_from
        shipment_filters['Shipment_Date__date__gte'] = date_from
        opening_bill_filter['date__gte'] = date_from

    if date_to:
        date_to = datetime.strptime(date_to, "%Y-%m-%d")
        invoice_filters['invoice_date__lte'] = date_to
        adjustment_filters['date__lte'] = date_to
        shipment_filters['Shipment_Date__date__lte'] = date_to
        opening_bill_filter['date__lte'] = date_to

   


    get_all_open_acc = data_filter_user_wise(request , OpenAccount , Status="Active") 
    get_all_open_acc_branch = data_filter_branch_data(request) 

    if get_party:
        all_purchase_unpaid_invoice = filter_unpaid_invoice(PurchaseInvoice ,  "Purchase" , request , status=invoice_status,  **invoice_filters).filter(Q(Voucher_Number__icontains=search_query) | Q(Comments__icontains=search_query))

        all_sale_unpaid_invoice = filter_unpaid_invoice(SaleInvoice , "Sale" , request ,  status=invoice_status, **invoice_filters).filter(Q(Voucher_Number__icontains=search_query) | Q(Comments__icontains=search_query))
    

        get_all_unpaid_adjustment = filter_unpaid_adjustment_invoice(request , status=invoice_status, adjust_type="Advance" , **adjustment_filters).filter(Q(voucher_number__icontains=search_query))

        get_all_unpaid_shipemt = filter_unpaid_shipment_invoice(Shipment , request ,  status=invoice_status, **shipment_filters).filter(Q(AWB_Number__icontains=search_query) | Q(CN_NUMBER__icontains=search_query) )

        get_all_Opening_Bill = filter_unpaid_Openinig_invoice(OpeningBills , request ,  status=invoice_status, **opening_bill_filter).filter(Q(bill_no__icontains=search_query) | Q(tran_no__icontains=search_query) )

        all_purchase_unpaid_invoice = all_purchase_unpaid_invoice.annotate(sort_date=F('invoice_date'))
        all_sale_unpaid_invoice = all_sale_unpaid_invoice.annotate(sort_date=F('invoice_date'))
        get_all_unpaid_adjustment = get_all_unpaid_adjustment.annotate(sort_date=F('date'))
        get_all_unpaid_shipemt = get_all_unpaid_shipemt.annotate(sort_date=F('Shipment_Date'))
        get_all_Opening_Bill = get_all_Opening_Bill.annotate(sort_date=F('date'))


        def normalize_date(d):
            if isinstance(d, date) and not isinstance(d, datetime):
                return datetime.combine(d, datetime.min.time())
            return d


        combined_invoices = sorted(
            chain(
                all_purchase_unpaid_invoice,
                all_sale_unpaid_invoice,
                get_all_unpaid_adjustment,
                get_all_unpaid_shipemt,
                get_all_Opening_Bill,
            ),
            key=lambda x: normalize_date(x.sort_date),
            reverse=True
        )
        


        purchase_qs = all_purchase_unpaid_invoice.values(
            'invoice_total', 'total_adjusted', 'balance', 'sort_date'
        )
        sale_qs = all_sale_unpaid_invoice.values(
            'invoice_total', 'total_adjusted', 'balance', 'sort_date'
        )
        adjust_qs = get_all_unpaid_adjustment.values(
            'invoice_total', 'total_adjusted', 'balance', 'sort_date'
        )
        shipment_qs = get_all_unpaid_shipemt.values(
            'invoice_total', 'total_adjusted', 'balance', 'sort_date'
        )

        opening_bill_qs =  get_all_Opening_Bill.values(
            'invoice_total', 'total_adjusted', 'balance', 'sort_date'
        )

        combined_qs = purchase_qs.union(sale_qs, adjust_qs, shipment_qs , opening_bill_qs)

        overall_total = combined_qs.aggregate(
            over_all_invoice_total=Coalesce(Sum('invoice_total', output_field=DecimalField()), Decimal(0)),
            over_all_total_adjusted=Coalesce(Sum('total_adjusted', output_field=DecimalField()), Decimal(0)),
            over_all_balance=Coalesce(Sum('balance', output_field=DecimalField()), Decimal(0)),
            
        )


        # Format each number with commas
        for key, value in overall_total.items():
            if value:
                overall_total[key] = f"{value:,.2f}"   # 2 decimal places
    
    else:
        combined_invoices = []
        overall_total = {
            'over_all_invoice_total': "0.00",
            'over_all_total_adjusted': "0.00",
            'over_all_balance': "0.00",
        }

    # Pagination
    if is_download == "Yes":

        params = {
            'combined_invoices':combined_invoices,
            'query_string':query_string,
            'a':get_party,
            'branch':get_brance,
            'overall_total':overall_total,

        }

        return params
    else:
        paginator = Paginator(combined_invoices, per_page=100)
        page_number = request.GET.get('page' , 1)
        page_obj = paginator.get_page(page_number)
        last_page = paginator.num_pages
        all_invoices = page_obj.object_list


        params = {
            'get_all_open_acc':get_all_open_acc,
            'combined_invoices':all_invoices,
            'get_all_open_acc_branch':get_all_open_acc_branch,
            'paginator':paginator,'page_obj':page_obj,'page_number':int(page_number),
            'last_page':int(last_page),
            'query_string':query_string,
            'a':get_party,
            'branch':get_brance,
            'overall_total':overall_total,
            
            
        }

        return render(request , 'admin/invoice_aging_reports.html' , params)
    



from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Font
from decimal import Decimal


def export_invoice_aging_excel(request):

    # 🔹 Same logic call karein jo report me hai
    response = invoice_aging_reports(request)
    data = response['combined_invoices']
    totals = response['overall_total']
    party_details = response['a']
    filter_data = response['query_string']


    wb = Workbook()
    ws = wb.active
    ws.title = "Invoice Aging Report"

    # Header
    client_headers = [
        f"Party : {party_details.Account_Name} | {party_details.Code} | {party_details.Account_type}",
    ] 
    ws.append(client_headers)

    for cell in ws[1]:
        cell.font = Font(bold=True , size=20)

    filter_headers = [
        f"Filter : {filter_data}",
    ] 

    ws.append(filter_headers)

    headers = [
        "Date",
        "Voucher / Ref",
        "Type",
        "Details",
        "Invoice Total",
        "Adjusted",
        "Balance",
        "Due Date"
    ]

    ws.append(headers)

    for cell in ws[3]:
        cell.font = Font(bold=True)

    # Data Rows
    for obj in data:
        ws.append([
            str(obj.invoicecommondetails()['date']),
            obj.invoicecommondetails()['invoice_no'] ,
            obj.invoicecommondetails()['invoice_type'],
            obj.invoicecommondetails()['invoice_details'],
            obj.invoicecommondetails()['invoice_amount'],
            obj.Pay_Amount(),
            obj.Balance(),
            str(obj.invoicecommondetails()['due_date'])
        ])

    # Totals Row
    ws.append([])
    ws.append([
        "TOTAL",
        "",
        "",
        "",
        totals['over_all_invoice_total'],
        totals['over_all_total_adjusted'],
        totals['over_all_balance'],
        "",
    ])

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    response['Content-Disposition'] = 'attachment; filename="invoice_aging_report.xlsx"'

    wb.save(response)

    return response



from django.template.loader import get_template
from xhtml2pdf import pisa
from django.http import HttpResponse


def export_invoice_aging_pdf(request):

    response = invoice_aging_reports(request)
    last_com = data_filter_user_wise(request, Company).last()
    context = response
    context['request'] = request
    context['company'] = last_com
    context['currency'] = last_com.currency_type.Currency_name
    

    template = get_template("admin/invoice_aging_pdf.html")
    html = template.render(context)

    pdf = pisa.CreatePDF(html)

    if pdf.err:
        return HttpResponse("PDF generation error")

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="invoice_aging_report.pdf"'
    response.write(pdf.dest.getvalue())

    return response




def adjustment_voucher_delete(request , v_id):

    if not request.user.is_authenticated:
        messages.error(request , 'Sorry User is Not Authenticated')
        return redirect(f'/')
    
    if request.user.has_perm('app.delete_adjustmentinvoice'):
        
        try:
            get_emp = Employee.objects.get(user=request.user , status="Active")
        except:
            messages.error(request , 'Error Employee Profile Not Found')
            return redirect('/')
        try:
            get_adjustment = AdjustmentInvoice.objects.get(branche=get_emp.branche, id=v_id)
        except:
            messages.error(request , 'Adjustment Invoice Not Found')
            return HttpResponseRedirect(request.META.get('HTTP_REFERER', '/'))
        
        if request.method == "POST":
            
            get_adjustment.delete()
            return JsonResponse({"success": True , 'msg':'Adjustment Deleted Successfully'})

        adjustment_ct = ContentType.objects.get_for_model(AdjustmentInvoice)
        all_jE = JournalEntry.objects.filter(voucher_type=adjustment_ct, voucher_id=get_adjustment.id)
        get_all_details = AdjustmentDetail.objects.filter(adjustment=get_adjustment)

        params = {
            'adjustment':get_adjustment,
            'all_jE':all_jE,
            'get_all_details':get_all_details
        }
        return render(request , 'admin/adjustment_delete.html' , params)
    else:
        messages.error(request , 'Adjustment Invoice Delete Not Allow')
        return HttpResponseRedirect(request.META.get('HTTP_REFERER', '/'))



from django.contrib.auth.decorators import login_required
from xhtml2pdf import pisa
import io

@login_required
def adjustment_invoice_view(request, adjustment_id):
    """View to display adjustment invoice in HTML format"""
    try:
        # Get the adjustment invoice
        adjustment = data_filter_user_wise(request, AdjustmentInvoice , id=adjustment_id).get(id=adjustment_id)
        
        # Get company details (assuming single company)
        company = data_filter_user_wise(request , Company).first()
        
        # Get adjustment details
        adjustment_details = data_filter_user_wise(request , AdjustmentDetail , adjustment=adjustment)
        
        # Calculate totals
        context = {
            'adjustment': adjustment,
            'company': company,
            'adjustment_details': adjustment_details,
            'title': f'Adjustment Invoice - {adjustment.voucher_number}',
        }
        
        return render(request, 'admin/adjustment_invoice.html', context)
        
    except Exception as e:
        return HttpResponse(f"Error loading invoice: {str(e)}", status=500)


@login_required
def adjustment_invoice_pdf(request, adjustment_id):
    """Generate PDF version of adjustment invoice"""
    try:
        # Get the adjustment invoice
        adjustment = get_object_or_404(AdjustmentInvoice, id=adjustment_id)
        
        # Get company details
        company = data_filter_user_wise(request, Company).last()
        
        # Get adjustment details
        adjustment_details = AdjustmentDetail.objects.filter(adjustment=adjustment)
        
        # Prepare context
        context = {
            'adjustment': adjustment,
            'company': company,
            'adjustment_details': adjustment_details,
            'title': f'Adjustment Invoice - {adjustment.voucher_number}',
        }
        
        # Render HTML template
        html_string = render_to_string('admin/adjustment_invoice.html', context)
        
        # Create PDF
        pdf_file = io.BytesIO()
        pisa_status = pisa.CreatePDF(html_string, dest=pdf_file)
        
        if pisa_status.err:
            return HttpResponse('Error generating PDF', status=500)
        
        # Prepare response
        pdf_file.seek(0)
        response = HttpResponse(pdf_file.read(), content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="adjustment_invoice_{adjustment.voucher_number}.pdf"'
        
        return response
        
    except Exception as e:
        return HttpResponse(f"Error generating PDF: {str(e)}", status=500)


@login_required
def adjustment_invoice_print(request, adjustment_id):
    """Redirect to invoice view with print parameter"""
    return adjustment_invoice_view(request, adjustment_id)




def je_report(request):
    if request.user.is_staff or request.user.is_superuser:
        from_date = request.GET.get('from_date')
        to_date = request.GET.get('to_date')
        Account_id = request.GET.get('id')

        try:
            get_emp = Employee.objects.get(user=request.user , status="Active")
        except:
            messages.error(request , 'Error Employee Profile Not Found')
            return redirect('/')
        
        if get_emp.Report_lock == "Yes":
            messages.error(request , 'Report Access Not Allow')
            return redirect('/')
        else:

            account_list = []
            if request.GET and from_date and to_date:
                form_date_obj = datetime.strptime(from_date , '%Y-%m-%d')
                one_date = timedelta(days=1)
                opening_date = form_date_obj - one_date

                if Account_id:
                    all_acc = data_filter_user_wise(request , OpenAccount , id=Account_id)
                else:
                    all_acc = data_filter_user_wise(request , OpenAccount)
                
                all_acc_form  = AccountFilter(request.GET , queryset=all_acc)

                all_acc_form_qs = all_acc_form.qs
                

                for i in all_acc_form_qs:
                    opening_bal = i.Open_Balance(form_date_obj.date())
                    filter_all_je_account_wise = data_filter_user_wise(request , JournalEntry , account=i)
                    filter_je_data = JeReportFilter(request.GET , queryset=filter_all_je_account_wise.order_by('created_at') ,  request=request)
                    acc = OpenAccount.objects.filter(id=i.id).last()
                    acc.opening = opening_bal
                    acc.je_data = filter_je_data.qs
                    account_list.append(acc)
            else:
                opening_date = "00-00-0000"
                all_acc = OpenAccount.objects.none()
                all_acc_form  = AccountFilter(request.GET , queryset=all_acc)


            filterclass =  JeReportFilter(request.GET ,  request=request)

            all_account = data_filter_user_wise(request , OpenAccount)
            
            if Account_id:
                Account_id_int = int(Account_id)
            else:
                Account_id_int = Account_id

            params =  {'all_acc_form':all_acc_form ,  "filterclass":filterclass , 'opening_date':opening_date , 'account_list':account_list , 'all_account':all_account , 'Account_id':Account_id_int}
            return render(request,  'admin/je_report.html' , params)
    
    else:
        return redirect("/")





def shipper_invoice(request):
    if request.user.is_staff or request.user.is_superuser:
        from_date = request.GET.get('from_date')
        to_date = request.GET.get('to_date')
        Account_id = request.GET.get('id')
        get_invoice_status  = request.GET.get('invoice_status' , 'Both')

        grand_total_amount = 0
        grand_total_adjusted = 0
        grand_total_balance = 0

        try:
            get_emp = Employee.objects.get(user=request.user , status="Active")
        except:
            messages.error(request , 'Error Employee Profile Not Found')
            return redirect('/')
        
        if get_emp.Report_lock == "Yes":
            messages.error(request , 'Report Access Not Allow')
            return redirect('/')
        else:

            account_list = []
            if request.GET and from_date and to_date:
                form_date_obj = datetime.strptime(from_date , '%Y-%m-%d')
                one_date = timedelta(days=1)
                opening_date = form_date_obj - one_date

                if Account_id:
                    all_acc = data_filter_user_wise(request , OpenAccount , id=Account_id , Account_type="Customer")
                else:
                    all_acc = data_filter_user_wise(request , OpenAccount , Account_type="Customer")
                
                all_acc_form  = AccountFilter(request.GET , queryset=all_acc)

                all_acc_form_qs = all_acc_form.qs
                
                
                
                for i in all_acc_form_qs:
                    
                    filter_all_invoice_account_wise = data_filter_user_wise(request , Shipment , customer=i)

                    filter_je_data = InvoiceFilter(request.GET , queryset=filter_all_invoice_account_wise.order_by('Shipment_Date'))
                    acc = OpenAccount.objects.filter(id=i.id).last()
                    all_crv = CashVoucherTransaction.objects.filter(account=i , voucher__Voucher_Method="Receipt Voucher" , date__gte=from_date , date__lte=to_date).aggregate(total=Sum('amount'))

                    all_brv = BankVoucherTransaction.objects.filter(account=i , voucher__Voucher_Method="Receipt Voucher" , date__gte=from_date , date__lte=to_date).aggregate(total=Sum('amount'))

                    if all_crv['total']:
                        all_crv = all_crv['total']
                    else:
                        all_crv = 0

                    
                    if all_brv['total']:
                        all_brv = all_brv['total']
                    else:
                        all_brv = 0

                    sum_of_Rv = float(all_crv + all_brv) 

                    invoice_data = []
                    invoice_status = get_invoice_status
                    total_amount = 0
                    total_adjusted = 0
                    total_balance = 0
                    for s in filter_je_data.qs:
                        if sum_of_Rv > s.Total_Delivery_charges:
                            s.adjust = numberformet(s.Total_Delivery_charges) 
                            s.balance = 0.00

                            s.adjust_num = s.Total_Delivery_charges
                            s.balance_num = 0.00
                            if invoice_status == "Paid":
                                total_amount += s.Total_Delivery_charges
                                total_adjusted += s.adjust_num
                                total_balance += 0.00
                                invoice_data.append(s)

                            sum_of_Rv -= float(s.Total_Delivery_charges) 
                        else:
                            bal = float(s.Total_Delivery_charges) - sum_of_Rv
                            s.adjust = numberformet(sum_of_Rv)
                            s.balance = numberformet(bal)
                            s.adjust_num = sum_of_Rv
                            s.balance_num = bal
                            if invoice_status == "Unpaid":
                                total_amount += s.Total_Delivery_charges
                                total_adjusted += s.adjust_num
                                total_balance += s.balance_num
                                invoice_data.append(s)
                            sum_of_Rv -= sum_of_Rv

                        if invoice_status == "Both":

                            total_amount += s.Total_Delivery_charges
                            total_adjusted += s.adjust_num
                            total_balance += s.balance_num
                            
                            invoice_data.append(s)

                    acc.invoice_data = invoice_data
                    acc.total_amount = numberformet(total_amount)
                    acc.total_adjusted = numberformet(total_adjusted)
                    acc.total_balance = numberformet(total_balance)

                    grand_total_amount += total_amount
                    grand_total_adjusted += total_adjusted
                    grand_total_balance += total_balance
                    account_list.append(acc)
            else:
                opening_date = "00-00-0000"
                all_acc = OpenAccount.objects.none()
                all_acc_form  = AccountFilter(request.GET , queryset=all_acc)

            filterclass =  InvoiceFilter(request.GET)

            all_account = data_filter_user_wise(request , OpenAccount)
            
            if Account_id:
                Account_id_int = int(Account_id)
            else:
                Account_id_int = Account_id
     
            params =  {'all_acc_form':all_acc_form ,  "filterclass":filterclass , 'opening_date':opening_date , 'account_list':account_list , 'all_account':all_account , 'Account_id':Account_id_int , 'grand_total_amount':numberformet(grand_total_amount) , 'grand_total_adjusted':numberformet(grand_total_adjusted) , 'grand_total_balance' :numberformet(grand_total_balance) , 'get_invoice_status':get_invoice_status}
            return render(request,  'admin/invoice_pdf.html' , params)
    
    else:
        return redirect("/")



@csrf_exempt
def get_destinations_by_third_party(request):
    if request.user.is_staff or request.user.is_superuser:
        third_party_id = request.GET.get('third_party_id')
        
        try:
            get_emp = Employee.objects.get(user=request.user , status="Active")
        except:
            return JsonResponse({'error':'Error Employee Profile Not Found'} , status=400)

        try:
            get_tpl = OpenAccount.objects.get(id=third_party_id)
        except:
            return JsonResponse({'error':'Error Third Party Profile Not Found'} , status=400)
        
        if not third_party_id:
            return JsonResponse({'error': 'Third party ID is required'}, status=400)

        try:
            vendor_rating = VendorRating.objects.get(Third_Party_Courier=get_tpl)
            calculate_type = vendor_rating.calculate_type

            if calculate_type == 'Country Wise':
                # Get unique Destination objects from RateTemplate
                destinations = Destination.objects.filter(
                    id__in=RateTemplate.objects.filter(
                        Vendor_Rating=vendor_rating,
                        destination__isnull=False
                    ).values_list('destination', flat=True).distinct()
                )
                destination_data = [{'id': dest.id, 'name': dest.name} for dest in destinations]

                return JsonResponse({'type': 'Country Wise', 'destinations': destination_data})

            elif calculate_type == 'Zone Wise':
                zones = Zone.objects.filter(
                    id__in=RateTemplate.objects.filter(
                        Vendor_Rating=vendor_rating,
                        Zone__isnull=False
                    ).values_list('Zone', flat=True).distinct()
                ).distinct()

                zone_data = []
                for zone in zones:
                    countries = ZoneCountry.objects.filter(zone=zone).select_related('country')
                    country_list = [{'id': c.country.id, 'name': c.country.name} for c in countries]

                    zone_data.append({
                        'id': zone.id,
                        'title': zone.Zone_title,
                        'countries': country_list
                    })

                return JsonResponse({'type': 'Zone Wise', 'zones': zone_data})


            else:
                return JsonResponse({'error': 'Invalid calculate type'}, status=400)

        except VendorRating.DoesNotExist:
            return JsonResponse({'error': 'Rating not Found'}, status=404)
        
    return JsonResponse({'error':'User Error'} , status=400)







def check_awb_no(request):
    if request.user.is_authenticated and request.user.is_staff:
        awvb_id =  request.GET.get('awb')
        try:
            get_emp = Employee.objects.get(user=request.user , status="Active")
        except:
            return JsonResponse({"reponse_type":'error' , 'msg':'Employee Profile Not Found'})
        
        count_Acc_obj = Shipment.objects.filter(AWB_Number=awvb_id).exists()

        if count_Acc_obj:
            return JsonResponse({"reponse_type":'error' , 'msg':f'Awb No Already Exist "{awvb_id}"'})
        else:
            return JsonResponse({'reponse_type':'success' , 'msg':f'AWB No is Valid'})
    else:
        return JsonResponse({"reponse_type":'error' , 'msg':'Auth Access Error'})
    





from django.http import JsonResponse
from django.template.loader import render_to_string
from django.db.models import Sum, Q
from decimal import Decimal
from django.shortcuts import get_object_or_404


def accounts_tree(request):
    """Accounts Tree View"""
    branches = data_filter_branch_data(request)
    
    # Get root accounts (accounts without parent)
    root_accounts = Accounts.objects.filter(Control_Account__isnull=True)

    try:
        get_first_je_date = JournalEntry.objects.all().first().created_at
    except:
        get_first_je_date = ''
    
    
    context = {
        'branches': branches,
        'root_accounts': root_accounts,
        'page_title': 'Chart of Accounts - Tree View',
        'get_first_je_date':get_first_je_date
    }

    

    return render(request, 'admin/trial_balance_tree.html', context)


def accounts_tree_api(request):
    """API endpoint for accounts tree data with debit/credit breakdown"""
    if request.method == 'GET':
        # try:
        branch_id = request.GET.get('branch')
        fromdate = request.GET.get('from_date')
        as_of_date = request.GET.get('as_of_date')
        include_zero = request.GET.get('include_zero' , 'true') == 'true'
        With_Opeing_and_Closing = request.GET.get('show_balances', 'false') == 'true'

        # Filter accounts based on user permissions
        accounts = data_filter_user_wise(request, Accounts)
        open_accounts = data_filter_user_wise(request, OpenAccount, Status='Active')
        branch_id_is = branch_id
        
        # if branch_id:
        #     open_accounts = open_accounts.filter(branche__id=branch_id)
        
        
        # Build tree structure with debit/credit breakdown
        def build_tree(parent_id=None, level=0):
            children = []
            
            # Get child accounts
            child_accounts = accounts.filter(Control_Account_id=parent_id)
            for account in child_accounts:
                # Calculate debit/credit for this account and its children
                opening_bal , debit, credit, closing_balance = calculate_account_debit_credit(account, open_accounts, fromdate, as_of_date, branch_id_is, With_Opeing_and_Closing , request=request)
                if include_zero == False and debit == 0 and credit == 0 and opening_bal == 0 and closing_balance == 0:
                    continue

                child_data = {
                    'id': f"account_{account.id}",
                    'main_id':account.id,
                    'account_code': account.Code,
                    'account_title': account.Account_Title,
                    'account_type': 'Control',
                    'level': level,
                    'opening_balance': numberformet(float(opening_bal or 0)),
                    'debit': numberformet(float(debit)),
                    'credit': numberformet(float(credit)),
                    'closing_balance': numberformet(float(closing_balance)),
                    'children': build_tree(account.id, level + 1),
                    'is_open_account': False
                }
                
                # Add open accounts under this control account
                open_accs = open_accounts.filter(Nature=account)
                for open_acc in open_accs:
                    opening_bal , open_debit, open_credit, closing_balance = calculate_open_account_debit_credit(open_acc, fromdate, as_of_date , branch_id_is ,  None , with_oc=With_Opeing_and_Closing , request=request)
                    if include_zero == False and open_debit == 0 and open_credit == 0 and opening_bal == 0 and closing_balance == 0:
                        continue

                    child_data['children'].append({
                        'id': f"openacc_{open_acc.id}",
                        'main_id':open_acc.id,
                        'account_code': open_acc.Code,
                        'account_title': open_acc.Account_Name,
                        'account_type': open_acc.Account_type,
                        'level': level + 1,
                        'opening_balance': numberformet(float(opening_bal or 0)),
                        'debit': numberformet(float(open_debit)),
                        'credit': numberformet(float(open_credit)),
                        'closing_balance': numberformet(float(closing_balance)),
                        'children': [],
                        'is_open_account': True
                    })
                
                children.append(child_data)
            
            return children
        
        # Get root level (accounts without parent)
        tree_data = build_tree()
        
        # Add open accounts without nature
        open_accs_no_nature = open_accounts.filter(Nature__isnull=True)
        for open_acc in open_accs_no_nature:
            opening_bal ,open_debit, open_credit, closing_balance = calculate_open_account_debit_credit(open_acc, fromdate , as_of_date , branch_id_is , None , with_oc=With_Opeing_and_Closing , request=request)
            if include_zero == False and opening_bal == 0 and open_debit == 0 and open_credit == 0 and closing_balance == 0:
                continue

            tree_data.append({
                'id': f"openacc_{open_acc.id}",
                'main_id':open_acc.id,
                'account_code': open_acc.Code,
                'account_title': open_acc.Account_Name,
                'account_type': open_acc.Account_type,
                'level': 0,
                'opening_balance': numberformet(float(opening_bal or 0)),
                'debit': numberformet(float(open_debit)),
                'credit': numberformet(float(open_credit)),
                'closing_balance': numberformet(float(closing_balance)),
                'children': [],
                'is_open_account': True
            })
        

        all_je_entries = data_filter_user_wise(request, JournalEntry)
    

        grand_opening_bal ,grand_debit, grand_credit, grand_closing_balance = calculate_open_account_debit_credit(all_je_entries , fromdate , as_of_date , branch_id_is , type="all_je" , with_oc=With_Opeing_and_Closing , request=request)

     
        return JsonResponse({'success': True, 'data': tree_data , 'from_date': fromdate , 'asOfdate':as_of_date, 'grand_opening_bal': numberformet(grand_opening_bal), 'grand_debit': numberformet(grand_debit), 'grand_credit': numberformet(grand_credit), 'grand_closing_balance': numberformet(grand_closing_balance)})
            
        # except Exception as e:
        #     return JsonResponse({'success': False, 'error': str(e)})





def calculate_account_debit_credit(account, open_accounts, from_date=None ,  as_of_date=None , branch_id_is=None , with_oc=False , request=None):
    """Calculate debit/credit breakdown for a control account"""
    total_debit = 0
    total_credit = 0
    total_opening_balance = 0
    
    
    # Get all open accounts under this control account
    open_accs = open_accounts.filter(Nature=account)
    for open_acc in open_accs:
        opening_balance , debit, credit, closing_balance = calculate_open_account_debit_credit(open_acc, from_date, as_of_date , branch_id_is ,  None , with_oc=with_oc , request=request)
        total_debit += debit
        total_credit += credit
        total_opening_balance += opening_balance
        # total_closing_balance += closing_balance
    
    # Recursively calculate for child control accounts
    child_accounts = data_filter_user_wise(request , Accounts , Control_Account=account)
    for child_account in child_accounts:
        opening_balance ,debit, credit, closing_balance = calculate_account_debit_credit(child_account, open_accounts, from_date, as_of_date , branch_id_is , with_oc , request=request)
        total_debit += debit
        total_credit += credit
        total_opening_balance += opening_balance
        # total_closing_balance += closing_balance
    

    if with_oc: 
        total_closing_balance = total_opening_balance + total_debit - total_credit
        return  total_opening_balance,  total_debit,  total_credit, total_closing_balance
    else:
        balance = total_debit - total_credit
        if balance >= 0:
            total_debit = balance
            total_credit = 0
        else:
            total_debit = 0
            total_credit = abs(balance)
        return 0 , total_debit, total_credit, 0



def calculate_open_account_debit_credit(open_account=None, from_date=None, as_of_date=None, branch_id_is=None, type=None , with_oc=False , request=None):

    if open_account and type is None:
        qs =  data_filter_user_wise(request, JournalEntry)
        qs = qs.filter(account=open_account)
        create_opening_for = "Account"

        if branch_id_is:
            qs = qs.filter(branche__id=branch_id_is)
    else:
        qs = open_account
        create_opening_for = "All"


    data = qs.aggregate(

        opening_debit=Coalesce(Sum(
            Case(
                When(created_at__date__lt=from_date, then=F("debit")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        opening_credit=Coalesce(Sum(
            Case(
                When(created_at__date__lt=from_date, then=F("credit")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        period_debit=Coalesce(Sum(
            Case(
                When(created_at__date__range=(from_date, as_of_date), then=F("debit")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        period_credit=Coalesce(Sum(
            Case(
                When(created_at__date__range=(from_date, as_of_date), then=F("credit")),
                output_field=models.FloatField()
            )
        ), Value(0)),
    )

    if create_opening_for == "All":
        
        opening_balance = (
            + data['opening_debit']
            - data['opening_credit']
        )
    else:
        opening_balance = (
            open_account.Opening_Balance
            + data['opening_debit']
            - data['opening_credit']
        )

    closing_balance = (
        opening_balance
        + data['period_debit']
        - data['period_credit']
    )


    if with_oc: 
        return (
            float(opening_balance),
            float(data['period_debit']),
            float(data['period_credit']),
            float(closing_balance)
        )
    else:
        if create_opening_for == "All":
            return 0, float(data['period_debit']), float(data['period_credit']), 0
        else:
            balance = data['period_debit'] - data['period_credit']
            if balance >= 0:
                total_debit = balance
                total_credit = 0
            else:
                total_debit = 0
                total_credit = abs(balance)

            return 0 , total_debit, total_credit, 0
    

    





def stock_accounts_tree(request):
    """Stock Tree View"""
    branches = data_filter_branch_data(request)

    get_store = data_filter_user_wise(request , CompanyUnits)

   
    
    # Get root accounts (accounts without parent)
    root_accounts = data_filter_user_wise(request , Accounts , Control_Account__isnull=True)

    try:
        get_first_je_date = JournalEntry.objects.all().first().created_at
    except:
        get_first_je_date = ''
    
    
    context = {
        'get_store': get_store,
        'root_accounts': root_accounts,
        'page_title': 'Stock Summary Reports',
        'get_first_je_date':get_first_je_date
    }

    

    return render(request, 'admin/stock_summry_report.html', context)


def stock_accounts_tree_api(request):
    """API endpoint for accounts tree data with stock-in/stock-out breakdown"""

    if request.method == 'GET':
        # try:
        store_id = request.GET.get('store_id')
        fromdate = request.GET.get('from_date')
        as_of_date = request.GET.get('as_of_date')
        include_zero = request.GET.get('include_zero' , 'true') == 'true'
        With_Opeing_and_Closing = request.GET.get('show_balances', 'false') == 'true'


        # Filter accounts based on user permissions
        accounts = data_filter_user_wise(request , Category)
        get_store = data_filter_user_wise(request , CompanyUnits)
        open_accounts =  data_filter_user_wise(request , ProductMaster)
        branch_id_is = store_id
        
        # if store_id:
        #     open_accounts = open_accounts.filter(unitlistproductmaster__unit__id=store_id)
        
        
        # Build tree structure with debit/credit breakdown
        def build_tree(parent_id=None, level=0):
            children = []
            
            # Get child accounts
            child_accounts = accounts.filter(Control_Account_id=parent_id)
            for account in child_accounts:
                # Calculate debit/credit for this account and its children
                opening_bal , debit, credit, closing_balance = stock_calculate_account_debit_credit(account, open_accounts, fromdate, as_of_date, branch_id_is, With_Opeing_and_Closing , request=request)
                if include_zero == False and debit == 0 and credit == 0 and opening_bal == 0 and closing_balance == 0:
                    continue

                child_data = {
                    'id': f"account_{account.id}",
                    'main_id':account.id,
                    'account_code': account.Code,
                    'account_title': account.Account_Title,
                    'account_type': 'Control',
                    'level': level,
                    'opening_balance': numberformet(float(opening_bal or 0)),
                    'debit': numberformet(float(debit)),
                    'credit': numberformet(float(credit)),
                    'closing_balance': numberformet(float(closing_balance)),
                    'children': build_tree(account.id, level + 1),
                    'is_open_account': False
                }
                
                # Add open accounts under this control account
                open_accs = open_accounts.filter(category=account)
                for open_acc in open_accs:
                    opening_bal , open_debit, open_credit, closing_balance = stock_calculate_open_account_debit_credit(open_acc, fromdate, as_of_date , branch_id_is ,  None , with_oc=With_Opeing_and_Closing , request=request)
                    if include_zero == False and open_debit == 0 and open_credit == 0 and opening_bal == 0 and closing_balance == 0:
                        continue

                    child_data['children'].append({
                        'id': f"openacc_{open_acc.id}",
                        'main_id':open_acc.id,
                        'account_code': open_acc.Code,
                        'account_title': open_acc.item_name,
                        'account_type': open_acc.pri_uom.unit_value,
                        'level': level + 1,
                        'opening_balance': numberformet(float(opening_bal or 0)),
                        'debit': numberformet(float(open_debit)),
                        'credit': numberformet(float(open_credit)),
                        'closing_balance': numberformet(float(closing_balance)),
                        'children': [],
                        'is_open_account': True
                    })
                
                children.append(child_data)
            
            return children
        
        # Get root level (accounts without parent)
        tree_data = build_tree()
        
        # Add open accounts without nature
        open_accs_no_nature = open_accounts.filter(category__isnull=True)
        for open_acc in open_accs_no_nature:
            opening_bal ,open_debit, open_credit, closing_balance = stock_calculate_open_account_debit_credit(open_acc, fromdate , as_of_date , branch_id_is , None , with_oc=With_Opeing_and_Closing , request=request)
            if include_zero == False and opening_bal == 0 and open_debit == 0 and open_credit == 0 and closing_balance == 0:
                continue

            tree_data.append({
                'id': f"openacc_{open_acc.id}",
                'main_id':open_acc.id,
                'account_code': open_acc.Code,
                'account_title': open_acc.item_name,
                'account_type': open_acc.pri_uom.unit_value,
                'level': 0,
                'opening_balance': numberformet(float(opening_bal or 0)),
                'debit': numberformet(float(open_debit)),
                'credit': numberformet(float(open_credit)),
                'closing_balance': numberformet(float(closing_balance)),
                'children': [],
                'is_open_account': True
            })
        

        all_stock_entries = data_filter_user_wise(request, StockLadger)

        grand_opening_bal ,grand_debit, grand_credit, grand_closing_balance = stock_calculate_open_account_debit_credit(all_stock_entries , fromdate , as_of_date , branch_id_is , type="all_je" , with_oc=With_Opeing_and_Closing , request=request)

     
        return JsonResponse({'success': True, 'data': tree_data , 'from_date': fromdate , 'asOfdate':as_of_date, 'grand_opening_bal': numberformet(grand_opening_bal), 'grand_debit': numberformet(grand_debit), 'grand_credit': numberformet(grand_credit), 'grand_closing_balance': numberformet(grand_closing_balance)})
            
        # except Exception as e:
        #     return JsonResponse({'success': False, 'error': str(e)})





def stock_calculate_account_debit_credit(account, open_accounts, from_date=None ,  as_of_date=None , branch_id_is=None , with_oc=False , request=None):
    """Calculate debit/credit breakdown for a control account"""
    total_debit = 0
    total_credit = 0
    total_opening_balance = 0
    
    
    # Get all open accounts under this control account
    open_accs = open_accounts.filter(category=account)
    for open_acc in open_accs:
        opening_balance , debit, credit, closing_balance = stock_calculate_open_account_debit_credit(open_acc, from_date, as_of_date , branch_id_is ,  None , with_oc=with_oc , request=request)
        total_debit += debit
        total_credit += credit
        total_opening_balance += opening_balance
        # total_closing_balance += closing_balance
    
    # Recursively calculate for child control accounts
    child_accounts = data_filter_user_wise(request , Category, Control_Account=account) 
    for child_account in child_accounts:
        opening_balance ,debit, credit, closing_balance = stock_calculate_account_debit_credit(child_account, open_accounts, from_date, as_of_date , branch_id_is , with_oc  , request=request)
        total_debit += debit
        total_credit += credit
        total_opening_balance += opening_balance
        # total_closing_balance += closing_balance
    

    if with_oc: 
        total_closing_balance = total_opening_balance + total_debit - total_credit
        return  float(total_opening_balance),  total_debit,  total_credit, total_closing_balance
    else:
        balance = total_debit - total_credit
        if balance >= 0:
            total_debit = balance
            total_credit = 0
        else:
            total_debit = 0
            total_credit = abs(balance)

        total_closing_balance = total_opening_balance + total_debit - total_credit
        return float(total_opening_balance)  , total_debit, total_credit, total_closing_balance



def stock_calculate_open_account_debit_credit(open_account=None, from_date=None, as_of_date=None, branch_id_is=None, type=None , with_oc=False , request=None):

    if open_account and type is None:
        qs = data_filter_user_wise(request, StockLadger).filter(item=open_account)
        store_opening_qs = UnitListProductMaster.objects.filter(product_master=open_account)
        create_opening_for = "Account"
        if branch_id_is:
            qs = qs.filter(Store__id=branch_id_is)
            store_opening_qs = store_opening_qs.filter(unit__id=branch_id_is)
           
        item_store_opening =  store_opening_qs.aggregate(total_opening=Sum('Opening_Balance_1'))['total_opening'] or 0

    else:
        qs = open_account
        all_prod_balance = data_filter_user_wise(request, ProductMaster) 
        create_opening_for = "All"
        total_direct_opening_bal = all_prod_balance.aggregate(total_direct_opening_bal=Coalesce(Sum('unitlistproductmaster__Opening_Balance_1'), Value(0)))



    

    data = qs.aggregate(

        opening_debit=Coalesce(Sum(
            Case(
                When(created_at__date__lt=from_date, then=F("Stock_In")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        opening_credit=Coalesce(Sum(
            Case(
                When(created_at__date__lt=from_date, then=F("Stock_Out")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        period_debit=Coalesce(Sum(
            Case(
                When(created_at__date__range=(from_date, as_of_date), then=F("Stock_In")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        period_credit=Coalesce(Sum(
            Case(
                When(created_at__date__range=(from_date, as_of_date), then=F("Stock_Out")),
                output_field=models.FloatField()
            )
        ), Value(0)),
    )

    if create_opening_for == "All":
        
        opening_balance = (
            float(total_direct_opening_bal['total_direct_opening_bal'])
            + data['opening_debit']
            - data['opening_credit']
        )
    else:

        opening_balance = (
            float(item_store_opening)
            + data['opening_debit']
            - data['opening_credit']
        )

    closing_balance = (
        opening_balance
        + data['period_debit']
        - data['period_credit']
    )


    if with_oc: 
        return (
            float(opening_balance),
            float(data['period_debit']),
            float(data['period_credit']),
            float(closing_balance)
        )
    else:
        if create_opening_for == "All":
            return float(opening_balance), float(data['period_debit']), float(data['period_credit']), float(closing_balance)
        else:
            balance = data['period_debit'] - data['period_credit']
            if balance >= 0:
                total_debit = balance
                total_credit = 0
            else:
                total_debit = 0
                total_credit = abs(balance)

            return float(opening_balance) , total_debit, total_credit, float(closing_balance)
    





# ==================== PROFIT & LOSS REPORT ====================

@login_required
def profit_loss_report(request):
    """Profit & Loss Report View with COGS Calculation"""
    try:
        get_emp = Employee.objects.get(user=request.user, status="Active")
    except Employee.DoesNotExist:
        messages.error(request, 'Employee Profile Not Found')
        return redirect('/')
    
    if get_emp.Report_lock == "Yes":
        messages.error(request, 'Report Access Not Allow')
        return redirect('/')
    
    # Get filter parameters
    from_date = request.GET.get('from_date')
    to_date = request.GET.get('to_date')
    branch_id = request.GET.get('branch')
    is_download = request.GET.get('is_download', 'No')
    
    # Get branches for filter
    branches = data_filter_branch_data(request)
    
    # Initialize report data
    report_data = {}
    summary = {}
    cogs_data = {}
    
    if from_date and to_date:
        # try:
        from_date_obj = datetime.strptime(from_date, '%Y-%m-%d').date()
        to_date_obj = datetime.strptime(to_date, '%Y-%m-%d').date()
        
        # Calculate previous period for comparison
        days_diff = (to_date_obj - from_date_obj).days
        prev_from_date = from_date_obj - timedelta(days=days_diff)
        prev_to_date = from_date_obj - timedelta(days=1)
        
        # ========== COGS CALCULATION ==========
        cogs_data = calculate_cogs_report(request, from_date_obj, to_date_obj, branch_id)
        
        # ========== EXPENSE ACCOUNTS (Excluding COGS from expenses) ==========
        accounts = data_filter_user_wise(request, OpenAccount, Status='Active')
        
        # Income Accounts (Sale/Revenue)
        income_accounts = accounts.filter(
            Q(Account_type='Sale') | 
            Q(Account_type='Sale/Revenue') |
            Q(Nature__Account_Title__icontains='Revenue') |
            Q(Nature__Account_Title__icontains='Sale')
        )
        
        # Expense Accounts (excluding COGS related accounts)
        expense_accounts = accounts.filter(
            Q(Account_type='Expense') |
            Q(Nature__Account_Title__icontains='Expense')
        ).exclude(
            Q(Nature__Account_Title__icontains='COGS') |
            Q(Nature__Account_Title__icontains='Cost of Goods Sold')
        )
        
        # ========== INCOME CALCULATION ==========
        income_data = []
        total_income = 0
        prev_total_income = 0
        
        for account in income_accounts:
            je_qs = data_filter_user_wise(request, JournalEntry)
            
            if branch_id:
                je_qs = je_qs.filter(branche__id=branch_id)
            
            current_credit = je_qs.filter(
                account=account,
                created_at__date__range=[from_date_obj, to_date_obj]
            ).aggregate(total=Coalesce(Sum('credit'), 0))['total']
            
            current_debit = je_qs.filter(
                account=account,
                created_at__date__range=[from_date_obj, to_date_obj]
            ).aggregate(total=Coalesce(Sum('debit'), 0))['total']
            
            current_balance = float(current_credit) - float(current_debit)
            
            prev_credit = je_qs.filter(
                account=account,
                created_at__date__range=[prev_from_date, prev_to_date]
            ).aggregate(total=Coalesce(Sum('credit'), 0))['total']
            
            prev_debit = je_qs.filter(
                account=account,
                created_at__date__range=[prev_from_date, prev_to_date]
            ).aggregate(total=Coalesce(Sum('debit'), 0))['total']
            
            prev_balance = float(prev_credit) - float(prev_debit)
            
            if current_balance != 0 or prev_balance != 0:
                income_data.append({
                    'code': account.Code,
                    'name': account.Account_Name,
                    'current_amount': current_balance,
                    'previous_amount': prev_balance,
                    'increase_decrease': current_balance - prev_balance,
                    'current_amount_comma': numberformet(current_balance),
                    'previous_amount_comma': numberformet(prev_balance),
                    'increase_decrease_comma': numberformet(current_balance - prev_balance),
                    'percentage': ((current_balance - prev_balance) / prev_balance * 100) if prev_balance != 0 else 0
                })
                
                total_income += current_balance
                prev_total_income += prev_balance
        
        # ========== EXPENSE CALCULATION ==========
        expense_data = []
        total_expense = 0
        prev_total_expense = 0
        
        for account in expense_accounts:
            je_qs = data_filter_user_wise(request, JournalEntry)
            
            if branch_id:
                je_qs = je_qs.filter(branche__id=branch_id)
            
            current_debit = je_qs.filter(
                account=account,
                created_at__date__range=[from_date_obj, to_date_obj]
            ).aggregate(total=Coalesce(Sum('debit'), 0))['total']
            
            current_credit = je_qs.filter(
                account=account,
                created_at__date__range=[from_date_obj, to_date_obj]
            ).aggregate(total=Coalesce(Sum('credit'), 0))['total']
            
            current_balance = float(current_debit) - float(current_credit)
            
            prev_debit = je_qs.filter(
                account=account,
                created_at__date__range=[prev_from_date, prev_to_date]
            ).aggregate(total=Coalesce(Sum('debit'), 0))['total']
            
            prev_credit = je_qs.filter(
                account=account,
                created_at__date__range=[prev_from_date, prev_to_date]
            ).aggregate(total=Coalesce(Sum('credit'), 0))['total']
            
            prev_balance = float(prev_debit) - float(prev_credit)
            
            if current_balance != 0 or prev_balance != 0:
                expense_data.append({
                    'code': account.Code,
                    'name': account.Account_Name,
                    'current_amount': current_balance,
                    'previous_amount': prev_balance,
                    'increase_decrease': current_balance - prev_balance,
                    'current_amount_comma': numberformet(current_balance),
                    'previous_amount_comma': numberformet(prev_balance),
                    'increase_decrease_comma': numberformet(current_balance - prev_balance),
                    'percentage': ((current_balance - prev_balance) / prev_balance * 100) if prev_balance != 0 else 0
                })
                
                total_expense += current_balance
                prev_total_expense += prev_balance
        
        # ========== ADD COGS TO EXPENSES ==========
        # Add COGS as a separate expense line item
        cogs_total = cogs_data['total_cogs']
        prev_cogs_total = 0  # You can implement previous period COGS if needed
        
        if cogs_total > 0:
            expense_data.append({
                'code': 'COGS',
                'name': 'Cost of Goods Sold',
                'current_amount': cogs_total,
                'previous_amount': prev_cogs_total,
                'increase_decrease': cogs_total - prev_cogs_total,
                'current_amount_comma': numberformet(cogs_total),
                'previous_amount_comma': numberformet(prev_cogs_total),
                'increase_decrease_comma': numberformet(cogs_total - prev_cogs_total),
                'percentage': ((cogs_total - prev_cogs_total) / prev_cogs_total * 100) if prev_cogs_total != 0 else 0
            })
            total_expense += cogs_total
            prev_total_expense += prev_cogs_total
        
        # Calculate Net Profit/Loss
        net_profit = total_income - total_expense
        prev_net_profit = prev_total_income - prev_total_expense
        
        # Get company details
        company = data_filter_user_wise(request, Company).last()
        
        report_data = {
            'income_accounts': income_data,
            'expense_accounts': expense_data,
            'total_income': total_income,
            'total_expense': total_expense,
            'net_profit': net_profit,
            'prev_total_income': prev_total_income,
            'prev_total_expense': prev_total_expense,
            'prev_net_profit': prev_net_profit,
            'total_income_plus_prev_income': total_income - prev_total_income,
            'total_expense_plus_prev_expense': total_expense - prev_total_expense,
            
            'total_income_comma': numberformet(total_income),
            'total_expense_comma': numberformet(total_expense),
            'net_profit_comma': numberformet(net_profit),
            'prev_total_income_comma': numberformet(prev_total_income),
            'prev_total_expense_comma': numberformet(prev_total_expense),
            'prev_net_profit_comma': numberformet(prev_net_profit),
            'total_income_plus_prev_income_comma': numberformet(total_income - prev_total_income),
            'total_expense_plus_prev_expense_comma': numberformet(total_expense - prev_total_expense),
            
            'from_date': from_date_obj,
            'to_date': to_date_obj,
            'prev_from_date': prev_from_date,
            'prev_to_date': prev_to_date,
            'company': company,
            'branch': Branche.objects.get(id=branch_id) if branch_id else None
        }
        
        # Add COGS summary
        report_data['cogs_summary'] = {
            'total_cogs': numberformet(cogs_total),
            'total_sales': numberformet(cogs_data['total_sale_amount']),
            'total_gross_profit': numberformet(cogs_data['total_gross_profit']),
            'gross_profit_margin': f"{cogs_data['overall_margin']:.2f}%",
            'products_sold': len(cogs_data['products'])
        }
        
        summary = {
            'total_income': total_income,
            'total_expense': total_expense,
            'net_profit': net_profit,
            'net_profit_inc_dec': numberformet(net_profit + report_data['prev_net_profit']),
            
            'total_income_comma': numberformet(total_income),
            'total_expense_comma': numberformet(total_expense),
            'net_profit_comma': numberformet(net_profit),
            'net_profit_inc_dec_comma': numberformet(net_profit + report_data['prev_net_profit']),
            
            'profit_margin': (net_profit / total_income * 100) if total_income != 0 else 0
        }
            
        # except Exception as e:
        #     messages.error(request, f'Error generating report: {str(e)}')
    
    context = {
        'branches': branches,
        'report_data': report_data,
        'summary': summary,
        'cogs_data': cogs_data,  # Pass COGS details to template
        'from_date': from_date,
        'to_date': to_date,
        'branch_id': branch_id,
        'page_title': 'Profit & Loss Report'
    }
    
    # Handle download
    if is_download == 'Yes':
        format_type = request.GET.get('format', 'pdf')
        if format_type == 'excel':
            return export_profit_loss_excel(request, report_data, summary)
        else:
            return export_profit_loss_pdf(request, report_data, summary)
    
    return render(request, 'admin/profit_loss_report.html', context)


def export_profit_loss_excel(request, report_data, summary):
    """Export Profit & Loss to Excel"""
    wb = Workbook()
    ws = wb.active
    ws.title = "Profit & Loss Report"
    
    # Company Info
    company = report_data.get('company', data_filter_user_wise(request, Company).last())
    ws.merge_cells('A1:F1')
    title_cell = ws['A1']
    title_cell.value = f"{company.Company_Name if company else 'Company'} - Profit & Loss Report"
    title_cell.font = Font(size=16, bold=True)
    title_cell.alignment = Alignment(horizontal='center')
    
    # Period Info
    ws.merge_cells('A2:F2')
    period_cell = ws['A2']
    period_cell.value = f"Period: {report_data['from_date']} to {report_data['to_date']}"
    period_cell.font = Font(size=12, italic=True)
    period_cell.alignment = Alignment(horizontal='center')
    
    # Headers
    headers = ['Account Code', 'Account Name', 'Current Period', 'Previous Period', 'Increase/Decrease', 'Change %']
    ws.append([])
    ws.append(headers)
    
    # Style headers
    header_fill = PatternFill(start_color=company.Color.replace('#' , ''), end_color=company.Color.replace('#' , ''), fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    
    for col in range(1, 7):
        cell = ws.cell(row=4, column=col)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
    
    # Income Section
    ws.append(['INCOME', '', '', '', '', ''])
    row_num = ws.max_row + 1
    ws.cell(row=row_num-1, column=1).font = Font(bold=True, size=11)
    
    total_income = 0
    for acc in report_data['income_accounts']:
        ws.append([
            acc['code'],
            acc['name'],
            acc['current_amount_comma'],
            acc['previous_amount_comma'],
            acc['increase_decrease_comma'],
            f"{acc['percentage']:.2f}%"
        ])
        total_income += acc['current_amount']
    
    # Total Income
    ws.append(['Total Income', '', total_income, report_data['prev_total_income'], 
               report_data['total_income_plus_prev_income_comma'], ''])
    row_num = ws.max_row
    for col in range(3, 6):
        ws.cell(row=row_num, column=col).font = Font(bold=True)
    
    # Expense Section
    ws.append([])
    ws.append(['EXPENSES', '', '', '', '', ''])
    row_num = ws.max_row
    ws.cell(row=row_num, column=1).font = Font(bold=True, size=11)
    
    total_expense = 0
    for acc in report_data['expense_accounts']:
        ws.append([
            acc['code'],
            acc['name'],
            acc['current_amount_comma'],
            acc['previous_amount_comma'],
            acc['increase_decrease_comma'],
            f"{acc['percentage']:.2f}%"
        ])
        total_expense += acc['current_amount']
    
    # Total Expense
    ws.append(['Total Expenses', '', total_expense, report_data['prev_total_expense'],
               report_data['total_expense_plus_prev_expense_comma'], ''])
    row_num = ws.max_row
    for col in range(3, 6):
        ws.cell(row=row_num, column=col).font = Font(bold=True)
    
    # Net Profit/Loss
    ws.append([])
    ws.append(['NET PROFIT/LOSS', '', summary['net_profit_comma'], report_data['prev_net_profit_comma'],
               summary['net_profit_inc_dec_comma'], 
               f"{summary['profit_margin']:.2f}%"])
    row_num = ws.max_row
    for col in range(3, 7):
        ws.cell(row=row_num, column=col).font = Font(bold=True)
    
    # Format numbers
    for row in range(6, ws.max_row + 1):
        for col in range(3, 7):
            cell = ws.cell(row=row, column=col)
            if cell.value and isinstance(cell.value, (int, float)):
                cell.number_format = '#,##0.00'
    
    # Adjust column widths
    for col in range(1, 7):
        ws.column_dimensions[get_column_letter(col)].width = 18
    
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="profit_loss_report_{report_data["from_date"]}_to_{report_data["to_date"]}.xlsx"'
    wb.save(response)
    return response


def export_profit_loss_pdf(request, report_data, summary):
    """Export Profit & Loss to PDF"""
    context = {
        'report_data': report_data,
        'summary': summary,
        'company': report_data.get('company', data_filter_user_wise(request, Company).last()),
        'request': request
    }
    
    html_string = render_to_string('admin/profit_loss_pdf.html', context)
    
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="profit_loss_report_{report_data["from_date"]}_to_{report_data["to_date"]}.pdf"'
    
    pisa_status = pisa.CreatePDF(html_string, dest=response)
    
    if pisa_status.err:
        return HttpResponse('Error generating PDF', status=500)
    
    return response


# ==================== BALANCE SHEET REPORT ====================

@login_required
def balance_sheet_report(request):
    """Balance Sheet Report View"""
    try:
        get_emp = Employee.objects.get(user=request.user, status="Active")
    except Employee.DoesNotExist:
        messages.error(request, 'Employee Profile Not Found')
        return redirect('/')
    
    if get_emp.Report_lock == "Yes":
        messages.error(request, 'Report Access Not Allow')
        return redirect('/')
    
    # Get filter parameters
    as_of_date = request.GET.get('as_of_date')
    branch_id = request.GET.get('branch')
    is_download = request.GET.get('is_download', 'No')
    
    # Get branches for filter
    branches = data_filter_branch_data(request)
    
    # Initialize report data
    report_data = {}
    
    if as_of_date:
        try:
            as_of_date_obj = datetime.strptime(as_of_date, '%Y-%m-%d').date()
            
            # # Get all accounts
            # accounts = data_filter_user_wise(request, OpenAccount, Status='Active')
            # print('asadasdasd' , accounts)
            
            # if branch_id:
            #     accounts = accounts.filter(branche_id=branch_id)

            accounts = data_filter_user_wise(request , Accounts)
            
            # Categorize accounts
            assets = []
            liabilities = []
            equity = []
            
            total_assets = 0
            total_liabilities = 0
            total_income = 0
            total_expense = 0
            total_equity = 0
            
            for account in accounts:
                # Calculate balance up to as_of_date
          
                # Categorize based on account type
                if  account.Code.startswith('CA-01'):
                    balance = calculate_account_balance(request , account, 'CA-01' ,  as_of_date_obj , branch_id )
                    if balance != 0:
                        assets.append({
                            'code': account.Code,
                            'name': account.Account_Title,
                            'balance': abs(balance) if balance < 0 else balance,
                            'balance_comma': numberformet(abs(balance) if balance < 0 else balance)
                        })
                        total_assets += abs(balance) if balance < 0 else balance
                    
                elif account.Code.startswith('CA-02'):
                    balance = calculate_account_balance(request , account, 'CA-02' , as_of_date_obj  , branch_id)
                    if balance != 0:
                        liabilities.append({
                            'code': account.Code,
                            'name': account.Account_Title,
                            'balance': abs(balance) if balance < 0 else balance,
                            'balance_comma': numberformet(abs(balance) if balance < 0 else balance)
                        })
                        total_liabilities += abs(balance) if balance < 0 else balance
                
                elif account.Code.startswith('CA-03'):
                    balance = calculate_account_balance(request , account, 'CA-03' , as_of_date_obj  , branch_id)
                    total_income += abs(balance) if balance < 0 else balance

                
                elif account.Code.startswith('CA-04'):
                    balance = calculate_account_balance(request , account, 'CA-04' , as_of_date_obj  , branch_id)
                    total_expense += abs(balance) if balance < 0 else balance
                    
                elif account.Code.startswith('CA-05'):

                    balance = calculate_account_balance(request , account, 'CA-05' , as_of_date_obj  , branch_id)
                    if balance != 0:
                        equity.append({
                            'code': account.Code,
                            'name': account.Account_Title,
                            'balance': abs(balance) if balance < 0 else balance,
                            'balance_comma': numberformet(abs(balance) if balance < 0 else balance)
                        })
                        total_equity += abs(balance) if balance < 0 else balance
            
            # Calculate Net Profit/Loss for the period
            # Get income and expense accounts

        

            # income_total = JournalEntry.objects.filter(
            #     account__in=accounts.filter(Code__startswith='CA-04'),
            #     created_at__date__lte=as_of_date_obj
            # ).aggregate(total=Coalesce(Sum('credit') - Sum('debit'), 0))['total']
            
            # expense_total = JournalEntry.objects.filter(
            #     account__in=accounts.filter(Code__startswith='CA-03'),
            #     created_at__date__lte=as_of_date_objbalance-sheet/
            # ).aggregate(total=Coalesce(Sum('debit') - Sum('credit'), 0))['total']
            
            net_profit = float(total_income) - float(total_expense)
            
            # Add net profit to equity
            if net_profit != 0:
                equity.append({
                    'code': 'PL',
                    'name': 'Retained Earnings / Net Profit',
                    'balance': abs(net_profit) if net_profit < 0 else net_profit ,
                    'balance_comma': numberformet(abs(net_profit) if net_profit < 0 else net_profit),
                    'is_pl': True
                })
                total_equity += abs(net_profit) if net_profit < 0 else net_profit
            
            # Get company details
            company = data_filter_user_wise(request, Company).last()
            
            report_data = {
                'assets': assets,
                'liabilities': liabilities,
                'equity': equity,
                'total_assets': total_assets,
                'total_liabilities': total_liabilities,
                'total_equity': total_equity,
                'total_liabilities_equity':total_liabilities + total_equity,

                'total_assets_comma':numberformet(total_assets),
                'total_liabilities_comma':numberformet(total_liabilities),
                'total_equity_comma':numberformet(total_equity),
                'total_liabilities_equity_comma':numberformet(total_liabilities + total_equity),

                'as_of_date': as_of_date_obj,
                'company': company,
                'branch': Branche.objects.get(id=branch_id) if branch_id else None,
                'difference': total_assets - (total_liabilities + total_equity),
                'difference_comma': numberformet(total_assets  - (total_liabilities + total_equity))
            }
            
        except Exception as e:
            messages.error(request, f'Error generating report: {str(e)}')
    
    context = {
        'branches': branches,
        'report_data': report_data,
        'as_of_date': as_of_date,
        'branch_id': branch_id,
        'page_title': 'Balance Sheet'
    }
    
    # Handle download
    if is_download == 'Yes':
        format_type = request.GET.get('format', 'pdf')
        if format_type == 'excel':
            return export_balance_sheet_excel(request, report_data)
        else:
            return export_balance_sheet_pdf(request, report_data)
    
    return render(request, 'admin/balance_sheet_report.html', context)


def calculate_account_balance(request ,  account, start_code , as_of_date ,  branch_id=None):
    """Helper function to calculate account balance up to a date"""
    journal_entries = data_filter_user_wise(request , JournalEntry).filter(
        account__Nature=account,
        created_at__date__lte=as_of_date
    )

    filter_Open_accounts = data_filter_user_wise(request , OpenAccount).filter(Nature=account , Status="Active")

    if branch_id:
        journal_entries = journal_entries.filter(branche__id=branch_id)
        # filter_Open_accounts = filter_Open_accounts.filter(branche__id=branch_id)

    
    total_opening = filter_Open_accounts.aggregate(total_opening=Coalesce(Sum('Opening_Balance'), 0))['total_opening']
    
    total_debit = journal_entries.aggregate(total=Coalesce(Sum('debit'), 0))['total']
    total_credit = journal_entries.aggregate(total=Coalesce(Sum('credit'), 0))['total']
    
    return float(abs(total_debit)) - float(abs(total_credit)) + float((total_opening))


def export_balance_sheet_excel(request, report_data):
    """Export Balance Sheet to Excel"""
    wb = Workbook()
    ws = wb.active
    ws.title = "Balance Sheet"
    
    # Company Info
    company = report_data.get('company', data_filter_user_wise(request, Company).last())
    ws.merge_cells('A1:D1')
    title_cell = ws['A1']
    title_cell.value = f"{company.Company_Name if company else 'Company'} - Balance Sheet"
    title_cell.font = Font(size=16, bold=True)
    title_cell.alignment = Alignment(horizontal='center')
    
    # As of Date
    ws.merge_cells('A2:D2')
    date_cell = ws['A2']
    date_cell.value = f"As of {report_data['as_of_date']}"
    date_cell.font = Font(size=12, italic=True)
    date_cell.alignment = Alignment(horizontal='center')
    
    # Assets Section
    ws.append([])
    ws.append(['ASSETS', '', '', ''])
    row_num = ws.max_row
    ws.cell(row=row_num, column=1).font = Font(bold=True, size=12)
    
    # Assets headers
    headers = ['Account Code', 'Account Name', 'Amount', 'Note']
    ws.append(headers)
    
    # Style headers
    header_fill = PatternFill(start_color=company.Color.replace('#' , ''), end_color=company.Color.replace('#' , ''), fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    
    for col in range(1, 5):
        cell = ws.cell(row=ws.max_row, column=col)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
    
    # Assets data
    total_assets = 0
    for asset in report_data['assets']:
        ws.append([asset['code'], asset['name'], asset['balance_comma'], ''])
        total_assets += asset['balance']
    
    # Total Assets
    
    ws.append(['', 'TOTAL ASSETS', numberformet(total_assets), ''])
    row_num = ws.max_row
    for col in range(3, 4):
        ws.cell(row=row_num, column=col).font = Font(bold=True)
    
    # Liabilities Section
    ws.append([])
    ws.append(['LIABILITIES', '', '', ''])
    row_num = ws.max_row
    ws.cell(row=row_num, column=1).font = Font(bold=True, size=12)
    
    ws.append(headers)
    for col in range(1, 5):
        cell = ws.cell(row=ws.max_row, column=col)
        cell.fill = header_fill
        cell.font = header_font
    
    total_liabilities = 0
    for liability in report_data['liabilities']:
        ws.append([liability['code'], liability['name'], liability['balance_comma'], ''])
        total_liabilities += liability['balance']
    
    ws.append(['', 'TOTAL LIABILITIES', numberformet(total_liabilities), ''])
    row_num = ws.max_row
    for col in range(3, 4):
        ws.cell(row=row_num, column=col).font = Font(bold=True)
    
    # Equity Section
    ws.append([])
    ws.append(["OWNER'S EQUITY", '', '', ''])
    row_num = ws.max_row
    ws.cell(row=row_num, column=1).font = Font(bold=True, size=12)
    
    ws.append(headers)
    for col in range(1, 5):
        cell = ws.cell(row=ws.max_row, column=col)
        cell.fill = header_fill
        cell.font = header_font
    
    total_equity = 0
    for eq in report_data['equity']:
        ws.append([eq['code'], eq['name'], eq['balance_comma'], 'Retained Earnings' if eq.get('is_pl') else ''])
        total_equity += eq['balance']
    
    ws.append(['', 'TOTAL EQUITY', numberformet(total_equity) , ''])
    row_num = ws.max_row
    for col in range(3, 4):
        ws.cell(row=row_num, column=col).font = Font(bold=True)
    
    # Summary
    ws.append([])
    ws.append(['', '', '', ''])
    ws.append(['Total Assets', '', numberformet(total_assets), ''])
    ws.append(['Total Liabilities + Equity', '', numberformet(total_liabilities + total_equity), ''])
    ws.append(['Difference (should be 0)', '', report_data['difference'], ''])
    
    # Format numbers
    for row in range(6, ws.max_row + 1):
        for col in range(3, 4):
            cell = ws.cell(row=row, column=col)
            if cell.value and isinstance(cell.value, (int, float)):
                cell.number_format = '#,##0.00'
    
    # Adjust column widths
    ws.column_dimensions['A'].width = 15
    ws.column_dimensions['B'].width = 30
    ws.column_dimensions['C'].width = 15
    ws.column_dimensions['D'].width = 20
    
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="balance_sheet_{report_data["as_of_date"]}.xlsx"'
    wb.save(response)
    return response


def export_balance_sheet_pdf(request, report_data):
    """Export Balance Sheet to PDF"""
    context = {
        'report_data': report_data,
        'company': report_data.get('company', data_filter_user_wise(request, Company).last()),
        'request': request
    }
    
    html_string = render_to_string('admin/balance_sheet_pdf.html', context)
    
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="balance_sheet_{report_data["as_of_date"]}.pdf"'
    
    pisa_status = pisa.CreatePDF(html_string, dest=response)
    
    if pisa_status.err:
        return HttpResponse('Error generating PDF', status=500)
    
    return response


# ==================== REPORT DOWNLOAD HANDLER ====================

@login_required
def download_report(request, report_type):
    """Handle report downloads"""
    if report_type == 'profit_loss':
        return profit_loss_report(request)
    elif report_type == 'balance_sheet':
        return balance_sheet_report(request)
    else:
        messages.error(request, 'Invalid report type')
        return redirect('/')


def account_details_api(request, account_id):
    """API endpoint for account details"""
    try:
        account_type = request.GET.get('type', 'control')
        
        if account_type == 'open':
            account = get_object_or_404(OpenAccount, id=account_id)
            
            # Get journal entries
            journal_entries = JournalEntry.objects.filter(account=account).order_by('-created_at')[:50]
            
            entries_data = []
            for entry in journal_entries:
                entries_data.append({
                    'date': entry.created_at.strftime('%Y-%m-%d'),
                    'description': entry.description,
                    'debit': float(entry.debit),
                    'credit': float(entry.credit),
                    'voucher': entry.Voucher_No()
                })
            
            response_data = {
                'account_code': account.Code,
                'account_name': account.Account_Name,
                'account_type': account.Account_type,
                'opening_balance': float(account.Opening_Balance),
                'current_balance': float(account.balance()),
                'branch': account.branche.Branche_Name if account.branche else 'N/A',
                'journal_entries': entries_data
            }
            
        else:  # control account
            account = get_object_or_404(Accounts, id=account_id)
            
            # Get child accounts
            child_accounts = Accounts.objects.filter(Control_Account=account)
            child_open_accounts = OpenAccount.objects.filter(Nature=account, Status='Active')
            
            children_data = []
            for child in child_accounts:
                children_data.append({
                    'code': child.Code,
                    'title': child.Account_Title,
                    'type': 'Control Account',
                    'id': child.id
                })
            
            for open_acc in child_open_accounts:
                children_data.append({
                    'code': open_acc.Code,
                    'title': open_acc.Account_Name,
                    'type': open_acc.Account_type,
                    'id': open_acc.id,
                    'is_open_account': True,
                    'balance': float(open_acc.balance())
                })
            
            response_data = {
                'account_code': account.Code,
                'account_title': account.Account_Title,
                'child_count': len(children_data),
                'children': children_data
            }
        
        return JsonResponse({'success': True, 'data': response_data})
        
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})
    




import pandas as pd
from django.http import HttpResponse
from django.views import View
import json
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter


def export_trail_balance(request):
    # Your JSON data



    get_com = data_filter_user_wise(request, Company).last()
    
    request_data = accounts_tree_api(request)


    include_zero = request.GET.get('include_zero' , 'true') == 'true'
    With_Opeing_and_Closing = request.GET.get('show_balances', 'false') == 'true'

    data_parse = json.loads(request_data.content)

    if data_parse['success'] == True:
        data = data_parse['data']
    else:
        return HttpResponse(data_parse)

    # Flatten the nested JSON data
    flattened_data = flatten_data(data , data_parse , 0 , None , With_Opeing_and_Closing)
    
    # Create DataFrame

    df = pd.DataFrame(flattened_data)

    # Create Excel response
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="trial_balance_reports.xlsx"'
    
    # Write DataFrame to Excel
    with pd.ExcelWriter(response, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Chart of Accounts', index=False)
        
        # Get the workbook and worksheet
        workbook = writer.book
        worksheet = writer.sheets['Chart of Accounts']

        # Add header title
        if With_Opeing_and_Closing:
            worksheet.merge_cells('A1:F1')
        else:
            worksheet.merge_cells('A1:D1')
            
        title_cell = worksheet['A1']
        title_cell.value = f"{get_com.Company_Name} | Trial Balance Report | From :{data_parse['from_date']} - To:{data_parse['asOfdate']}"
        title_cell.font = Font(size=15, bold=True)
        title_cell.alignment = Alignment(horizontal='center', vertical='center')
        
        # Add total row
        total_row = len(df) + 3  # +3 because we started from row 3 (header title + column headers + data offset)
        
        # Add "Total" label
        worksheet.cell(row=total_row, column=1).value = "TOTAL"
        worksheet.cell(row=total_row, column=1).font = Font(bold=True)
        worksheet.cell(row=total_row, column=1).alignment = Alignment(horizontal='right')
        
        if With_Opeing_and_Closing:
            # Add total openig balance
            worksheet.cell(row=total_row, column=3).value = data_parse['grand_opening_bal']
            worksheet.cell(row=total_row, column=3).font = Font(bold=True)

        if With_Opeing_and_Closing:
            grand_debit_col_space_no = 4
            grand_credit_col_space_no = 5
        else:
            grand_debit_col_space_no = 3
            grand_credit_col_space_no = 4

        # Add total debit
        worksheet.cell(row=total_row, column=grand_debit_col_space_no).value = data_parse['grand_debit']
        worksheet.cell(row=total_row, column=grand_debit_col_space_no).font = Font(bold=True)
        
        # Add total credit
        worksheet.cell(row=total_row, column=grand_credit_col_space_no).value = data_parse['grand_credit']
        worksheet.cell(row=total_row, column=grand_credit_col_space_no).font = Font(bold=True)

        if With_Opeing_and_Closing:
            # Add total closing balance
            worksheet.cell(row=total_row, column=6).value = data_parse['grand_closing_balance']
            worksheet.cell(row=total_row, column=6).font = Font(bold=True)
        
        # Format total row
        thin = Side(border_style='thin', color='000000')
        border = Border(top=thin, bottom=thin)
        for col in range(1, 7):  # Columns A to G
            worksheet.cell(row=total_row, column=col).border = border

        
        format_excel_sheet(request , worksheet, workbook)

        # Apply formatting
    
    return response



def flatten_data(accounts, data=None ,  level=0, flattened=None ,  With_Opeing_and_Closing=True):


    if flattened is None:
        flattened = []
        if With_Opeing_and_Closing:
            flattened.append({
                'Account Title': "Account Title",
                # 'Account Type': "Account_Type",
                'Level': "Level",
                "Opening Balance": "Opening Balance",
                'Debit':"Debit",
                'Credit': "Credit",
                "Closing Balance": "Closing Balance",
                # 'Balance': account['balance'],
                # 'Is Open Account': account['is_open_account']
            })
        else:
            flattened.append({
                'Account Title': "Account Title",
                # 'Account Type': "Account_Type",
                'Level': "Level",
                'Debit':"Debit",
                'Credit': "Credit",
                # 'Balance': account['balance'],
                # 'Is Open Account': account['is_open_account']
            })
       
    for account in accounts:
        # Add current account
        spance_str = ''
        for i in range(0 , level):
            spance_str += '-'

        if With_Opeing_and_Closing:

            flattened.append({
                'Account Title': f"{spance_str} {account['account_title']} | {account['account_code']}",
                # 'Account Type': account['account_type'],
                'Level': account['level'],
                "Opening Balance": account['opening_balance'],
                'Debit': account['debit'],
                'Credit': account['credit'],
                "Closing Balance": account['closing_balance'],
                # 'Balance': account['balance'],
                # 'Is Open Account': account['is_open_account']
            })
        else:
            flattened.append({
                'Account Title': f"{spance_str} {account['account_title']} | {account['account_code']}",
                # 'Account Type': account['account_type'],
                'Level': account['level'],
                # "Opening Balance": account['opening_balance'],
                'Debit': account['debit'],
                'Credit': account['credit'],
                # "Closing Balance": account['closing_balance'],
                # 'Balance': account['balance'],
                # 'Is Open Account': account['is_open_account']
            })

        
        # Add children recursively
        if account['children']:
            flatten_data(account['children'], data , level + 1, flattened , With_Opeing_and_Closing)
    
    return flattened






def export_stock_balance(request):
    # Your JSON data



    get_com = data_filter_user_wise(request, Company).last()
    
    request_data = stock_accounts_tree_api(request)


    include_zero = request.GET.get('include_zero' , 'true') == 'true'
    With_Opeing_and_Closing = request.GET.get('show_balances', 'false') == 'true'

    data_parse = json.loads(request_data.content)

    if data_parse['success'] == True:
        data = data_parse['data']
    else:
        return HttpResponse(data_parse)

    # Flatten the nested JSON data
    flattened_data = stock_flatten_data(data , data_parse , 0 , None , With_Opeing_and_Closing)
    
    # Create DataFrame

    df = pd.DataFrame(flattened_data)

    # Create Excel response
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="Stock-Ledger-Summary-Report.xlsx"'
    
    # Write DataFrame to Excel
    with pd.ExcelWriter(response, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Stock Ledger Summary Reports', index=False)
        
        # Get the workbook and worksheet
        workbook = writer.book
        worksheet = writer.sheets['Stock Ledger Summary Reports']

        # Add header title
        if With_Opeing_and_Closing:
            worksheet.merge_cells('A1:G1')
        else:
            worksheet.merge_cells('A1:D1')
            
        title_cell = worksheet['A1']
        title_cell.value = f"{get_com.Company_Name} | Stock Summary Report | From :{data_parse['from_date']} - To:{data_parse['asOfdate']}"
        title_cell.font = Font(size=15, bold=True)
        title_cell.alignment = Alignment(horizontal='center', vertical='center')
        
        # Add total row
        total_row = len(df) + 3  # +3 because we started from row 3 (header title + column headers + data offset)
        
        # Add "Total" label
        worksheet.cell(row=total_row, column=1).value = "TOTAL"
        worksheet.cell(row=total_row, column=1).font = Font(bold=True)
        worksheet.cell(row=total_row, column=1).alignment = Alignment(horizontal='right')
        
        if With_Opeing_and_Closing:
            # Add total openig balance
            worksheet.cell(row=total_row, column=4).value = data_parse['grand_opening_bal']
            worksheet.cell(row=total_row, column=4).font = Font(bold=True)

        
        if With_Opeing_and_Closing:
            # Add total debit
            worksheet.cell(row=total_row, column=5).value = data_parse['grand_debit']
            worksheet.cell(row=total_row, column=5).font = Font(bold=True)
            
            # Add total credit
            worksheet.cell(row=total_row, column=6).value = data_parse['grand_credit']
            worksheet.cell(row=total_row, column=6).font = Font(bold=True)

        if With_Opeing_and_Closing:
            # Add total closing balance
            worksheet.cell(row=total_row, column=7).value = data_parse['grand_closing_balance']
            worksheet.cell(row=total_row, column=7).font = Font(bold=True)
        else:
            # Add total closing balance
            worksheet.cell(row=total_row, column=4).value = data_parse['grand_closing_balance']
            worksheet.cell(row=total_row, column=4).font = Font(bold=True)  
        
        # Format total row
        thin = Side(border_style='thin', color='000000')
        border = Border(top=thin, bottom=thin)
        for col in range(1, 7):  # Columns A to G
            worksheet.cell(row=total_row, column=col).border = border

        
        format_excel_sheet(request , worksheet, workbook)

        # Apply formatting
    
    return response



def stock_flatten_data(accounts, data=None ,  level=0, flattened=None ,  With_Opeing_and_Closing=True):


    if flattened is None:
        flattened = []
        if With_Opeing_and_Closing:
            flattened.append({
                'Item Name': "Item Name",
                'Unit': "Unit",
                'Level': "Level",
                "Opening Balance": "Opening Balance",
                'Stock-In':"Stock-In",
                'Stock-Out': "Stock-Out",
                "Closing Balance": "Closing Balance",
            })
        else:
            flattened.append({
                'Item Name': "Item Name",
                'Unit': "Unit",
                'Level': "Level",
                'Qty In Hand': "Qty In Hand",
            })
       
    for account in accounts:
        # Add current account
        spance_str = ''
        for i in range(0 , level):
            spance_str += '-'

        if With_Opeing_and_Closing:

            flattened.append({
                'Item Name': f"{spance_str} {account['account_title']} | {account['account_code']}",
                'Unit': account['account_type'],
                'Level': account['level'],
                "Opening Balance": account['opening_balance'],
                'Stock-In': account['debit'],
                'Stock-Out': account['credit'],
                "Closing Balance": account['closing_balance'],
            })
        else:
            flattened.append({
                'Item Name': f"{spance_str} {account['account_title']} | {account['account_code']}",
                'Unit': account['account_type'],
                'Level': account['level'],
                "Qty In Hand": account['closing_balance'],
            })

        
        # Add children recursively
        if account['children']:
            stock_flatten_data(account['children'], data , level + 1, flattened , With_Opeing_and_Closing)
    
    return flattened




def format_excel_sheet(request , worksheet, workbook):
    # Apply basic formatting
    # header_fill = workbook.add_format({
    #     'bold': True,
    #     'text_wrap': True,
    #     'valign': 'top',
    #     'fg_color': '#366092',
    #     'font_color': 'white',
    #     'border': 1
    # })

    get_com =  data_filter_user_wise(request, Company).last()
     # Styles
    header_fill = PatternFill(start_color=get_com.Color.replace('#' , ''), end_color=get_com.Color.replace('#' , ''), fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    header_align = Alignment(wrap_text=True, vertical='top')
    thin = Side(border_style='thin', color='000000')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Apply header formatting — assumes header is first row (row 1)
    for cell in worksheet[2]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_align
        cell.border = border
    

    fill = PatternFill(start_color="000000", end_color="000000", fill_type="solid")  # Black background
    font = Font(color="FFFFFF", bold=True)  # White bold text
    thin = Side(border_style="thin", color="000000")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    align = Alignment(horizontal="left", vertical="center")

    # Find column index of "Account Type"
    col_idx = None
    for cell in worksheet[2]:  # header row
        if cell.value == "Account Title" or cell.value == "Item Name":
            col_idx = cell.column
            break
    if not col_idx:
        return

    # Loop rows (skip header row)
    for row in worksheet.iter_rows(min_row=2):
        level = row[ worksheet.max_column - 5 ].value if "Level" in [c.value for c in worksheet[2]] else None  # try to get "Level" col
        if level == 0:  # only root-level accounts
            cell = row[col_idx - 1]  # adjust index
            cell.fill = fill
            cell.font = font
            cell.border = border
            cell.alignment = align
    
    # Apply header formatting
    # for col_num, value in enumerate(worksheet.row_values(0)):
    #     worksheet.write(0, col_num, value, header_fill)
    
    # Auto-adjust column widths
    for i, col in enumerate(worksheet.columns):
        try:
            max_length = 0
            column = col[0].column_letter
            for cell in col:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = (max_length + 2)
            worksheet.column_dimensions[column].width = adjusted_width
        except:
            pass





def ProductMasterCodeApi(request):
    
    if request.user.is_authenticated:
        acc_id =  request.GET.get('id')
        try:
            get_acc = Category.objects.get(id=acc_id)
        except:
            return JsonResponse({"reponse_type":'error' , 'msg':'Category Not Found'})
        
        count_Acc_obj = data_filter_user_wise(request , Category , Control_Account=get_acc).order_by('-Code').first()

        try:
            last_id = data_filter_user_wise(request , Category).last().id + 1
        except:
            last_id =  1

        try:
            openacc_last_id = data_filter_user_wise(request , ProductMaster).last().id + 1
        except:
            openacc_last_id =  1

        count_open_obj = data_filter_user_wise(request , ProductMaster , category=get_acc).order_by('-Code').first()


        get_Code = code_increment("PM-" , get_acc.Code , count_Acc_obj , count_open_obj)

        # get_Code = settings.self_code_gen(get_acc.Code , count_Acc_obj + count_open_obj)


        return JsonResponse({'reponse_type':'success' ,  'data':{'id':get_acc.id , 'gencode':get_Code , 'nature_name':get_acc.Account_Title , 'parent_code':get_acc.Code , 'last_id':last_id , 'openacc_last_id':openacc_last_id} , 'msg':f'Request Success'})
    else:
        return JsonResponse({"reponse_type":'error' , 'msg':'login_not'})


def get_product_detail(request):

    try:
        
        prod_id = request.GET.get("prod_id")
        get_prod = ProductMaster.objects.get(id=prod_id)
        
        if get_prod.sec_uom:
            sec_uom = get_prod.sec_uom.unit_value
        else:
            sec_uom = None

        get_prod_dict = {'id':get_prod.id , 'Code':get_prod.Code,  'item_name': get_prod.item_name, 'pri_uom': get_prod.pri_uom.unit_value, 'sec_uom':sec_uom , 'Purchase_Price': get_prod.Purchase_Price, 'sales_Price': get_prod.sales_Price, 'sales_tax': get_prod.sales_tax, 'discount': get_prod.discount, 'Expiry': get_prod.Expiry , 'min_stock': get_prod.min_stock, 'max_stock': get_prod.max_stock,}

        return JsonResponse({"data": get_prod_dict})

    except:
        return JsonResponse({"error" : "Product Not Found"})
    
# End API 




def purchaseinvoice_add(request):
    if request.user.is_authenticated and request.user.is_staff:
        invoice_type = request.GET.get('invoice_type')
        is_stock_url = request.GET.get('is_stock', 'Yes') 
        if request.method == "POST":

            try:
                with transaction.atomic():
                    is_stock = request.POST.get('is_stock', is_stock_url)

                    try:
                        get_user = Employee.objects.get(user=request.user , status="Active")
                    except:
                        messages.error(request , 'User Profile Not Found')
                        return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
                    # invoice details 
                    
                    if invoice_type == "Purchase":
                        invoice_number =  settings.modal_code_gen("PI" , PurchaseInvoice)
                        auto_invoice_type = "PURCHASE"
                    elif invoice_type == "Purchase_Return":
                        invoice_number =  settings.modal_code_gen("PRI" , PurchaseInvoice)
                        auto_invoice_type = "PURCHASE RETURN"
                    else:
                        messages.error(request , 'Invoice Type Not Found')
                        return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')

                    is_stock = request.POST.get('is_stock', 'Yes')
                    external_challan_id = request.POST.get('external_challan_id') or None

                    receiving_required = _purchase_receiving_required_for_invoice(request)

                    # Step 5: enforce / drop challan based on config
                    if is_stock == 'No' and receiving_required:
                        if not external_challan_id:
                            messages.error(request, 'Purchase Receiving (External Challan) is required for this company when creating a no-stock invoice.')
                            return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')
                        try:
                            get_external_challan = data_filter_user_wise(
                                request, ExternalChallan, id=external_challan_id
                            ).get(id=external_challan_id)
                        except Exception:
                            messages.error(request, 'Selected Purchase Receiving (External Challan) is invalid or unauthorized.')
                            return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')
                    elif is_stock == 'No' and not receiving_required:
                        # Not required — drop any stale submission
                        external_challan_id = None
                        get_external_challan = None
                    else:
                        # is_stock == 'Yes' → no challan handling (existing behavior)
                        try:
                            get_external_challan = (
                                data_filter_user_wise(request, ExternalChallan, id=external_challan_id)
                                .get(id=external_challan_id)
                                if external_challan_id else None
                            )
                        except Exception:
                            get_external_challan = None

                    purchase_ac_id = request.POST.get('purchase_ac_id')
                    vendor_id = request.POST.get('vendor_id')
                    due_date = request.POST.get('due_date')
                    invoice_date = request.POST.get('invoice_date')
                    tax_ac_id = request.POST.get('tax_ac_id')
                    further_tax_ac_id = request.POST.get('further_tax_ac_id')
                    advance_tax_ac_id = request.POST.get('advance_tax_ac_id')
                    advance_tax_ac_percentage = request.POST.get('advance_tax_ac_percentage')
                    sale_tax_type = request.POST.get('sale_tax_type')
                    gst = request.POST.get('gst')
                    credit_days =  float(request.POST.get('credit_days' , 0))
                    Terms =  float(request.POST.get('Terms' , 0))
                    Comments = request.POST.get('Comments' , '')
                    attachment = request.FILES.get('attachment')


                    # invoice Item Details 
                    store_name = request.POST.getlist('store_name')
                    product = request.POST.getlist('product')
                    qty_pri = request.POST.getlist('qty_pri')
                    qty_sec = request.POST.getlist('qty_sec')
                    rate = request.POST.getlist('rate')
                    discount_percentage = request.POST.getlist('discount_percentage')
                    discount_amount = request.POST.getlist('disc_amount')
                    sale_tax_per = request.POST.getlist('sale_tax_per')
                    further_tax_per = request.POST.getlist('further_tax_per')
                    item_expiry = request.POST.getlist('item_expiry')
                    


                    try:
                        get_party = data_filter_user_wise(request , OpenAccount , id=vendor_id , Status="Active").get(id=vendor_id , Status="Active")
                    except:
                        messages.error(request , 'Party Not Found!')
                        return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
                    
                    try:
                        get_purchase = data_filter_user_wise(request , OpenAccount , id=purchase_ac_id , Status="Active").get(id=purchase_ac_id , Status="Active")

                    except:
                        messages.error(request , 'Purchase A/C Not Found!')
                        return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
                    

                    try:
                        get_tax_acc = data_filter_user_wise(request , OpenAccount , id=tax_ac_id , Status="Active").get(id=tax_ac_id , Status="Active")
                    except:
                        messages.error(request , 'Tax A/C Not Found!')
                        return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
                    
                    try:
                        get_further_tax_acc = data_filter_user_wise(request , OpenAccount , id=further_tax_ac_id , Status="Active").get(id=further_tax_ac_id , Status="Active")

                    except:
                        messages.error(request , 'Further Tax A/C Not Found!')
                        return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')

                    try:
                        get_advance_tax_acc = data_filter_user_wise(request , OpenAccount , id=advance_tax_ac_id , Status="Active").get(id=advance_tax_ac_id , Status="Active")
                    except:
                        get_advance_tax_acc = None

                    
                    adv_tax_per_decimal = Decimal(str(advance_tax_ac_percentage)).quantize(
                        Decimal('0.0'),
                        rounding=ROUND_DOWN
                    )

                    invoice_created =  PurchaseInvoice.objects.create(
                        user=request.user,
                        branche=get_user.branche,
                        Voucher_Number=invoice_number,
                        Purchase_Ac=get_purchase,
                        Party=get_party,
                        Purchase_Tax_Ac=get_tax_acc,
                        Purchase_further_Tax_Ac=get_further_tax_acc,
                        Purchase_Advance_Tax_Ac=get_advance_tax_acc,
                        Sale_Tax_type=sale_tax_type,
                        invoice_date=invoice_date,
                        invoice_due_date=due_date,
                        GST=gst,
                        Credit_days=round(credit_days , 0),
                        Terms=round(Terms, 0),
                        Invoice_Type=auto_invoice_type,
                        is_stock=is_stock,             
                        external_challan=get_external_challan, 
                        Advance_Tax_236_percentage=adv_tax_per_decimal,
                        Comments=Comments,
                        Attachment=attachment
                    )

                    log_action(
                        user=invoice_created.user,
                        obj=invoice_created,
                        action_flag=ADDITION,
                        message=f"Added By {invoice_created.user}"
                    )



                    for st, pd , q1 , q2 , rt , dis , slt , ex , damt , ftt in itertools.zip_longest(store_name , product , qty_pri , qty_sec , rate , discount_percentage ,  sale_tax_per , item_expiry , discount_amount , further_tax_per):
                        try:
                            get_item = data_filter_user_wise(request, ProductMaster , id=pd , status="Active").get(id=pd , status="Active")

                            # ✅ NEW: Handle missing/0 store (from External Challan with NULL store)
                            if not st or st == '0':
                                messages.error(request, f"Store missing for product '{get_item.item_name}'. Please select a store in the challan or invoice.")
                                return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')

                            get_store = data_filter_user_wise(request , CompanyUnits , id=st).get(id=st)
                        
                            # iqty = float("{0:.3f}".format(float(q1)))
                            # iqty2 = float("{0:.3f}".format(float(q2)))
                            # irate = float("{0:.2f}".format(float(rt.replace(',' , ''))))
                            # dis_per = float("{0:.2f}".format(float(dis)))
                            # dis_amt = float("{0:.2f}".format(float(damt)))
                            # sale_tax_per = float("{0:.3f}".format(float(slt))) 

                            iqty = Decimal(str(q1)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)
                            iqty2 = Decimal(str(q2)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)
                            irate = Decimal(str(rt).replace(',', '')).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                            dis_per = Decimal(str(dis)).quantize(Decimal('0.01'),rounding=ROUND_DOWN)
                            dis_amt = Decimal(str(damt)).quantize( Decimal('0.01'),rounding=ROUND_DOWN)
                            sale_tax_per = Decimal(str(slt)).quantize(Decimal('0.01'),rounding=ROUND_DOWN)
                            further_tax_per = Decimal(str(ftt)).quantize(Decimal('0.01'),rounding=ROUND_DOWN)


                            if get_item.sec_uom:
                                items_sec_uom = get_item.sec_uom
                            else:
                                items_sec_uom = None

                            if ex and ex.strip():
                                try:
                                    # case 1: dd/mm/yyyy
                                    ex_formatted_date = datetime.strptime(ex, '%d/%m/%Y').date()
                                except ValueError:
                                    try:
                                        # case 2: yyyy-mm-dd (already correct)
                                        ex_formatted_date = datetime.strptime(ex, '%Y-%m-%d').date()
                                    except ValueError:
                                        ex_formatted_date = None
                            else:
                                ex_formatted_date = None

                            gross_amt = iqty * irate
                            if dis_amt > 0 and gross_amt > 0:
                                dis_per = (dis_amt / gross_amt * Decimal('100')).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                            elif dis_per > 0 and gross_amt > 0:
                                dis_amt = (gross_amt * dis_per / Decimal('100')).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                            else:
                                dis_per = Decimal('0.00')
                                dis_amt = Decimal('0.00')

                            create_item = PurchaseInvoiceItem.objects.create(
                                user=request.user,
                                branche=get_user.branche,
                                inovice=invoice_created,
                                Store=get_store,
                                Product=get_item,
                                Quantity_Primary=iqty,
                                UOM_Primary=get_item.pri_uom,
                                Quantity_Sec=iqty2,
                                UOM_Sec=items_sec_uom,
                                Rate=irate,
                                Discount_Percentage=dis_per,
                                Discount_Amount=dis_amt,
                                Sale_Tax_Percentage=sale_tax_per,
                                further_Tax_Percentage=further_tax_per,
                                Expiry_date=ex_formatted_date,

                            )


                            if iqty <= get_item.demand_order:
                                update_demand_order = float(get_item.demand_order) - float(iqty)
                            else:
                                update_demand_order = 0

                            get_update_item = data_filter_user_wise(request, ProductMaster , id=pd , status="Active").get(id=pd , status="Active")
                            get_update_item.demand_order = Decimal(update_demand_order) 
                            get_update_item.save()

                            
                            

                            log_action(
                                user=create_item.user,
                                obj=create_item,
                                action_flag=ADDITION,
                                message=f"Added By {create_item.user}"
                            )
        

                        except Exception as e:
                            messages.error(request , e)
                            return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
                        
            
                  
                    data_filter_user_wise(request, PurchaseInvoice , id=invoice_created.id).get(id=invoice_created.id).save()
                    messages.success(request , 'Purchase Invoice Successfully Created')

                    _save = request.POST.get('_save','')
                    _addanother = request.POST.get('_addanother','')
                    _continue = request.POST.get('_continue','')
                    _save_print = request.POST.get('_save_print','')


                    if _save == "Save":
                        return redirect('/app/purchaseinvoice/')
                    elif _addanother == "Save and add another":
                        return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
                    elif _continue == "Save and continue editing":
                        return redirect(f'/app/purchaseinvoice/{invoice_created.id}/change/')
                    elif _save_print == "Save and print":
                        return redirect(f'/api/print-invoice/{invoice_created.id}/purchaseinvoice/pdf/')

            except Exception as e:
                messages.error(request , e)
                return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}') 


        else:
            messages.error(request , 'Invalid Request')
            return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
    else:
        messages.error(request , 'Sorry User is Not Authenticated')
        return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
    


def purchaseinvoice_update(request , id):
    if request.user.is_authenticated and request.user.is_staff:
        if request.method == "POST":
            try:
                with transaction.atomic():
                    

                    try:
                        get_invoice =  data_filter_user_wise(request, PurchaseInvoice , id=id).get(id=id)
                    except:
                        messages.error(request , f'Inovice {id} is Not Found')
                        return redirect(f'/app/purchaseinvoice/')

                    is_stock = request.POST.get('is_stock', 'Yes')
                    external_challan_id = request.POST.get('external_challan_id') or None

                    receiving_required = _purchase_receiving_required_for_invoice(request)

                    if is_stock == 'No' and receiving_required:
                        if not external_challan_id:
                            # allow preserving legacy challan on the existing invoice
                            if get_invoice.external_challan_id:
                                get_external_challan = get_invoice.external_challan
                            else:
                                messages.error(request, 'Purchase Receiving (External Challan) is required for this company when saving a no-stock invoice.')
                                return redirect(f'/app/purchaseinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')
                        else:
                            try:
                                get_external_challan = data_filter_user_wise(
                                    request, ExternalChallan, id=external_challan_id
                                ).get(id=external_challan_id)
                            except Exception:
                                messages.error(request, 'Selected Purchase Receiving (External Challan) is invalid or unauthorized.')
                                return redirect(f'/app/purchaseinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')
                    elif is_stock == 'No' and not receiving_required:
                        # Not required — preserve legacy, drop new submissions
                        if get_invoice.external_challan_id:
                            get_external_challan = get_invoice.external_challan
                        else:
                            external_challan_id = None
                            get_external_challan = None
                    else:
                        # is_stock == 'Yes' → no challan handling (existing behavior)
                        try:
                            get_external_challan = (
                                data_filter_user_wise(request, ExternalChallan, id=external_challan_id)
                                .get(id=external_challan_id)
                                if external_challan_id else None
                            )
                        except Exception:
                            get_external_challan = None

                    try:
                        get_external_challan = (
                            data_filter_user_wise(request, ExternalChallan, id=external_challan_id)
                            .get(id=external_challan_id)
                            if external_challan_id else None
                        )
                    except Exception:
                        get_external_challan = None
                
                    if get_invoice.Invoice_Type == "PURCHASE":
                        invoice_type = "Purchase"
                    elif get_invoice.Invoice_Type == "PURCHASE RETURN":
                        invoice_type = "Purchase_Return"
                    else:
                        messages.error(request , 'Invoice Type Not Found')
                        return redirect(f'/app/purchaseinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')

                    try:
                        get_user = Employee.objects.get(user=request.user , status="Active")
                    except:
                        messages.error(request , 'User Profile Not Found')
                        return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')

                    # invoice details 
                
                    purchase_ac_id = request.POST.get('purchase_ac_id')
                    vendor_id = request.POST.get('vendor_id')
                    due_date = request.POST.get('due_date')
                    invoice_date = request.POST.get('invoice_date')
                    tax_ac_id = request.POST.get('tax_ac_id')
                    further_tax_ac_id = request.POST.get('further_tax_ac_id')
                    advance_tax_ac_id = request.POST.get('advance_tax_ac_id')
                    advance_tax_ac_percentage = request.POST.get('advance_tax_ac_percentage')
                    sale_tax_type = request.POST.get('sale_tax_type')
                    gst = request.POST.get('gst')
                    credit_days = request.POST.get('credit_days' , 0)
                    Terms = request.POST.get('Terms' , 0)
                    Comments = request.POST.get('Comments' , '')
                    attachment = request.FILES.get('attachment')

                    # invoice Item Details 
                    productitem_id = request.POST.getlist('productitem_id')
                    del_row = request.POST.getlist('del_row_id')
                    store_name = request.POST.getlist('store_name')
                    product = request.POST.getlist('product')
                    qty_pri = request.POST.getlist('qty_pri')
                    qty_sec = request.POST.getlist('qty_sec')
                    rate = request.POST.getlist('rate')
                    discount_percentage = request.POST.getlist('discount_percentage')
                    discount_amount = request.POST.getlist('disc_amount')
                    sale_tax_per = request.POST.getlist('sale_tax_per')
                    further_tax_per = request.POST.getlist('further_tax_per')
                    item_expiry = request.POST.getlist('item_expiry')


                    try:
                        get_party = data_filter_user_wise(request , OpenAccount , id=vendor_id , Status="Active").get(id=vendor_id , Status="Active")
                    except:
                        messages.error(request , 'Party Not Found!')
                        return redirect(f'/app/purchaseinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')
                    
                    
                    try:
                        get_purchase = data_filter_user_wise(request , OpenAccount , id=purchase_ac_id , Status="Active").get(id=purchase_ac_id , Status="Active")
                    except:
                        messages.error(request , 'Purchase A/C Not Found!')
                        return redirect(f'/app/purchaseinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')
                    
                    try:
                        get_tax_acc = data_filter_user_wise(request , OpenAccount , id=tax_ac_id , Status="Active").get(id=tax_ac_id , Status="Active")
                    except:
                        messages.error(request , 'Tax A/C Not Found!')
                        return redirect(f'/app/purchaseinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')

                    try:
                        get_further_tax_acc = data_filter_user_wise(request , OpenAccount , id=further_tax_ac_id , Status="Active").get(id=further_tax_ac_id , Status="Active")
                    except: 
                        messages.error(request , 'Further Tax A/C Not Found!')
                        return redirect(f'/app/purchaseinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')


                    try:
                        get_advance_tax_acc = data_filter_user_wise(request , OpenAccount , id=advance_tax_ac_id , Status="Active").get(id=advance_tax_ac_id , Status="Active")
                    except:
                        get_advance_tax_acc = None


                    if attachment:
                        fss = FileSystemStorage(location=settings.UPLOAD_ROOT , base_url='app/attachmnt')
                        filename = fss.save(attachment.name,attachment)
                        attachment = f"app/attachmnt/{filename}"
                    else:
                        attachment = get_invoice.Attachment

                    adv_tax_per_decimal = Decimal(str(advance_tax_ac_percentage)).quantize(
                        Decimal('0.0'),
                        rounding=ROUND_DOWN
                    )

                    
                    get_invoice.Purchase_Ac = get_purchase
                    get_invoice.Party = get_party
                    get_invoice.is_stock = is_stock
                    get_invoice.external_challan = get_external_challan
                    get_invoice.Purchase_Tax_Ac=get_tax_acc
                    get_invoice.Purchase_further_Tax_Ac=get_further_tax_acc
                    get_invoice.Purchase_Advance_Tax_Ac=get_advance_tax_acc
                    get_invoice.Sale_Tax_type = sale_tax_type
                    get_invoice.invoice_date = invoice_date
                    get_invoice.invoice_due_date = due_date
                    get_invoice.GST = gst
                    get_invoice.Credit_days = credit_days
                    get_invoice.Terms = Terms
                    get_invoice.Comments = Comments
                    get_invoice.Advance_Tax_236_percentage=adv_tax_per_decimal
                    get_invoice.Attachment = attachment

                    old_is_stock = get_invoice.is_stock

                    # If is_stock changed (Yes → No or No → Yes), delete old stock ledger entries
                    if old_is_stock != is_stock:
                        purchase_item_ct = ContentType.objects.get_for_model(PurchaseInvoiceItem)
                        old_item_ids = list(get_invoice.purchaseinvoiceitem_set.values_list('id', flat=True))
                        if old_item_ids:
                            StockLadger.objects.filter(
                                voucher_type=purchase_item_ct,
                                voucher_id__in=old_item_ids
                            ).delete()

                    get_invoice.is_stock = is_stock
                    get_invoice.external_challan = get_external_challan


                    get_invoice.save()


                    try:
                        new_get_invoice =  data_filter_user_wise(request , PurchaseInvoice , id=id).get(id=id)
                    except:
                        messages.error(request , f'Inovice {id} is Not Found')
                        return redirect(f'/app/purchaseinvoice/')
                    

                    change_msg = get_change_message(get_invoice, new_get_invoice)
                    if change_msg != "No changes detected":
                        log_action(
                            user=request.user,
                            obj=get_invoice,
                            action_flag=CHANGE,
                            message=change_msg,
                        )


                    for pid , did , st, pd , q1 , q2 , rt , dis , slt , ex , damt , ftt in itertools.zip_longest(productitem_id , del_row , store_name , product , qty_pri , qty_sec , rate , discount_percentage , sale_tax_per , item_expiry , discount_amount , further_tax_per , fillvalue=None):
                        
                            try:
                                get_item = data_filter_user_wise(request, ProductMaster, id=pd , status="Active").get(id=pd , status="Active")
                                get_store = data_filter_user_wise(request , CompanyUnits , id=st).get(id=st)

                                if pid not in del_row:
                                    # iqty = float("{0:.3f}".format(float(q1)))
                                    # iqty2 = float("{0:.3f}".format(float(q2)))
                                    # irate = float("{0:.3f}".format(float(rt.replace(',' , ''))))
                                    # dis_per = float("{0:.3f}".format(float(dis)))
                                    # sale_tax_per = float("{0:.3f}".format(float(slt))) 
                                    # gross_amt = float("{0:.2f}".format(float(iqty) * float(irate)))
                                    # dis_amo_num = float("{0:.2f}".format((gross_amt * dis_per) / 100))
                                    # excl_amo_num = float("{0:.2f}".format(gross_amt - dis_amo_num)) 
                                    # sale_tax_amt = float("{0:.2f}".format((excl_amo_num * sale_tax_per) / 100))
                                    # net_amt = float("{0:.2f}".format(excl_amo_num - sale_tax_amt)) 

                                    iqty = Decimal(str(q1)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)
                                    iqty2 = Decimal(str(q2)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)
                                    irate = Decimal(str(rt).replace(',', '')).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                                    dis_per = Decimal(str(dis)).quantize(Decimal('0.01'),rounding=ROUND_DOWN)
                                    dis_amt = Decimal(str(damt)).quantize( Decimal('0.01'),rounding=ROUND_DOWN)
                                    sale_tax_per = Decimal(str(slt)).quantize(Decimal('0.01'),rounding=ROUND_DOWN)
                                    further_tax_per = Decimal(str(ftt)).quantize(Decimal('0.01'),rounding=ROUND_DOWN)

                                    if get_item.sec_uom:
                                        items_sec_uom = get_item.sec_uom
                                    else:
                                        items_sec_uom = None

                                    try:
                                        get_old_item = data_filter_user_wise(request , PurchaseInvoiceItem , id=pid, inovice=get_invoice).get(id=pid, inovice=get_invoice)
                                    except:
                                        get_old_item = None

                                    if ex and ex.strip():
                                        try:
                                            # case 1: dd/mm/yyyy
                                            ex_formatted_date = datetime.strptime(ex, '%d/%m/%Y').date()
                                        except ValueError:
                                            try:
                                                # case 2: yyyy-mm-dd (already correct)
                                                ex_formatted_date = datetime.strptime(ex, '%Y-%m-%d').date()
                                            except ValueError:
                                                ex_formatted_date = None
                                    else:
                                        ex_formatted_date = None


                                    gross_amt = iqty * irate
                                    if dis_amt > 0 and gross_amt > 0:
                                        dis_per = (dis_amt / gross_amt * Decimal('100')).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                                    elif dis_per > 0 and gross_amt > 0:
                                        dis_amt = (gross_amt * dis_per / Decimal('100')).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                                    else:
                                        dis_per = Decimal('0.00')
                                        dis_amt = Decimal('0.00')

                                    update_item ,  create_item = PurchaseInvoiceItem.objects.update_or_create(
                                        id=pid,
                                        inovice=get_invoice,
                                        defaults={
                                        'user':request.user,
                                        'branche':get_user.branche,
                                        'inovice':get_invoice, 
                                        'Store':get_store,
                                        'Product':get_item,
                                        'Quantity_Primary':iqty,
                                        'UOM_Primary':get_item.pri_uom,
                                        'Quantity_Sec':iqty2,
                                        'UOM_Sec':items_sec_uom,
                                        'Rate':irate,
                                        'Discount_Percentage':dis_per,
                                        'Sale_Tax_Percentage':sale_tax_per,
                                        'Discount_Amount':dis_amt,
                                        'further_Tax_Percentage':further_tax_per,
                                        'Expiry_date':ex_formatted_date
            

                                        }

                                    )

                                    
                                    if get_old_item:
                                        current_demand_order = float(get_item.demand_order) + float(get_old_item.Quantity_Primary)
                                    else:
                                        current_demand_order = float(get_item.demand_order)
                                    if iqty <= current_demand_order:
                                        update_demand_order = current_demand_order - float(iqty)
                                    else:
                                        update_demand_order = 0

                                    get_update_item = data_filter_user_wise(request, ProductMaster , id=pd , status="Active").get(id=pd , status="Active")
                                    get_update_item.demand_order = Decimal(update_demand_order) 
                                    get_update_item.save()

                                    

                                    # data_filter_user_wise(request , PurchaseInvoiceItem , id=pid, inovice=get_invoice,).get(id=pid,  inovice=get_invoice,).save()


                                    if create_item == True:
                                        log_action(
                                            user=request.user,
                                            obj=update_item,
                                            action_flag=ADDITION,
                                            message=f"Added By {request.user}"
                                        )
                                    else:
                                        if get_old_item:
                                            change_msg = get_change_message(get_old_item, update_item)
                                            if change_msg != "No changes detected":
                                                log_action(
                                                    user=request.user,
                                                    obj=update_item,
                                                    action_flag=CHANGE,
                                                    message=change_msg,
                                                )

                                else:
                                    try:
                                        get_del_item_obj = data_filter_user_wise(request, PurchaseInvoiceItem , id=pid, inovice=get_invoice).get(id=pid, inovice=get_invoice)
                                        log_action(
                                            user=request.user,
                                            obj=get_del_item_obj,
                                            action_flag=DELETION,
                                            message=f"Deleted {get_del_item_obj.Product.item_name} | {get_del_item_obj.inovice.Voucher_Number}",
                                        )
                                        data_filter_user_wise(request , PurchaseInvoiceItem , id=pid, inovice=get_invoice).delete()
                                    except:
                                        pass
                                        
                                        # StockLadger.objects.filter(voucher_id=pid).delete()


                            except Exception as e:
                                messages.error(request , e)
                                return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
                        
                    

                    data_filter_user_wise(request, PurchaseInvoice , id=id).get(id=id).save()

                    _save = request.POST.get('_save','')
                    _addanother = request.POST.get('_addanother','')
                    _continue = request.POST.get('_continue','')
                    _save_print = request.POST.get('_save_print','')

                    messages.success(request , 'Purchase Invoice Successfully Updated')

                    if _save == "Save":
                        return redirect('/app/purchaseinvoice/')
                    elif _addanother == "Save and add another":
                        return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
                    elif _continue == "Save and continue editing":
                        return redirect(f'/app/purchaseinvoice/{id}/change/')
                    elif _save_print == "Save and print":
                        return redirect(f'/api/print-invoice/{id}/purchaseinvoice/pdf/')

            except Exception as e:
                messages.error(request , e)
                return redirect(f'/app/purchaseinvoice/{id}/change/?invoice_type={invoice_type}')

        else:
            messages.error(request , 'Invalid Request')
            return redirect(f'/app/purchaseinvoice/')
    else:
        messages.error(request , 'Sorry User is Not Authenticated')
        return redirect(f'/app/purchaseinvoice/')




def saleinvoice_add(request):
    if request.user.is_authenticated and request.user.is_staff:
        invoice_type = request.GET.get('invoice_type')
        is_stock_url = request.GET.get('is_stock', 'Yes')

        if request.method != "POST":
            messages.error(request, 'Invalid Request')
            return redirect(f'/app/saleinvoice/')

        try:
            with transaction.atomic():
                is_stock = request.POST.get('is_stock', is_stock_url)

                # ─── employee ────────────────────────────────────
                try:
                    get_user = Employee.objects.get(user=request.user, status="Active")
                except Exception:
                    messages.error(request, 'User Profile Not Found')
                    return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                # ─── invoice number & type ───────────────────────
                if invoice_type == "Sale":
                    invoice_number = settings.modal_code_gen("SI", SaleInvoice)
                    auto_invoice_type = "SALE"
                elif invoice_type == "Sale_Return":
                    invoice_number = settings.modal_code_gen("SRI", SaleInvoice)
                    auto_invoice_type = "SALE RETURN"
                else:
                    messages.error(request, 'Invoice Type Not Found')
                    return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')

                # ─── header fields ───────────────────────────────
                sale_ac_id = request.POST.get('sale_ac_id')
                vendor_id = request.POST.get('vendor_id')
                due_date = request.POST.get('due_date')
                invoice_date = request.POST.get('invoice_date')

                tax_ac_id = request.POST.get('tax_ac_id')
                further_tax_ac_id = request.POST.get('further_tax_ac_id')
                advance_tax_ac_id = request.POST.get('advance_tax_ac_id')
                advance_tax_ac_percentage = request.POST.get('advance_tax_ac_percentage', 0)

                sale_tax_type = request.POST.get('sale_tax_type')
                gst = request.POST.get('gst')
                credit_days = float(request.POST.get('credit_days', 0))
                Terms = float(request.POST.get('Terms', 0))
                Comments = request.POST.get('Comments', '')
                attachment = request.FILES.get('attachment')

                destination_id = request.POST.get('destination_id')
                delivery_courier = request.POST.get('delivery_courier')
                service_type_id = request.POST.get('service_type_id')
                api_cn = request.POST.get('api_cn')

                # ─── Sale Order (only if is_stock == No) ─────────
                sale_order_id = request.POST.get('sale_order_id') or None

                # ─── item arrays ─────────────────────────────────
                store_name = request.POST.getlist('store_name')
                product = request.POST.getlist('product')
                qty_pri = request.POST.getlist('qty_pri')
                qty_sec = request.POST.getlist('qty_sec')
                rate = request.POST.getlist('rate')
                discount_percentage = request.POST.getlist('discount_percentage')
                discount_amount = request.POST.getlist('disc_amount')
                sale_tax_per = request.POST.getlist('sale_tax_per')
                further_tax_per = request.POST.getlist('further_tax_per')
                sale_challan_item_ids = request.POST.getlist('item_sale_challan_item')
                if not sale_challan_item_ids:
                    sale_challan_item_ids = [
                        request.POST.get(f'item_sale_challan_item_{i}', '')
                        for i in range(len(product))
                    ]

                # ─── account lookups ─────────────────────────────

                sale_challan_id = request.POST.get('sale_challan_id') or None
                if is_stock == "No" and sale_challan_id and not vendor_id:
                    _ch = data_filter_user_wise(request, SaleChallan, id=sale_challan_id).first()
                    if _ch and _ch.customer_id:
                        vendor_id = _ch.customer_id
                        request.POST = request.POST.copy()
                        request.POST['vendor_id'] = str(vendor_id)

                try:
                    get_party = data_filter_user_wise(
                        request, OpenAccount, id=vendor_id, Status="Active"
                    ).get(id=vendor_id, Status="Active")
                except Exception:
                    messages.error(request, 'Party Not Found!')
                    return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                try:
                    sale_ac_id = data_filter_user_wise(
                        request, OpenAccount, id=sale_ac_id, Status="Active"
                    ).get(id=sale_ac_id, Status="Active")
                except Exception:
                    messages.error(request, 'Sale A/C Not Found!')
                    return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                try:
                    tax_ac_id = data_filter_user_wise(
                        request, OpenAccount, id=tax_ac_id, Status="Active"
                    ).get(id=tax_ac_id, Status="Active")
                except Exception:
                    messages.error(request, 'Tax A/C Not Found!')
                    return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                try:
                    get_further_tax_acc = data_filter_user_wise(
                        request, OpenAccount, id=further_tax_ac_id, Status="Active"
                    ).get(id=further_tax_ac_id, Status="Active")
                except Exception:
                    messages.error(request, 'Further Tax A/C Not Found!')
                    return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                try:
                    get_destination = Destination.objects.get(id=destination_id)
                except Exception:
                    get_destination = None

                try:
                    get_courier = CourierServiceProvider.objects.get(id=delivery_courier)
                except Exception:
                    get_courier = None

                try:
                    get_advance_tax_acc = data_filter_user_wise(
                        request, OpenAccount, id=advance_tax_ac_id, Status="Active"
                    ).get(id=advance_tax_ac_id, Status="Active")
                except Exception:
                    get_advance_tax_acc = None

                try:
                    adv_tax_per_decimal = Decimal(str(advance_tax_ac_percentage or 0)).quantize(
                        Decimal('0.0'), rounding=ROUND_DOWN
                    )
                except Exception:
                    adv_tax_per_decimal = Decimal('0.0')

                # ─── Resolve Sale Order (only used in normal mode) ─
                get_sale_order = None
                if is_stock == "No" and sale_order_id:
                    try:
                        get_sale_order = data_filter_user_wise(
                            request, SaleOrder, id=sale_order_id
                        ).first()

                        if not get_sale_order:
                            messages.error(request, 'Sale Order not found or not authorized.')
                            return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                        # Safety: party must match SO customer
                        if get_sale_order.customer_id != get_party.id:
                            messages.error(
                                request,
                                f'Sale Order customer ({get_sale_order.customer.Account_Name if get_sale_order.customer else "—"}) '
                                f'does not match selected Customer ({get_party.Account_Name}).'
                            )
                            return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                        # Safety: closed / cancelled SO
                        if get_sale_order.status in ('Closed', 'Cancelled'):
                            messages.error(
                                request,
                                f'Sale Order {get_sale_order.so_no} is {get_sale_order.status} — cannot create invoice.'
                            )
                            return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                    except Exception as e:
                        messages.error(request, f'Sale Order error: {e}')
                        return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                challan_required = _sale_challan_required_for_invoice(request)

                sale_challan_id = request.POST.get('sale_challan_id') or None
                get_sale_challan = None

                if is_stock == "No" and challan_required:
                    # Challan is MANDATORY for is_stock=No
                    if not sale_challan_id:
                        messages.error(
                            request,
                            'Sale Challan is required for this company '
                            'when creating a no-stock sale invoice.'
                        )
                        return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                    get_sale_challan = data_filter_user_wise(
                        request, SaleChallan, id=sale_challan_id
                    ).first()
                    if not get_sale_challan:
                        messages.error(request, 'Sale Challan not found or not authorized.')
                        return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                    if get_sale_challan.customer_id != get_party.id:
                        messages.error(
                            request,
                            f'Sale Challan customer ({get_sale_challan.customer.Account_Name if get_sale_challan.customer else "—"}) '
                            f'does not match selected Customer ({get_party.Account_Name}).'
                        )
                        return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                    # derive SO from challan if not already selected
                    if not get_sale_order and get_sale_challan.sale_order_id:
                        get_sale_order = get_sale_challan.sale_order

                elif is_stock == "No" and not challan_required:
                    # Not required — drop any stale submission for NEW invoices
                    sale_challan_id = None
                    get_sale_challan = None

                else:
                    # is_stock == "Yes" → existing behavior (challan ignored / null)
                    if sale_challan_id:
                        try:
                            get_sale_challan = data_filter_user_wise(
                                request, SaleChallan, id=sale_challan_id
                            ).first()
                        except Exception:
                            get_sale_challan = None
                    else:
                        get_sale_challan = None

                # ── Validate each item against challan remaining qty ──
                if is_stock == "No" and get_sale_challan:
                    remaining_map = {}
                    for it in get_sale_challan.items.all():
                        already = SaleInvoiceItem.objects.filter(
                            sale_challan_item=it
                        ).aggregate(total=Sum('Quantity_Primary'))['total'] or 0
                        remaining_map[str(it.id)] = float(it.qty or 0) - float(already)

                    # If challan has no remaining items at all → fail early
                    if not remaining_map or all(v <= 0 for v in remaining_map.values()):
                        messages.error(
                            request,
                            f'Sale Challan {get_sale_challan.challan_id} has no remaining '
                            f'quantity to invoice.'
                        )
                        return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                    errors = []
                    processed_any = False
                    i = 0
                    while True:
                        pid = request.POST.get(f'item_product_{i}')
                        if pid is None:
                            break
                        if pid:
                            processed_any = True
                            qty_raw = request.POST.get(f'item_qty_{i}', '0') or '0'
                            try:
                                qty = float(qty_raw)
                            except ValueError:
                                qty = 0
                            scl_id = (request.POST.get(f'item_sale_challan_item_{i}') or '').strip()
                            name = request.POST.get(f'item_name_{i}') or f'Row {i+1}'

                            if qty <= 0:
                                errors.append(f"{name}: qty must be > 0")
                            elif not scl_id:
                                errors.append(f"{name}: challan line missing — reload from challan")
                            elif scl_id not in remaining_map:
                                errors.append(f"{name}: challan line not found in selected challan")
                            elif qty > remaining_map[scl_id] + 1e-9:
                                errors.append(
                                    f"{name}: allowed {remaining_map[scl_id]:.3f}, entered {qty:.3f}"
                                )
                        i += 1

                    if not processed_any:
                        messages.error(request, 'No items submitted — please load from Sale Challan.')
                        return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                    if errors:
                        messages.error(request, 'Invoice validation failed: ' + '; '.join(errors))
                        return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                # ─── create invoice header ───────────────────────
                invoice_created = SaleInvoice.objects.create(
                    user=request.user,
                    branche=get_user.branche,
                    Voucher_Number=invoice_number,
                    Sale_Ac=sale_ac_id,
                    Party=get_party,
                    Sale_Tax_Ac=tax_ac_id,
                    Sale_further_Tax_Ac=get_further_tax_acc,
                    Sale_Advance_Tax_Ac=get_advance_tax_acc,
                    DELIVERY_RIDER=get_courier,
                    Api_Sp_Type=service_type_id,
                    destination=get_destination,
                    Api_Tracking_No=api_cn,
                    Sale_Tax_type=sale_tax_type,
                    invoice_date=invoice_date,
                    invoice_due_date=due_date,
                    GST=gst,
                    Credit_days=credit_days,
                    Terms=Terms,
                    Invoice_Type=auto_invoice_type,
                    is_stock=is_stock,
                    Advance_Tax_236_percentage=adv_tax_per_decimal,
                    Comments=Comments,
                    Attachment=attachment,
                    sale_order=get_sale_order,
                    sale_challan=get_sale_challan,
                )

                log_action(
                    user=invoice_created.user,
                    obj=invoice_created,
                    action_flag=ADDITION,
                    message=f"Added By {invoice_created.user}"
                )

                # ─── line items ──────────────────────────────────
                for st, pd, q1, q2, rt, dis, slt, damt, ftt, scl_item_id in itertools.zip_longest(
                    store_name, product, qty_pri, qty_sec, rate,
                    discount_percentage, sale_tax_per, discount_amount, further_tax_per,
                    sale_challan_item_ids,
                ):
                    try:
                        get_item = data_filter_user_wise(
                            request, ProductMaster, id=pd, status="Active"
                        ).get(id=pd, status="Active")

                        # In normal mode, store_name is submitted as a hidden input so 'st' is always present
                        try:
                            get_store = data_filter_user_wise(
                                request, CompanyUnits, id=st
                            ).get(id=st)
                        except Exception:
                            # Fallback: first store
                            get_store = data_filter_user_wise(request, CompanyUnits).first()
                            if not get_store:
                                messages.error(request, 'No store available for this branch.')
                                raise Exception("No store available")

                        iqty   = Decimal(str(q1)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)
                        iqty2  = Decimal(str(q2)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)
                        irate  = Decimal(str(rt).replace(',', '')).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                        dis_per = Decimal(str(dis)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                        dis_amt = Decimal(str(damt)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                        st_per  = Decimal(str(slt)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                        ft_per  = Decimal(str(ftt)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

                        items_sec_uom = get_item.sec_uom if get_item.sec_uom else None

                        # ✅ Stock check ONLY if is_stock == Yes
                        if is_stock == "Yes":
                            available = float(item_store_wise_current_stock(
                                request, get_item, store_filter=get_store.id
                            ))
                            if iqty > available:
                                messages.error(
                                    request,
                                    f'Only {available} {get_item.pri_uom} Stock Available for {get_item.item_name}'
                                )
                                continue  # skip this item only

                        create_item = SaleInvoiceItem.objects.create(
                            user=request.user,
                            branche=get_user.branche,
                            inovice=invoice_created,
                            Store=get_store,
                            Product=get_item,
                            Quantity_Primary=iqty,
                            UOM_Primary=get_item.pri_uom,
                            Quantity_Sec=iqty2,
                            UOM_Sec=items_sec_uom,
                            Rate=irate,
                            Discount_Percentage=dis_per,
                            Discount_Amount=dis_amt,
                            Sale_Tax_Percentage=st_per,
                            further_Tax_Percentage=ft_per,
                            sale_challan_item_id=scl_item_id or None,
                        )

                        log_action(
                            user=create_item.user,
                            obj=create_item,
                            action_flag=ADDITION,
                            message=f"Added By {create_item.user}"
                        )

                    except Exception as e:
                        messages.error(request, f'Item error: {e}')
                        return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')

                # ✅ re-save header → recalculates totals & journal entries
                data_filter_user_wise(request, SaleInvoice, id=invoice_created.id)\
                    .get(id=invoice_created.id).save()

                messages.success(request, 'Sale Invoice Successfully Created')

                _save       = request.POST.get('_save', '')
                _addanother = request.POST.get('_addanother', '')
                _continue   = request.POST.get('_continue', '')
                _save_print = request.POST.get('_save_print', '')

                stock_qs = f"&is_stock={is_stock}" if is_stock == "No" else ""

                if _save == "Save":
                    return redirect('/app/saleinvoice/')
                elif _addanother == "Save and add another":
                    return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}{stock_qs}')
                elif _continue == "Save and continue editing":
                    return redirect(f'/app/saleinvoice/{invoice_created.id}/change/')
                elif _save_print == "Save and print":
                    return redirect(f'/api/print-invoice/{invoice_created.id}/saleinvoice/pdf/')

        except Exception as e:
            messages.error(request, f'Unexpected error: {e}')
            return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}&is_stock={is_stock}')
    else:
        messages.error(request, 'Sorry User is Not Authenticated')
        return redirect(f'/app/saleinvoice/')


def saleinvoice_update(request, id):
    if request.user.is_authenticated and request.user.is_staff:
        if request.method != "POST":
            messages.error(request, 'Invalid Request')
            return redirect(f'/app/saleinvoice/')

        try:
            with transaction.atomic():

                # ─── fetch existing invoice ──────────────────────
                try:
                    get_invoice = data_filter_user_wise(
                        request, SaleInvoice, id=id
                    ).get(id=id)
                except Exception:
                    messages.error(request, f'Invoice {id} is Not Found')
                    return redirect(f'/app/saleinvoice/')

                if get_invoice.Invoice_Type == "SALE":
                    invoice_type = "Sale"
                elif get_invoice.Invoice_Type == "SALE RETURN":
                    invoice_type = "Sale_Return"
                else:
                    messages.error(request, 'Invoice Type Not Found')
                    return redirect(
                        f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}'
                    )

                # ─── employee ────────────────────────────────────
                try:
                    get_user = Employee.objects.get(user=request.user, status="Active")
                except Exception:
                    messages.error(request, 'User Profile Not Found')
                    return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')

                # ─── is_stock (falls back to existing) ───────────
                is_stock = request.POST.get('is_stock', get_invoice.is_stock)
                old_is_stock = get_invoice.is_stock

                # ─── header fields ───────────────────────────────
                sale_ac_id = request.POST.get('sale_ac_id')
                vendor_id = request.POST.get('vendor_id')
                due_date = request.POST.get('due_date')
                invoice_date = request.POST.get('invoice_date')

                tax_ac_id = request.POST.get('tax_ac_id')
                further_tax_ac_id = request.POST.get('further_tax_ac_id')
                advance_tax_ac_id = request.POST.get('advance_tax_ac_id')
                advance_tax_ac_percentage = request.POST.get('advance_tax_ac_percentage', 0)

                sale_tax_type = request.POST.get('sale_tax_type')
                gst = request.POST.get('gst')
                credit_days = float(request.POST.get('credit_days', 0))
                Terms = float(request.POST.get('Terms', 0))
                Comments = request.POST.get('Comments', '')
                attachment = request.FILES.get('attachment')

                destination_id = request.POST.get('destination_id')
                delivery_courier = request.POST.get('delivery_courier')
                service_type_id = request.POST.get('service_type_id')
                api_cn = request.POST.get('api_cn')

                # ─── Sale Order (only used in normal mode) ───────
                sale_order_id = request.POST.get('sale_order_id') or None

                # ─── item arrays ─────────────────────────────────
                productitem_id = request.POST.getlist('productitem_id')
                del_row = request.POST.getlist('del_row_id')
                store_name = request.POST.getlist('store_name')
                product = request.POST.getlist('product')
                qty_pri = request.POST.getlist('qty_pri')
                qty_sec = request.POST.getlist('qty_sec')
                rate = request.POST.getlist('rate')
                discount_percentage = request.POST.getlist('discount_percentage')
                discount_amount = request.POST.getlist('disc_amount')
                sale_tax_per = request.POST.getlist('sale_tax_per')
                further_tax_per = request.POST.getlist('further_tax_per')
                sale_challan_item_ids = request.POST.getlist('item_sale_challan_item')
                if not sale_challan_item_ids:
                    sale_challan_item_ids = [
                        request.POST.get(f'item_sale_challan_item_{i}', '')
                        for i in range(len(product))
                    ]

                # ─── account lookups ─────────────────────────────
                # ✅ Fallback — derive vendor from challan if missing
                sale_challan_id = request.POST.get('sale_challan_id') or None
                if is_stock == "No" and sale_challan_id and not vendor_id:
                    _ch = data_filter_user_wise(request, SaleChallan, id=sale_challan_id).first()
                    if _ch and _ch.customer_id:
                        vendor_id = _ch.customer_id
                        request.POST = request.POST.copy()
                        request.POST['vendor_id'] = str(vendor_id)

                try:
                    get_party = data_filter_user_wise(
                        request, OpenAccount, id=vendor_id, Status="Active"
                    ).get(id=vendor_id, Status="Active")
                except Exception:
                    messages.error(request, 'Party Not Found!')
                    return redirect(
                        f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}'
                    )

                try:
                    sale_ac_id = data_filter_user_wise(
                        request, OpenAccount, id=sale_ac_id, Status="Active"
                    ).get(id=sale_ac_id, Status="Active")
                except Exception:
                    messages.error(request, 'Sale A/C Not Found!')
                    return redirect(
                        f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}'
                    )

                try:
                    tax_ac_id = data_filter_user_wise(
                        request, OpenAccount, id=tax_ac_id, Status="Active"
                    ).get(id=tax_ac_id, Status="Active")
                except Exception:
                    messages.error(request, 'Tax A/C Not Found!')
                    return redirect(
                        f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}'
                    )

                try:
                    get_further_tax_acc = data_filter_user_wise(
                        request, OpenAccount, id=further_tax_ac_id, Status="Active"
                    ).get(id=further_tax_ac_id, Status="Active")
                except Exception:
                    messages.error(request, 'Further Tax A/C Not Found!')
                    return redirect(
                        f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}'
                    )

                try:
                    get_advance_tax_acc = data_filter_user_wise(
                        request, OpenAccount, id=advance_tax_ac_id, Status="Active"
                    ).get(id=advance_tax_ac_id, Status="Active")
                except Exception:
                    get_advance_tax_acc = None

                # ─── attachment ──────────────────────────────────
                if attachment:
                    fss = FileSystemStorage(location=settings.UPLOAD_ROOT, base_url='app/attachmnt')
                    filename = fss.save(attachment.name, attachment)
                    attachment = f"app/attachmnt/{filename}"
                else:
                    attachment = get_invoice.Attachment

                try:
                    get_destination = Destination.objects.get(id=destination_id)
                except Exception:
                    get_destination = None

                try:
                    get_courier = CourierServiceProvider.objects.get(id=delivery_courier)
                except Exception:
                    get_courier = None

                try:
                    adv_tax_per_decimal = Decimal(str(advance_tax_ac_percentage or 0)).quantize(
                        Decimal('0.0'), rounding=ROUND_DOWN
                    )
                except Exception:
                    adv_tax_per_decimal = Decimal('0.0')

                # ─── Resolve Sale Order (normal mode only) ───────
                get_sale_order = get_invoice.sale_order  # keep existing by default

                if is_stock == "No" and sale_order_id:
                    try:
                        new_sale_order = data_filter_user_wise(
                            request, SaleOrder, id=sale_order_id
                        ).first()

                        if new_sale_order:
                            # Safety: party must match SO customer
                            if new_sale_order.customer_id != get_party.id:
                                messages.error(
                                    request,
                                    f'Sale Order customer '
                                    f'({new_sale_order.customer.Account_Name if new_sale_order.customer else "—"}) '
                                    f'does not match selected Customer ({get_party.Account_Name}).'
                                )
                                return redirect(
                                    f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}'
                                )

                            if new_sale_order.status in ('Closed', 'Cancelled'):
                                messages.error(
                                    request,
                                    f'Sale Order {new_sale_order.so_no} is {new_sale_order.status} — cannot use.'
                                )
                                return redirect(
                                    f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}'
                                )

                            get_sale_order = new_sale_order

                    except Exception as e:
                        messages.error(request, f'Sale Order error: {e}')
                        return redirect(
                            f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}'
                        )

                challan_required = _sale_challan_required_for_invoice(request)

                sale_challan_id = request.POST.get('sale_challan_id') or None
                get_sale_challan = None

                if is_stock == "No" and challan_required:
                    if not sale_challan_id:
                        # allow preserving legacy challan on the existing invoice
                        if get_invoice.sale_challan_id:
                            get_sale_challan = get_invoice.sale_challan
                        else:
                            messages.error(
                                request,
                                'Sale Challan is required for this company '
                                'when saving a no-stock sale invoice.'
                            )
                            return redirect(f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')
                    else:
                        get_sale_challan = data_filter_user_wise(
                            request, SaleChallan, id=sale_challan_id
                        ).first()
                        if not get_sale_challan:
                            messages.error(request, 'Sale Challan not found.')
                            return redirect(f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')
                        if get_sale_challan.customer_id != get_party.id:
                            messages.error(request, 'Customer does not match challan.')
                            return redirect(f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')

                    # derive SO from challan if not already selected
                    if not get_sale_order and get_sale_challan and get_sale_challan.sale_order_id:
                        get_sale_order = get_sale_challan.sale_order

                elif is_stock == "No" and not challan_required:
                    # Not required — preserve legacy, drop new submission
                    if get_invoice.sale_challan_id:
                        get_sale_challan = get_invoice.sale_challan
                    else:
                        sale_challan_id = None
                        get_sale_challan = None

                else:
                    # is_stock == "Yes" → existing behavior
                    if sale_challan_id:
                        try:
                            get_sale_challan = data_filter_user_wise(
                                request, SaleChallan, id=sale_challan_id
                            ).first()
                        except Exception:
                            get_sale_challan = None
                    else:
                        get_sale_challan = None

                # If invoice is not normal anymore, unlink SO
                if is_stock == "Yes":
                    get_sale_order = None

                # ── Validate each item against challan remaining qty (excluding THIS invoice) ──
                if is_stock == "No" and get_sale_challan:
                    remaining_map = {}
                    for it in get_sale_challan.items.all():
                        already = SaleInvoiceItem.objects.filter(
                            sale_challan_item=it
                        ).exclude(inovice=get_invoice).aggregate(
                            total=Sum('Quantity_Primary')
                        )['total'] or 0
                        remaining_map[str(it.id)] = float(it.qty or 0) - float(already)

                    errors = []
                    i = 0
                    while True:
                        pid = request.POST.get(f'item_product_{i}')
                        if pid is None:
                            break
                        if pid:
                            # skip deleted rows
                            if pid in del_row:
                                i += 1
                                continue

                            qty_raw = request.POST.get(f'item_qty_{i}', '0') or '0'
                            try:
                                qty = float(qty_raw)
                            except ValueError:
                                qty = 0
                            scl_id = (request.POST.get(f'item_sale_challan_item_{i}') or '').strip()
                            name = request.POST.get(f'item_name_{i}') or f'Row {i+1}'

                            if qty <= 0:
                                errors.append(f"{name}: qty must be > 0")
                            elif not scl_id:
                                errors.append(f"{name}: challan line missing")
                            elif scl_id not in remaining_map:
                                errors.append(f"{name}: challan line not found in selected challan")
                            elif qty > remaining_map[scl_id] + 1e-9:
                                errors.append(
                                    f"{name}: allowed {remaining_map[scl_id]:.3f}, entered {qty:.3f}"
                                )
                        i += 1

                    if errors:
                        messages.error(request, 'Invoice validation failed: ' + '; '.join(errors))
                        return redirect(
                            f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}'
                        )

                # ─── update header fields ────────────────────────
                get_invoice.Sale_Ac = sale_ac_id
                get_invoice.Sale_Tax_Ac = tax_ac_id
                get_invoice.Sale_further_Tax_Ac = get_further_tax_acc
                get_invoice.Sale_Advance_Tax_Ac = get_advance_tax_acc
                get_invoice.Party = get_party
                get_invoice.DELIVERY_RIDER = get_courier
                get_invoice.Api_Sp_Type = service_type_id
                get_invoice.destination = get_destination
                get_invoice.Api_Tracking_No = api_cn
                get_invoice.Sale_Tax_type = sale_tax_type
                get_invoice.invoice_date = invoice_date
                get_invoice.invoice_due_date = due_date
                get_invoice.GST = gst
                get_invoice.Credit_days = credit_days
                get_invoice.Terms = Terms
                get_invoice.Comments = Comments
                get_invoice.Advance_Tax_236_percentage = adv_tax_per_decimal
                get_invoice.Attachment = attachment
                get_invoice.sale_order = get_sale_order
                get_invoice.sale_challan = get_sale_challan

                # ✅ If is_stock changed → clear old stock ledger entries
                if old_is_stock != is_stock:
                    sale_item_ct = ContentType.objects.get_for_model(SaleInvoiceItem)
                    old_item_ids = list(
                        get_invoice.saleinvoiceitem_set.values_list('id', flat=True)
                    )
                    if old_item_ids:
                        StockLadger.objects.filter(
                            voucher_type=sale_item_ct,
                            voucher_id__in=old_item_ids
                        ).delete()

                get_invoice.is_stock = is_stock
                get_invoice.save()

                # ─── log header changes ──────────────────────────
                try:
                    new_get_invoice = data_filter_user_wise(
                        request, SaleInvoice, id=id
                    ).get(id=id)
                except Exception:
                    messages.error(request, f'Invoice {id} is Not Found')
                    return redirect(f'/app/saleinvoice/')

                change_msg = get_change_message(get_invoice, new_get_invoice)
                if change_msg != "No changes detected":
                    log_action(
                        user=request.user,
                        obj=get_invoice,
                        action_flag=CHANGE,
                        message=change_msg,
                    )

                # ─── process line items ──────────────────────────
                for idx, (pid, did, st, pd, q1, q2, rt, dis, slt, damt, ftt) in enumerate(
                    itertools.zip_longest(
                        productitem_id, del_row, store_name, product, qty_pri, qty_sec,
                        rate, discount_percentage, sale_tax_per, discount_amount,
                        further_tax_per, fillvalue=None
                    )
                ):
                    try:
                        # Extract the challan line id for THIS row
                        scl_item_id = (
                            request.POST.get(f'item_sale_challan_item_{idx}') or ''
                        ).strip() or None

                        get_item = data_filter_user_wise(
                            request, ProductMaster, id=pd, status="Active"
                        ).get(id=pd, status="Active")

                        try:
                            get_store = data_filter_user_wise(
                                request, CompanyUnits, id=st
                            ).get(id=st)
                        except Exception:
                            get_store = data_filter_user_wise(request, CompanyUnits).first()
                            if not get_store:
                                raise Exception("No store available")

                        if pid in del_row:
                            # ─── deleted row ─────────────────────
                            try:
                                get_del_item_obj = data_filter_user_wise(
                                    request, SaleInvoiceItem, id=pid, inovice=get_invoice
                                ).get(id=pid, inovice=get_invoice)

                                # ✅ NEW: delete associated StockLadger row
                                sale_item_ct = ContentType.objects.get_for_model(SaleInvoiceItem)
                                StockLadger.objects.filter(
                                    voucher_type=sale_item_ct,
                                    voucher_id=get_del_item_obj.id
                                ).delete()

                                log_action(
                                    user=request.user,
                                    obj=get_del_item_obj,
                                    action_flag=DELETION,
                                    message=f"Deleted {get_del_item_obj.Product.item_name} | {get_del_item_obj.inovice.Voucher_Number}",
                                )
                                data_filter_user_wise(
                                    request, SaleInvoiceItem, id=pid, inovice=get_invoice
                                ).delete()
                            except Exception:
                                pass
                            continue

                        # ─── parse item values ───────────────────
                        iqty   = Decimal(str(q1)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)
                        iqty2  = Decimal(str(q2)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)
                        irate  = Decimal(str(rt).replace(',', '')).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                        dis_per = Decimal(str(dis)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                        dis_amt = Decimal(str(damt)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                        st_per  = Decimal(str(slt)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                        ft_per  = Decimal(str(ftt)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

                        items_sec_uom = get_item.sec_uom if get_item.sec_uom else None

                        try:
                            get_old_item = data_filter_user_wise(
                                request, SaleInvoiceItem, id=pid, inovice=get_invoice
                            ).get(id=pid, inovice=get_invoice)
                        except Exception:
                            get_old_item = None

                        old_qty = 0
                        old_item_id = None
                        if get_old_item:
                            old_qty = float(get_old_item.Quantity_Primary)
                            old_item_id = get_old_item.Product.id

                        # ✅ Stock check ONLY if is_stock == Yes
                        if is_stock == "Yes":
                            current_stock = float(item_store_wise_current_stock(
                                request, get_item, store_filter=get_store.id
                            ))
                            if old_item_id and old_item_id == get_item.id:
                                available_stock = current_stock + old_qty
                            else:
                                available_stock = current_stock

                            if iqty > available_stock:
                                messages.error(
                                    request,
                                    f'Only {available_stock} {get_item.pri_uom} Stock Available for {get_item.item_name}'
                                )
                                continue

                        update_item, create_item = SaleInvoiceItem.objects.update_or_create(
                            id=pid,
                            inovice=get_invoice,
                            defaults={
                                'user': request.user,
                                'branche': get_user.branche,
                                'inovice': get_invoice,
                                'Store': get_store,
                                'Product': get_item,
                                'Quantity_Primary': iqty,
                                'UOM_Primary': get_item.pri_uom,
                                'Quantity_Sec': iqty2,
                                'UOM_Sec': items_sec_uom,
                                'Rate': irate,
                                'Discount_Percentage': dis_per,
                                'Discount_Amount': dis_amt,
                                'further_Tax_Percentage': ft_per,
                                'Sale_Tax_Percentage': st_per,
                                # ✅ NEW — persist challan line link on update too
                                'sale_challan_item_id': scl_item_id,
                            }
                        )

                        if create_item == True:
                            log_action(
                                user=request.user,
                                obj=update_item,
                                action_flag=ADDITION,
                                message=f"Added By {request.user}"
                            )
                        else:
                            if get_old_item:
                                change_msg = get_change_message(get_old_item, update_item)
                                if change_msg != "No changes detected":
                                    log_action(
                                        user=request.user,
                                        obj=update_item,
                                        action_flag=CHANGE,
                                        message=change_msg,
                                    )

                    except Exception as e:
                        messages.error(request, f'Item error: {e}')
                        return redirect(
                            f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}'
                        )

                # ✅ re-save header → recalc totals & journals
                data_filter_user_wise(request, SaleInvoice, id=get_invoice.id)\
                    .get(id=get_invoice.id).save()

                messages.success(request, 'Sale Invoice Successfully Updated')

                _save       = request.POST.get('_save', '')
                _addanother = request.POST.get('_addanother', '')
                _continue   = request.POST.get('_continue', '')
                _save_print = request.POST.get('_save_print', '')

                if _save == "Save":
                    return redirect('/app/saleinvoice/')
                elif _addanother == "Save and add another":
                    return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')
                elif _continue == "Save and continue editing":
                    return redirect(f'/app/saleinvoice/{get_invoice.id}/change/')
                elif _save_print == "Save and print":
                    return redirect(f'/api/print-invoice/{get_invoice.id}/saleinvoice/pdf/')

        except Exception as e:
            messages.error(request, f'Unexpected error: {e}')
            return redirect(f'/app/saleinvoice/{id}/change/?invoice_type={invoice_type}')
    else:
        messages.error(request, 'Sorry User is Not Authenticated')
        return redirect(f'/app/saleinvoice/')



def internal_challan_add(request):
    if request.user.is_authenticated and request.user.is_staff:
        challan_type = request.GET.get('challan_type')

        if request.method == "POST":

            try:
                with transaction.atomic():   # ✅ FULL TRANSACTION START

                    try:
                        get_user = Employee.objects.get(user=request.user , status="Active")
                    except:
                        messages.error(request , 'User Profile Not Found')
                        return redirect(f'/app/internalchallan/add/?challan_type={challan_type}')

                    # 🔹 Challan Number
                    if challan_type == "Delivery":
                        challan_number = settings.modal_code_gen("IDC" , InternalChallan)
                    elif challan_type == "Receive":
                        challan_number = settings.modal_code_gen("IRC" , InternalChallan)
                    else:
                        messages.error(request , 'Challan Type Not Found')
                        return redirect(f'/app/internalchallan/add/?challan_type={challan_type}')

                    # 🔹 Form Data
                    department_ac_id = request.POST.get('department_ac_id')
                    store_id = request.POST.get('store_id')
                    invoice_date = request.POST.get('invoice_date')
                    Comments = request.POST.get('Comments' , '')
                    trans_type = request.POST.get('trans_type' , '')
                    refrance_no = request.POST.get('refrance_no' , '')
                    attachment = request.FILES.get('attachment')

                    product = request.POST.getlist('product')
                    qty_pri = request.POST.getlist('qty_pri')
                    qty_sec = request.POST.getlist('qty_sec')
                    machine = request.POST.getlist('machine')
                    product_desc = request.POST.getlist('product_desc')
                    item_lot_no = request.POST.getlist('item_lot_no')

                    # 🔹 Validations
                    department = data_filter_user_wise(request , Department , id=department_ac_id).get(id=department_ac_id)
                    store = data_filter_user_wise(request , CompanyUnits , id=store_id).get(id=store_id)

                    # 🔹 Create Challan Header
                    challan_created = InternalChallan.objects.create(
                        user=request.user,
                        branche=get_user.branche,
                        Code=challan_number,
                        Voucher=challan_type, 
                        transfer_type=trans_type,
                        department=department,
                        Store=store,
                        Refrance_No=refrance_no,
                        date=invoice_date,
                        comment=Comments,
                        Attachment=attachment
                    )

                    log_action(
                        user=challan_created.user,
                        obj=challan_created,
                        action_flag=ADDITION,
                        message=f"Added By {challan_created.user}"
                    )

                    # 🔹 Line Items
                    for pd , q1 , q2 , pdesc , il , mid in itertools.zip_longest(
                        product , qty_pri , qty_sec , product_desc , item_lot_no , machine , fillvalue=None):

                        get_item = data_filter_user_wise(request , ProductMaster ,id=pd , status="Active").get(id=pd , status="Active")

                        if mid:
                            get_machine = data_filter_user_wise(request , MachineMaster , id=mid).get(id=mid)
                        else:
                            get_machine = None

                        iqty = Decimal(str(q1)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)
                        iqty2 = Decimal(str(q2)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)



                        items_sec_uom = get_item.sec_uom if get_item.sec_uom else None

                        # 🔥 Stock Validation (important)
                        current_stock = item_store_wise_current_stock(request, get_item , store_filter=store.id)

                        if challan_type == "Delivery":
                            if iqty > current_stock:
                                raise ValueError(
                                    f'Only {current_stock} {get_item.pri_uom} Stock Available for {get_item.item_name}'
                                )

                        InternalChallanLineItem.objects.create(
                            user=request.user,
                            branche=get_user.branche,
                            challan=challan_created,
                            product=get_item,
                            machine_no=get_machine, 
                            lot_no=il,
                            product_description=pdesc,
                            quantity_1=iqty,
                            UOM_1=get_item.pri_uom,
                            quantity_2=iqty2,
                            UOM_2=items_sec_uom,
                        )

                    # 🔹 Final Save
                    challan_created.save()

                    messages.success(request , 'Internal Challan Successfully Created')

                    _save = request.POST.get('_save','')
                    _addanother = request.POST.get('_addanother','')
                    _continue = request.POST.get('_continue','')
                    _save_print = request.POST.get('_save_print','')

                    if _save == "Save":
                        return redirect('/app/internalchallan/')
                    elif _addanother == "Save and add another":
                        return redirect(f'/app/internalchallan/add/?challan_type={challan_type}')
                    elif _continue == "Save and continue editing":
                        return redirect(f'/app/internalchallan/{challan_created.id}/change/')
                    elif _save_print == "Save and print":
                        return redirect(f'/api/internal_challan_print/{challan_created.id}/')

            except Exception as e:
                # ❌ Yahan aate hi FULL rollback ho jaye ga
                messages.error(request , str(e))
                return redirect(f'/app/internalchallan/add/?challan_type={challan_type}')

        else:
            messages.error(request , 'Invalid Request')
            return redirect(f'/app/internalchallan/')
    else:
        messages.error(request , 'Sorry User is Not Authenticated')
        return redirect(f'/app/internalchallan/')


def internal_challan_update(request, pk):
    if request.user.is_authenticated and request.user.is_staff:
        if request.method == "POST":
            try:
                get_challan = data_filter_user_wise(request, InternalChallan, id=pk).get(id=pk)
                challan_type = get_challan.Voucher  # 'Delivery' or 'Receive'
            except InternalChallan.DoesNotExist:
                messages.error(request, f'Challan {pk} is Not Found')
                return redirect(f'/app/internalchallan/')

            try:
                with transaction.atomic():
                    try:
                        get_user = Employee.objects.get(user=request.user, status="Active")
                    except Employee.DoesNotExist:
                        messages.error(request, 'User Profile Not Found')
                        return redirect(f'/app/internalchallan/{get_challan.id}/change/')

                    # Form Data
                    department_ac_id = request.POST.get('department_ac_id')
                    store_id = request.POST.get('store_id')
                    invoice_date = request.POST.get('invoice_date')
                    Comments = request.POST.get('Comments', '')
                    trans_type = request.POST.get('trans_type', '')
                    refrance_no = request.POST.get('refrance_no', '')
                    attachment = request.FILES.get('attachment')

                    # Invoice Item Details
                    line_item_id = request.POST.getlist('line_item_id')
                    del_row = request.POST.getlist('del_row_id')
                    product = request.POST.getlist('product')
                    qty_pri = request.POST.getlist('qty_pri')
                    qty_sec = request.POST.getlist('qty_sec')
                    machine = request.POST.getlist('machine')
                    product_desc = request.POST.getlist('product_desc')
                    item_lot_no = request.POST.getlist('item_lot_no')

                    # Validations
                    try:
                        department = data_filter_user_wise(request, Department, id=department_ac_id).get(id=department_ac_id)
                    except Department.DoesNotExist:
                        messages.error(request, 'Department Not Found!')
                        return redirect(f'/app/internalchallan/{get_challan.id}/change/')

                    try:
                        store = data_filter_user_wise(request, CompanyUnits, id=store_id).get(id=store_id)
                    except CompanyUnits.DoesNotExist:
                        messages.error(request, 'Store Not Found!')
                        return redirect(f'/app/internalchallan/{get_challan.id}/change/')

                    # Handle attachment
                    if attachment:
                        fss = FileSystemStorage(location=settings.UPLOAD_ROOT, base_url='app/attachmnt')
                        filename = fss.save(attachment.name, attachment)
                        attachment = f"app/attachmnt/{filename}"
                    else:
                        attachment = get_challan.Attachment

                    # Store old values for logging
                    old_challan = data_filter_user_wise(request, InternalChallan, id=pk).get(id=pk)


                    get_challan.transfer_type = trans_type
                    get_challan.department = department
                    get_challan.Store = store
                    get_challan.Refrance_No = refrance_no
                    get_challan.date = invoice_date
                    get_challan.comment = Comments
                    get_challan.Attachment = attachment

                    get_challan.save()


                    # Get updated challan for logging
                    try:
                        new_get_challan = InternalChallan.objects.get(id=pk)
                    except InternalChallan.DoesNotExist:
                        messages.error(request, f'Challan {pk} is Not Found')
                        return redirect(f'/app/internalchallan/')

                    # Log changes
                    change_msg = get_change_message(old_challan, new_get_challan)
                    if change_msg != "No changes detected":
                        log_action(
                            user=request.user,
                            obj=get_challan,
                            action_flag=CHANGE,
                            message=change_msg,
                        )

                    # Process line items
                    for lid, did, pd, q1, q2, mid, pdesc, il in itertools.zip_longest(
                        line_item_id, del_row, product, qty_pri, qty_sec, 
                        machine, product_desc, item_lot_no, fillvalue=None
                    ):
                        
                        try:
                            if pd:  # Only process if product exists
                                get_item = ProductMaster.objects.get(id=pd, status="Active")
                                
                                if mid:
                                    try:
                                        get_machine = data_filter_user_wise(request, MachineMaster, id=mid).get(id=mid)
                                    except MachineMaster.DoesNotExist:
                                        get_machine = None
                                else:
                                    get_machine = None

                                iqty = Decimal(str(q1)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)
                                iqty2 = Decimal(str(q2)).quantize(Decimal('0.001'), rounding=ROUND_DOWN)
                                items_sec_uom = get_item.sec_uom if get_item.sec_uom else None

                                # Check if this is an existing item or new item
                                if lid not in del_row:
                                    try:
                                        get_old_item = InternalChallanLineItem.objects.get(id=lid, challan=get_challan)
                                    except InternalChallanLineItem.DoesNotExist:
                                        get_old_item = None

                                    # Stock validation for Delivery type
                                    if challan_type == "Delivery":
                                        # Get old quantity if exists
                                        old_qty = 0
                                        old_prodid = None
                                        if get_old_item:
                                            old_qty = float(get_old_item.quantity_1)
                                            old_prodid = get_old_item.product.id
                                        
                                  
                                        current_stock = float(item_store_wise_current_stock(request , get_item , store_filter=store.id))

                                        if old_prodid and old_prodid == get_item.id:
                                            available_stock = current_stock + old_qty
                                        else:
                                            available_stock = current_stock


                                        if iqty > available_stock:
                                            raise ValueError(
                                                f'Only {available_stock} {get_item.pri_uom.unit_value} Stock Available for {get_item.item_name}'
                                            )

                                    # Update or create line item
                                    update_item, created = InternalChallanLineItem.objects.update_or_create(
                                        id=lid,
                                        challan=get_challan,
                                        defaults={
                                            'user': request.user,
                                            'branche': get_user.branche,
                                            'challan': get_challan,
                                            'product': get_item,
                                            'machine_no': get_machine,
                                            'lot_no': il,
                                            'product_description': pdesc,
                                            'quantity_1': iqty,
                                            'UOM_1': get_item.pri_uom,
                                            'quantity_2': iqty2,
                                            'UOM_2': items_sec_uom,
                                        }
                                    )

                                    # update_item.save()


                                    # data_filter_user_wise(request , InternalChallanLineItem , id=lid, challan=get_challan).get(id=lid,  challan=get_challan).save()

                                    if created:
                                        log_action(
                                            user=request.user,
                                            obj=update_item,
                                            action_flag=ADDITION,
                                            message=f"Added By {request.user}"
                                        )
                                    else:
                                        if get_old_item:
                                            change_msg = get_change_message(get_old_item, update_item)
                                            if change_msg != "No changes detected":
                                                log_action(
                                                    user=request.user,
                                                    obj=update_item,
                                                    action_flag=CHANGE,
                                                    message=change_msg,
                                                )

                                else:
                                    try:
                                        get_del_item_obj = InternalChallanLineItem.objects.get(id=lid, challan=get_challan)
                                        log_action(
                                            user=request.user,
                                            obj=get_del_item_obj,
                                            action_flag=DELETION,
                                            message=f"Deleted {get_del_item_obj.product.item_name} from Challan {get_challan.Code}",
                                        )
                                        InternalChallanLineItem.objects.filter(id=lid, challan=get_challan).delete()
                                    except InternalChallanLineItem.DoesNotExist:
                                        pass
                            

                        except Exception as e:
                            messages.error(request, str(e))
                            return redirect(f'/app/internalchallan/{get_challan.id}/change/')

                    # Final save to trigger any signals
                    InternalChallan.objects.get(id=get_challan.id).save()
                    messages.success(request, 'Internal Challan Successfully Updated')

                    # Handle redirects based on button clicked
                    _save = request.POST.get('_save', '')
                    _addanother = request.POST.get('_addanother', '')
                    _continue = request.POST.get('_continue', '')
                    _save_print = request.POST.get('_save_print', '')

                    if _save == "Save":
                        return redirect('/app/internalchallan/')
                    elif _addanother == "Save and add another":
                        return redirect(f'/app/internalchallan/add/?challan_type={challan_type}')
                    elif _continue == "Save and continue editing":
                        return redirect(f'/app/internalchallan/{get_challan.id}/change/')
                    elif _save_print == "Save and print":
                        return redirect(f'/api/internal_challan_print/{get_challan.id}/')

            except Exception as e:
                messages.error(request, str(e))
                return redirect(f'/app/internalchallan/{pk}/change/')

        else:
            messages.error(request, 'Invalid Request')
            return redirect(f'/app/internalchallan/')
    else:
        messages.error(request, 'Sorry User is Not Authenticated')
        return redirect(f'/app/internalchallan/')




from django.http import HttpResponse
from django.template.loader import get_template
from xhtml2pdf import pisa
import pandas as pd
from io import BytesIO
import tempfile
import os
from django.conf import settings

def internal_challan_print(request, pk):
    if request.user.is_authenticated and request.user.is_staff:
        try:
            challan = data_filter_user_wise(request, InternalChallan , id=pk).get(id=pk)
            line_items = data_filter_user_wise(request, InternalChallanLineItem, challan=challan)

            get_com = data_filter_user_wise(request , Company).first()
            
            context = {
                'challan': challan,
                'line_items': line_items,
                'com_name': get_com.Company_Name if get_com else 'Company Name',
                'com_address': get_com.address if get_com else "Company Address",
                'com_phone': get_com.contact_phone if get_com else "Company Phone",
                'com_email': get_com.email if get_com else "Company Email",
                'com_logo': get_com.logo if get_com else "Company Logo",
                'current_date': timezone.now().date(),
            }
            

            return render(request, 'admin/internal_challan_print.html', context)
            
    
        except InternalChallan.DoesNotExist:
            messages.error(request, 'Challan not found')
            return redirect('/app/internalchallan/')
    else:
        messages.error(request, 'User not authenticated')
        return redirect('/app/internalchallan/')


def internal_challan_export_excel(request, pk):
    if request.user.is_authenticated and request.user.is_staff:
        try:
            challan = data_filter_user_wise(request, InternalChallan, id=pk).get(id=pk)
            line_items = data_filter_user_wise(request, InternalChallanLineItem, challan=challan)

            get_com = data_filter_user_wise(request , Company).first()

            # Create Excel file
            output = BytesIO()
            
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                
                # Prepare data for the same sheet
                sheet_name = f'Challan_{challan.Code}'
                
                # Create a list to store all rows
                all_rows = []
                
                # Add Challan Header Information
                all_rows.append([f'{get_com.Company_Name} |  CHALLAN INFORMATION'])
                all_rows.append([])  # Empty row
                all_rows.append(['Challan Number:', challan.Code])
                all_rows.append(['Challan Type:', challan.Voucher])
                all_rows.append(['Date:', challan.date.strftime('%Y-%m-%d') if challan.date else ''])
                all_rows.append(['Department:', challan.department.department_name if challan.department else ''])
                all_rows.append(['Store:', challan.Store.unit_name if challan.Store else ''])
                all_rows.append(['Transfer Type:', dict(TRANS_TYPE).get(challan.transfer_type, '')])
                all_rows.append(['Reference No:', challan.Refrance_No or ''])
                all_rows.append(['Comments:', challan.comment or ''])
                all_rows.append(['Created By:', challan.user.username if challan.user else ''])
                all_rows.append(['Created At:', challan.created_at.strftime('%Y-%m-%d %H:%M:%S') if challan.created_at else ''])
                all_rows.append([])  # Empty row
                all_rows.append([])  # Empty row
                
                # Add Line Items Header
                all_rows.append(['LINE ITEMS'])
                all_rows.append([])  # Empty row
                
                # Add column headers for line items
                all_rows.append([
                    'S.No',
                    'Product Code',
                    'Product Name',
                    'Machine',
                    'Machine Code',
                    'Quantity (Primary)',
                    'UOM (Primary)',
                    'Quantity (Secondary)',
                    'UOM (Secondary)',
                    'Product Description',
                    'Lot Number'
                ])
                
                # Add line items data
                for idx, item in enumerate(line_items, start=1):
                    all_rows.append([
                        idx,
                        item.product.Code if item.product else '',
                        item.product.item_name if item.product else '',
                        item.machine_no.name if item.machine_no else '',
                        item.machine_no.Code if item.machine_no else '',
                        float(item.quantity_1) if item.quantity_1 else 0,
                        item.UOM_1.unit_value if item.UOM_1 else '',
                        float(item.quantity_2) if item.quantity_2 else 0,
                        item.UOM_2.unit_value if item.UOM_2 else '',
                        item.product_description or '',
                        item.lot_no or '',
                    ])
                
                # Add summary rows
                if line_items:
                    all_rows.append([])  # Empty row
                    all_rows.append(['SUMMARY'])
                    all_rows.append([])  # Empty row
                    
                    total_qty_primary = sum(float(item.quantity_1) for item in line_items if item.quantity_1)
                    total_qty_secondary = sum(float(item.quantity_2) for item in line_items if item.quantity_2)
                    total_items = line_items.count()
                    
                    all_rows.append(['Total Items:', total_items])
                    all_rows.append(['Total Quantity (Primary):', f'{total_qty_primary:.3f}'])
                    all_rows.append(['Total Quantity (Secondary):', f'{total_qty_secondary:.3f}'])
                
                # Create DataFrame from all rows
                df = pd.DataFrame(all_rows)
                
                # Write to Excel without index and header
                df.to_excel(writer, sheet_name=sheet_name[:31], index=False, header=False)  # Sheet name max 31 chars
                
                # Get the worksheet
                worksheet = writer.sheets[sheet_name[:31]]
                
                # Merge cells for title rows
                from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
              

                theme_color = get_com.Color.replace('#', '').upper()
                theme_text_color = get_com.Text_Color.replace('#', '').upper()

          
                # Style for title
                title_font = Font(bold=True, size=12)
                title_fill = PatternFill(start_color=f'{theme_color}', end_color=f'{theme_color}', fill_type='solid')
                title_font_white = Font(bold=True, size=12, color=f'{theme_text_color}')
                
                # Style for headers
                header_font = Font(bold=True, size=10)
                header_fill = PatternFill(start_color=f'{theme_color}', end_color=f'{theme_color}', fill_type='solid')
                header_border = Border(
                    bottom=Side(style='thin'),
                    top=Side(style='thin'),
                    left=Side(style='thin'),
                    right=Side(style='thin')
                )
                
                # Style for cells
                cell_border = Border(
                    bottom=Side(style='thin'),
                    left=Side(style='thin'),
                    right=Side(style='thin')
                )
                
                # Apply styles
                for row in worksheet.iter_rows(min_row=1, max_row=1):
                    for cell in row:
                        cell.font = title_font_white
                        cell.fill = title_fill
                        cell.alignment = Alignment(horizontal='center', vertical='center')
                
                # Style for Challan Info section
                for row_idx in range(3, 14):  # Rows 3 to 13 (Challan info)
                    for col_idx in range(2):  # First 2 columns
                        cell = worksheet.cell(row=row_idx + 1, column=col_idx + 1)
                        if col_idx == 0:  # Label column
                            cell.font = Font(bold=True)
                        cell.alignment = Alignment(horizontal='left', vertical='center')
                
                # Style for LINE ITEMS title
                line_items_title_row = len(all_rows[:all_rows.index(['LINE ITEMS'])]) + 1
                for cell in worksheet[line_items_title_row]:
                    if cell.value == 'LINE ITEMS':
                        cell.font = title_font_white
                        cell.fill = title_fill
                        cell.alignment = Alignment(horizontal='center', vertical='center')
                
                # Style for column headers
                header_row_idx = len(all_rows[:all_rows.index([
                    'S.No', 'Product Code', 'Product Name', 'Machine', 'Machine Code',
                    'Quantity (Primary)', 'UOM (Primary)', 'Quantity (Secondary)',
                    'UOM (Secondary)', 'Product Description', 'Lot Number'
                ])]) + 1
                
                for col_idx in range(1, 12):  # 11 columns
                    cell = worksheet.cell(row=header_row_idx, column=col_idx)
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.border = header_border
                    cell.alignment = Alignment(horizontal='center', vertical='center')
                
                # Style for data rows
                data_start_row = header_row_idx + 1
                data_end_row = data_start_row + len(line_items) - 1
                
                for row_idx in range(data_start_row, data_end_row + 1):
                    for col_idx in range(1, 12):
                        cell = worksheet.cell(row=row_idx, column=col_idx)
                        cell.border = cell_border
                        if col_idx in [6, 8]:  # Quantity columns - right align
                            cell.alignment = Alignment(horizontal='right', vertical='center')
                        else:
                            cell.alignment = Alignment(horizontal='left', vertical='center')
                
                # Auto-adjust column widths
                for column in worksheet.columns:
                    max_length = 0
                    column_letter = column[0].column_letter
                    for cell in column:
                        try:
                            if cell.value and len(str(cell.value)) > max_length:
                                max_length = len(str(cell.value))
                        except:
                            pass
                    adjusted_width = min(max_length + 2, 50)
                    worksheet.column_dimensions[column_letter].width = adjusted_width
                
                # Set row heights
                worksheet.row_dimensions[1].height = 25  # Title row
                worksheet.row_dimensions[line_items_title_row].height = 25  # Line Items title row
                
            output.seek(0)
            
            # Create response
            response = HttpResponse(
                output.read(),
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
            response['Content-Disposition'] = f'attachment; filename="challan_{challan.Code}.xlsx"'
            
            return response
            
        except InternalChallan.DoesNotExist:
            messages.error(request, 'Challan not found')
            return redirect('/app/internalchallan/')
        except Exception as e:
            messages.error(request, f'Error generating Excel: {str(e)}')
            return redirect('/app/internalchallan/')
    else:
        messages.error(request, 'User not authenticated')
        return redirect('/app/internalchallan/')


# ======== POS SYSTEM ============



# views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.utils import timezone
from .models import *
import json
from decimal import Decimal

@login_required
def pos_dashboard(request):
    """POS Dashboard - Main POS Interface"""
    # Get user's branch
    try:
        employee = Employee.objects.get(user=request.user)
        branch = employee.branche
    except Employee.DoesNotExist:
        branch = None

    # Get open session or create new one
    open_session = data_filter_user_wise(request ,POSSession ,
        user=request.user, 
        status='Open',
     
    ).first()
    
    # Get products for the branch

    
    products = data_filter_user_wise(request , ProductMaster ,   status='Active').select_related('category', 'pri_uom') 
    
    # Get payment accounts
    cash_accounts = data_filter_user_wise(request ,OpenAccount ,  
        Account_type='Other',
        Nature__Account_Title='Cash in hand',
        Status='Active',
    ) 
    
    bank_accounts = data_filter_user_wise(request ,OpenAccount ,  
        Account_type='Other',
        Nature__Account_Title='Bank',
        Status='Active',
    ) 

    
    # Get customers
  
    customers = data_filter_user_wise(request ,OpenAccount ,  
        Account_type='Customer',
        Status='Active',
    )


    store = data_filter_user_wise(request , CompanyUnits)
    
    sale_account = data_filter_user_wise(request ,OpenAccount ,  
        Account_type='Sale',
        Status='Active',
    )


    tax_account = data_filter_user_wise(request ,OpenAccount ,  
        Account_type='Tax',
        Status='Active',
    )

   


 
    all_sale_of_pos_count = data_filter_user_wise(request ,POSInvoice , session=open_session).count()

    total_item =   data_filter_user_wise(request , ProductMaster).count()

    try:
        low_stock_products = data_filter_user_wise(request, ProductMaster).annotate(
            total_in=Coalesce(Sum('stockladger__Stock_In'), Value(0), output_field=DecimalField()),
            total_out=Coalesce(Sum('stockladger__Stock_Out'), Value(0), output_field=DecimalField()),
            opening_balance_decimal=Cast('Opening_Balance', DecimalField()),
            current_stock=Cast(
                F('opening_balance_decimal') + F('total_in') - F('total_out'),
                DecimalField()
            )
        ).filter(
            current_stock__lte=F('re_order_level')  # current_stock <= re_order_level
        ).count()

    except Exception as e:
        low_stock_products = 0

    
    context = {
        'open_session': open_session,
        'products': products,
        'cash_accounts': cash_accounts,
        'bank_accounts': bank_accounts,
        'customers': customers,
        'branch': branch,
        'store':store,
        'sale_account':sale_account,
        'all_sale_of_pos_count':all_sale_of_pos_count,
        'low_stock_products':low_stock_products,
        'total_item':total_item,
        'tax_account':tax_account,
    }
    
    return render(request, 'admin/pos_dashboard.html', context)

@login_required
@transaction.atomic
def start_pos_session(request):
    """Start a new POS session"""
    if request.method == 'POST':
        try:
            opening_cash = Decimal(request.POST.get('opening_cash', 0))
            branch_id = request.POST.get('branch')
            
            branch = get_object_or_404(Branche, id=branch_id) if branch_id else None
            
            # Close any existing open session for this user
            data_filter_user_wise(request ,POSSession ,
                user=request.user, 
                status='Open',
            ).update(status='Closed', end_date=timezone.now())
            
            # Create new session
            session = POSSession.objects.create(
                user=request.user,
                branche=branch,
                start_date=timezone.now(),
                opening_cash=opening_cash,
                status='Open'
            )
            
            return JsonResponse({
                'success': True,
                'session_code': session.session_code,
                'message': 'POS session started successfully'
            })
            
        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': f'Error starting session: {str(e)}'
            })
    
    return JsonResponse({'success': False, 'message': 'Invalid request'})

@login_required
@transaction.atomic
def close_pos_session(request):
    """Close current POS session"""
    if request.method == 'POST':
        try:
            session_id = request.POST.get('session_id')
            closing_cash = Decimal(request.POST.get('closing_cash', 0))
            
            session = get_object_or_404(POSSession, id=session_id, user=request.user)
            
            # Calculate totals
            # session.calculate_totals()
            # session.closing_cash = closing_cash
            session.end_date = timezone.now()
            session.status = 'Closed'
            session.save()
            
            return JsonResponse({
                'success': True,
                'message': 'POS session closed successfully'
            })
            
        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': f'Error closing session: {str(e)}'
            })
    
    return JsonResponse({'success': False, 'message': 'Invalid request'})




@login_required
@csrf_exempt
@transaction.atomic
def process_pos_sale(request):
    """Process POS sale transaction with enhanced features"""
    if request.method == 'POST':
        try:
            with transaction.atomic():
                data = json.loads(request.body)
                
                # Get current session
                session = get_object_or_404(
                    POSSession, 
                    id=data.get('session_id'), 
                    user=request.user,
                    status='Open'
                )


                try:
                    get_customer = OpenAccount.objects.get(id=data.get('customer_id'))
                except:
                    return JsonResponse({'success': False, 'message': 'Customer Not Found'})

                try:
                    get_sale_acc = OpenAccount.objects.get(id=data.get('sale_ac_id'))
                except:
                    return JsonResponse({'success': False, 'message': 'Sale Account Not Found'})

                try:
                    get_tax_acc = OpenAccount.objects.get(id=data.get('tax_acc_id'))
                except:
                    return JsonResponse({'success': False, 'message': 'Tax Account Not Found'})
                
                try:
                    get_cash_acc = OpenAccount.objects.get(id=data.get('cash_account_id'))
                except:
                    get_cash_acc = None
                

                try:
                    get_bank_acc = OpenAccount.objects.get(id=data.get('bank_account_id'))
                except:
                    get_bank_acc = None
                

                # Create POS invoice
                pos_invoice = POSInvoice.objects.create(
                    user=request.user,
                    branche=session.branche,
                    session=session,
                    customer=get_customer,
                    Pos_Sale_Ac=get_sale_acc,
                    Pos_Tax_Ac=get_tax_acc,
                    Pos_Cash_Ac=get_cash_acc,
                    Pos_Bank_Ac=get_bank_acc,
                    customer_name=data.get('customer_name', ''),
                    customer_phone=data.get('customer_phone', ''),
                    invoice_type=data.get('invoice_type', 'SALE'),
                    payment_method=data.get('payment_method', 'Cash'),
                    cash_received=Decimal(data.get('cash_received', 0)),
                    bank_received=Decimal(data.get('bank_received', 0)),
                    amount_paid=Decimal(data.get('amount_paid', 0)),
                    change_given=Decimal(data.get('change_given', 0)),
                    discount_amount=Decimal(data.get('global_discount', 0)),
                    status='Paid'
                )
                
                # Process items with enhanced features
                # total_gross = Decimal(0)
                # total_discount = Decimal(0)
                # total_tax = Decimal(0)
                # global_discount = Decimal(data.get('global_discount', 0))
                

                for item_data in data.get('items', []):
                    product = get_object_or_404(ProductMaster, id=item_data['id'])
                    store = get_object_or_404(CompanyUnits, id=item_data['store_id'])
                    
                    quantity = Decimal(item_data['quantity'])
                    unit_price = Decimal(item_data['unit_price'])
                    discount_percentage = Decimal(item_data.get('discount_percentage', 0))
                    discount_amount = Decimal(item_data.get('discount_amount', 0))
                    tax_percentage = Decimal(item_data.get('tax_percentage', product.sales_tax))
                    
                    # Check stock availability for sales
                    if data.get('invoice_type') == 'SALE' and quantity > product.current_stock():
                        raise ValueError(f"Not enough stock for {product.item_name}. Available: {product.current_stock()}")
                    
                    # Create invoice item with enhanced fields
                    pos_item = POSInvoiceItem.objects.create(
                        user=request.user,
                        branche=session.branche,
                        invoice=pos_invoice,
                        product=product,
                        store=store,
                        quantity=quantity,
                        unit_price=unit_price,
                        discount_percentage=discount_percentage,
                        discount_amount=discount_amount,
                        tax_percentage=tax_percentage
                    )
                    
                
                POSInvoice.objects.get(id=pos_invoice.id).save()

                total_sale = session.SUM_TOTAL_SALE()
                all_sale_of_pos_count = data_filter_user_wise(request , POSInvoice , session=session).count()
                
                return JsonResponse({
                    'success': True,
                    'invoice_number': pos_invoice.invoice_number,
                    'invoice_id':pos_invoice.id,
                    'total_sale':total_sale['total_sale_num'],
                    'total_sale_num':total_sale['total_sale'],
                    'all_sale_of_pos_count':all_sale_of_pos_count,
                    'net_total': str(pos_invoice.net_total),
                    'message': 'Sale processed successfully'
                })

        except Exception as e:
            return JsonResponse({'success': False, 'message': f'Error processing sale: {str(e)}'})
            
    
    return JsonResponse({'success': False, 'message': 'Invalid request'})


def update_inventory_and_accounts(pos_invoice, data):
    """Update stock ledger and journal entries for POS transaction with cash account selection"""
    
    # Stock Ledger Entries
    for item in pos_invoice.items.all():
        if pos_invoice.invoice_type == 'SALE':
            stock_in = 0
            stock_out = item.quantity

        else:  # SALE RETURN
            stock_in = item.quantity
            stock_out = 0

        
        StockLadger.objects.create(
            user=pos_invoice.user,
            branche=pos_invoice.branche,
            Store=item.store,
            item=item.product,
            voucher_type=ContentType.objects.get_for_model(POSInvoiceItem),
            voucher_id=item.id,
            description=f"POS {pos_invoice.invoice_type} - {pos_invoice.invoice_number}",
            Stock_In=stock_in,
            Stock_Out=stock_out,
            date=timezone.now().date()
        )
    
    # Journal Entries with cash account selection
    pos_ct = ContentType.objects.get_for_model(POSInvoice)
    
    if pos_invoice.invoice_type == 'SALE':
        # Customer pays (debit customer account)
        if pos_invoice.customer:
            JournalEntry.objects.create(
                user=pos_invoice.user,
                branche=pos_invoice.branche,
                account=pos_invoice.customer,
                voucher_type=pos_ct,
                voucher_id=pos_invoice.id,
                create_index=1,
                description=f"POS Sale - {pos_invoice.invoice_number}",
                debit=pos_invoice.net_total,
                credit=0,
                created_at=timezone.now()
            )
        
        # Sale income (credit sale account)
        sale_account = OpenAccount.objects.filter(
            Account_type='Sale',
            branche=pos_invoice.branche
        ).first()
        
        if sale_account:
            JournalEntry.objects.create(
                user=pos_invoice.user,
                branche=pos_invoice.branche,
                account=sale_account,
                voucher_type=pos_ct,
                voucher_id=pos_invoice.id,
                create_index=2,
                description=f"POS Sale Income - {pos_invoice.invoice_number}",
                debit=0,
                credit=pos_invoice.net_total,
                created_at=timezone.now()
            )
        
        # Cash/Bank receipts with selected accounts
        if pos_invoice.cash_received > 0:
            cash_account_id = data.get('cash_account_id')
            if cash_account_id:
                cash_account = OpenAccount.objects.get(id=cash_account_id)
                JournalEntry.objects.create(
                    user=pos_invoice.user,
                    branche=pos_invoice.branche,
                    account=cash_account,
                    voucher_type=pos_ct,
                    voucher_id=pos_invoice.id,
                    create_index=3,
                    description=f"POS Cash Receipt - {pos_invoice.invoice_number}",
                    debit=pos_invoice.cash_received,
                    credit=0,
                    created_at=timezone.now()
                )
        
        if pos_invoice.bank_received > 0:
            bank_account_id = data.get('bank_account_id')
            if bank_account_id:
                bank_account = OpenAccount.objects.get(id=bank_account_id)
                JournalEntry.objects.create(
                    user=pos_invoice.user,
                    branche=pos_invoice.branche,
                    account=bank_account,
                    voucher_type=pos_ct,
                    voucher_id=pos_invoice.id,
                    create_index=4,
                    description=f"POS Bank Receipt - {pos_invoice.invoice_number}",
                    debit=pos_invoice.bank_received,
                    credit=0,
                    created_at=timezone.now()
                )




@login_required
def get_product_details(request, product_id):
    """Get product details for POS"""
    try:
        product = data_filter_user_wise(request, ProductMaster , id=product_id).get(id=product_id)
        get_store_id = request.GET.get('store_id' , None)
        
        return JsonResponse({
            'success': True,
            'product': {
                'id': product.id,
                'name': product.item_name,
                'code': product.Code,
                'sales_price': float(product.sales_Price),
                'sales_tax': float(product.sales_tax),
                'current_stock': item_store_wise_current_stock(request , product , store_filter=get_store_id),
                'opening_balance': product.Opening_Balance,
                'uom': product.pri_uom.unit_value if product.pri_uom else '',
                'image':f"{product.Item_Image.url}"
            }
        })
    except ProductMaster.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Product not found'})
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'Error: {str(e)}'})
    


@login_required
def pos_session_report(request, session_id):
    """Generate POS session report"""
    session = get_object_or_404(POSSession, id=session_id)
    invoices = data_filter_user_wise(request ,  POSInvoice  , session=session)
    
    context = {
        'session': session,
        'invoices': invoices,
    }
    
    return render(request, 'pos/session_report.html', context)



@login_required
def get_pos_products(request):
    page = int(request.GET.get("page", 1))
    search = request.GET.get("search", "")
    store_id = request.GET.get("store_id", "")

    queryset =  data_filter_user_wise(request, ProductMaster , status="Active")

    if search:
        queryset = queryset.filter(
            Q(item_name__icontains=search) |
            Q(Code=search) |
            Q(category__Account_Title__icontains=search)
        )

    paginator = Paginator(queryset, 20)  # 20 items per page
    products_page = paginator.get_page(page)

    for i in products_page:
        i.store_current_stock = item_store_wise_current_stock(request , i , store_filter=store_id)

    try:
        comp_currency = data_filter_user_wise(request, Company).last().currency_type
    except:
        comp_currency = "Rs."

    html = render_to_string("admin/product_card_partial.html", {"products": products_page , "comp_currency":comp_currency})

    return JsonResponse({
        "html": html,
        "has_next": products_page.has_next()
    })



@login_required
def pos_recipt_print(request , id):

    try:
        sale_inv = POSInvoice.objects.get(id=id)
        all_item = data_filter_user_wise(request , POSInvoiceItem , invoice=sale_inv)
    except:
        messages.error(request , "Invoice not Found")
        return redirect('/api/pos/')
    
    params = {
        'invoice':sale_inv,
        'all_item':all_item
    }

    return render(request , 'admin/thermal_sale_invoice.html' , params)


# ======== END POS SYSTEM ============




def tracking(request):
    get_cn = request.GET.get('CN')
    if get_cn:
        get_cn = request.GET.get('CN').strip()
    else:
        get_cn = request.GET.get('CN')
   
    # if get_cn:
    #     pass
    # else:
    #     return redirect('/')
    try:
        get_parcel = SaleInvoice.objects.get(Voucher_Number=get_cn)
        origin = get_parcel.branche.Loaction
    except:
        get_parcel = []
        origin = ""


    params = {
        'parcel':get_parcel,
        'get_cn':get_cn,
        'origin':origin,
   
    }
    return render(request , 'admin/tracking.html' , params)







@login_required(login_url='/')
def multiply_address_label(request):
    if request.user.is_authenticated:
        if request.method == "POST":
            selected =  request.POST.getlist('selected_id')
            
            tpl_is = "No"

            if tpl_is == "No":
                per_page_no = 3
            else:
                per_page_no = 2

            label_list = []
            per_p =  math.ceil(len(selected) / per_page_no);


            for n in range(per_p):
            
                current_len = 0
                for l in label_list:
                    current_len += len(l)

                list_grp = []
                for i in selected[current_len:current_len+per_page_no]:
                    try:
                        get_parcel = SaleInvoice.objects.get(id=i)
                        list_grp.append(get_parcel)
                    except:
                        pass

                label_list.append(list_grp)
            
        
            params = {'parcel_list':label_list , 'page':range(per_p) , '3PL_label':tpl_is}
            
            
            get_awb_design = data_filter_user_wise(request, Company).last().AWB_design

            if get_awb_design == '1':
                return render(request , 'admin/multiple_address_label.html' , params)
            elif get_awb_design == '2':
                return render(request , 'admin/multiple_address_label2.html' , params)
            else:
                return render(request , 'admin/multiple_address_label.html' , params)
        else:
            messages.error(request , 'Sorry Something Went Wrong')
            return redirect('/my_parcel/')
    else:
        return redirect("/")
    






def auto_update_status_fun(request):
    if request.user.is_authenticated and request.user.is_staff:
        job_data = my_scheduled_job()
        job_success_count = len(job_data['success_cn'])
        job_error_count = len(job_data['error_cn'])

        params = {
            'success_job':job_data['success_cn'],
            'error_job':job_data['error_cn'],
            'total_success_job':job_success_count,
            'total_error_job':job_error_count,
      
            'call_for':'Status',
           
        }
        # print(job_data)
        return HttpResponse(f"Run Success  {params}")
    else:
        return redirect('/')
    

def auto_update_payment_fun(request):
    if request.user.is_authenticated and request.user.is_staff:
        job_data = my_scheduled_job_payment()
        job_success_count = len(job_data['success_cn'])
        job_error_count = len(job_data['error_cn'])

        params = {
            'success_job':job_data['success_cn'],
            'error_job':job_data['error_cn'],
            'total_success_job':job_success_count,
            'total_error_job':job_error_count,
            'call_for':'Payment',
           
        }
        # print(job_data)
        return HttpResponse(f"Run Success  {params}")
    else:
        return redirect('/')









from app.stock_report import store_stock_report
import openpyxl


def stock_report_view(request):

    date = request.GET.get("date")
    branch = request.GET.get("branch")
    category = request.GET.get("category")
    search = request.GET.get('search' , '')

    if branch:
        branch = int(branch)
        get_branch = Branche.objects.get(id=branch)
    else:
        get_branch = None
    
    if category:
        category = int(category)
        get_cate = Category.objects.get(id=category)
    else:
        get_cate = None

    report, stores, overall_total = store_stock_report(request , date, branch, category , search)

    context = {
        "report": report,
        "stores": stores,
        "overall_total": overall_total,
        "branches": data_filter_branch_data(request),
        "categories":  data_filter_user_wise(request , Category),
        'as_of_date':date,
        'branch':branch,
        'category':category,
        'search':search,
        'get_branch':get_branch,
        'get_cate':get_cate,
    }

    return render(request, "admin/stock_report.html", context)




def get_store_products(request):
    if not (request.user.is_authenticated and request.user.is_staff):
        return JsonResponse({
            "status": False,
            "message": "Unauthorized",
            "results": []
        }, status=403)

    store_id = request.GET.get("store_id")
    search = request.GET.get("q", "").strip()
    page = int(request.GET.get("page", 1))
    page_size = 20

    if not store_id:
        return JsonResponse({
            "status": True,
            "results": [],
            "pagination": {"more": False}
        })

    if len(search) < 1:
        return JsonResponse({
            "status": True,
            "results": [],
            "pagination": {"more": False}
        })

    try:
        Employee.objects.get(
            user=request.user,
            status="Active"
        )
    except Employee.DoesNotExist:
        return JsonResponse({
            "status": False,
            "message": "Unauthorized Employee",
            "results": []
        }, status=403)

    # Sirf searched products
    products_qs = (
        data_filter_user_wise(request, ProductMaster)
        .filter(
            Q(item_name__icontains=search) |
            Q(Code__icontains=search) | Q(category__Account_Title__icontains=search)
        )
        .select_related("pri_uom")
        .order_by("item_name")
    )

    total_count = products_qs.count()

    start = (page - 1) * page_size
    end = start + page_size

    products = products_qs[start:end]

    results = []

    for product in products:

        stock = item_store_wise_current_stock(
            request,
            product,
            store_filter=store_id
        )

        results.append({
            "id": product.id,
            "text": (
                f"{product.item_name} | "
                f"{product.Code or ''} | "
                f"Stock: {numberformet(stock)} "
                f"{product.pri_uom.unit_value if product.pri_uom else ''}"
            )
        })

    return JsonResponse({
        "status": True,
        "results": results,
        "pagination": {
            "more": end < total_count
        }
    })



class ProductStockAPIView(View):
    def get(self, request):
        if request.user.is_authenticated and request.user.is_staff:
            product_id = request.GET.get('product_id')

            store_id = request.GET.get('store_id')

            if not product_id:
                return JsonResponse({'error': 'Product ID required'}, status=400)

            try:
                product = data_filter_user_wise(request , ProductMaster , id=product_id).get(id=product_id)
                current_stock = item_store_wise_current_stock(request,  product , store_filter=store_id)

                return JsonResponse({
                    'product_id': product.id,
                    'product_name': product.item_name,
                    'current_stock': current_stock
                })

            except ProductMaster.DoesNotExist:
                return JsonResponse({'error': 'Product not found'}, status=404)
            
        else:
            return JsonResponse({"error":"Unauthorized", } , status=404)




def print_invoice_pdf(request, pk, inv_type):

    try:
        if inv_type == "purchaseinvoice":
            invoice = data_filter_user_wise(request, PurchaseInvoice, id=pk).get(id=pk)
            items = data_filter_user_wise(request, PurchaseInvoiceItem, inovice=invoice)
            template_name = "admin/purchase_invoice_export.html"   # ⬅️ choose template

        elif inv_type == "saleinvoice":
            invoice = data_filter_user_wise(request, SaleInvoice, id=pk).get(id=pk)
            items = data_filter_user_wise(request, SaleInvoiceItem, inovice=invoice)
            template_name = "admin/sale_invoice_export.html"       # ⬅️ NEW template

        else:
            invoice = None
            items = None
            template_name = None

    except Exception as e:
        messages.error(request, f'Error: {e}')
        return redirect('/')

    if not invoice:
        messages.error(request, 'Invoice Not Found Please try again')
        return redirect('/')

    context = {
        "logo_url": request.build_absolute_uri(invoice.branche.Branch_Company.logo.url)
                    if invoice.branche.Branch_Company.logo else "",
        "com_name": invoice.branche.Branch_Company.Company_Name,
        "com_address": invoice.branche.Branch_Company.address,

        "invoice_type": invoice.Invoice_Type,
        "invoice_number": invoice.Voucher_Number,
        "invoice_date": invoice.invoice_date,
        "main_invoice": invoice,
        "main_company": invoice.branche.Branch_Company,
        "DEVELOPED_BY": DEVELOPED_BY,
        "DEVELOPED_BY_URL": DEVELOPED_BY_URL,

        "party": invoice.Party,
        "items": items,

        "gross_total": invoice.Total_Get()['invoice_Gross_total'],
        "disc_total": invoice.Total_Get()['invoice_Discount_Amount_Total'],
        "tax_total": invoice.Total_Get()['invoice_Sale_Tax_Amount_Total'],
        "further_tax_total": invoice.Total_Get()['invoice_further_Tax_Amount_Total'],
        "sub_total": invoice.Total_Get()['invoice_sub_total'],
        "sum_with_236_tax_amount": invoice.Total_Get()['sum_with_236_tax_amount'],
        "net_total": invoice.Total_Get()['invoice_Net_Total'],

        'inv_obj_type': inv_type
    }

    return render(request, template_name, context)
    # html = template.render(context)
    

    # response = HttpResponse(content_type='application/pdf')
    # response['Content-Disposition'] = f'filename=invoice_{pk}.pdf'

    # pisa.CreatePDF(html, dest=response)

    # return response



# demand order report 
from django.shortcuts import render, get_object_or_404
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Q, Sum, F
from django.template.loader import get_template
from django.utils.html import format_html
from io import BytesIO
import xlsxwriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape , portrait
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, mm
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
import tempfile
import os
from django.db.models import Subquery, OuterRef, Value, DecimalField
from django.db.models.functions import Coalesce

@staff_member_required
def demand_order_report(request):
    """Main Demand Order Report View - Optimized"""
    
    # Get base queryset with user permissions
    products = data_filter_user_wise(request, ProductMaster)
    
    # Apply filters BEFORE pagination
    code_filter = request.GET.get('code_filter', '')
    item_name_filter = request.GET.get('item_name_filter', '')
    store_filter = request.GET.get('store_filter', '')
    purchase_party_filter = request.GET.get('purchase_party_filter', '')
    low_stock_filter = request.GET.get('low_stock_filter', '')
    demand_order_filter = request.GET.get('demand_order_filter', '')  # NEW FILTER
    
    if code_filter:
        products = products.filter(Code__icontains=code_filter)
    
    if item_name_filter:
        products = products.filter(item_name__icontains=item_name_filter)
    
    if purchase_party_filter:
        products = products.filter(purchase_party_id=purchase_party_filter)
    
    # NEW: Filter by demand_order
    if demand_order_filter == 'zero':
        products = products.filter(demand_order=0)
    elif demand_order_filter == 'greater':
        products = products.filter(demand_order__gt=0)
    
    # ORDER the queryset for consistent pagination
    products = products.order_by('id')
    
    # Get stores for filter dropdown
    stores = data_filter_user_wise(request, CompanyUnits)
    
    # --- IMPORTANT: Use .values() to get only needed fields ---
    # This reduces data transfer from database
    products = products.values(
        'id', 'Code', 'item_name', 'pri_uom__unit_value', 
        'demand_order', 're_order_level'
    )
    
    # Apply low stock filter using SQL subquery instead of Python loop
    if low_stock_filter == 'true':
        # We need to filter using Subquery/OuterRef
    
        
        # Create a subquery that calculates current stock per product
        # Using the item_store_wise_current_stock logic but in SQL
        
        # Get opening balances
        opening_subquery = UnitListProductMaster.objects.filter(
            product_master_id=OuterRef('id')
        ).values('product_master_id').annotate(
            total_opening=Coalesce(Sum('Opening_Balance_1'), Value(0))
        ).values('total_opening')[:1]
        
        # Get stock in
        stock_in_subquery = StockLadger.objects.filter(
            item_id=OuterRef('id')
        ).values('item_id').annotate(
            total_in=Coalesce(Sum('Stock_In'), Value(0))
        ).values('total_in')[:1]
        
        # Get stock out
        stock_out_subquery = StockLadger.objects.filter(
            item_id=OuterRef('id')
        ).values('item_id').annotate(
            total_out=Coalesce(Sum('Stock_Out'), Value(0))
        ).values('total_out')[:1]
        
        # Annotate each product with calculated stock
        products = ProductMaster.objects.filter(
            id__in=products.values_list('id', flat=True)
        ).annotate(
            calc_opening=Coalesce(opening_subquery, Value(0, output_field=DecimalField())),
            calc_stock_in=Coalesce(stock_in_subquery, Value(0, output_field=DecimalField())),
            calc_stock_out=Coalesce(stock_out_subquery, Value(0, output_field=DecimalField())),
        ).annotate(
            current_stock=F('calc_opening') + F('calc_stock_in') - F('calc_stock_out')
        ).filter(
            current_stock__lte=F('re_order_level')
        ).values(
            'id', 'Code', 'item_name', 'pri_uom__unit_value', 
            'demand_order', 're_order_level'
        )
    
    # --- PERFORM PAGINATION ON THE DATABASE QUERY, NOT PYTHON LIST ---
    paginator = Paginator(products, 50)  # Increased to 25 per page for better UX
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    # Now we only process the products on the current page
    product_list = []
    for product in page_obj:
        # For each product, get current stock (now only 25 products, not 5000)
        product_obj = ProductMaster.objects.get(id=product['id'])
        current_stock = item_store_wise_current_stock(request, product_obj, store_filter=store_filter)
        
        product_list.append({
            'id': product['id'],
            'Code': product.get('Code', '-'),
            'item_name': product.get('item_name', '-'),
            'pri_uom': product.get('pri_uom__unit_value', '-'),
            'current_stock': current_stock,
            'demand_order': product.get('demand_order', 0),
            're_order_level': product.get('re_order_level', 0),
        })
    
    # Get purchase parties for filter
    purchase_parties = data_filter_user_wise(request, ProductMaster).exclude(
        purchase_party__isnull=True
    ).values_list('purchase_party__id', 'purchase_party__Account_Name').distinct()
    
    # Get branches for filter
    branches = data_filter_branch_data(request)
    
    context = {
        'products': page_obj,  # Keep original paginator object for template
        'product_list': product_list,  # Pass processed list to template
        'code_filter': code_filter,
        'item_name_filter': item_name_filter,
        'store_filter': store_filter,
        'purchase_party_filter': purchase_party_filter,
        'low_stock_filter': low_stock_filter,
        'demand_order_filter': demand_order_filter,  # NEW
        'branches': branches,
        'stores': stores,
        'purchase_parties': purchase_parties,
    }
    
    return render(request, 'admin/demand_order_report.html', context)


@staff_member_required
def update_demand_order(request):
    """AJAX endpoint to update demand_order value"""
    if request.method == 'POST':
        import json
        data = json.loads(request.body)
        product_id = data.get('product_id')
        new_value = data.get('demand_order')
        
        try:
            product = ProductMaster.objects.get(id=product_id)
            product.demand_order = new_value
            product.save()
            return JsonResponse({'success': True, 'message': 'Updated successfully'})
        except ProductMaster.DoesNotExist:
            return JsonResponse({'success': False, 'message': 'Product not found'})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)})
    
    return JsonResponse({'success': False, 'message': 'Invalid request'})


@staff_member_required
def export_demand_order_pdf(request):
    """Export Demand Order Report to PDF"""
    
    # Get company details
    company = data_filter_user_wise(request, Company).last()
    
    # Get filtered products (same logic as main view)
    products = get_filtered_products(request)
    
    # Create PDF
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=portrait(A4),
        rightMargin=30,
        leftMargin=30,
        topMargin=50,
        bottomMargin=30
    )
    
    # Styles
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=16,
        alignment=TA_CENTER,
        spaceAfter=20
    )
    header_style = ParagraphStyle(
        'Header',
        parent=styles['Normal'],
        fontSize=10,
        alignment=TA_CENTER,
        textColor=colors.whitesmoke,
        backColor=colors.HexColor('#2c3e50')
    )
    cell_style = ParagraphStyle(
        'Cell',
        parent=styles['Normal'],
        fontSize=8,
    )
    
    # Build content
    story = []
    
    # Company Logo and Header
    if company and company.logo:
        try:
            logo_path = os.path.join(settings.MEDIA_ROOT, company.logo.name)
            if os.path.exists(logo_path):
                img = Image(logo_path, width=2*inch, height=0.75*inch)
                story.append(img)
        except:
            pass
    
    # Title
    title = f"Demand Order Report"
    if company:
        title = f"{company.Company_Name} - {title}"
    story.append(Paragraph(title, title_style))
    story.append(Spacer(1, 10))
    
    # Filter details
    filter_text = get_filter_text(request)
    if filter_text:
        filter_style = ParagraphStyle('Filter', parent=styles['Normal'], fontSize=12, textColor=colors.black)
        story.append(Paragraph(f"<b> {filter_text} </b>", filter_style))
        story.append(Spacer(1, 10))
    
    # Table data
    table_data = [['S.No', 'Code', 'Item Name', 'Primary UOM', 'Demand Order']]  # current_stock removed
    
    for idx, product in enumerate(products, 1):
        table_data.append([
            str(idx),
            product['Code'] or '-',
            product['item_name'],
            product['pri_uom'],
            str(product['demand_order']),
        ])
    
    # Create table
    col_widths = [0.5*inch, 1.5*inch, 3*inch, 1*inch, 1*inch]
    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    
    # Table style
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('ALIGN', (4, 1), (4, -1), 'CENTER'),
    ]))
    
    # Alternate row colors
    for i in range(1, len(table_data)):
        if i % 2 == 0:
            table.setStyle(TableStyle([('BACKGROUND', (0, i), (-1, i), colors.lightgrey)]))
    
    story.append(table)
    
    # Footer
    story.append(Spacer(1, 20))
    footer_style = ParagraphStyle('Footer', parent=styles['Normal'], fontSize=7, alignment=TA_CENTER)
    story.append(Paragraph(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", footer_style))
    story.append(Paragraph(f"Contact Us: +92 300 8254057", footer_style))
    story.append(Paragraph(f"Developed by: IEPS Network", footer_style))
    
    # Build PDF
    doc.build(story)
    buffer.seek(0)
    
    response = HttpResponse(buffer, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="demand_order_report.pdf"'
    return response


@staff_member_required
def export_demand_order_excel(request):
    """Export Demand Order Report to Excel"""
    
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter
    
    # Get company details
    company = data_filter_user_wise(request, Company).last()
    
    # Get filtered products
    products = get_filtered_products(request)
    
    # Create workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Demand Order Report"
    
    # Add Company Header
    row = 1
    if company:
        ws.merge_cells(f'A{row}:E{row}')
        cell = ws.cell(row=row, column=1, value=company.Company_Name)
        cell.font = Font(size=16, bold=True)
        cell.alignment = Alignment(horizontal='center')
        row += 1
        
        if company.address:
            ws.merge_cells(f'A{row}:E{row}')
            cell = ws.cell(row=row, column=1, value=company.address)
            cell.font = Font(size=10)
            cell.alignment = Alignment(horizontal='center')
            row += 1
        
        row += 1
    
    # Filter details
    filter_text = get_filter_text(request)
    if filter_text:
        ws.merge_cells(f'A{row}:E{row}')
        cell = ws.cell(row=row, column=1, value=f"Filters Applied: {filter_text}")
        cell.font = Font(size=9, italic=True)
        cell.alignment = Alignment(horizontal='left')
        row += 1
        row += 1
    
    # Headers (without current_stock)
    headers = ['S.No', 'Code', 'Item Name', 'Primary UOM', 'Demand Order']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="2c3e50", end_color="2c3e50", fill_type="solid")
        cell.alignment = Alignment(horizontal='center')
    
    row += 1
    
    # Add data
    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    for idx, product in enumerate(products, 1):
        ws.cell(row=row, column=1, value=idx)
        ws.cell(row=row, column=2, value=product['Code'] or '-')
        ws.cell(row=row, column=3, value=product['item_name'])
        ws.cell(row=row, column=4, value=product['pri_uom'])
        ws.cell(row=row, column=5, value=product['demand_order'])
        
        # Apply borders
        for col in range(1, 6):
            ws.cell(row=row, column=col).border = thin_border
        
        # Center align specific columns
        ws.cell(row=row, column=1).alignment = Alignment(horizontal='center')
        ws.cell(row=row, column=5).alignment = Alignment(horizontal='center')
        
        row += 1
    
    # Auto-adjust column widths
    for col in range(1, 6):
        max_length = 0
        column_letter = get_column_letter(col)
        for cell_row in range(1, row + 1):
            cell_value = ws.cell(row=cell_row, column=col).value
            if cell_value:
                max_length = max(max_length, len(str(cell_value)))
        adjusted_width = min(max_length + 2, 50)
        ws.column_dimensions[column_letter].width = adjusted_width
    
    # Prepare response
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="demand_order_report.xlsx"'
    wb.save(response)
    return response


def get_filtered_products(request):
    """Helper function to get filtered products for export"""

    # Get base queryset with user permissions
    products = data_filter_user_wise(request, ProductMaster)
    
    # Apply filters BEFORE pagination
    code_filter = request.GET.get('code_filter', '')
    item_name_filter = request.GET.get('item_name_filter', '')
    purchase_party_filter = request.GET.get('purchase_party_filter', '')
    low_stock_filter = request.GET.get('low_stock_filter', '')
    demand_order_filter = request.GET.get('demand_order_filter', '')  # NEW FILTER
    
    if code_filter:
        products = products.filter(Code__icontains=code_filter)
    
    if item_name_filter:
        products = products.filter(item_name__icontains=item_name_filter)
    
    if purchase_party_filter:
        products = products.filter(purchase_party_id=purchase_party_filter)
    
    # NEW: Filter by demand_order
    if demand_order_filter == 'zero':
        products = products.filter(demand_order=0)
    elif demand_order_filter == 'greater':
        products = products.filter(demand_order__gt=0)
    
    # ORDER the queryset for consistent pagination
    products = products.order_by('id')

    # --- IMPORTANT: Use .values() to get only needed fields ---
    # This reduces data transfer from database
    products = products.values(
        'id', 'Code', 'item_name', 'pri_uom__unit_value', 
        'demand_order', 're_order_level'
    )
    
    # Apply low stock filter using SQL subquery instead of Python loop
    if low_stock_filter == 'true':
        # We need to filter using Subquery/OuterRef
    
        
        # Create a subquery that calculates current stock per product
        # Using the item_store_wise_current_stock logic but in SQL
        
        # Get opening balances
        opening_subquery = UnitListProductMaster.objects.filter(
            product_master_id=OuterRef('id')
        ).values('product_master_id').annotate(
            total_opening=Coalesce(Sum('Opening_Balance_1'), Value(0))
        ).values('total_opening')[:1]
        
        # Get stock in
        stock_in_subquery = StockLadger.objects.filter(
            item_id=OuterRef('id')
        ).values('item_id').annotate(
            total_in=Coalesce(Sum('Stock_In'), Value(0))
        ).values('total_in')[:1]
        
        # Get stock out
        stock_out_subquery = StockLadger.objects.filter(
            item_id=OuterRef('id')
        ).values('item_id').annotate(
            total_out=Coalesce(Sum('Stock_Out'), Value(0))
        ).values('total_out')[:1]
        
        # Annotate each product with calculated stock
        products = ProductMaster.objects.filter(
            id__in=products.values_list('id', flat=True)
        ).annotate(
            calc_opening=Coalesce(opening_subquery, Value(0, output_field=DecimalField())),
            calc_stock_in=Coalesce(stock_in_subquery, Value(0, output_field=DecimalField())),
            calc_stock_out=Coalesce(stock_out_subquery, Value(0, output_field=DecimalField())),
        ).annotate(
            current_stock=F('calc_opening') + F('calc_stock_in') - F('calc_stock_out')
        ).filter(
            current_stock__lte=F('re_order_level')
        ).values(
            'id', 'Code', 'item_name', 'pri_uom__unit_value', 
            'demand_order', 're_order_level'
        )
    
 
    
    # Now we only process the products on the current page
    product_list = []
    for product in products:

        product_list.append({
            'id': product['id'],
            'Code': product.get('Code', '-'),
            'item_name': product.get('item_name', '-'),
            'pri_uom': product.get('pri_uom__unit_value', '-'),
            'demand_order': product.get('demand_order', 0),

        })
    
    return product_list


def get_filter_text(request):
    """Helper function to get filter text for export"""
    filters = []
    
    code_filter = request.GET.get('code_filter', '')
    if code_filter:
        filters.append(f"Code: {code_filter}")
    
    item_name_filter = request.GET.get('item_name_filter', '')
    if item_name_filter:
        filters.append(f"Item Name: {item_name_filter}")
    
    # store_filter = request.GET.get('store_filter', '')
    # if store_filter:
    #     try:
    #         store = CompanyUnits.objects.get(id=store_filter)
    #         filters.append(f"Store: {store.unit_name}")
    #     except:
    #         pass
    
    purchase_party_filter = request.GET.get('purchase_party_filter', '')
    if purchase_party_filter:
        try:
            party = OpenAccount.objects.get(id=purchase_party_filter)
            filters.append(f"Purchase Party: {party.Account_Name}")
        except:
            pass
    
    # low_stock_filter = request.GET.get('low_stock_filter', '')
    # if low_stock_filter == 'true':
    #     filters.append("Low Stock (<= Reorder Level)")
    
    return ", ".join(filters) if filters else "None"



@staff_member_required
def get_stores_by_branch(request):
    """AJAX endpoint to get stores by branch"""
    branch_id = request.GET.get('branch_id')
    if branch_id:
        stores = CompanyUnits.objects.filter(branche_id=branch_id).values('id', 'unit_name')
        return JsonResponse({'stores': list(stores)})
    return JsonResponse({'stores': []})




# end of demand order report code



# Stock Ledger Report View
# ========================

from django.shortcuts import render
from django.http import HttpResponse, JsonResponse
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.db.models import Sum, Q
from django.utils import timezone
from datetime import datetime, date
from decimal import Decimal
import json


# ─── helpers ──────────────────────────────────────────────────────────────────

def _parse_date(value, fallback=None):
    if value:
        try:
            return datetime.strptime(value, "%Y-%m-%d").date()
        except ValueError:
            pass
    return fallback


def _get_voucher_url(entry):
    """
    Resolve the admin / detail URL for the source invoice.
    Returns (voucher_number, url) or ('—', None).
    """
    try:
        obj = entry.voucher
        if obj is None:
            return "—", None

        model_name = type(obj).__name__

        # ── map model → (display_field, url_pattern) ───────────────────────
        model_map = {
            "PurchaseInvoiceItem": (
                lambda o: getattr(o.inovice, "Voucher_Number", "—"),
                lambda o: f"/app/purchaseinvoice/{o.inovice.id}/change/",
            ),
            "SaleInvoiceItem": (
                lambda o: getattr(o.inovice, "Voucher_Number", "—"),
                lambda o: f"/app/saleinvoice/{o.inovice.id}/change/",
            ),
            "POSInvoiceItem": (
                lambda o: getattr(o.invoice, "invoice_number", "—"),
                lambda o: f"/app/posinvoice/{o.invoice.id}/change/",
            ),
            "StockAdjustmentItem": (
                lambda o: getattr(o.adjustment, "Code", "—"),
                lambda o: f"/app/stockadjustment/{o.adjustment_id}/change/",
            ),

            "InternalChallanLineItem": (
                lambda o: getattr(o.challan, "Code", "—"),
                lambda o: f"/app/internalchallanlineitem/{o.challan.id}/change/",
            ),
        }

        if model_name in model_map:
            label_fn, url_fn = model_map[model_name]
            return label_fn(obj), url_fn(obj)

        # Generic fallback — try common attributes
        for attr in ("Voucher_Number", "Code", "invoice_number", "pk"):
            val = getattr(obj, attr, None)
            if val:
                return str(val), None

        return f"{model_name} #{entry.voucher_id}", None

    except Exception:
        return "—", None


def _determine_type(entry):
    """Return a human-readable transaction type label."""
    try:
        model_name = type(entry.voucher).__name__
        type_map = {
            "PurchaseInvoiceItem": "Purchase",
            "SaleInvoiceItem":     "Sale",
            "POSInvoiceItem":      "POS Sale",
            "StockAdjustmentItem": "Adjustment",
            "InternalChallanLineItem": "Depart Challan"
        }
        # Further refine by invoice type if available
        voucher = entry.voucher
        if model_name == "SaleInvoiceItem" and voucher:
            inv_type = getattr(voucher.inovice,  "Invoice_Type", "")
            if "RETURN" in inv_type.upper():
                return "Sale Return"
        if model_name == "PurchaseInvoiceItem" and voucher:
            inv_type = getattr(voucher.inovice, "Invoice_Type", "")
            if "RETURN" in inv_type.upper():
                return "Purchase Return"
            
        if model_name == "InternalChallanLineItem" and voucher:
            inv_type = getattr(voucher.challan, "Voucher", "")
            if "Receive" in inv_type.upper():
                return "Receive"
            
        return type_map.get(model_name, model_name)
    except Exception:
        return "—"


def _build_product_ledger(request , product, date_from, date_to, store_filter=None):
    """
    Returns:
        opening_balance  – qty before date_from
        rows             – list of dicts for ledger entries within [date_from, date_to]
        totals           – {'stock_in': ..., 'stock_out': ...}
    """
    qs = data_filter_user_wise(request , StockLadger , item=product ).select_related(
        "Store", "voucher_type"
    )
    
    item_opening = UnitListProductMaster.objects.filter(product_master=product)
    
    if store_filter:
        qs = qs.filter(Store=store_filter)
        item_opening = item_opening.filter(unit=store_filter)
    
    item_opening = item_opening.aggregate(total_opening=Sum('Opening_Balance_1'))['total_opening'] or 0

    # ── opening balance (product master + all movements BEFORE date_from) ──
    opening = item_opening
    if date_from:
        pre = qs.filter(date__lt=date_from).aggregate(
            pre_in=Sum("Stock_In"), pre_out=Sum("Stock_Out")
        )
        opening += Decimal(str(pre["pre_in"] or 0)) - Decimal(str(pre["pre_out"] or 0))

    # ── entries within range ────────────────────────────────────────────────
    period_qs = qs
    if date_from:
        period_qs = period_qs.filter(date__gte=date_from)
    if date_to:
        period_qs = period_qs.filter(date__lte=date_to)
    period_qs = period_qs.order_by("date", "created_at")

    rows = []
    running = opening
    total_in = Decimal("0")
    total_out = Decimal("0")

    for entry in period_qs:
        stock_in  = Decimal(str(entry.Stock_In  or 0))
        stock_out = Decimal(str(entry.Stock_Out or 0))
        running  += stock_in - stock_out
        total_in  += stock_in
        total_out += stock_out

        ref_no, ref_url = _get_voucher_url(entry)

        rows.append({
            "type":        _determine_type(entry),
            "date":        entry.date,
            "ref_no":      ref_no,
            "ref_url":     ref_url,
            "store":       entry.Store.unit_name if entry.Store else "—",
            "description": entry.description or "",
            "stock_in":    stock_in,
            "stock_out":   stock_out,
            "balance":     running,
        })

    return opening, rows, {"stock_in": total_in, "stock_out": total_out}


# ─── main report view ─────────────────────────────────────────────────────────


from django.http import JsonResponse
from django.views.decorators.http import require_GET
import json

@login_required
def stock_ledger_report(request):
    # ── filter params ───────────────────────────────────────────────────────
    today = date.today()
    date_from_str = request.GET.get("date_from", "")
    date_to_str = request.GET.get("date_to", "")
    product_ids = request.GET.getlist("product_ids")
    store_id = request.GET.get("store_id", "")
    page = request.GET.get("page", 1)



    date_from = _parse_date(date_from_str)
    date_to = _parse_date(date_to_str)

    # ── Check if filters are applied ──────────────────────────────────────
    has_filters = any([date_from_str, date_to_str, product_ids, store_id])
    
    if date_from and date_to:
        pass
    elif has_filters and not date_from:
        date_from = today.replace(day=1)
        date_to = today
        date_from_str = date_from.strftime("%Y-%m-%d")
        date_to_str = date_to.strftime("%Y-%m-%d")
    else:
        date_from = None
        date_to = None
        date_from_str = ""
        date_to_str = ""

    stores_qs = data_filter_user_wise(request, CompanyUnits).order_by("unit_name")
    products_qs = data_filter_user_wise(request, ProductMaster, status="Active").order_by("item_name")
    products_select = products_qs

    store_obj = None
    if store_id:
        try:
            store_obj = data_filter_user_wise(request, CompanyUnits, id=store_id).first()
        except CompanyUnits.DoesNotExist:
            pass

    if product_ids:
        products_qs = products_qs.filter(pk__in=product_ids)

    # ── Build product summary data (without ledger rows) ──────────────────
    report_data = []
    grand_in = Decimal("0")
    grand_out = Decimal("0")
    grand_opening = Decimal("0")

    if has_filters and date_from and date_to:
        for product in products_qs:
            opening, rows, totals = _build_product_ledger_summary(
                request, product, date_from, date_to, store_obj
            )

            closing = opening + totals["stock_in"] - totals["stock_out"]
            
            # Skip zero balance products
            if closing == 0 and totals["stock_in"] == 0 and totals["stock_out"] == 0:
                continue

            report_data.append({
                "product": product,
                "product_id": product.id,
                "product_code": product.Code,
                "product_name": product.item_name,
                "product_category": product.category.Account_Title if product.category else "",
                "opening": opening,
                "total_in": totals["stock_in"],
                "total_out": totals["stock_out"],
                "closing": closing,
                "row_count": len(rows),  # Store row count for display
                "has_rows": len(rows) > 0,
            })
            
            grand_in += totals["stock_in"]
            grand_out += totals["stock_out"]
            grand_opening += opening

        grand_closing = grand_opening + grand_in - grand_out
        report_data.sort(key=lambda x: x["product_name"].lower())
    else:
        grand_closing = Decimal("0")

    # ── Pagination ──────────────────────────────────────────────────────────
    paginator = Paginator(report_data, 100)
    try:
        page_obj = paginator.get_page(page)
    except PageNotAnInteger:
        page_obj = paginator.get_page(1)
    except EmptyPage:
        page_obj = paginator.get_page(paginator.num_pages)

    # ── company info ──────────────────────────────────────────────────────
    try:
        company = data_filter_user_wise(request, Company).last()
    except Exception:
        company = None

    context = {
        "report_data": page_obj,
        "page_obj": page_obj,
        "has_filters": has_filters,
        "grand_in": grand_in,
        "grand_out": grand_out,
        "grand_opening": grand_opening,
        "grand_closing": grand_closing,
        "all_products": products_select,
        "all_stores": stores_qs,
        "selected_products": product_ids,
        "selected_store": store_id,
        "date_from": date_from_str,
        "date_to": date_to_str,
        "company": company,
        "generated_at": timezone.now(),
        "date_from_obj": date_from,
        "date_to_obj": date_to,
        "store_obj_id": store_obj.id if store_obj else None,
    
    }
    return render(request, "admin/stock_ledger_report.html", context)


@login_required
@require_GET
def stock_ledger_ajax(request):
    """
    AJAX endpoint to load ledger rows for a specific product.
    Returns JSON with product details and ledger entries.
    """
    product_id = request.GET.get("product_id")
    date_from_str = request.GET.get("date_from")
    date_to_str = request.GET.get("date_to")
    store_id = request.GET.get("store_id")
    
    if not product_id or not date_from_str or not date_to_str:
        return JsonResponse({"error": "Missing required parameters"}, status=400)
    
    try:
        date_from = datetime.strptime(date_from_str, "%Y-%m-%d").date()
        date_to = datetime.strptime(date_to_str, "%Y-%m-%d").date()
    except ValueError:
        return JsonResponse({"error": "Invalid date format"}, status=400)
    
    try:
        product = data_filter_user_wise(request, ProductMaster).get(id=product_id)
    except ProductMaster.DoesNotExist:
        return JsonResponse({"error": "Product not found"}, status=404)
    
    store_obj = None
    if store_id:
        try:
            store_obj = data_filter_user_wise(request, CompanyUnits, id=store_id).first()
        except CompanyUnits.DoesNotExist:
            pass
    
    # Build full ledger for this product
    opening, rows, totals = _build_product_ledger(
        request, product, date_from, date_to, store_obj
    )
    
    # Format rows for JSON response
    formatted_rows = []
    for row in rows:
        formatted_rows.append({
            "date": row["date"].strftime("%d %b %Y") if row["date"] else "",
            "type": row["type"],
            "type_badge": _get_type_badge_html(row["type"]),
            "ref_no": row["ref_no"],
            "ref_url": row["ref_url"],
            "store": row["store"],
            "description": row["description"],
            "stock_in": float(row["stock_in"]),
            "stock_out": float(row["stock_out"]),
            "balance": float(row["balance"]),
        })
    
    return JsonResponse({
        "success": True,
        "product_id": product.id,
        "product_code": product.Code,
        "product_name": product.item_name,
        "opening": float(opening),
        "total_in": float(totals["stock_in"]),
        "total_out": float(totals["stock_out"]),
        "closing": float(opening + totals["stock_in"] - totals["stock_out"]),
        "rows": formatted_rows,
        "row_count": len(formatted_rows),
    })


def _build_product_ledger_summary(request, product, date_from, date_to, store_obj=None):
    """
    Build only summary data (opening, totals) without full row details.
    Used for initial page load.
    """
    from decimal import Decimal

    # Opening balance
    opening_ledger = data_filter_user_wise(request, StockLadger, item=product)
    if store_obj:
        opening_ledger = opening_ledger.filter(Store=store_obj)

    opening_in = opening_ledger.filter(date__lt=date_from).aggregate(
        total=Coalesce(Sum("Stock_In"), Decimal("0"))
    )["total"] or Decimal("0")
    
    opening_out = opening_ledger.filter(date__lt=date_from).aggregate(
        total=Coalesce(Sum("Stock_Out"), Decimal("0"))
    )["total"] or Decimal("0")

    unit_opening = Decimal("0")
    unit_qs = UnitListProductMaster.objects.filter(product_master=product)
    if store_obj:
        unit_qs = unit_qs.filter(unit=store_obj)
    unit_total = unit_qs.aggregate(
        total=Coalesce(Sum("Opening_Balance_1"), Decimal("0"))
    )["total"] or Decimal("0")
    unit_opening = Decimal(str(unit_total))

    opening = unit_opening + opening_in - opening_out

    # Period totals
    period_ledger = data_filter_user_wise(request, StockLadger, item=product)
    if store_obj:
        period_ledger = period_ledger.filter(Store=store_obj)
    period_ledger = period_ledger.filter(date__gte=date_from, date__lte=date_to)

    total_in = period_ledger.aggregate(
        total=Coalesce(Sum("Stock_In"), Decimal("0"))
    )["total"] or Decimal("0")
    
    total_out = period_ledger.aggregate(
        total=Coalesce(Sum("Stock_Out"), Decimal("0"))
    )["total"] or Decimal("0")

    # Get rows (but we won't return them for summary)
    rows = []
    if total_in > 0 or total_out > 0:
        period_ledger = period_ledger.order_by("date", "id")
        running = opening
        for entry in period_ledger:
            stock_in = Decimal(str(entry.Stock_In or 0))
            stock_out = Decimal(str(entry.Stock_Out or 0))
            running = running + stock_in - stock_out
            rows.append({
                "stock_in": stock_in,
                "stock_out": stock_out,
                "balance": running,
            })

    return opening, rows, {"stock_in": total_in, "stock_out": total_out}


def _build_product_ledger(request, product, date_from, date_to, store_obj=None):
    """
    Build full ledger rows for a single product.
    Used for AJAX loading.
    """
    from decimal import Decimal

    # Opening balance
    opening_ledger = data_filter_user_wise(request, StockLadger, item=product)
    if store_obj:
        opening_ledger = opening_ledger.filter(Store=store_obj)

    opening_in = opening_ledger.filter(date__lt=date_from).aggregate(
        total=Coalesce(Sum("Stock_In"), Decimal("0"))
    )["total"] or Decimal("0")
    
    opening_out = opening_ledger.filter(date__lt=date_from).aggregate(
        total=Coalesce(Sum("Stock_Out"), Decimal("0"))
    )["total"] or Decimal("0")

    unit_opening = Decimal("0")
    unit_qs = UnitListProductMaster.objects.filter(product_master=product)
    if store_obj:
        unit_qs = unit_qs.filter(unit=store_obj)
    unit_total = unit_qs.aggregate(
        total=Coalesce(Sum("Opening_Balance_1"), Decimal("0"))
    )["total"] or Decimal("0")
    unit_opening = Decimal(str(unit_total))

    opening = unit_opening + opening_in - opening_out

    # Period transactions
    period_ledger = data_filter_user_wise(request, StockLadger, item=product)
    if store_obj:
        period_ledger = period_ledger.filter(Store=store_obj)
    period_ledger = period_ledger.filter(date__gte=date_from, date__lte=date_to)
    period_ledger = period_ledger.order_by("date", "id")

    rows = []
    running = opening
    total_in = Decimal("0")
    total_out = Decimal("0")

    for entry in period_ledger:
        stock_in = Decimal(str(entry.Stock_In or 0))
        stock_out = Decimal(str(entry.Stock_Out or 0))
        running = running + stock_in - stock_out
        total_in += stock_in
        total_out += stock_out

        ref_no = "—"
        ref_url = None
        entry_type = "Adjustment"
        description = entry.description or ""
        date_val = entry.date

        # try:
        if entry.voucher:
            if hasattr(entry.voucher, "inovice"):
                inv = entry.voucher.inovice
                if hasattr(inv, "Voucher_Number"):
                    ref_no = inv.Voucher_Number
                    ref_url = f"/app/{inv._meta.model_name}/{inv.id}/change/"
                if inv.Invoice_Type == "PURCHASE":
                    entry_type = "Purchase" 
                elif inv.Invoice_Type == "PURCHASE RETURN":
                    entry_type = "Purchase Return"
                elif inv.Invoice_Type == "SALE":
                    entry_type = "Sale"
                elif inv.Invoice_Type == "SALE RETURN":
                    entry_type = "Sale Return"
              
                else:
                    entry_type = "Adjustment"

                if hasattr(inv, "invoice_date"):
                    date_val = inv.invoice_date

            
            elif hasattr(entry.voucher, "invoice"):
                inv = entry.voucher.invoice
                if hasattr(inv, "invoice_number"):
                    ref_no = inv.invoice_number
                    ref_url = f"/app/{inv._meta.model_name}/{inv.id}/change/"
                if inv.invoice_type == "SALE":
                    entry_type = "POS Sale"
                elif inv.invoice_type == "SALE RETURN":
                    entry_type = "POS Sale Return"
                else:
                    entry_type = "Adjustment"
                    
                if hasattr(inv, "invoice_date"):
                    date_val = inv.invoice_date


            elif hasattr(entry.voucher, "challan"):
                challan = entry.voucher.challan
                if hasattr(challan, "Code"):
                    ref_no = challan.Code
                    ref_url = f"/app/{challan._meta.model_name}/{challan.id}/change/"
                entry_type = "Depart Challan" if challan.Voucher == "Delivery" else "Receive Challan"
                date_val = challan.date

            elif hasattr(entry.voucher, "challan"):
                challan = entry.voucher.challan
                if hasattr(challan, "Code"):
                    ref_no = challan.Code
                    ref_url = f"/app/{challan._meta.model_name}/{challan.id}/change/"
                entry_type = "Depart Challan" if challan.Voucher == "Delivery" else "Receive Challan"
                date_val = challan.date
            else:
                date_val = entry.date
        # except Exception:
        #     date_val = entry.date
    

        rows.append({
            "date": date_val,
            "type": entry_type,
            "ref_no": ref_no,
            "ref_url": ref_url,
            "store": entry.Store.unit_name if entry.Store else "—",
            "description": description,
            "stock_in": stock_in,
            "stock_out": stock_out,
            "balance": running,
        })

    return opening, rows, {"stock_in": total_in, "stock_out": total_out}


def _get_type_badge_html(entry_type):
    """Generate HTML for type badge"""
    badges = {
        "Purchase": '<span class="type-badge type-purchase"><i class="fa fa-truck-loading"></i> Purchase</span>',
        "Sale": '<span class="type-badge type-sale"><i class="fa fa-shopping-cart"></i> Sale</span>',
        "Sale Return": '<span class="type-badge type-sale-return"><i class="fa fa-undo"></i> Sale Return</span>',
        "Purchase Return": '<span class="type-badge type-purchase-return"><i class="fa fa-undo"></i> Purch. Return</span>',
        "POS Sale": '<span class="type-badge type-pos"><i class="fa fa-cash-register"></i> POS</span>',
        "Depart Challan": '<span class="type-badge type-challan"><i class="fa fa-exchange-alt"></i> Challan</span>',
        "Receive Challan": '<span class="type-badge type-challan"><i class="fa fa-exchange-alt"></i> Receive</span>',
    }
    return badges.get(entry_type, '<span class="type-badge type-adjustment">Adjustment</span>')


def _parse_date(date_str):
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return None




@login_required
def stock_ledger_export_excel(request):
    """Export stock ledger to .xlsx with filters & company header."""
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, numbers
        from openpyxl.utils import get_column_letter
    except ImportError:
        return HttpResponse("openpyxl not installed. Run: pip install openpyxl", status=500)

    # ── same filters as main view ───────────────────────────────────────────
    date_from_str = request.GET.get("date_from", "")
    date_to_str   = request.GET.get("date_to",   "")
    product_ids   = request.GET.getlist("product_ids")
    store_id      = request.GET.get("store_id",  "")

    date_from = _parse_date(date_from_str)
    date_to   = _parse_date(date_to_str)

    today = date.today()
    if date_from and date_to:
        pass
    else:
        date_from = today.replace(day=1)
        date_to   = today
        date_from_str = date_from.strftime("%Y-%m-%d")
        date_to_str   = date_to.strftime("%Y-%m-%d")

    products_qs = data_filter_user_wise(request, ProductMaster, status="Active").order_by("item_name")

    store_obj = None
    if store_id:
        try:
            store_obj = data_filter_user_wise(request, CompanyUnits, id=store_id).first()
        except CompanyUnits.DoesNotExist:
            pass

    if product_ids:
        products_qs = products_qs.filter(pk__in=product_ids)

    try:
        company = data_filter_user_wise(request, Company).last()
    except Exception:
        company = None

    # ── workbook ────────────────────────────────────────────────────────────
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Stock Ledger"

    # ── styles ───────────────────────────────────────────────────────────────
    HDR_FILL    = PatternFill("solid", fgColor="1E3A5F")
    SUB_FILL    = PatternFill("solid", fgColor="2D6A9F")
    OPB_FILL    = PatternFill("solid", fgColor="E8F4FD")
    TOT_FILL    = PatternFill("solid", fgColor="D4EDDA")
    GRAND_FILL  = PatternFill("solid", fgColor="1E3A5F")
    WHITE_FONT  = Font(color="FFFFFF", bold=True, name="Calibri", size=11)
    BOLD_FONT   = Font(bold=True, name="Calibri", size=10)
    BODY_FONT   = Font(name="Calibri", size=10)
    CENTER      = Alignment(horizontal="center", vertical="center")
    LEFT        = Alignment(horizontal="left",   vertical="center")
    RIGHT       = Alignment(horizontal="right",  vertical="center")
    thin        = Side(style="thin", color="AAAAAA")
    BORDER      = Border(left=thin, right=thin, top=thin, bottom=thin)

    # ── number format with thousands separator + 2 decimals ─────────────────
    NUM_FMT = '#,##0.00'

    COLS = ["Type", "Date", "Invoice / Ref No", "Store",
            "Product Name", "Description", "Stock In", "Stock Out", "Balance"]
    COL_WIDTHS = [15, 14, 22, 20, 30, 35, 15, 15, 16]

    row = 1

    # ── company header ───────────────────────────────────────────────────────
    if company:
        ws.merge_cells(f"A{row}:I{row}")
        ws[f"A{row}"] = company.Company_Name
        ws[f"A{row}"].font = Font(color="1E3A5F", bold=True, size=16, name="Calibri")
        ws[f"A{row}"].alignment = CENTER
        row += 1

    ws.merge_cells(f"A{row}:I{row}")
    ws[f"A{row}"] = "STOCK LEDGER REPORT"
    ws[f"A{row}"].font = Font(color="1E3A5F", bold=True, size=13, name="Calibri")
    ws[f"A{row}"].alignment = CENTER
    row += 1

    # ── filter info ──────────────────────────────────────────────────────────
    filter_parts = []
    if date_from_str: filter_parts.append(f"From: {date_from_str}")
    if date_to_str:   filter_parts.append(f"To: {date_to_str}")
    if store_obj:     filter_parts.append(f"Store: {store_obj.unit_name}")
    if product_ids:   filter_parts.append(f"Products: {len(product_ids)} selected")
    filter_parts.append(f"Generated: {date.today().strftime('%d-%b-%Y')}")

    ws.merge_cells(f"A{row}:I{row}")
    ws[f"A{row}"] = "  |  ".join(filter_parts)
    ws[f"A{row}"].font = Font(color="666666", italic=True, size=9, name="Calibri")
    ws[f"A{row}"].alignment = CENTER
    row += 2

    # ── column headers ───────────────────────────────────────────────────────
    for c, (col_name, width) in enumerate(zip(COLS, COL_WIDTHS), start=1):
        cell = ws.cell(row=row, column=c, value=col_name)
        cell.fill      = HDR_FILL
        cell.font      = WHITE_FONT
        cell.alignment = CENTER
        cell.border    = BORDER
        ws.column_dimensions[get_column_letter(c)].width = width
    row += 1

    grand_in      = Decimal("0")
    grand_out     = Decimal("0")
    grand_opening = Decimal("0")

    for product in products_qs:
        opening, rows, totals = _build_product_ledger(
            request, product, date_from, date_to, store_obj
        )
        if not rows and opening == 0:
            continue

        closing = opening + totals["stock_in"] - totals["stock_out"]

        # ── product header row ───────────────────────────────────────────────
        ws.merge_cells(f"A{row}:F{row}")
        hdr_cell = ws.cell(row=row, column=1,
                           value=f"  {product.Code}  |  {product.item_name}  |  {product.category}")
        hdr_cell.fill      = SUB_FILL
        hdr_cell.font      = WHITE_FONT
        hdr_cell.alignment = LEFT
        for c in range(1, 10):
            ws.cell(row=row, column=c).fill   = SUB_FILL
            ws.cell(row=row, column=c).border = BORDER
        row += 1

        # ── opening balance row ──────────────────────────────────────────────
        ws.merge_cells(f"A{row}:F{row}")
        opb = ws.cell(row=row, column=1, value="  Opening Balance (b/f)")
        opb.fill = OPB_FILL; opb.font = BOLD_FONT; opb.alignment = LEFT
        for c in range(1, 10):
            ws.cell(row=row, column=c).fill   = OPB_FILL
            ws.cell(row=row, column=c).border = BORDER
        opb_val = ws.cell(row=row, column=9, value=float(opening))
        opb_val.alignment = RIGHT
        opb_val.font = BOLD_FONT
        opb_val.number_format = NUM_FMT
        row += 1

        # ── detail rows ──────────────────────────────────────────────────────
        for i, r in enumerate(rows):
            fill = PatternFill("solid", fgColor="FFFFFF" if i % 2 == 0 else "F5F8FC")
            data = [
                r["type"],
                r["date"].strftime("%d-%b-%Y") if r["date"] else "",
                r["ref_no"],
                r["store"],
                product.item_name,
                r["description"],
                float(r["stock_in"])  if r["stock_in"]  else None,
                float(r["stock_out"]) if r["stock_out"] else None,
                float(r["balance"]),
            ]
            for c, val in enumerate(data, start=1):
                cell = ws.cell(row=row, column=c, value=val)
                cell.fill      = fill
                cell.font      = BODY_FONT
                cell.border    = BORDER
                cell.alignment = RIGHT if c >= 7 else LEFT
                if c >= 7 and val is not None:
                    cell.number_format = NUM_FMT
            row += 1

        # ── product total row ────────────────────────────────────────────────
        for c in range(1, 10):
            ws.cell(row=row, column=c).fill   = TOT_FILL
            ws.cell(row=row, column=c).border = BORDER

        ws.merge_cells(f"A{row}:F{row}")
        ws.cell(row=row, column=1, value=f"  Total — {product.item_name}").font = BOLD_FONT
        ws.cell(row=row, column=1).alignment = LEFT
        ws.cell(row=row, column=1).fill = TOT_FILL

        ti = ws.cell(row=row, column=7, value=float(totals["stock_in"]))
        ti.font = BOLD_FONT; ti.number_format = NUM_FMT; ti.alignment = RIGHT

        to = ws.cell(row=row, column=8, value=float(totals["stock_out"]))
        to.font = BOLD_FONT; to.number_format = NUM_FMT; to.alignment = RIGHT

        cl = ws.cell(row=row, column=9, value=float(closing))
        cl.font = BOLD_FONT; cl.number_format = NUM_FMT; cl.alignment = RIGHT

        row += 2

        grand_in      += totals["stock_in"]
        grand_out     += totals["stock_out"]
        grand_opening += opening

    grand_closing = grand_opening + grand_in - grand_out

    # ── grand total ──────────────────────────────────────────────────────────
    for c in range(1, 10):
        ws.cell(row=row, column=c).fill   = GRAND_FILL
        ws.cell(row=row, column=c).font   = WHITE_FONT
        ws.cell(row=row, column=c).border = BORDER

    ws.merge_cells(f"A{row}:F{row}")
    ws.cell(
        row=row, column=1,
        value=f"  GRAND TOTAL      Opening: {grand_opening:,.2f}"
    ).alignment = LEFT
    ws.cell(row=row, column=1).fill = GRAND_FILL

    gin = ws.cell(row=row, column=7, value=float(grand_in))
    gin.alignment = RIGHT; gin.number_format = NUM_FMT

    gout = ws.cell(row=row, column=8, value=float(grand_out))
    gout.alignment = RIGHT; gout.number_format = NUM_FMT

    gcl = ws.cell(row=row, column=9, value=float(grand_closing))
    gcl.alignment = RIGHT; gcl.number_format = NUM_FMT

    # ── freeze panes & response ──────────────────────────────────────────────
    ws.freeze_panes = ws["A7"]

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = 'attachment; filename="Stock_Ledger_Report.xlsx"'
    wb.save(response)
    return response




@login_required
def stock_ledger_export_pdf(request):
    """Export stock ledger to PDF with filters & company header."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.platypus import (
            SimpleDocTemplate, Table, TableStyle, Paragraph,
            Spacer, HRFlowable
        )
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
        import io
    except ImportError:
        return HttpResponse("reportlab not installed. Run: pip install reportlab", status=500)

    # ── filters ─────────────────────────────────────────────────────────────
    date_from_str = request.GET.get("date_from", "")
    date_to_str   = request.GET.get("date_to",   "")
    product_ids   = request.GET.getlist("product_ids")
    store_id      = request.GET.get("store_id",  "")

    date_from = _parse_date(date_from_str)
    date_to   = _parse_date(date_to_str)

    today = date.today()
    if date_from and date_to:
        pass
    else:
        date_from = today.replace(day=1)
        date_to   = today
        date_from_str = date_from.strftime("%Y-%m-%d")
        date_to_str   = date_to.strftime("%Y-%m-%d")

    products_qs = data_filter_user_wise(request, ProductMaster, status="Active").order_by("item_name")

    store_obj = None
    if store_id:
        try:
            store_obj = data_filter_user_wise(request, CompanyUnits, id=store_id).first()
        except CompanyUnits.DoesNotExist:
            pass

    if product_ids:
        products_qs = products_qs.filter(pk__in=product_ids)

    try:
        company = data_filter_user_wise(request, Company).last()
    except Exception:
        company = None

    # ── number formatter ────────────────────────────────────────────────────
    def fmt(v):
        """Return comma-separated number with 2 decimals, or '' if falsy."""
        if v in (None, "", 0, Decimal("0")):
            return ""
        try:
            return f"{Decimal(str(v)):,.2f}"
        except Exception:
            return str(v)

    def fmt0(v):
        """Always format (even zero) — used for totals."""
        try:
            return f"{Decimal(str(v)):,.2f}"
        except Exception:
            return str(v)

    # ── document ─────────────────────────────────────────────────────────────
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=1.2*cm, leftMargin=1.2*cm,
        topMargin=1.5*cm, bottomMargin=1.5*cm,
    )

    styles = getSampleStyleSheet()
    NAVY   = colors.HexColor(company.Color)
    BLUE   = colors.HexColor("#000000")
    LTBLUE = colors.HexColor("#E8F4FD")
    GREEN  = colors.HexColor("#D4EDDA")
    GRAY   = colors.HexColor("#666666")
    Text_color = colors.HexColor(company.Text_Color)

    style_company = ParagraphStyle("company", fontName="Helvetica-Bold",
                                   fontSize=16, textColor=NAVY, alignment=TA_CENTER)
    style_title   = ParagraphStyle("title",   fontName="Helvetica-Bold",
                                   fontSize=12, textColor=NAVY, alignment=TA_CENTER)
    style_filter  = ParagraphStyle("filter",  fontName="Helvetica",
                                   fontSize=8, textColor=GRAY, alignment=TA_CENTER)

    story = []

    if company:
        story.append(Paragraph(company.Company_Name, style_company))
        story.append(Spacer(1, 0.2*cm))

    story.append(Paragraph("STOCK LEDGER REPORT", style_title))
    story.append(Spacer(1, 0.15*cm))

    filter_parts = []
    if date_from_str: filter_parts.append(f"From: {date_from_str}")
    if date_to_str:   filter_parts.append(f"To: {date_to_str}")
    if store_obj:     filter_parts.append(f"Store: {store_obj.unit_name}")
    filter_parts.append(f"Generated: {date.today().strftime('%d-%b-%Y')}")
    story.append(Paragraph("   |   ".join(filter_parts), style_filter))
    story.append(Spacer(1, 0.4*cm))

    COL_HEADERS  = ["Type", "Date", "Invoice/Ref", "Store",
                    "Product", "Description", "In", "Out", "Balance"]
    COL_WIDTHS_P = [2.4*cm, 2.4*cm, 3.5*cm, 3.2*cm,
                    4.5*cm, 5.5*cm, 2.2*cm, 2.2*cm, 2.6*cm]

    grand_in = grand_out = grand_opening = Decimal("0")

    for product in products_qs:
        opening, rows, totals = _build_product_ledger(
            request, product, date_from, date_to, store_obj
        )
        if not rows and opening == 0:
            continue

        closing = opening + totals["stock_in"] - totals["stock_out"]

        table_data = [COL_HEADERS]

        # opening balance
        table_data.append([
            Paragraph("<b>Opening Balance (b/f)</b>",
                      ParagraphStyle("", fontName="Helvetica-Bold", fontSize=7.5)),
            "", "", "", "", "", "", "", fmt0(opening)
        ])

        for r in rows:
            table_data.append([
                r["type"],
                r["date"].strftime("%d-%b-%Y") if r["date"] else "",
                r["ref_no"],
                r["store"],
                product.item_name,
                r["description"][:45],
                fmt(r["stock_in"]),
                fmt(r["stock_out"]),
                fmt0(r["balance"]),
            ])

        # product total
        table_data.append([
            Paragraph(f"<b>Total — {product.item_name}</b>",
                      ParagraphStyle("", fontName="Helvetica-Bold", fontSize=7.5)),
            "", "", "", "", "",
            fmt0(totals["stock_in"]),
            fmt0(totals["stock_out"]),
            fmt0(closing),
        ])

        t = Table(table_data, colWidths=COL_WIDTHS_P, repeatRows=1)

        n = len(table_data)
        ts = TableStyle([
            ("BACKGROUND",  (0, 0), (-1,  0), NAVY),
            ("TEXTCOLOR",   (0, 0), (-1,  0), Text_color),
            ("FONTNAME",    (0, 0), (-1,  0), "Helvetica-Bold"),
            ("FONTSIZE",    (0, 0), (-1, -1), 7.5),
            ("ALIGN",       (6, 0), (-1, -1), "RIGHT"),
            ("ALIGN",       (0, 0), (5,  -1), "LEFT"),
            ("ROWBACKGROUNDS", (0, 1), (-1, n-2), [colors.white, colors.HexColor("#F5F8FC")]),
            ("BACKGROUND",  (0, 1), (-1,  1), LTBLUE),
            ("SPAN",        (0, 1), (5,   1)),
            ("BACKGROUND",  (0, n-1), (-1, n-1), GREEN),
            ("FONTNAME",    (0, n-1), (-1, n-1), "Helvetica-Bold"),
            ("SPAN",        (0, n-1), (5,  n-1)),
            ("GRID",        (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
            ("VALIGN",      (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING",  (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING",(0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ])
        t.setStyle(ts)

        prod_title = Paragraph(
            f"<b>{product.Code} | {product.item_name}</b>",
            ParagraphStyle("pt", fontName="Helvetica-Bold", fontSize=9,
                           textColor=colors.white, backColor=BLUE,
                           leftIndent=4, spaceAfter=0)
        )
        story.append(prod_title)
        story.append(t)
        story.append(Spacer(1, 0.4*cm))

        grand_in      += totals["stock_in"]
        grand_out     += totals["stock_out"]
        grand_opening += opening

    grand_closing = grand_opening + grand_in - grand_out

    # ── grand total table ────────────────────────────────────────────────────
    gt_data = [
        [
            f"GRAND TOTAL    Opening: {fmt0(grand_opening)}",
            "", "", "", "", "",
            fmt0(grand_in),
            fmt0(grand_out),
            fmt0(grand_closing),
        ]
    ]
    gt = Table(gt_data, colWidths=COL_WIDTHS_P)
    gt.setStyle(TableStyle([
        ("BACKGROUND",  (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR",   (0, 0), (-1, 0), Text_color),
        ("FONTNAME",    (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",    (0, 0), (-1, 0), 9),
        ("SPAN",        (0, 0), (5,  0)),
        ("ALIGN",       (6, 0), (-1, 0), "RIGHT"),
        ("ALIGN",       (0, 0), (5,  0), "LEFT"),
        ("GRID",        (0, 0), (-1, 0), 0.4, colors.white),
        ("TOPPADDING",  (0, 0), (-1, 0), 5),
        ("BOTTOMPADDING",(0,0), (-1, 0), 5),
        ("LEFTPADDING", (0, 0), (-1, 0), 6),
    ]))
    story.append(gt)

    doc.build(story)
    buffer.seek(0)

    response = HttpResponse(buffer, content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="Stock_Ledger_Report.pdf"'
    return response


# ── Optional export libs ────────────────────────────────────────────────────
try:
    import openpyxl
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

try:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        SimpleDocTemplate, Table, TableStyle, Paragraph,
        Spacer, HRFlowable,
    )
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False


# ════════════════════════════════════════════════════════════════════════════
# HELPERS
# ════════════════════════════════════════════════════════════════════════════

def _get_company(request):
    """Return Company linked to the logged-in user's branch, or first company."""
    try:
        emp = Employee.objects.select_related('branche__Branch_Company').get(user=request.user)
        return emp.branche.Branch_Company if emp.branche else None
    except Exception:
        return data_filter_user_wise(request, Company).last()


def _build_queryset(request, filters: dict):
    """
    Apply data_filter_user_wise then additional filters.
    Returns an optimised queryset with select_related.
    """
    qs = data_filter_user_wise(request, DepartmentStockLadger)
    qs = qs.select_related('department', 'Store', 'item', 'branche')

    if filters.get('department'):
        qs = qs.filter(department_id=filters['department'])
    if filters.get('store'):
        qs = qs.filter(Store_id=filters['store'])
    if filters.get('product'):
        qs = qs.filter(item_id=filters['product'])
    if filters.get('date_from'):
        qs = qs.filter(date__gte=filters['date_from'])
    if filters.get('date_to'):
        qs = qs.filter(date__lte=filters['date_to'])

    return qs.order_by('date', 'id')


def _parse_filters(request):
    def _date(val):
        try:
            return datetime.strptime(val, '%Y-%m-%d').date()
        except (ValueError, TypeError):
            return None

    def _clean(val):
        """Convert 'None', 'null', '', None → None; else strip."""
        if val is None:
            return None
        val = str(val).strip()
        if val in ('', 'None', 'null', 'undefined'):
            return None
        return val

    return {
        'department': _clean(request.GET.get('department')),
        'store':      _clean(request.GET.get('store')),
        'product':    _clean(request.GET.get('product')),
        'date_from':  _date(request.GET.get('date_from')),
        'date_to':    _date(request.GET.get('date_to')),
        'party':      _clean(request.GET.get('party')),
        'status':     _clean(request.GET.get('status')),
        'code':       _clean(request.GET.get('code')),
    }

def _parse_report_filters(request):
    """Parse GET params for Purchase/Sale reports."""
    def _date(val):
        try:
            return datetime.strptime(val, '%Y-%m-%d').date()
        except (ValueError, TypeError):
            return None

    return {
        'date_from':  _date(request.GET.get('date_from')),
        'date_to':    _date(request.GET.get('date_to')),
        'party':      request.GET.get('party')  or None,
        'status':     request.GET.get('status') or None,
        'code':       request.GET.get('code')   or None,
    }

def _totals(qs):
    agg = qs.aggregate(
        total_in=Sum('Stock_In'),
        total_out=Sum('Stock_Out'),
    )
    return {
        'total_in':  agg['total_in']  or 0,
        'total_out': agg['total_out'] or 0,
    }


def _filter_dropdowns(request):
    """Dropdown data scoped with data_filter_user_wise."""
    departments = data_filter_user_wise(request, Department).order_by('department_name')
    stores      = data_filter_user_wise(request, CompanyUnits).order_by('unit_name')
    products    = data_filter_user_wise(request, ProductMaster).order_by('item_name')
    return departments, stores, products



def _apply_common_filters(qs, f, code_field, date_field, party_field):
    if f['code']:
        qs = qs.filter(**{f'{code_field}__icontains': f['code']})
    if f['date_from']:
        qs = qs.filter(**{f'{date_field}__gte': f['date_from']})
    if f['date_to']:
        qs = qs.filter(**{f'{date_field}__lte': f['date_to']})
    if f['party']:
        qs = qs.filter(**{f'{party_field}__id': f['party']})
    if f['status']:
        qs = qs.filter(Status=f['status'])
    return qs


def _party_list(request, account_type):
    from .models import OpenAccount
    return data_filter_user_wise(request, OpenAccount, Account_type=account_type, Status="Active")

from .report_utils import export_report
def _render_report(request, *, model, party_account_type,
                   code_field, date_field, party_field, amount_field,
                   report_title, template, filename_prefix):
    f = _parse_report_filters(request)
    qs = data_filter_user_wise(request, model)
    qs = _apply_common_filters(qs, f, code_field, date_field, party_field)
    qs = qs.select_related(party_field).order_by(f'-{date_field}', '-id')

    # summary
    agg = qs.aggregate(total=Coalesce(Sum(amount_field), Decimal(0)), cnt=Count('id'))
    summary = {
        'total_records': agg['cnt'] or 0,
        'total_amount' : agg['total'] or Decimal(0),
    }

    # export
    export_kind = request.GET.get('export')
    if export_kind in ('excel', 'pdf'):
        company = get_company(request)
        rows = []
        headers = ['#', 'Code', 'Date', 'Party', 'Amount', 'Status']
        for idx, o in enumerate(qs, 1):
            rows.append([
                idx,
                getattr(o, code_field, ''),
                getattr(o, date_field).strftime('%d-%b-%Y') if getattr(o, date_field) else '',
                getattr(getattr(o, party_field), 'Account_Name', '') if getattr(o, party_field, None) else '',
                float(getattr(o, amount_field, 0) or 0),
                getattr(o, 'Status', ''),
            ])
        sum_list = [
            ('Total Records', len(rows)),
            ('Total Amount',  f'Rs. {numberformet(summary["total_amount"])}'),
        ]
        return export_report(
            request, kind=export_kind, rows=rows, headers=headers,
            title=report_title, company=company,
            date_from=f['date_from'], date_to=f['date_to'],
            summary=sum_list,
            col_widths=[5, 20, 14, 28, 16, 12],
            filename_prefix=filename_prefix,
        )

    return render(request, template, {
        'qs'           : qs,
        'summary'      : summary,
        'date_from': f['date_from'].strftime('%Y-%m-%d') if f['date_from'] else '',
        'date_to':   f['date_to'].strftime('%Y-%m-%d')   if f['date_to']   else '',
        'selected_party': f['party'],
        'selected_status': f['status'],
        'selected_code': f['code'],
        'parties'      : _party_list(request, party_account_type),
        'report_title' : report_title,
        'currency'     : getattr(get_company(request), 'currency_type', 'Rs.') or 'Rs.',
    })


# ══════════════════════════════════════════════════════════════
# 1. PURCHASE REQUEST REPORT  (qty-based, no amount)
# ══════════════════════════════════════════════════════════════
@login_required
def purchase_request_report(request):
    from .models import PurchaseRequest

    f = _parse_filters(request)

    qs = data_filter_user_wise(request, PurchaseRequest)

    # ── Filters ─────────────────────────────────────────────
    if f.get('code'):
        qs = qs.filter(request_id__icontains=f['code'])
    if f.get('date_from'):
        qs = qs.filter(date__gte=f['date_from'])
    if f.get('date_to'):
        qs = qs.filter(date__lte=f['date_to'])
    if f.get('party'):
        qs = qs.filter(requested_supplier__id=f['party'])
    if f.get('status'):
        qs = qs.filter(status=f['status'])

    qs = qs.select_related('requested_supplier', 'department').order_by('-date', '-id')

    # ── Total Qty per row ───────────────────────────────────
    qs = qs.annotate(
        total_qty=Coalesce(
            Sum('items__qty', output_field=DecimalField(max_digits=20, decimal_places=3)),
            Decimal('0.000'),
        )
    )

    # ── Summary ─────────────────────────────────────────────
    agg = qs.aggregate(
        total_qty_sum=Coalesce(
            Sum('items__qty', output_field=DecimalField(max_digits=20, decimal_places=3)),
            Decimal('0.000'),
        ),
        cnt=Count('id'),
    )
    summary = {
        'total_records': agg['cnt'] or 0,
        'total_qty'    : agg['total_qty_sum'] or Decimal(0),
    }

    # ── Export ──────────────────────────────────────────────
    export_kind = request.GET.get('export')
    if export_kind in ('excel', 'pdf'):
        company = get_company(request)
        rows    = []
        headers = ['#', 'Request ID', 'Date', 'Supplier', 'Department', 'Total Qty', 'Status']
        for idx, o in enumerate(qs, 1):
            rows.append([
                idx,
                o.request_id,
                o.date.strftime('%d-%b-%Y') if o.date else '',
                o.requested_supplier.Account_Name if o.requested_supplier else '',
                o.department.department_name if o.department else '',
                float(o.total_qty or 0),
                o.status,
            ])
        return export_report(
            request, kind=export_kind, rows=rows, headers=headers,
            title='Purchase Request Report', company=company,
            date_from=f['date_from'].strftime('%Y-%m-%d') if f['date_from'] else '',
            date_to=f['date_to'].strftime('%Y-%m-%d') if f['date_to'] else '',
            summary=[
                ('Total Requests', len(rows)),
                ('Total Qty',      f'{summary["total_qty"]:.3f}'),
            ],
            col_widths=[5, 20, 14, 28, 22, 14, 12],
            filename_prefix='PurchaseRequest',
        )

    return render(request, 'admin/reports/purchase_request_report.html', {
        'qs'             : qs,
        'summary'        : summary,
        'date_from'      : f['date_from'].strftime('%Y-%m-%d') if f['date_from'] else '',
        'date_to'        : f['date_to'].strftime('%Y-%m-%d')   if f['date_to']   else '',
        'selected_party' : f.get('party'),
        'selected_status': f.get('status'),
        'selected_code'  : f.get('code'),
        'parties'        : _party_list(request, 'Vendor'),
        'report_title'   : 'Purchase Request Report',
        'currency'       : getattr(get_company(request), 'currency_type', 'Rs.') or 'Rs.',
    })




# ══════════════════════════════════════════════════════════════
# 2. PURCHASE ORDER REPORT
# ══════════════════════════════════════════════════════════════
@login_required
def purchase_order_report(request):
    from .models import PurchaseOrder

    f = _parse_report_filters(request)

    qs = data_filter_user_wise(request, PurchaseOrder)

    if f.get('code'):
        qs = qs.filter(po_no__icontains=f['code'])
    if f.get('date_from'):
        qs = qs.filter(date__gte=f['date_from'])
    if f.get('date_to'):
        qs = qs.filter(date__lte=f['date_to'])
    if f.get('party'):
        qs = qs.filter(party_account__id=f['party'])
    if f.get('status'):
        qs = qs.filter(status=f['status'])

    qs = qs.select_related('party_account').order_by('-date', '-id')

    # ✅ Correct approach: aggregate PEHLE, annotate BAAD me
    # (ya aggregate separately karein taake join duplicate na ho)
    
    # Summary (on base qs WITHOUT annotate)
    summary_agg = qs.aggregate(
        total_sum=Coalesce(
            Sum('items__net_amount', output_field=DecimalField(max_digits=20, decimal_places=2)),
            Decimal('0.00'),
        ),
        cnt=Count('id', distinct=True),
    )
    total_amount = summary_agg['total_sum'] or Decimal(0)
    total_records = summary_agg['cnt'] or 0

    # Row-level annotate
    qs = qs.annotate(
        total_amount=Coalesce(
            Sum('items__net_amount', output_field=DecimalField(max_digits=20, decimal_places=2)),
            Decimal('0.00'),
        ),
        total_items=Count('items', distinct=True),
    )

    summary = {
        'total_records': total_records,
        'total_amount' : total_amount,
    }

    # Export
    export_kind = request.GET.get('export')
    if export_kind in ('excel', 'pdf'):
        company = get_company(request)
        rows, headers = [], ['#', 'PO No', 'Date', 'Supplier', 'Items', 'Status', 'Amount']
        for idx, o in enumerate(qs, 1):
            rows.append([
                idx,
                o.po_no,
                o.date.strftime('%d-%b-%Y') if o.date else '',
                o.party_account.Account_Name if o.party_account else '',
                o.total_items or 0,
                o.status,
                float(o.total_amount or 0),          # ✅ amount LAST column
            ])
        return export_report(
            request, kind=export_kind, rows=rows, headers=headers,
            title='Purchase Order Report', company=company,
            date_from=f['date_from'].strftime('%Y-%m-%d') if f['date_from'] else '',
            date_to=f['date_to'].strftime('%Y-%m-%d') if f['date_to'] else '',
            summary=[
                ('Total Orders', len(rows)),
                ('Total Amount', f'Rs. {numberformet(total_amount)}'),
            ],
            col_widths=[5, 22, 14, 28, 10, 12, 18],
            filename_prefix='PurchaseOrder',
            grand_total=total_amount,                # ✅ explicit grand total
        )

    return render(request, 'admin/reports/purchase_order_report.html', {
        'qs'             : qs,
        'summary'        : summary,
        'date_from'      : f['date_from'].strftime('%Y-%m-%d') if f['date_from'] else '',
        'date_to'        : f['date_to'].strftime('%Y-%m-%d')   if f['date_to']   else '',
        'selected_party' : f.get('party'),
        'selected_status': f.get('status'),
        'selected_code'  : f.get('code'),
        'parties'        : _party_list(request, 'Vendor'),
        'report_title'   : 'Purchase Order Report',
        'currency'       : getattr(get_company(request), 'currency_type', 'Rs.') or 'Rs.',
    })

# ══════════════════════════════════════════════════════════════
# 3. PURCHASE CHALLAN REPORT  (ExternalChallan)
# ══════════════════════════════════════════════════════════════
@login_required
def purchase_challan_report(request):
    from .models import ExternalChallan

    f = _parse_report_filters(request)
    challan_type = request.GET.get('challan_type') or ''

    qs = data_filter_user_wise(request, ExternalChallan)

    # ── Filters ─────────────────────────────────────────────
    if f.get('code'):
        qs = qs.filter(challan_id__icontains=f['code'])
    if f.get('date_from'):
        qs = qs.filter(date__gte=f['date_from'])
    if f.get('date_to'):
        qs = qs.filter(date__lte=f['date_to'])
    if f.get('party'):
        qs = qs.filter(party_account__id=f['party'])      # ✅ party_account
    if challan_type:
        qs = qs.filter(type=challan_type)                  # ← field name confirm karein

    qs = qs.select_related('party_account').order_by('-date', '-id')   # ✅ party_account

    # ── Annotate per row ────────────────────────────────────
    qs = qs.annotate(
        total_qty=Coalesce(
            Sum('items__qty', output_field=DecimalField(max_digits=20, decimal_places=3)),
            Decimal('0.000'),
        ),
        total_items=Count('items', distinct=True),
        stores=Count('items__store', distinct=True),
    )

    # ── Summary (base qs) ──────────────────────────────────
    summary_agg = qs.aggregate(
        total_qty_sum=Coalesce(
            Sum('items__qty', output_field=DecimalField(max_digits=20, decimal_places=3)),
            Decimal('0.000'),
        ),
        cnt=Count('id', distinct=True),
    )
    total_qty = summary_agg['total_qty_sum'] or Decimal(0)
    total_records = summary_agg['cnt'] or 0

    summary = {
        'total_records': total_records,
        'total_qty'    : total_qty,
    }

    # ── Export ─────────────────────────────────────────────
    export_kind = request.GET.get('export')
    if export_kind in ('excel', 'pdf'):
        company = get_company(request)
        rows, headers = [], ['#', 'Challan #', 'Date', 'Vendor', 'Type', 'Stores', 'Items', 'Total Qty']
        for idx, o in enumerate(qs, 1):
            rows.append([
                idx,
                o.challan_id,
                o.date.strftime('%d-%b-%Y') if o.date else '',
                o.party_account.Account_Name if o.party_account else '',
                getattr(o, 'type', '') or '',
                o.stores or 0,
                o.total_items or 0,
                float(o.total_qty or 0),
            ])
        return export_report(
            request, kind=export_kind, rows=rows, headers=headers,
            title='Purchase Challan Report', company=company,
            date_from=f['date_from'].strftime('%Y-%m-%d') if f['date_from'] else '',
            date_to=f['date_to'].strftime('%Y-%m-%d') if f['date_to'] else '',
            summary=[
                ('Total Challans', len(rows)),
                ('Total Qty',      f'{float(total_qty):.3f}'),
            ],
            col_widths=[5, 20, 14, 28, 16, 10, 10, 14],
            filename_prefix='PurchaseChallan',
            grand_total=total_qty,
        )

    return render(request, 'admin/reports/purchase_challan_report.html', {
        'qs'             : qs,
        'summary'        : summary,
        'date_from'      : f['date_from'].strftime('%Y-%m-%d') if f['date_from'] else '',
        'date_to'        : f['date_to'].strftime('%Y-%m-%d')   if f['date_to']   else '',
        'selected_party' : f.get('party'),
        'selected_code'  : f.get('code'),
        'selected_type'  : challan_type,
        'parties'        : _party_list(request, 'Vendor'),
        'report_title'   : 'Purchase Challan Report',
        'currency'       : getattr(get_company(request), 'currency_type', 'Rs.') or 'Rs.',
    })


# ══════════════════════════════════════════════════════════════
# 6. SALE ORDER REPORT
# ══════════════════════════════════════════════════════════════
@login_required
def sale_order_report(request):
    from .models import SaleOrder

    f = _parse_report_filters(request)

    qs = data_filter_user_wise(request, SaleOrder)

    # ── Filters ─────────────────────────────────────────────
    if f.get('code'):
        qs = qs.filter(so_no__icontains=f['code'])
    if f.get('date_from'):
        qs = qs.filter(date__gte=f['date_from'])
    if f.get('date_to'):
        qs = qs.filter(date__lte=f['date_to'])
    if f.get('party'):
        qs = qs.filter(customer__id=f['party'])          # ✅ customer
    if f.get('status'):
        qs = qs.filter(status=f['status'])

    qs = qs.select_related('customer').order_by('-date', '-id')   # ✅ customer

    # ── Summary (base qs) ──────────────────────────────────
    summary_agg = qs.aggregate(
        total_sum=Coalesce(
            Sum('items__net_amount', output_field=DecimalField(max_digits=20, decimal_places=2)),
            Decimal('0.00'),
        ),
        total_qty_sum=Coalesce(
            Sum('items__qty', output_field=DecimalField(max_digits=20, decimal_places=3)),
            Decimal('0.000'),
        ),
        total_gross=Coalesce(
            Sum('items__gross_amount', output_field=DecimalField(max_digits=20, decimal_places=2)),
            Decimal('0.00'),
        ),
        total_discount=Coalesce(
            Sum('items__discount_amount', output_field=DecimalField(max_digits=20, decimal_places=2)),
            Decimal('0.00'),
        ),
        total_tax=Coalesce(
            Sum('items__sales_tax_amount', output_field=DecimalField(max_digits=20, decimal_places=2)),
            Decimal('0.00'),
        ),
        cnt=Count('id', distinct=True),
    )
    summary = {
        'total_records' : summary_agg['cnt'] or 0,
        'total_amount'  : summary_agg['total_sum'] or Decimal(0),
        'total_qty'     : summary_agg['total_qty_sum'] or Decimal(0),
        'total_gross'   : summary_agg['total_gross'] or Decimal(0),
        'total_discount': summary_agg['total_discount'] or Decimal(0),
        'total_tax'     : summary_agg['total_tax'] or Decimal(0),
    }

    # ── Per row annotate ───────────────────────────────────
    qs = qs.annotate(
        total_amount=Coalesce(
            Sum('items__net_amount', output_field=DecimalField(max_digits=20, decimal_places=2)),
            Decimal('0.00'),
        ),
        total_items=Count('items', distinct=True),
        total_qty=Coalesce(
            Sum('items__qty', output_field=DecimalField(max_digits=20, decimal_places=3)),
            Decimal('0.000'),
        ),
    )

    # ── Export ─────────────────────────────────────────────
    export_kind = request.GET.get('export')
    if export_kind in ('excel', 'pdf'):
        company = get_company(request)
        rows, headers = [], [
            '#', 'SO No', 'Date', 'Customer', 'Items', 'Total Qty', 'Net Amount', 'Status'
        ]
        for idx, o in enumerate(qs, 1):
            rows.append([
                idx,
                o.so_no,
                o.date.strftime('%d-%b-%Y') if o.date else '',
                o.customer.Account_Name if o.customer else '',
                o.total_items or 0,
                float(o.total_qty or 0),
                float(o.total_amount or 0),
                o.status,
            ])
        return export_report(
            request, kind=export_kind, rows=rows, headers=headers,
            title='Sale Order Report', company=company,
            date_from=f['date_from'].strftime('%Y-%m-%d') if f['date_from'] else '',
            date_to=f['date_to'].strftime('%Y-%m-%d') if f['date_to'] else '',
            summary=[
                ('Total Orders',  len(rows)),
                ('Total Qty',     f'{float(summary["total_qty"]):.3f}'),
                ('Total Amount',  f'Rs. {numberformet(summary["total_amount"])}'),
            ],
            col_widths=[5, 22, 14, 28, 10, 14, 18, 12],
            filename_prefix='SaleOrder',
            grand_total=summary['total_amount'],
        )

    return render(request, 'admin/reports/sale_order_report.html', {
        'qs'             : qs,
        'summary'        : summary,
        'date_from'      : f['date_from'].strftime('%Y-%m-%d') if f['date_from'] else '',
        'date_to'        : f['date_to'].strftime('%Y-%m-%d')   if f['date_to']   else '',
        'selected_party' : f.get('party'),
        'selected_status': f.get('status'),
        'selected_code'  : f.get('code'),
        'parties'        : _party_list(request, 'Customer'),
        'report_title'   : 'Sale Order Report',
        'currency'       : getattr(get_company(request), 'currency_type', 'Rs.') or 'Rs.',
    })

# ══════════════════════════════════════════════════════════════
# 7. SALE CHALLAN REPORT
# ══════════════════════════════════════════════════════════════
@login_required
def sale_challan_report(request):
    from .models import SaleChallan

    f = _parse_report_filters(request)
    challan_type1 = request.GET.get('type1') or ''
    challan_type2 = request.GET.get('type2') or ''

    qs = data_filter_user_wise(request, SaleChallan)

    # ── Filters ─────────────────────────────────────────────
    if f.get('code'):
        qs = qs.filter(challan_id__icontains=f['code'])
    if f.get('date_from'):
        qs = qs.filter(date__gte=f['date_from'])
    if f.get('date_to'):
        qs = qs.filter(date__lte=f['date_to'])
    if f.get('party'):
        qs = qs.filter(customer__id=f['party'])
    if challan_type1:
        qs = qs.filter(type1=challan_type1)
    if challan_type2:
        qs = qs.filter(type2=challan_type2)

    qs = qs.select_related('customer', 'store', 'sale_order').order_by('-date', '-id')

    # ── Summary (header fields — no join needed) ───────────
    agg = qs.aggregate(
        total_gross=Coalesce(
            Sum('gross_total', output_field=DecimalField(max_digits=20, decimal_places=2)),
            Decimal('0.00'),
        ),
        total_discount=Coalesce(
            Sum('discount_total', output_field=DecimalField(max_digits=20, decimal_places=2)),
            Decimal('0.00'),
        ),
        total_tax=Coalesce(
            Sum('tax_total', output_field=DecimalField(max_digits=20, decimal_places=2)),
            Decimal('0.00'),
        ),
        total_net=Coalesce(
            Sum('net_total', output_field=DecimalField(max_digits=20, decimal_places=2)),
            Decimal('0.00'),
        ),
        total_qty=Coalesce(
            Sum('items__qty', output_field=DecimalField(max_digits=20, decimal_places=3)),
            Decimal('0.000'),
        ),
        cnt=Count('id', distinct=True),
    )
    summary = {
        'total_records' : agg['cnt'] or 0,
        'total_amount'  : agg['total_net'] or Decimal(0),
        'total_gross'   : agg['total_gross'] or Decimal(0),
        'total_discount': agg['total_discount'] or Decimal(0),
        'total_tax'     : agg['total_tax'] or Decimal(0),
        'total_qty'     : agg['total_qty'] or Decimal(0),
    }

    # ── Per row item count ─────────────────────────────────
    qs = qs.annotate(
        total_items=Count('items', distinct=True),
    )

    # ── Export ─────────────────────────────────────────────
    export_kind = request.GET.get('export')
    if export_kind in ('excel', 'pdf'):
        company = get_company(request)
        rows, headers = [], [
            '#', 'Challan #', 'Date', 'Customer', 'Store', 'Type 1', 'Type 2',
            'Items', 'Gross', 'Discount', 'Tax', 'Net Amount'
        ]
        for idx, o in enumerate(qs, 1):
            rows.append([
                idx,
                o.challan_id,
                o.date.strftime('%d-%b-%Y') if o.date else '',
                o.customer.Account_Name if o.customer else '',
                o.store.unit_name if o.store else '',
                o.type1 or '',
                o.type2 or '',
                o.total_items or 0,
                float(o.gross_total or 0),
                float(o.discount_total or 0),
                float(o.tax_total or 0),
                float(o.net_total or 0),
            ])
        return export_report(
            request, kind=export_kind, rows=rows, headers=headers,
            title='Sale Challan Report', company=company,
            date_from=f['date_from'].strftime('%Y-%m-%d') if f['date_from'] else '',
            date_to=f['date_to'].strftime('%Y-%m-%d') if f['date_to'] else '',
            summary=[
                ('Total Challans', len(rows)),
                ('Total Qty',      f'{float(summary["total_qty"]):.3f}'),
                ('Gross Total',    f'Rs. {numberformet(summary["total_gross"])}'),
                ('Discount Total', f'Rs. {numberformet(summary["total_discount"])}'),
                ('Tax Total',      f'Rs. {numberformet(summary["total_tax"])}'),
                ('Net Amount',     f'Rs. {numberformet(summary["total_amount"])}'),
            ],
            col_widths=[5, 20, 14, 28, 20, 18, 12, 10, 16, 16, 16, 18],
            filename_prefix='SaleChallan',
            grand_total=summary['total_amount'],
        )

    return render(request, 'admin/reports/sale_challan_report.html', {
        'qs'             : qs,
        'summary'        : summary,
        'date_from'      : f['date_from'].strftime('%Y-%m-%d') if f['date_from'] else '',
        'date_to'        : f['date_to'].strftime('%Y-%m-%d')   if f['date_to']   else '',
        'selected_party' : f.get('party'),
        'selected_code'  : f.get('code'),
        'selected_type1' : challan_type1,
        'selected_type2' : challan_type2,
        'parties'        : _party_list(request, 'Customer'),
        'report_title'   : 'Sale Challan Report',
        'currency'       : getattr(get_company(request), 'currency_type', 'Rs.') or 'Rs.',
    })

# ════════════════════════════════════════════════════════════════════════════
# MAIN REPORT VIEW
# ════════════════════════════════════════════════════════════════════════════

@login_required
def department_stock_ledger_report(request):
    filters      = _parse_filters(request)
    qs           = _build_queryset(request, filters)
    totals       = _totals(qs)           # totals over ALL records (not just page)
    company      = _get_company(request)

    departments, stores, products = _filter_dropdowns(request)

    # ── Pagination (100 per page) ────────────────────────────────────────
    paginator   = Paginator(qs, 100)
    page_number = request.GET.get('page', 1)
    page_obj    = paginator.get_page(page_number)

    context = {
        'page_obj':    page_obj,
        'filters':     filters,
        'totals':      totals,
        'company':     company,
        'departments': departments,
        'stores':      stores,
        'products':    products,
        'total_records': qs.count(),
        'today':       date.today(),
    }
    return render(request, 'admin/department_stock_ledger.html', context)


# ════════════════════════════════════════════════════════════════════════════
# EXCEL EXPORT
# ════════════════════════════════════════════════════════════════════════════

@login_required
def department_stock_ledger_export_excel(request):
    if not OPENPYXL_AVAILABLE:
        return HttpResponse("openpyxl not installed.", status=500)

    filters = _parse_filters(request)
    qs      = _build_queryset(request, filters)
    totals  = _totals(qs)
    company = _get_company(request)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Dept Stock Ledger"

    web_color = company.Color.replace('#' , '').upper()
    web_text = company.Text_Color.replace('#' , '').upper()
    # ── Styles ───────────────────────────────────────────────────────────
    header_fill   = PatternFill("solid", fgColor=f"{web_color}")
    sub_fill      = PatternFill("solid", fgColor=f"{web_color}")
    filter_fill   = PatternFill("solid", fgColor="D6E4F0")
    total_fill    = PatternFill("solid", fgColor="E2EFDA")
    white_font    = Font(color=f"{web_text}", bold=True, size=11)
    bold_font     = Font(bold=True, size=10)
    normal_font   = Font(size=10)
    center        = Alignment(horizontal='center', vertical='center', wrap_text=True)
    left          = Alignment(horizontal='left',   vertical='center', wrap_text=True)
    thin          = Side(style='thin', color='BFBFBF')
    thin_border   = Border(left=thin, right=thin, top=thin, bottom=thin)

    COLS = ['A','B','C','D','E','F','G']
    col_widths = [6, 22, 22, 30, 28, 14, 14]

    for i, w in enumerate(col_widths):
        ws.column_dimensions[COLS[i]].width = w

    row = 1

    # ── Company header ───────────────────────────────────────────────────
    ws.merge_cells(f'A{row}:G{row}')
    c = ws[f'A{row}']
    c.value       = company.Company_Name if company else "Company"
    c.font        = Font(color=f"{web_text}", bold=True, size=14)
    c.fill        = header_fill
    c.alignment   = center
    ws.row_dimensions[row].height = 28
    row += 1

    ws.merge_cells(f'A{row}:G{row}')
    c = ws[f'A{row}']
    addr_parts = []
    if company:
        if company.address:    addr_parts.append(company.address)
        if company.contact_phone: addr_parts.append(f"Tel: {company.contact_phone}")
        if company.email:      addr_parts.append(company.email)
    c.value     = "  |  ".join(addr_parts)
    c.font      = Font(color=f"{web_text}", size=9)
    c.fill      = header_fill
    c.alignment = center
    row += 1

    # ── Report title ─────────────────────────────────────────────────────
    ws.merge_cells(f'A{row}:G{row}')
    c = ws[f'A{row}']
    c.value     = "DEPARTMENT STOCK LEDGER REPORT"
    c.font      = Font(color=f"{web_text}", bold=True, size=12)
    c.fill      = sub_fill
    c.alignment = center
    ws.row_dimensions[row].height = 22
    row += 1

    # ── Filter info ──────────────────────────────────────────────────────
    filter_labels = {
        'Department': filters['department'],
        'Store':      filters['store'],
        'Product':    filters['product'],
        'Date From':  filters['date_from'],
        'Date To':    filters['date_to'],
    }
    filter_str_parts = []
    for k, v in filter_labels.items():
        if v:
            if k == 'Department':
                try:
                    v = Department.objects.get(pk=v).department_name
                except: pass
            elif k == 'Store':
                try:
                    v = CompanyUnits.objects.get(pk=v).unit_name
                except: pass
            elif k == 'Product':
                try:
                    v = ProductMaster.objects.get(pk=v).item_name
                except: pass
            filter_str_parts.append(f"{k}: {v}")

    ws.merge_cells(f'A{row}:G{row}')
    c = ws[f'A{row}']
    c.value     = "Filters: " + ("  |  ".join(filter_str_parts) if filter_str_parts else "None")
    c.font      = Font(size=9, italic=True)
    c.fill      = filter_fill
    c.alignment = left
    row += 1

    ws.merge_cells(f'A{row}:G{row}')
    c = ws[f'A{row}']
    c.value     = f"Generated: {datetime.now().strftime('%d-%b-%Y  %H:%M')}   |   Total Records: {qs.count()}"
    c.font      = Font(size=9, italic=True)
    c.fill      = filter_fill
    c.alignment = left
    row += 1

    # ── Column headers ───────────────────────────────────────────────────
    headers = ['#', 'Department', 'Store', 'Item', 'Description', 'Stock In', 'Stock Out']
    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col_idx, value=h)
        cell.font      = white_font
        cell.fill      = sub_fill
        cell.alignment = center
        cell.border    = thin_border
    ws.row_dimensions[row].height = 20
    row += 1

    # ── Data rows ────────────────────────────────────────────────────────
    for i, entry in enumerate(qs, 1):
        row_data = [
            i,
            entry.department.department_name if entry.department else '',
            entry.Store.unit_name            if entry.Store      else '',
            entry.item.item_name             if entry.item       else '',
            entry.description                or '',
            float(entry.Stock_In),
            float(entry.Stock_Out),
        ]
        fill = PatternFill("solid", fgColor="FFFFFF") if i % 2 == 0 else PatternFill("solid", fgColor="F5F9FF")
        for col_idx, val in enumerate(row_data, 1):
            cell = ws.cell(row=row, column=col_idx, value=val)
            cell.font      = normal_font
            cell.fill      = fill
            cell.alignment = center if col_idx in (1, 6, 7) else left
            cell.border    = thin_border
        row += 1

    # ── Footer totals ────────────────────────────────────────────────────
    for col_idx in range(1, 6):
        cell = ws.cell(row=row, column=col_idx, value="TOTAL" if col_idx == 4 else '')
        cell.font      = bold_font
        cell.fill      = total_fill
        cell.alignment = center
        cell.border    = thin_border

    cell_in = ws.cell(row=row, column=6, value=float(totals['total_in']))
    cell_in.font = Font(bold=True, size=10)
    cell_in.fill = total_fill
    cell_in.alignment = center
    cell_in.border = thin_border

    cell_out = ws.cell(row=row, column=7, value=float(totals['total_out']))
    cell_out.font = Font(bold=True, size=10)
    cell_out.fill = total_fill
    cell_out.alignment = center
    cell_out.border = thin_border

    # ── Stream ──────────────────────────────────────────────────────────
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="dept_stock_ledger.xlsx"'
    wb.save(response)
    return response


# ════════════════════════════════════════════════════════════════════════════
# PDF EXPORT
# ════════════════════════════════════════════════════════════════════════════

@login_required
def department_stock_ledger_export_pdf(request):
    if not REPORTLAB_AVAILABLE:
        return HttpResponse("reportlab not installed.", status=500)

    filters = _parse_filters(request)
    qs      = _build_queryset(request, filters)
    totals  = _totals(qs)
    company = _get_company(request)

    web_color = company.Color
    web_text = company.Text_Color

    buffer  = io.BytesIO()
    doc     = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=1.2*cm, leftMargin=1.2*cm,
        topMargin=1.2*cm, bottomMargin=1.2*cm,
    )

    styles   = getSampleStyleSheet()
    elements = []

    # ── Styles ───────────────────────────────────────────────────────────
    title_style = ParagraphStyle(
        'title', parent=styles['Normal'],
        fontSize=14, fontName='Helvetica-Bold',
        alignment=TA_CENTER, textColor=colors.HexColor(web_color),
        spaceAfter=2,
    )
    sub_style = ParagraphStyle(
        'sub', parent=styles['Normal'],
        fontSize=9, fontName='Helvetica',
        alignment=TA_CENTER, textColor=colors.HexColor('#555555'),
        spaceAfter=4,
    )
    report_title_style = ParagraphStyle(
        'rtitle', parent=styles['Normal'],
        fontSize=11, fontName='Helvetica-Bold',
        alignment=TA_CENTER, textColor=colors.HexColor(web_color),
        spaceAfter=4,
    )
    filter_style = ParagraphStyle(
        'filter', parent=styles['Normal'],
        fontSize=8, fontName='Helvetica-Oblique',
        alignment=TA_LEFT, textColor=colors.HexColor('#444444'),
        spaceAfter=2,
    )

    # ── Company header ───────────────────────────────────────────────────
    elements.append(Paragraph(company.Company_Name if company else "Company", title_style))
    addr_parts = []
    if company:
        if company.address:       addr_parts.append(company.address)
        if company.contact_phone: addr_parts.append(f"Tel: {company.contact_phone}")
        if company.email:         addr_parts.append(company.email)
    if addr_parts:
        elements.append(Paragraph("  |  ".join(addr_parts), sub_style))

    elements.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1F4E79')))
    elements.append(Spacer(1, 4))
    elements.append(Paragraph("DEPARTMENT STOCK LEDGER REPORT", report_title_style))
    elements.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#2E75B6')))
    elements.append(Spacer(1, 4))

    # ── Filter info ──────────────────────────────────────────────────────
    filter_parts = []
    if filters['department']:
        try:
            name = Department.objects.get(pk=filters['department']).department_name
            filter_parts.append(f"Department: {name}")
        except: pass
    if filters['store']:
        try:
            name = CompanyUnits.objects.get(pk=filters['store']).unit_name
            filter_parts.append(f"Store: {name}")
        except: pass
    if filters['product']:
        try:
            name = ProductMaster.objects.get(pk=filters['product']).item_name
            filter_parts.append(f"Product: {name}")
        except: pass
    if filters['date_from']:
        filter_parts.append(f"From: {filters['date_from']}")
    if filters['date_to']:
        filter_parts.append(f"To: {filters['date_to']}")

    elements.append(Paragraph(
        f"<b>Filters:</b> {'  |  '.join(filter_parts) if filter_parts else 'None'}",
        filter_style,
    ))
    elements.append(Paragraph(
        f"<b>Generated:</b> {datetime.now().strftime('%d-%b-%Y  %H:%M')}   "
        f"<b>Total Records:</b> {qs.count()}",
        filter_style,
    ))
    elements.append(Spacer(1, 6))

    # ── Table ────────────────────────────────────────────────────────────
    col_widths_pdf = [1*cm, 4.5*cm, 4.5*cm, 5.5*cm, 6*cm, 2.8*cm, 2.8*cm]

    table_data = [['#', 'Department', 'Store', 'Item', 'Description', 'Stock In', 'Stock Out']]

    for i, entry in enumerate(qs, 1):
        table_data.append([
            str(i),
            entry.department.department_name if entry.department else '',
            entry.Store.unit_name            if entry.Store      else '',
            entry.item.item_name             if entry.item       else '',
            entry.description                or '',
            f"{entry.Stock_In:,.2f}",
            f"{entry.Stock_Out:,.2f}",
        ])

    # Footer row
    table_data.append([
        '', '', '', '', 'TOTAL',
        f"{totals['total_in']:,.2f}",
        f"{totals['total_out']:,.2f}",
    ])

    table = Table(table_data, colWidths=col_widths_pdf, repeatRows=1)

    HEADER_BG  = colors.HexColor(web_color)
    FOOTER_BG  = colors.HexColor('#E2EFDA')
    ROW_ALT    = colors.HexColor('#F0F7FF')
    GRID_COLOR = colors.HexColor('#BFBFBF')
    TEXT_COLOR = colors.HexColor(web_text)

    style_cmds = [
        # Header
        ('BACKGROUND',  (0,0), (-1,0),  HEADER_BG),
        ('TEXTCOLOR',   (0,0), (-1,0),  TEXT_COLOR),
        ('FONTNAME',    (0,0), (-1,0),  'Helvetica-Bold'),
        ('FONTSIZE',    (0,0), (-1,0),  8),
        ('ALIGN',       (0,0), (-1,0),  'CENTER'),
        ('VALIGN',      (0,0), (-1,-1), 'MIDDLE'),
        # Data
        ('FONTNAME',    (0,1), (-1,-2), 'Helvetica'),
        ('FONTSIZE',    (0,1), (-1,-2), 7.5),
        ('ALIGN',       (0,1), (0,-1),  'CENTER'),   # # col
        ('ALIGN',       (5,1), (6,-1),  'CENTER'),   # qty cols
        ('ALIGN',       (1,1), (4,-1),  'LEFT'),
        # Footer
        ('BACKGROUND',  (0,-1), (-1,-1), FOOTER_BG),
        ('FONTNAME',    (0,-1), (-1,-1), 'Helvetica-Bold'),
        ('FONTSIZE',    (0,-1), (-1,-1), 8),
        ('ALIGN',       (4,-1), (-1,-1), 'CENTER'),
        # Grid
        ('GRID',        (0,0), (-1,-1), 0.4, GRID_COLOR),
        ('ROWBACKGROUNDS', (0,1), (-1,-2), [colors.white, ROW_ALT]),
        # Padding
        ('TOPPADDING',  (0,0), (-1,-1), 3),
        ('BOTTOMPADDING',(0,0),(-1,-1), 3),
        ('LEFTPADDING', (0,0), (-1,-1), 4),
        ('RIGHTPADDING',(0,0), (-1,-1), 4),
    ]
    table.setStyle(TableStyle(style_cmds))
    elements.append(table)

    doc.build(elements)
    buffer.seek(0)

    response = HttpResponse(buffer, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="dept_stock_ledger.pdf"'
    return response







# cash bank report function 



import io
from decimal import Decimal
from django.utils.dateparse import parse_date

# ReportLab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm, cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether, PageBreak
)
from reportlab.platypus.flowables import HRFlowable
from reportlab.pdfgen import canvas as rl_canvas

# openpyxl
import openpyxl
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, numbers
)
from openpyxl.utils import get_column_letter




# ---------------------------------------------------------------------------
# Helper: hex → reportlab Color
# ---------------------------------------------------------------------------

def hex_to_rl_color(hex_color, fallback_r=0, fallback_g=0, fallback_b=0):
    """Convert #RRGGBB hex to a ReportLab Color."""
    try:
        h = hex_color.lstrip('#')
        if len(h) == 3:
            h = ''.join(c * 2 for c in h)
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return colors.Color(r / 255, g / 255, b / 255)
    except Exception:
        return colors.Color(fallback_r, fallback_g, fallback_b)


def hex_to_xlsx_argb(hex_color, fallback='FF000000'):
    """Convert #RRGGBB to ARGB string for openpyxl."""
    try:
        h = hex_color.lstrip('#')
        if len(h) == 3:
            h = ''.join(c * 2 for c in h)
        return 'FF' + h.upper()
    except Exception:
        return fallback


# ---------------------------------------------------------------------------
# Helper: get company from request
# ---------------------------------------------------------------------------

def get_company(request):
    try:
        from app.models import Employee
        emp = Employee.objects.get(user=request.user)
        if emp.branche and emp.branche.Branch_Company:
            return emp.branche.Branch_Company
    except Exception:
        pass
    try:
        return data_filter_user_wise(request, Company).last()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Helper: build queryset for CashBook / BankBook report
# ---------------------------------------------------------------------------

def _build_cashbook_qs(request, date_from, date_to, voucher_method , voucher_code , tranc_id):
    """Return filtered CashVoucherTransaction queryset."""
    qs = data_filter_user_wise(request, CashVoucherTransaction)

    if voucher_code:
        qs = qs.filter(voucher__cash_Voucher_code=voucher_code)

    if tranc_id:
        qs = qs.filter(id=tranc_id)

    if date_from:
        qs = qs.filter(voucher__Date__gte=date_from)
    if date_to:
        qs = qs.filter(voucher__Date__lte=date_to)
    if voucher_method and voucher_method != 'All':
        qs = qs.filter(voucher__Voucher_Method=voucher_method)

    return qs.select_related('voucher', 'voucher__Account', 'account').order_by('voucher__Date', 'voucher__id')


def _build_bankbook_qs(request, date_from, date_to, voucher_method, bank_account_id , voucher_code , tranc_id):
    """Return filtered BankVoucherTransaction queryset."""
    qs = data_filter_user_wise(request, BankVoucherTransaction)
    if voucher_code:
        qs = qs.filter(voucher__Bank_Voucher_code=voucher_code)
    if tranc_id:
        qs = qs.filter(id=tranc_id)

    if date_from:
        qs = qs.filter(voucher__Date__gte=date_from)
    if date_to:
        qs = qs.filter(voucher__Date__lte=date_to)
    if voucher_method and voucher_method != 'All':
        qs = qs.filter(voucher__Voucher_Method=voucher_method)
    if bank_account_id:
        qs = qs.filter(voucher__Account__id=bank_account_id)
    return qs.select_related('voucher', 'voucher__Account', 'account').order_by('voucher__Date', 'voucher__id')


# ---------------------------------------------------------------------------
# HTML Report Views
# ---------------------------------------------------------------------------

@login_required
def cashbook_report(request):
    """CashBook HTML report view with filters."""
    company = get_company(request)
    
    date_from = request.GET.get('date_from')
    date_to   = request.GET.get('date_to')
    voucher_method = request.GET.get('voucher_method', 'All')  # All / Receipt Voucher / Payment Voucher
    voucher_code = request.GET.get('voucher_code' , "")
    trans_id = request.GET.get('trans_id' , "")

    transactions = []
    # total_amount = Decimal('0.00')

    if date_from or date_to or voucher_method != "All"  or voucher_code or trans_id:
        qs = _build_cashbook_qs(request, date_from, date_to, voucher_method , voucher_code , trans_id)
        transactions = list(qs)
        # total_amount = qs.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')

    
    receipt_total = sum(
        t.amount for t in transactions
        if t.voucher.Voucher_Method == 'Receipt Voucher'
    )
    payment_total = sum(
        t.amount for t in transactions
        if t.voucher.Voucher_Method == 'Payment Voucher'
    )

    total_amount = receipt_total - payment_total

    context = {
        'report_type': 'Cash Book',
        'company': company,
        'transactions': transactions,
        'total_amount': total_amount,
        'receipt_total':receipt_total,
        'payment_total':payment_total,
        'date_from': date_from,
        'date_to': date_to,
        'voucher_method': voucher_method,
        'voucher_code':voucher_code,
        'trans_id':trans_id
    }
    return render(request, 'admin/cashbook_report.html', context)


@login_required
def bankbook_report(request):
    """BankBook HTML report view with filters."""
    company  = get_company(request)
    
    date_from      = request.GET.get('date_from')
    date_to        = request.GET.get('date_to')
    voucher_method = request.GET.get('voucher_method', 'All')
    bank_account_id = request.GET.get('bank_account')
    voucher_code = request.GET.get('voucher_code' , "")
    trans_id = request.GET.get('trans_id' , "")
    

    # Bank accounts dropdown — accounts linked to BankBook vouchers
    bank_accounts = data_filter_user_wise(request, OpenAccount).filter(
        Account_Name__icontains='bank'
    ).order_by('Account_Name')

    transactions = []
    # total_amount = Decimal('0.00')

    if date_from or date_to or voucher_method != "All"  or bank_account_id or voucher_code or trans_id:
        qs = _build_bankbook_qs(request, date_from, date_to, voucher_method, bank_account_id , voucher_code , trans_id)
        transactions = list(qs)
        # total_amount = qs.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')

    # total_amount = sum(t.amount for t in transactions)
    receipt_total = sum(
        t.amount for t in transactions
        if t.voucher.Voucher_Method == 'Receipt Voucher'
    )
    payment_total = sum(
        t.amount for t in transactions
        if t.voucher.Voucher_Method == 'Payment Voucher'
    )

    total_amount = receipt_total - payment_total

    context = {
        'report_type': 'Bank Book',
        'company': company,
        'transactions': transactions,
        'total_amount': total_amount,
        'receipt_total':receipt_total,
        'payment_total':payment_total,
        'date_from': date_from,
        'date_to': date_to,
        'voucher_method': voucher_method,
        'bank_accounts': bank_accounts,
        'selected_bank': bank_account_id,
        'voucher_code':voucher_code,
        'trans_id':trans_id,
        
    }
    return render(request, 'admin/bankbook_report.html', context)


# ---------------------------------------------------------------------------
# PDF Export — CashBook
# ---------------------------------------------------------------------------

@login_required
def cashbook_pdf(request):
    date_from      = request.GET.get('date_from')
    date_to        = request.GET.get('date_to')
    voucher_method = request.GET.get('voucher_method', 'All')
    voucher_code = request.GET.get('voucher_code' , "")
    trans_id = request.GET.get('trans_id' , "")
    

    company = get_company(request)
    qs = _build_cashbook_qs(request, date_from, date_to, voucher_method , voucher_code , trans_id)
    transactions = list(qs)

    buf = io.BytesIO()
    _generate_voucher_book_pdf(
        buf, transactions, company,
        report_title='Cash Voucher',
        date_from=date_from, date_to=date_to,
        voucher_method=voucher_method
    )
    buf.seek(0)
    response = HttpResponse(buf.read(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="CashBook_{date_from}_{date_to}.pdf"'
    return response


@login_required
def bankbook_pdf(request):
    date_from       = request.GET.get('date_from')
    date_to         = request.GET.get('date_to')
    voucher_method  = request.GET.get('voucher_method', 'All')
    bank_account_id = request.GET.get('bank_account')
    voucher_code = request.GET.get('voucher_code' , "")
    trans_id = request.GET.get('trans_id' , "")

    company = get_company(request)
    qs = _build_bankbook_qs(request, date_from, date_to, voucher_method, bank_account_id , voucher_code , trans_id)
    transactions = list(qs)

    buf = io.BytesIO()
    _generate_voucher_book_pdf(
        buf, transactions, company,
        report_title='Bank Voucher',
        date_from=date_from, date_to=date_to,
        voucher_method=voucher_method,
        is_bank=True
    )
    buf.seek(0)
    response = HttpResponse(buf.read(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="BankBook_{date_from}_{date_to}.pdf"'
    return response


# ---------------------------------------------------------------------------
# Excel Export — CashBook / BankBook
# ---------------------------------------------------------------------------

@login_required
def cashbook_excel(request):
    date_from      = request.GET.get('date_from')
    date_to        = request.GET.get('date_to')
    voucher_method = request.GET.get('voucher_method', 'All')
    voucher_code = request.GET.get('voucher_code' , "")
    trans_id = request.GET.get('trans_id' , "")

    company = get_company(request)
    qs = _build_cashbook_qs(request, date_from, date_to, voucher_method , voucher_code , trans_id)
    transactions = list(qs)

    buf = io.BytesIO()
    _generate_voucher_book_excel(
        buf, transactions, company,
        report_title='Cash Book Report',
        date_from=date_from, date_to=date_to,
        voucher_method=voucher_method
    )
    buf.seek(0)
    response = HttpResponse(
        buf.read(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="CashBook_{date_from}_{date_to}.xlsx"'
    return response


@login_required
def bankbook_excel(request):
    date_from       = request.GET.get('date_from')
    date_to         = request.GET.get('date_to')
    voucher_method  = request.GET.get('voucher_method', 'All')
    bank_account_id = request.GET.get('bank_account')
    voucher_code = request.GET.get('voucher_code' , "")
    trans_id = request.GET.get('trans_id' , "")

    company = get_company(request)
    qs = _build_bankbook_qs(request, date_from, date_to, voucher_method, bank_account_id , voucher_code , trans_id)
    transactions = list(qs)

    buf = io.BytesIO()
    _generate_voucher_book_excel(
        buf, transactions, company,
        report_title='Bank Book Report',
        date_from=date_from, date_to=date_to,
        voucher_method=voucher_method,
        is_bank=True
    )
    buf.seek(0)
    response = HttpResponse(
        buf.read(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="BankBook_{date_from}_{date_to}.xlsx"'
    return response


# ---------------------------------------------------------------------------
# PDF Generator — cheque-style voucher layout
# ---------------------------------------------------------------------------

class _NumberedCanvas(rl_canvas.Canvas):
    """Canvas that draws page numbers at the bottom."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_page_number(num_pages)
            super().showPage()
        super().save()

    def _draw_page_number(self, page_count):
        self.setFont('Helvetica', 8)
        self.setFillColor(colors.grey)
        self.drawRightString(
            A4[0] - 20 * mm, 10 * mm,
            f"Page {self._pageNumber} of {page_count}"
        )


def _generate_voucher_book_pdf(buf, transactions, company, report_title,
                                date_from, date_to, voucher_method, is_bank=False):
    """Generate a cheque-style voucher PDF for CashBook or BankBook."""

    # Company theme colours
    primary_hex   = getattr(company, 'Color', '#1a3c5e')     if company else '#1a3c5e'
    text_hex      = getattr(company, 'Text_Color', '#ffffff') if company else '#ffffff'
    primary_color = hex_to_rl_color(primary_hex)
    text_color    = hex_to_rl_color(text_hex)

    # Lighter accent derived from primary (30% opacity mix with white)
    accent_color  = colors.Color(
        primary_color.red   * 0.3 + 0.7,
        primary_color.green * 0.3 + 0.7,
        primary_color.blue  * 0.3 + 0.7,
    )

    company_name    = company.Company_Name    if company else 'Company Name'
    company_address = company.address        if company else ''
    company_phone   = company.contact_phone  if company else ''
    company_email   = company.email          if company else ''

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=20 * mm,
    )

    styles = getSampleStyleSheet()

    # ── Custom paragraph styles ─────────────────────────────────────────────
    style_company = ParagraphStyle(
        'CompanyName',
        parent=styles['Normal'],
        fontSize=14,
        fontName='Helvetica-Bold',
        textColor=text_color,
        alignment=TA_LEFT,
        spaceAfter=2,
    )
    style_subtitle = ParagraphStyle(
        'SubTitle',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica',
        textColor=text_color,
        alignment=TA_LEFT,
        spaceAfter=1,
    )
    style_report_title = ParagraphStyle(
        'ReportTitle',
        parent=styles['Normal'],
        fontSize=13,
        fontName='Helvetica-Bold',
        textColor=text_color,
        alignment=TA_RIGHT,
        spaceAfter=2,
    )
    style_normal = ParagraphStyle(
        'MyNormal',
        parent=styles['Normal'],
        fontSize=8,
        fontName='Helvetica',
        textColor=colors.black,
    )
    style_small_center = ParagraphStyle(
        'SmallCenter',
        parent=styles['Normal'],
        fontSize=7,
        fontName='Helvetica',
        textColor=colors.grey,
        alignment=TA_CENTER,
    )
    style_amount_label = ParagraphStyle(
        'AmtLabel',
        parent=styles['Normal'],
        fontSize=7,
        fontName='Helvetica-Oblique',
        textColor=colors.HexColor('#888888'),
        alignment=TA_CENTER,
    )
    style_amount_value = ParagraphStyle(
        'AmtValue',
        parent=styles['Normal'],
        fontSize=13,
        fontName='Helvetica-Bold',
        textColor=primary_color,
        alignment=TA_CENTER,
    )

    story = []

    # ── Report-level header ─────────────────────────────────────────────────
    header_data = [[
        Paragraph(company_name, style_company),
        Paragraph(report_title, style_report_title),
    ]]

    header_info = ''
    if company_address:
        header_info += company_address
    if company_phone:
        header_info += f'  |  Tel: {company_phone}'
    if company_email:
        header_info += f'  |  {company_email}'

    sub_data = [[
        Paragraph(header_info, style_subtitle),
        Paragraph(
            f'Period: {date_from or "—"} to {date_to or "—"}  |  Type: {voucher_method}',
            ParagraphStyle('p2', parent=style_subtitle, alignment=TA_RIGHT)
        ),
    ]]

    header_table = Table(header_data, colWidths=[110 * mm, 65 * mm])
    header_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), primary_color),
        ('TEXTCOLOR',  (0, 0), (-1, -1), text_color),
        ('VALIGN',     (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ('LEFTPADDING',   (0, 0), (0, 0), 12),
        ('RIGHTPADDING',  (1, 0), (1, 0), 12),
    ]))

    sub_table = Table(sub_data, colWidths=[110 * mm, 65 * mm])
    sub_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), primary_color),
        ('TEXTCOLOR',  (0, 0), (-1, -1), text_color),
        ('VALIGN',     (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('LEFTPADDING',   (0, 0), (0, 0), 12),
        ('RIGHTPADDING',  (1, 0), (1, 0), 12),
    ]))

    story.append(header_table)
    story.append(sub_table)
    story.append(Spacer(1, 6 * mm))

    # ── Summary bar ─────────────────────────────────────────────────────────
    # total_amount = sum(t.amount for t in transactions)
    receipt_total = sum(
        t.amount for t in transactions
        if t.voucher.Voucher_Method == 'Receipt Voucher'
    )
    payment_total = sum(
        t.amount for t in transactions
        if t.voucher.Voucher_Method == 'Payment Voucher'
    )

    total_amount = receipt_total - payment_total

    summary_data = [[
        Paragraph('Total Transactions', style_amount_label),
        Paragraph('Total Receipts', style_amount_label),
        Paragraph('Total Payments', style_amount_label),
        Paragraph('Net Amount', style_amount_label),
    ], [
        Paragraph(str(len(transactions)), style_amount_value),
        Paragraph(f'Rs. {numberformet(receipt_total)}', style_amount_value),
        Paragraph(f'Rs. {numberformet(payment_total)}', style_amount_value),
        Paragraph(f'Rs. {numberformet(total_amount)}', style_amount_value),
    ]]

    summary_table = Table(summary_data, colWidths=[43 * mm] * 4)
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), accent_color),
        ('GRID',       (0, 0), (-1, -1), 0.5, colors.white),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('ROUNDEDCORNERS', [4]),
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 6 * mm))

    # ── Voucher cards ────────────────────────────────────────────────────────
    for idx, txn in enumerate(transactions):
        voucher = txn.voucher
        is_receipt = voucher.Voucher_Method == 'Receipt Voucher'
        voucher_code = (
            voucher.Bank_Voucher_code if is_bank
            else voucher.cash_Voucher_code
        )
        account_name  = voucher.Account.Account_Name if voucher.Account else '—'
        party_name    = txn.account.Account_Name     if txn.account    else '—'
        party_phone   = txn.account.Phone or '—'
        party_address = txn.account.Address or '—'
        description   = txn.description or voucher.Description or '—'
        cheque_no     = getattr(txn, 'ChequeNo', '—') or '—'
        cheque_date   = getattr(txn, 'ChequeDate', '—')
        voucher_date  = voucher.Date.strftime('%d-%b-%Y') if voucher.Date else '—'

        badge_color = colors.HexColor('#1e8449') if is_receipt else colors.HexColor('#c0392b')
        badge_label = 'RECEIPT' if is_receipt else 'PAYMENT'

        # ── Cheque-style voucher card ────────────────────────────────────────
        # Row 1: Voucher type badge + voucher code + date
        row1 = [
            [
                Paragraph(badge_label, ParagraphStyle(
                    'Badge', parent=style_normal,
                    fontSize=8, fontName='Helvetica-Bold',
                    textColor=colors.white, alignment=TA_CENTER,
                )),
                Paragraph(
                    f'<b>Voucher No:</b> {voucher_code}',
                    ParagraphStyle('vc', parent=style_normal, fontSize=8)
                ),
                Paragraph(
                    f'<b>Date:</b> {voucher_date}',
                    ParagraphStyle('vd', parent=style_normal, fontSize=8, alignment=TA_RIGHT)
                ),
            ]
        ]
        t_row1 = Table(row1, colWidths=[22 * mm, 90 * mm, 63 * mm])
        t_row1.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, 0), badge_color),
            ('BACKGROUND', (1, 0), (2, 0), primary_color),
            ('TEXTCOLOR',  (1, 0), (2, 0), text_color),
            ('VALIGN',     (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (0, 0), 5),
            ('LEFTPADDING', (1, 0), (1, 0), 8),
            ('RIGHTPADDING', (2, 0), (2, 0), 8),
        ]))

        # Row 2: Company (bank/cash) account + Party details
        row2 = [[
            [
                Paragraph('<b>Account (Bank/Cash)</b>', ParagraphStyle(
                    'lbl', parent=style_normal, fontSize=7,
                    textColor=colors.HexColor('#888888')
                )),
                Paragraph(account_name, ParagraphStyle(
                    'acc', parent=style_normal, fontSize=9, fontName='Helvetica-Bold'
                )),
            ],
            [
                Paragraph('<b>Party / Description</b>', ParagraphStyle(
                    'lbl2', parent=style_normal, fontSize=7,
                    textColor=colors.HexColor('#888888')
                )),
                Paragraph(party_name, ParagraphStyle(
                    'pn', parent=style_normal, fontSize=9, fontName='Helvetica-Bold'
                )),
                Paragraph(
                    f'Phone: {party_phone}   |   {party_address[:60]}',
                    ParagraphStyle('pa', parent=style_normal, fontSize=7)
                ),
            ],
        ]]

        t_row2 = Table(row2, colWidths=[87 * mm, 88 * mm])
        t_row2.setStyle(TableStyle([
            ('VALIGN',     (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('LEFTPADDING', (0, 0), (0, 0), 8),
            ('LEFTPADDING', (1, 0), (1, 0), 10),
            ('LINEAFTER',  (0, 0), (0, 0), 0.5, colors.HexColor('#dddddd')),
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f9f9f9')),
        ]))

        # Row 3: Description + Cheque + Amount
        row3 = [[
            Paragraph(
                f'<b>Description:</b> {description}',
                ParagraphStyle('desc', parent=style_normal, fontSize=8)
            ),
            Paragraph(
                f'<b>Cheque No:</b> {cheque_no}   <b>Cheque Date:</b> {cheque_date}',
                ParagraphStyle('chq', parent=style_normal, fontSize=8, alignment=TA_CENTER)
            ),
            Table(
                [[Paragraph('Amount', style_amount_label)],
                 [Paragraph(f'Rs. {numberformet(txn.amount)}', ParagraphStyle(
                     'amtv', parent=style_normal, fontSize=12,
                     fontName='Helvetica-Bold', textColor=primary_color, alignment=TA_CENTER
                 ))]],
                colWidths=[48 * mm]
            ),
        ]]
        t_row3 = Table(row3, colWidths=[72 * mm, 55 * mm, 48 * mm])
        t_row3.setStyle(TableStyle([
            ('VALIGN',     (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (0, 0), 8),
            ('RIGHTPADDING', (2, 0), (2, 0), 8),
            ('LINEAFTER',  (0, 0), (1, 0), 0.5, colors.HexColor('#dddddd')),
            ('BACKGROUND', (2, 0), (2, 0), accent_color),
            ('BACKGROUND', (0, 0), (1, 0), colors.white),
        ]))

        # Row 4: Signature boxes
        sig_label_style = ParagraphStyle(
            'SigLbl', parent=style_normal,
            fontSize=7, textColor=colors.HexColor('#888888'),
            alignment=TA_CENTER
        )
        sig_line_style = ParagraphStyle(
            'SigLine', parent=style_normal,
            fontSize=7, textColor=colors.HexColor('#888888'),
            alignment=TA_CENTER
        )

        sig_row = [[
            Table([
                [Paragraph('', sig_label_style)],
                [Paragraph('_' * 30, sig_line_style)],
                [Paragraph('Prepared By', sig_label_style)],
            ], colWidths=[57 * mm]),

            Table([
                [Paragraph('', sig_label_style)],
                [Paragraph('_' * 30, sig_line_style)],
                [Paragraph('Checked By', sig_label_style)],
            ], colWidths=[57 * mm]),

            Table([
                [Paragraph('', sig_label_style)],
                [Paragraph('_' * 30, sig_line_style)],
                [Paragraph('Authorized Signature', sig_label_style)],
            ], colWidths=[61 * mm]),
        ]]

        t_sig = Table(sig_row, colWidths=[57 * mm, 57 * mm, 61 * mm])
        t_sig.setStyle(TableStyle([
            ('VALIGN',     (0, 0), (-1, -1), 'BOTTOM'),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f0f0f0')),
            ('LINEAFTER',  (0, 0), (1, 0), 0.5, colors.HexColor('#cccccc')),
        ]))

        # Outer card border
        card = Table([
            [t_row1],
            [t_row2],
            [t_row3],
            [t_sig],
        ], colWidths=[175 * mm])
        card.setStyle(TableStyle([
            ('BOX',       (0, 0), (-1, -1), 1, primary_color),
            ('LINEBELOW', (0, 0), (0, 0), 0.5, primary_color),
            ('LINEBELOW', (0, 1), (0, 1), 0.5, colors.HexColor('#eeeeee')),
            ('LINEBELOW', (0, 2), (0, 2), 0.5, colors.HexColor('#eeeeee')),
            ('TOPPADDING',    (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
            ('LEFTPADDING',   (0, 0), (-1, -1), 0),
            ('RIGHTPADDING',  (0, 0), (-1, -1), 0),
        ]))

        story.append(KeepTogether([card]))
        story.append(Spacer(1, 5 * mm))

    # ── Grand Total Footer ──────────────────────────────────────────────────
    story.append(HRFlowable(width='100%', thickness=1.5, color=primary_color))
    story.append(Spacer(1, 2 * mm))

    footer_data = [[
        Paragraph('<b>Grand Total</b>', ParagraphStyle(
            'gt', parent=style_normal, fontSize=10, fontName='Helvetica-Bold'
        )),
        Paragraph(
            f'Rs. {numberformet(total_amount)}',
            ParagraphStyle(
                'gta', parent=style_normal, fontSize=12,
                fontName='Helvetica-Bold', textColor=primary_color, alignment=TA_RIGHT
            )
        ),
    ]]
    ft = Table(footer_data, colWidths=[127 * mm, 48 * mm])
    ft.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('BACKGROUND', (1, 0), (1, 0), accent_color),
        ('LEFTPADDING', (0, 0), (0, 0), 8),
        ('RIGHTPADDING', (1, 0), (1, 0), 8),
    ]))
    story.append(ft)

    doc.build(story, canvasmaker=_NumberedCanvas)


# ---------------------------------------------------------------------------
# Excel Generator — CashBook / BankBook
# ---------------------------------------------------------------------------

def _generate_voucher_book_excel(buf, transactions, company, report_title,
                                  date_from, date_to, voucher_method, is_bank=False):
    """Generate a styled Excel workbook for CashBook or BankBook."""
    primary_hex = getattr(company, 'Color', '#1a3c5e') if company else '#1a3c5e'
    text_hex    = getattr(company, 'Text_Color', '#ffffff') if company else '#ffffff'
    primary_argb = hex_to_xlsx_argb(primary_hex)
    text_argb    = hex_to_xlsx_argb(text_hex)

    # Accent (light version)
    try:
        h = primary_hex.lstrip('#')
        if len(h) == 3:
            h = ''.join(c * 2 for c in h)
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        ar = min(255, int(r * 0.3 + 255 * 0.7))
        ag = min(255, int(g * 0.3 + 255 * 0.7))
        ab = min(255, int(b * 0.3 + 255 * 0.7))
        accent_argb = f'FF{ar:02X}{ag:02X}{ab:02X}'
    except Exception:
        accent_argb = 'FFD5E8F3'

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Voucher Book'

    company_name    = company.Company_Name    if company else 'Company'
    company_address = company.address        if company else ''
    company_phone   = company.contact_phone  if company else ''

    thin  = Side(style='thin',   color='CCCCCC')
    thick = Side(style='medium', color=primary_argb.lstrip('FF') if len(primary_argb) == 10 else primary_argb[2:])

    def _border(left=None, right=None, top=None, bottom=None):
        return Border(
            left   = left   or Side(style=None),
            right  = right  or Side(style=None),
            top    = top    or Side(style=None),
            bottom = bottom or Side(style=None),
        )

    header_fill   = PatternFill('solid', fgColor=primary_argb)
    accent_fill   = PatternFill('solid', fgColor=accent_argb)
    receipt_fill  = PatternFill('solid', fgColor='FF1E8449')
    payment_fill  = PatternFill('solid', fgColor='FFC0392B')
    white_fill    = PatternFill('solid', fgColor='FFFFFFFF')
    light_fill    = PatternFill('solid', fgColor='FFF9F9F9')
    sig_fill      = PatternFill('solid', fgColor='FFF0F0F0')

    header_font   = Font(bold=True, color=text_argb, size=14)
    sub_font      = Font(color=text_argb, size=9)
    col_font      = Font(bold=True, color=text_argb, size=9)
    normal_font   = Font(size=9)
    bold_font     = Font(bold=True, size=9)
    primary_font  = Font(bold=True, color=primary_argb, size=11)
    small_grey    = Font(size=8, color='FF888888', italic=True)
    sig_font      = Font(size=8, color='FF888888')
    white_font    = Font(bold=True, color='FFFFFFFF', size=8)

    row = 1
    # ── Company header row ──────────────────────────────────────────────────
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
    c = ws.cell(row=row, column=1, value=company_name)
    c.font = header_font
    c.fill = header_fill
    c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    ws.row_dimensions[row].height = 28
    row += 1

    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
    c = ws.cell(row=row, column=1,
                value=f'{report_title}   |   Period: {date_from or "—"} to {date_to or "—"}   |   Type: {voucher_method}')
    c.font = sub_font
    c.fill = header_fill
    c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    ws.row_dimensions[row].height = 18
    row += 1

    if company_address or company_phone:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
        c = ws.cell(row=row, column=1,
                    value=f'{company_address}   |   Tel: {company_phone}')
        c.font = sub_font
        c.fill = header_fill
        c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
        ws.row_dimensions[row].height = 16
        row += 1

    row += 1  # spacer

    # ── Summary ──────────────────────────────────────────────────────────────
    # total_amount  = sum(t.amount for t in transactions)
    receipt_total = sum(t.amount for t in transactions if t.voucher.Voucher_Method == 'Receipt Voucher')
    payment_total = sum(t.amount for t in transactions if t.voucher.Voucher_Method == 'Payment Voucher')

    total_amount = receipt_total - payment_total

    for label, value in [
        ('Total Transactions', len(transactions)),
        ('Total Receipts', f'Rs. {numberformet(receipt_total)}'),
        ('Total Payments', f'Rs. {numberformet(payment_total)}'),
        ('Net Amount', f'Rs. {numberformet(total_amount)}'),
    ]:
        col = 1 + [
            ('Total Transactions', len(transactions)),
            ('Total Receipts', f'Rs. {numberformet(receipt_total)}'),
            ('Total Payments', f'Rs. {numberformet(payment_total)}'),
            ('Net Amount', f'Rs. {numberformet(total_amount)}'),
        ].index((label, value)) * 2

        ws.merge_cells(start_row=row, start_column=col, end_row=row, end_column=col + 1)
        c = ws.cell(row=row, column=col, value=label)
        c.font = small_grey
        c.fill = accent_fill
        c.alignment = Alignment(horizontal='center', vertical='center')

        ws.merge_cells(start_row=row + 1, start_column=col, end_row=row + 1, end_column=col + 1)
        c2 = ws.cell(row=row + 1, column=col, value=value)
        c2.font = Font(bold=True, size=10, color=primary_argb)
        c2.fill = accent_fill
        c2.alignment = Alignment(horizontal='center', vertical='center')

    ws.row_dimensions[row].height = 16
    ws.row_dimensions[row + 1].height = 20
    row += 3

    # ── Column headers ───────────────────────────────────────────────────────
    headers = ['#', 'Voucher No', 'Date', 'Type', 'Account', 'Party', 'Description',
               'Cheque No', 'Cheque Date', 'Amount (Rs.)']
    col_widths = [5, 18, 14, 14, 24, 24, 30, 14, 14, 18]

    for i, (h, w) in enumerate(zip(headers, col_widths), start=1):
        c = ws.cell(row=row, column=i, value=h)
        c.font = col_font
        c.fill = header_fill
        c.alignment = Alignment(horizontal='center', vertical='center')
        c.border = _border(
            bottom=Side(style='medium', color='FFFFFFFF')
        )
        ws.column_dimensions[get_column_letter(i)].width = w

    ws.row_dimensions[row].height = 20
    row += 1

    # ── Data rows ─────────────────────────────────────────────────────────────
    for idx, txn in enumerate(transactions, start=1):
        voucher = txn.voucher
        is_receipt   = voucher.Voucher_Method == 'Receipt Voucher'
        voucher_code = (
            voucher.Bank_Voucher_code if is_bank
            else voucher.cash_Voucher_code
        )

        row_data = [
            idx,
            voucher_code,
            voucher.Date.strftime('%d-%b-%Y') if voucher.Date else '',
            'RECEIPT' if is_receipt else 'PAYMENT',
            voucher.Account.Account_Name if voucher.Account else '',
            txn.account.Account_Name if txn.account else '',
            txn.description or voucher.Description or '',
            getattr(txn, 'ChequeNo', '') or '',
            str(getattr(txn, 'ChequeDate', '') or ''),
            float(txn.amount),
        ]

        bg_fill = light_fill if idx % 2 == 0 else white_fill

        for col_i, val in enumerate(row_data, start=1):
            c = ws.cell(row=row, column=col_i, value=val)
            c.font = normal_font
            c.fill = bg_fill
            c.alignment = Alignment(vertical='center', wrap_text=True)
            c.border = _border(bottom=Side(style='thin', color='FFEEEEEE'))

            # Type badge colouring
            if col_i == 4:
                c.fill = receipt_fill if is_receipt else payment_fill
                c.font = white_font
                c.alignment = Alignment(horizontal='center', vertical='center')

            # Amount column right-align + format
            if col_i == 10:
                c.alignment = Alignment(horizontal='right', vertical='center')
                c.number_format = '#,##0.00'
                c.font = Font(bold=True, size=9, color=primary_argb)

        ws.row_dimensions[row].height = 18
        row += 1

        # ── Mini signature strip inside Excel ─────────────────────────────
        row += 1
        for sig_label, col_start, col_end in [
            ('Prepared By', 1, 3),
            ('Checked By', 4, 6),
            ('Authorized Signature', 7, 10),
        ]:
            ws.merge_cells(start_row=row, start_column=col_start,
                           end_row=row, end_column=col_end)
            c = ws.cell(row=row, column=col_start, value='')
            c.fill = sig_fill
            c.border = _border(bottom=Side(style='thin', color='FFAAAAAA'))

            ws.merge_cells(start_row=row + 1, start_column=col_start,
                           end_row=row + 1, end_column=col_end)
            c2 = ws.cell(row=row + 1, column=col_start, value=sig_label)
            c2.font = sig_font
            c2.fill = sig_fill
            c2.alignment = Alignment(horizontal='center', vertical='center')

        ws.row_dimensions[row].height = 20
        ws.row_dimensions[row + 1].height = 14
        row += 3

    # ── Grand total row ────────────────────────────────────────────────────
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=9)
    c = ws.cell(row=row, column=1, value='GRAND TOTAL')
    c.font = Font(bold=True, size=11, color=text_argb)
    c.fill = header_fill
    c.alignment = Alignment(horizontal='right', vertical='center', indent=1)

    c2 = ws.cell(row=row, column=10, value=float(total_amount))
    c2.font = Font(bold=True, size=11, color=text_argb)
    c2.fill = header_fill
    c2.alignment = Alignment(horizontal='right', vertical='center')
    c2.number_format = '#,##0.00'
    ws.row_dimensions[row].height = 22

    # Freeze header rows
    ws.freeze_panes = ws.cell(row=6, column=1)

    wb.save(buf)



# end cash book report function 





# ── helper: get company info for export headers ──
def get_company_info(request):
    """Return company name / address from the employee's branch."""
    try:
        from .models import Employee
        emp  = Employee.objects.get(user=request.user)
        comp = emp.branche.Branch_Company if emp.branche else None
        if comp:
            return {
                "name":    getattr(comp, "company_name", str(comp)),
                "address": getattr(comp, "address", ""),
                "phone":   getattr(comp, "phone",   ""),
            }
    except Exception:
        pass
    return {"name": "Company", "address": "", "phone": ""}


# ============================================================
# MAIN REPORT VIEW
# ============================================================


def item_expiry_report(request):
    today = date.today()

    expiry_from = request.GET.get("expiry_from", "")
    expiry_to   = request.GET.get("expiry_to",   "")
    store_id    = request.GET.get("store",        "")
    item_id     = request.GET.get("item",         "")
    export      = request.GET.get("export",       "")
    page_number = request.GET.get("page")  # 👈 NEW

    qs = data_filter_user_wise(request, StockLadger)
    qs = qs.filter(Expiry_date__isnull=False)

    if expiry_from:
        qs = qs.filter(Expiry_date__gte=expiry_from)
    if expiry_to:
        qs = qs.filter(Expiry_date__lte=expiry_to)
    if store_id:
        qs = qs.filter(Store__id=store_id)
    if item_id:
        qs = qs.filter(item__id=item_id)

    from django.db.models import F
    rows = (
        qs.values(
            "item__id",
            "item__item_name",
            "item__Code",
            "Expiry_date",
            "Store__unit_name",
            "Store__id",
        )
        .annotate(
            total_stock_in  = Sum("Stock_In"),
            total_stock_out = Sum("Stock_Out"),
        )
        .order_by("item__item_name", "Expiry_date")
    )

    report_rows = []
    for r in rows:
        expired_qty = (r["total_stock_in"] or 0) - (r["total_stock_out"] or 0)
        if expired_qty <= 0:
            continue

        exp_date = r["Expiry_date"]
        days_left = (exp_date - today).days

        if days_left < 0:
            status_label = "Expired"
            status_class = "badge-danger"
        elif days_left <= 30:
            status_label = f"Expires in {days_left}d"
            status_class = "badge-warning"
        else:
            status_label = f"{days_left}d left"
            status_class = "badge-success"

        current = item_store_wise_current_stock(
            request,
            ProductMaster.objects.get(id=r["item__id"]),
            store_filter=r["Store__id"],
        )

        report_rows.append({
            "item_id":      r["item__id"],
            "item_code":    r["item__Code"] or "",
            "item_name":    r["item__item_name"],
            "store":        r["Store__unit_name"] or "—",
            "expiry_date":  exp_date,
            "expired_qty":  round(expired_qty, 2),
            "current_stock": current,
            "days_left":    days_left,
            "status_label": status_label,
            "status_class": status_class,
        })

    # ✅ PAGINATION (100 per page)
    paginator = Paginator(report_rows, 100)
    page_obj = paginator.get_page(page_number)

    stores = data_filter_user_wise(request, CompanyUnits)
    items  = data_filter_user_wise(request, ProductMaster)

    company = get_company_info(request)

    if export == "excel":
        return _export_excel(report_rows, company, expiry_from, expiry_to)
    if export == "pdf":
        return _export_pdf(report_rows, company, expiry_from, expiry_to)

    context = {
        "report_rows": page_obj,   # 👈 IMPORTANT CHANGE
        "page_obj": page_obj,
        "stores": stores,
        "items": items,
        "expiry_from": expiry_from,
        "expiry_to": expiry_to,
        "store_id": store_id,
        "item_id": item_id,
        "today": today,
        "total_rows": paginator.count,
        "company": company,
    }

    return render(request, "admin/item_expiry_report.html", context)

# ============================================================
# EXCEL EXPORT
# ============================================================
def _export_excel(rows, company, expiry_from, expiry_to):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Expiry Report"

    # colour palette
    HDR_FILL  = PatternFill("solid", fgColor="1A3C5E")
    HDR_FONT  = Font(bold=True, color="FFFFFF", size=11)
    ALT_FILL  = PatternFill("solid", fgColor="EBF3FB")
    TITLE_FONT = Font(bold=True, size=14, color="1A3C5E")
    CENTER    = Alignment(horizontal="center", vertical="center")
    thin      = Side(style="thin", color="CCCCCC")
    BORDER    = Border(left=thin, right=thin, top=thin, bottom=thin)

    # company header block
    ws.merge_cells("A1:H1")
    ws["A1"] = company["name"]
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = CENTER

    ws.merge_cells("A2:H2")
    ws["A2"] = company["address"]
    ws["A2"].alignment = CENTER

    ws.merge_cells("A3:H3")
    period = f"Expiry Period: {expiry_from or 'All'} → {expiry_to or 'All'}"
    ws["A3"] = period
    ws["A3"].alignment = CENTER

    ws.append([])  # blank row

    # column headers
    headers = ["#", "Item Code", "Item Name", "Store",
               "Expiry Date", "Expired Qty", "Current Stock", "Status"]
    ws.append(headers)
    for cell in ws[5]:
        cell.fill   = HDR_FILL
        cell.font   = HDR_FONT
        cell.alignment = CENTER
        cell.border = BORDER

    # data rows
    for i, r in enumerate(rows, 1):
        ws.append([
            i,
            r["item_code"],
            r["item_name"],
            r["store"],
            r["expiry_date"].strftime("%d-%m-%Y") if r["expiry_date"] else "",
            float(r["expired_qty"]),
            float(r["current_stock"]),
            r["status_label"],
        ])
        row_num = ws.max_row
        fill = ALT_FILL if i % 2 == 0 else None
        for cell in ws[row_num]:
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center")
            if fill:
                cell.fill = fill
        # colour status cell
        status_cell = ws.cell(row=row_num, column=8)
        if r["days_left"] < 0:
            status_cell.font = Font(color="C0392B", bold=True)
        elif r["days_left"] <= 30:
            status_cell.font = Font(color="D68910", bold=True)

    # column widths
    col_widths = [5, 14, 30, 20, 15, 14, 16, 18]
    for idx, w in enumerate(col_widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = w

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = 'attachment; filename="item_expiry_report.xlsx"'
    wb.save(response)
    return response


# ============================================================
# PDF EXPORT
# ============================================================
def _export_pdf(rows, company, expiry_from, expiry_to):
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="item_expiry_report.pdf"'

    doc = SimpleDocTemplate(response, pagesize=landscape(A4),
                            leftMargin=15*mm, rightMargin=15*mm,
                            topMargin=15*mm, bottomMargin=15*mm)
    styles = getSampleStyleSheet()
    story  = []

    # title block
    title_style = ParagraphStyle("title", parent=styles["Title"],
                                 fontSize=16, textColor=colors.HexColor("#1A3C5E"),
                                 spaceAfter=4)
    sub_style   = ParagraphStyle("sub", parent=styles["Normal"],
                                 fontSize=9, textColor=colors.grey, spaceAfter=2)

    story.append(Paragraph(company["name"], title_style))
    if company["address"]:
        story.append(Paragraph(company["address"], sub_style))
    story.append(Paragraph(
        f"<b>Item Expiry Report</b>  |  Period: {expiry_from or 'All'} → {expiry_to or 'All'}",
        sub_style))
    story.append(Spacer(1, 6*mm))

    # table
    col_headers = ["#", "Code", "Item Name", "Store",
                   "Expiry Date", "Expired Qty", "Curr. Stock", "Status"]
    data = [col_headers]
    for i, r in enumerate(rows, 1):
        data.append([
            str(i),
            r["item_code"],
            r["item_name"],
            r["store"],
            r["expiry_date"].strftime("%d-%m-%Y") if r["expiry_date"] else "",
            str(r["expired_qty"]),
            str(r["current_stock"]),
            r["status_label"],
        ])

    col_widths_pdf = [10*mm, 20*mm, 70*mm, 40*mm, 25*mm, 25*mm, 25*mm, 30*mm]
    tbl = Table(data, colWidths=col_widths_pdf, repeatRows=1)

    tbl_style = TableStyle([
        # header
        ("BACKGROUND",  (0,0), (-1,0),  colors.HexColor("#1A3C5E")),
        ("TEXTCOLOR",   (0,0), (-1,0),  colors.white),
        ("FONTNAME",    (0,0), (-1,0),  "Helvetica-Bold"),
        ("FONTSIZE",    (0,0), (-1,0),  9),
        ("ALIGN",       (0,0), (-1,-1), "CENTER"),
        ("VALIGN",      (0,0), (-1,-1), "MIDDLE"),
        # rows
        ("FONTSIZE",    (0,1), (-1,-1), 8),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#EBF3FB")]),
        ("GRID",        (0,0), (-1,-1), 0.4, colors.HexColor("#CCCCCC")),
        ("TOPPADDING",  (0,0), (-1,-1), 4),
        ("BOTTOMPADDING",(0,0),(-1,-1), 4),
    ])
    tbl.setStyle(tbl_style)
    story.append(tbl)

    doc.build(story)
    return response



def invoice_ledger_view(request):
    get_all_purchases = data_filter_user_wise(request, PurchaseInvoice)
    get_all_sales = data_filter_user_wise(request, SaleInvoice)

    purchase_ledger_entries = []
    sale_ledger_entries = []

    for instance in get_all_purchases:
        purchase_ct = ContentType.objects.get_for_model(PurchaseInvoice)
        single_invoice_entries = []
        je_obj  = JournalEntry.objects.filter(voucher_type=purchase_ct, voucher_id=instance.id)
        for i in je_obj:
            single_invoice_entries.append({"id": i.id, "account": i.account.Account_Name if i.account else '—', "debit": i.debit, "credit": i.credit})

        purchase_ledger_entries.append(
            {'instance': instance, "details":{'gross_total': instance.Total_Get()['invoice_Gross_total'], 'tax_total': instance.Total_Get()['invoice_Sale_Tax_Amount_Total'], 'net_total': instance.Total_Get()['invoice_Net_Total']} , "entries": single_invoice_entries}
        )

    for instance in get_all_sales:
        sale_ct = ContentType.objects.get_for_model(SaleInvoice)
        single_invoice_entries = []
        je_obj = JournalEntry.objects.filter(voucher_type=sale_ct, voucher_id=instance.id)
        for i in je_obj:
            single_invoice_entries.append({"id": i.id, "account": i.account.Account_Name if i.account else '—', "debit": i.debit, "credit": i.credit})
        sale_ledger_entries.append(
            {'instance': instance, "details":{'gross_total': instance.Total_Get()['invoice_Gross_total'], 'tax_total': instance.Total_Get()['invoice_Sale_Tax_Amount_Total'], 'net_total': instance.Total_Get()['invoice_Net_Total']} , "entries": single_invoice_entries}
        )

    context = {
        "purchase_ledger_entries": purchase_ledger_entries, 
        "sale_ledger_entries": sale_ledger_entries,
    }

    return JsonResponse(str(context), safe=False)



def inventory_bulk_uploading(request):
    if request.user.is_authenticated and request.user.is_staff:
        try:
            get_emp = Employee.objects.get(user=request.user , status="Active")
        except:
            return HttpResponse("Not Allow")

        if request.method == "POST":

            from tablib import Dataset
            
            limit = 500
            dataset = Dataset()
            new_file = request.FILES['inventory_file']

    
            if new_file.name.endswith('xlsx') or new_file.name.endswith('XLSX'):
                file_format = 'xlsx'
            elif new_file.name.endswith('xls') or new_file.name.endswith('XLS'):
                file_format = 'xls'
            elif new_file.name.endswith('csv') or new_file.name.endswith('CSV'):
                file_format = 'csv'
            else:
                return HttpResponse("Wrong Format")
            
            imported_data = dataset.load(new_file.read() , format=file_format)

            if len(imported_data) > limit:
                messages.error(request, "only at a time 500 items upload")
                return redirect('/api/upload_inventory_file/')
            
            for data in imported_data:
                try:
                    cate_code = data[0]
                    prod_name = data[1]
                    unit_1 = data[2]
                    unit_2 = data[3]
                    p_price = data[4]
                    s_price = data[5]
                    vendor_code = data[6]
                    re_order = data[7]
                    store_1 = data[8]
                    store_1_open_bal = data[9]
                    store_2 = data[10]
                    store_2_open_bal = data[11]
                    store_3 = data[12]
                    store_3_open_bal = data[13]

                    get_cate =  data_filter_user_wise(request , Category , Code=cate_code).get(Code=cate_code)

                    if unit_1:
                        get_unit_1 = data_filter_user_wise(request , Units , unit_value=unit_1 , unit_type="Primary UOM").last()
                        if get_unit_1:
                            pass
                        else:
                            get_unit_1 = Units.objects.create(user=request.user , branche=get_emp.branche , unit_value=unit_1 , unit_type="Primary UOM")
                    else:
                        messages.error(request , "Please Enter Unit 1")
                        return redirect('/api/upload_inventory_file/')
                    
                    if unit_2:
                        get_unit_2 = data_filter_user_wise(request , Units , unit_value=unit_2 , unit_type="Secondary UOM").last()
                        if get_unit_2:
                            pass
                        else:
                            get_unit_2 = Units.objects.create(user=request.user , branche=get_emp.branche , unit_value=unit_2 , unit_type="Secondary UOM")
                    else:
                        get_unit_2 = None
                        

                    if vendor_code:
                        try:
                            product_vendor = data_filter_user_wise(request , OpenAccount , Code=vendor_code).get(Code=vendor_code)
                        except:
                            product_vendor = None
                    else:
                        product_vendor = None

                    if store_1:
                        try:
                            get_store_1  = data_filter_user_wise(request , CompanyUnits , id=store_1).get(id=store_1)
                        except:
                            messages.error(request , "Store not Found Please Enter Store ID")
                            return redirect('/api/upload_inventory_file/')
                    else:
                        messages.error(request , "Store not Found Please Enter Store ID")
                        return redirect('/api/upload_inventory_file/')
                    
                    if store_2:
                        try:
                            get_store_2 = data_filter_user_wise(request , CompanyUnits , id=store_2).get(id=store_2)
                        except:
                            get_store_2 = None
                    else:
                        get_store_2 = None

                    if store_3:
                        try:
                            get_store_3 = data_filter_user_wise(request , CompanyUnits , id=store_3).get(id=store_3)
                        except:
                            get_store_3 = None
                    else:
                        get_store_3 = None



                    if store_1_open_bal:
                        store_bal_1 = Decimal(str(store_1_open_bal)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                    else:
                        messages.error(request , "Please Enter Store Opening Stock")
                        return redirect('/api/upload_inventory_file/')

                    if store_2_open_bal:
                        store_bal_2 = Decimal(str(store_2_open_bal)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                    else:
                        store_bal_2 = Decimal("0.00")
                    
                    if store_3_open_bal:
                        store_bal_3 = Decimal(str(store_3_open_bal)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                    else:
                        store_bal_3 = Decimal("0.00")
                    
                    if re_order:
                        re_stock_decimal = Decimal(str(re_order)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
                    else:
                        re_stock_decimal = Decimal("0.00")

                    sum_of_opening = store_bal_1 + store_bal_2 + store_bal_3

                    count_cate_obj = data_filter_user_wise(request, Category , Control_Account=get_cate).order_by('-Code').first()
                    count_prodMaster_obj = data_filter_user_wise(request,  ProductMaster , category=get_cate).order_by('-Code').first()

                    item_code = code_increment("PM-" , get_cate.Code , count_cate_obj , count_prodMaster_obj)
                    
                    create_items =  ProductMaster.objects.create(
                        Code=item_code,
                        user=request.user,
                        branche=get_emp.branche,
                        category=get_cate,
                        item_name=prod_name,
                        pri_uom=get_unit_1,
                        sec_uom=get_unit_2,
                        Purchase_Price=float(p_price),
                        sales_Price=float(s_price),
                        purchase_party=product_vendor,
                        Opening_Balance=sum_of_opening,
                        re_order_level=re_stock_decimal,
                        price_list="Retail",
                        status="Active",
                        
                    )

                    if get_store_1:
                        UnitListProductMaster.objects.create(
                            product_master=create_items,
                            unit=get_store_1,
                            Opening_Balance_1=store_bal_1
                        )

                    if get_store_2:
                        UnitListProductMaster.objects.create(
                            product_master=create_items,
                            unit=get_store_2,
                            Opening_Balance_1=store_bal_2
                        )

                    if get_store_3:
                        UnitListProductMaster.objects.create(
                            product_master=create_items,
                            unit=get_store_3,
                            Opening_Balance_1=store_bal_3
                        )

                except Exception as e: 
                    messages.error(request , f"{e}")
                    return redirect('/api/upload_inventory_file/')


            messages.success(request , 'Your Inventory File has been Successfully Uploaded')
            return redirect(f'/app/category/')

        return render(request , 'admin/bulk_upload_inventory.html' )
    else:
        return HttpResponse("Not Found")






from django.views.decorators.http import require_GET
from .models import Category, ProductMaster



@require_GET
def get_category_children(request):
    """Fetch child categories and products for a given category ID"""
    category_id = request.GET.get('id')
    
    if not category_id:
        return JsonResponse({'error': 'Category ID required'}, status=400)
    
    try:
        category = data_filter_user_wise(request, Category , id=category_id).get(id=category_id)
    except Category.DoesNotExist:
        return JsonResponse({'error': 'Category not found'}, status=404)
    
    # Get child categories
    child_categories = data_filter_user_wise(request, Category , Control_Account=category)
    
    # Get products in this category
    products = data_filter_user_wise(request, ProductMaster , category=category)
    
    # Serialize data
    data = {
        'category_id': category.id,
        'children': [
            {
                'id': c.id,
                'code': c.Code,
                'name': c.Account_Title,
            }
            for c in child_categories
        ],
        'products': [
            {
                'id': p.id,
                'code': p.Code,
                'name': p.item_name,
                'stock': p.current_stock(),
                're_order_level': p.re_order_level
            }
            for p in products
        ]
    }
    
    return JsonResponse(data)




# Simple view to show popup
@login_required
def expense_popup(request):
    return render(request, 'admin/expense_popup.html')

# Simple API to get accounts
@login_required
def expense_accounts_api(request):
    type = request.GET.get('type', '')
    
    # Get cash/bank accounts
    if type == 'Bank':
        accounts = data_filter_user_wise(request, OpenAccount, 
                                        Nature__Account_Title="Bank", Status="Active")
    elif type == 'Cash':
        accounts = data_filter_user_wise(request, OpenAccount, 
                                        Nature__Account_Title="Cash in hand", Status="Active")
    else:
        accounts = []
    
    # Get expense accounts
    expense_accounts = data_filter_user_wise(request, OpenAccount, 
                                            Account_type="Expense", Status="Active")
    
    return JsonResponse({
        'success': True,
        'accounts': list(accounts.values('id', 'Code', 'Account_Name')),
        'expense_accounts': list(expense_accounts.values('id', 'Code', 'Account_Name'))
    })

# Simple API to save expenses
@csrf_exempt
@login_required
@transaction.atomic
def save_expense_api(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Invalid method'})
    
    try:
        data = json.loads(request.body)
        emp = Employee.objects.get(user=request.user, status="Active")
        
        # Get account
        account = OpenAccount.objects.get(id=data['account'], Status="Active")
        
        # Create voucher
        if data['type'] == 'Bank':
            voucher = BankBook.objects.create(
                user=request.user, branche=emp.branche,
                Account=account, Description=data.get('description', ''),
                Voucher_Method='Payment Voucher', Date=data['date']
            )
            TransModel = BankVoucherTransaction
        else:
            voucher = CashBook.objects.create(
                user=request.user, branche=emp.branche,
                Account=account, Description=data.get('description', ''),
                Voucher_Method='Payment Voucher', Date=data['date']
            )
            TransModel = CashVoucherTransaction
        
        # Create transactions
        for exp in data['expenses']:
            exp_acc = OpenAccount.objects.get(id=exp['account'], Status="Active")
            TransModel.objects.create(
                user=request.user, branche=emp.branche,
                voucher=voucher, account=exp_acc,
                amount=exp['amount'], description=exp.get('narration', ''),
                date=data['date']
            )
        
        code = voucher.Bank_Voucher_code if data['type'] == 'Bank' else voucher.cash_Voucher_code
        return JsonResponse({'success': True, 'voucher_code': code})
        
    except Exception as e:
        return JsonResponse({'success': False, 'message': str(e)})




@login_required
def pos_sale_expense_popup(request):
    """Render POS sale expense popup"""
    return render(request, 'admin/pos_sale_expense_popup.html')




@login_required
def pos_session_details_api(request):
    """API to get POS session details with sales and expenses"""
    session_code = request.GET.get('session_code')
    
    if not session_code:
        return JsonResponse({'success': False, 'message': 'Session code required'})
    
    try:
        session = data_filter_user_wise(request, POSSession, session_code=session_code).get(session_code=session_code)
    except POSSession.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Session not found'})
    
    # ─── Get Sales (SALE only) ──────────────────────────────────────────────
    total_sale_amount = 0
    sales = data_filter_user_wise(request, POSInvoice, session=session, invoice_type='SALE')
    sales_data = []
    for sale in sales:
        sales_data.append({
            'id': sale.id,
            'invoice_number': sale.invoice_number,
            'customer': sale.customer.Account_Name if sale.customer else None,
            'customer_name': sale.customer_name,
            'invoice_type': sale.invoice_type,
            'payment_method': sale.payment_method,
            'net_total': str(sale.sum_of_net_total_num()),
            'date': sale.invoice_date.strftime('%Y-%m-%d %H:%M'),
        })
        total_sale_amount += sale.sum_of_net_total_num()
    
    # ─── Get Sale Returns (SALE RETURN only) ────────────────────────────────
    total_return_amount = 0
    returns = data_filter_user_wise(request, POSInvoice, session=session, invoice_type='SALE RETURN')
    returns_data = []
    for ret in returns:
        returns_data.append({
            'id': ret.id,
            'invoice_number': ret.invoice_number,
            'customer': ret.customer.Account_Name if ret.customer else None,
            'customer_name': ret.customer_name,
            'invoice_type': ret.invoice_type,
            'payment_method': ret.payment_method,
            'net_total': str(ret.sum_of_net_total_num()),
            'date': ret.invoice_date.strftime('%Y-%m-%d %H:%M'),
        })
        total_return_amount += ret.sum_of_net_total_num()
    
    # ─── Get Items for Sales ────────────────────────────────────────────────
    items_data = []
    for sale in sales:
        items = data_filter_user_wise(request, POSInvoiceItem, invoice=sale)
        for item in items:
            items_data.append({
                'invoice_id': sale.id,
                'product_name': item.product.item_name,
                'product_code': item.product.Code,
                'store': item.store.unit_name if item.store else None,
                'quantity': str(item.quantity),
                'unit_price': str(item.Total_Net_total_num()),
                'uom': item.product.pri_uom.unit_value if item.product.pri_uom else None,
                'invoice_type': 'SALE',
            })
    
    # ─── Get Items for Returns ──────────────────────────────────────────────
    for ret in returns:
        items = data_filter_user_wise(request, POSInvoiceItem, invoice=ret)
        for item in items:
            items_data.append({
                'invoice_id': ret.id,
                'product_name': item.product.item_name,
                'product_code': item.product.Code,
                'store': item.store.unit_name if item.store else None,
                'quantity': str(item.quantity),
                'unit_price': str(item.Total_Net_total_num()),
                'uom': item.product.pri_uom.unit_value if item.product.pri_uom else None,
                'invoice_type': 'SALE RETURN',
            })
    
    # ─── Get Expenses (Summary Only) ───────────────────────────────────────
    bank_expenses = data_filter_user_wise(request, BankVoucherTransaction)
    bank_expenses = bank_expenses.filter(description__icontains=session_code).select_related('account')
    
    cash_expenses = data_filter_user_wise(request, CashVoucherTransaction)
    cash_expenses = cash_expenses.filter(description__icontains=session_code).select_related('account')
    
    # Group expenses by account - Summary only
    expense_summary = {}
    total_expense = 0
    
    for exp in bank_expenses:
        account_name = exp.account.Account_Name if exp.account else 'Unknown'
        if account_name not in expense_summary:
            expense_summary[account_name] = []
        expense_summary[account_name].append({
            'amount': str(exp.amount),
        })
        total_expense += float(exp.amount)
    
    for exp in cash_expenses:
        account_name = exp.account.Account_Name if exp.account else 'Unknown'
        if account_name not in expense_summary:
            expense_summary[account_name] = []
        expense_summary[account_name].append({
            'amount': str(exp.amount),
        })
        total_expense += float(exp.amount)
    
    # ─── Calculate Summary ──────────────────────────────────────────────────
    # Net = Total Sales - Total Returns - Total Expenses
    net_total = float(total_sale_amount) - float(total_return_amount) - float(total_expense)
    
    return JsonResponse({
        'success': True,
        'session': {
            'session_code': session.session_code,
            'user': session.user.username if session.user else None,
            'branche': session.branche.Branche_Name if session.branche else None,
            'start_date': session.start_date.strftime('%Y-%m-%d %H:%M') if session.start_date else None,
            'status': session.status,
            'opening_cash': str(session.opening_cash),
            'closing_cash': str(session.closing_cash) if session.closing_cash else None,
        },
        'sales': sales_data,
        'returns': returns_data,  # New separate field for returns
        'items': items_data,
        'expenses': expense_summary,
        'summary': {
            'total_sale': str(total_sale_amount),
            'total_return': str(total_return_amount),
            'total_expense': str(total_expense),
            'net': str(net_total),
        }
    })






# ------------------------------------------------------------
# 1. AJAX picker endpoint
# ------------------------------------------------------------
@login_required
def stock_transfer_picker_api(request):
    """
    Returns a paginated list of Active products (visible to the user)
    along with their current stock at the given store.

    Query params:
        store_id   : CompanyUnits id (required)
        q          : search term (matches item_name OR Code)
        page       : 1-based page number (default 1)
        page_size  : items per page (default 100, max 200)
    """
    if request.headers.get('X-Requested-With') != 'XMLHttpRequest':
        return JsonResponse(
            {'success': False, 'error': 'Invalid request'}, status=400
        )

    store_id = request.GET.get('store_id')
    query = (request.GET.get('q') or '').strip()

    try:
        page = max(1, int(request.GET.get('page', 1)))
    except (TypeError, ValueError):
        page = 1

    try:
        page_size = int(request.GET.get('page_size', 100))
    except (TypeError, ValueError):
        page_size = 100
    page_size = min(200, max(10, page_size))

    if not store_id:
        return JsonResponse(
            {'success': False, 'error': 'store_id required'}, status=400
        )

    store = data_filter_user_wise(request, CompanyUnits, id=store_id).first()
    if not store:
        return JsonResponse(
            {'success': False, 'error': 'Invalid or unauthorized store'},
            status=404
        )

    # Base queryset: user-visible, Active products
    qs = data_filter_user_wise(request, ProductMaster).filter(status='Active')

    if query:
        qs = qs.filter(
            Q(item_name__icontains=query) | Q(Code__icontains=query)
        )

    qs = qs.order_by('item_name')

    paginator = Paginator(qs, page_size)
    try:
        page_obj = paginator.page(page)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages if paginator.num_pages else 1)

    results = []
    for product in page_obj.object_list:
        try:
            current_stock = item_store_wise_current_stock(
                request, product, store_filter=store.id
            )
        except Exception:
            current_stock = 0

        results.append({
            'id':        product.id,
            'code':      product.Code or '',
            'name':      product.item_name or '',
            'uom_pri':   product.pri_uom.unit_value if product.pri_uom else '',
            'uom_sec':   product.sec_uom.unit_value if product.sec_uom else '',
            'available': float(current_stock or 0),
        })

    return JsonResponse({
        'success':     True,
        'results':     results,
        'total_count': paginator.count,
        'page':        page_obj.number,
        'num_pages':   paginator.num_pages,
    })


# ------------------------------------------------------------
# 2. ADD
# ------------------------------------------------------------
@login_required
def stock_transfer_add(request):
    """
    Handles:
      - GET  : (normally admin renders the add form; this is a safe redirect)
      - POST : create StockTransfer + line items + ledger sync

    POST fields (parallel arrays, one entry per selected row):
        store_from, store_to, date, comment, attachment
        product[], qty_pri[], qty_sec[], description[]
    """
    if request.method != 'POST':
        # Normally the admin's add_view renders the form template.
        # If someone hits this URL directly with GET, just send them back.
        return redirect('/app/stocktransfer/add/')

    # ---------- 0. Employee / branch ----------
    try:
        emp = Employee.objects.get(user=request.user, status='Active')
    except Employee.DoesNotExist:
        messages.error(request, "Employee profile not found or inactive.")
        return redirect('/app/stocktransfer/add/')

    # ---------- 1. Read + validate header ----------
    store_from_id = request.POST.get('store_from')
    store_to_id   = request.POST.get('store_to')
    date_value    = request.POST.get('date')
    comment       = (request.POST.get('comment') or '').strip()

    if not store_from_id or not store_to_id:
        messages.error(request, "From-Store and To-Store are required.")
        return redirect('/app/stocktransfer/add/')

    if store_from_id == store_to_id:
        messages.error(request, "From-Store and To-Store must be different.")
        return redirect('/app/stocktransfer/add/')

    store_from = data_filter_user_wise(
        request, CompanyUnits, id=store_from_id
    ).first()
    store_to = data_filter_user_wise(
        request, CompanyUnits, id=store_to_id
    ).first()

    if not store_from or not store_to:
        messages.error(request, "Invalid or unauthorized store selected.")
        return redirect('/app/stocktransfer/add/')

    # ---------- 2. Read line items ----------
    products     = request.POST.getlist('product')
    qty_pris     = request.POST.getlist('qty_pri')
    qty_secs     = request.POST.getlist('qty_sec')
    descriptions = request.POST.getlist('description')

    if not products:
        messages.error(request, "Please select at least one item to transfer.")
        return redirect('/app/stocktransfer/add/')

    # Pre-validate so we don't create a half-broken voucher
    prepared = []          # list of dicts ready to save
    errors   = []
    seen_ids = set()

    for idx, prod_id in enumerate(products):
        if not prod_id:
            continue

        if prod_id in seen_ids:
            continue   # ignore accidental duplicates
        seen_ids.add(prod_id)

        product = data_filter_user_wise(
            request, ProductMaster, id=prod_id
        ).first()
        if not product:
            errors.append(f"[{prod_id}] product not found / not authorized")
            continue

        # qty_pri
        try:
            qty_pri = Decimal((qty_pris[idx] if idx < len(qty_pris) else '0') or '0')
        except (InvalidOperation, ValueError):
            qty_pri = Decimal('0')

        if qty_pri <= 0:
            errors.append(f"{product.item_name}: qty_pri must be > 0")
            continue

        # qty_sec (optional)
        try:
            qty_sec = Decimal((qty_secs[idx] if idx < len(qty_secs) else '0') or '0')
        except (InvalidOperation, ValueError):
            qty_sec = Decimal('0')

        # stock check at From-Store
        try:
            available = Decimal(str(
                item_store_wise_current_stock(
                    request, product, store_filter=store_from.id
                ) or 0
            ))
        except Exception:
            available = Decimal('0')

        if qty_pri > available:
            errors.append(
                f"{product.item_name}: requested {qty_pri}, "
                f"available {available}"
            )
            continue

        desc = ''
        if idx < len(descriptions):
            desc = (descriptions[idx] or '').strip()

        prepared.append({
            'product':     product,
            'qty_pri':     qty_pri,
            'qty_sec':     qty_sec,
            'description': desc,
        })

    if not prepared:
        messages.error(
            request,
            "No valid items to transfer. " + ("; ".join(errors) if errors else "")
        )
        return redirect('/app/stocktransfer/add/')

    # ---------- 3. Create the header ----------
    transfer = StockTransfer.objects.create(
        user=request.user,
        branche=emp.branche,
        Store_from=store_from,
        Store_to=store_to,
        date=date_value or timezone.now().date(),
        comment=comment,
        Attachment=request.FILES.get('attachment'),
    )

    # ---------- 4. Create line items (each save() syncs StockLadger) ----------
    for row in prepared:
        StockTransferLineItem.objects.create(
            user=request.user,
            branche=emp.branche,
            transfer=transfer,
            product=row['product'],
            product_description=row['description'],
            quantity_pri=row['qty_pri'],
            UOM_pri=row['product'].pri_uom,
            quantity_sec=row['qty_sec'],
            UOM_sec=row['product'].sec_uom,
        )

    # ---------- 5. Surface any partial warnings ----------
    if errors:
        messages.warning(
            request,
            "Some items were skipped: " + "; ".join(errors)
        )

    messages.success(
        request,
        f"Stock Transfer {transfer.Voucher_Code} created successfully."
    )

    # ---------- 6. Redirect based on submit button ----------
    if '_save_print' in request.POST:
        return redirect(f'/api/stock_transfer_print/{transfer.id}/')
    if '_addanother' in request.POST:
        return redirect('/app/stocktransfer/add/')
    if '_continue' in request.POST:
        return redirect(f'/app/stocktransfer/{transfer.id}/change/')
    return redirect('/app/stocktransfer/')


# ------------------------------------------------------------
# 3. UPDATE
# ------------------------------------------------------------
@login_required
def stock_transfer_update(request, pk):
    """
    Replace header + line items, rebuild the StockLadger rows.
    """
    transfer = data_filter_user_wise(request, StockTransfer, id=pk).first()
    if not transfer:
        raise Http404

    if request.method != 'POST':
        return redirect(f'/app/stocktransfer/{transfer.id}/change/')

    # ---------- 0. Employee / branch ----------
    try:
        emp = Employee.objects.get(user=request.user, status='Active')
    except Employee.DoesNotExist:
        messages.error(request, "Employee profile not found.")
        return redirect(f'/app/stocktransfer/{transfer.id}/change/')

    # ---------- 1. Header ----------
    store_from_id = request.POST.get('store_from')
    store_to_id   = request.POST.get('store_to')

    if not store_from_id or not store_to_id:
        messages.error(request, "From-Store and To-Store are required.")
        return redirect(f'/app/stocktransfer/{transfer.id}/change/')

    if store_from_id == store_to_id:
        messages.error(request, "From-Store and To-Store must be different.")
        return redirect(f'/app/stocktransfer/{transfer.id}/change/')

    store_from = data_filter_user_wise(
        request, CompanyUnits, id=store_from_id
    ).first()
    store_to = data_filter_user_wise(
        request, CompanyUnits, id=store_to_id
    ).first()

    if not store_from or not store_to:
        messages.error(request, "Invalid store selected.")
        return redirect(f'/app/stocktransfer/{transfer.id}/change/')

    # ---------- 2. Line items ----------
    products     = request.POST.getlist('product')
    qty_pris     = request.POST.getlist('qty_pri')
    qty_secs     = request.POST.getlist('qty_sec')
    descriptions = request.POST.getlist('description')

    if not products:
        messages.error(request, "Please select at least one item.")
        return redirect(f'/app/stocktransfer/{transfer.id}/change/')

    prepared = []
    errors   = []
    seen_ids = set()

    for idx, prod_id in enumerate(products):
        if not prod_id or prod_id in seen_ids:
            continue
        seen_ids.add(prod_id)

        product = data_filter_user_wise(
            request, ProductMaster, id=prod_id
        ).first()
        if not product:
            errors.append(f"[{prod_id}] product not found")
            continue

        try:
            qty_pri = Decimal((qty_pris[idx] if idx < len(qty_pris) else '0') or '0')
        except (InvalidOperation, ValueError):
            qty_pri = Decimal('0')
        if qty_pri <= 0:
            errors.append(f"{product.item_name}: qty_pri must be > 0")
            continue

        try:
            qty_sec = Decimal((qty_secs[idx] if idx < len(qty_secs) else '0') or '0')
        except (InvalidOperation, ValueError):
            qty_sec = Decimal('0')

        # We'll check stock AFTER removing the old ledger entries so the
        # user isn't blocked by their own previous transfer.
        desc = (descriptions[idx] if idx < len(descriptions) else '') or ''

        prepared.append({
            'product':     product,
            'qty_pri':     qty_pri,
            'qty_sec':     qty_sec,
            'description': desc.strip(),
        })

    if not prepared:
        messages.error(
            request,
            "No valid items. " + ("; ".join(errors) if errors else "")
        )
        return redirect(f'/app/stocktransfer/{transfer.id}/change/')

    # ---------- 3. Delete old line items + their ledger rows ----------
    old_line_ids = list(transfer.line_items.values_list('id', flat=True))
    if old_line_ids:
        ct = ContentType.objects.get_for_model(StockTransferLineItem)
        StockLadger.objects.filter(
            voucher_type=ct,
            voucher_id__in=old_line_ids
        ).delete()
        transfer.line_items.all().delete()

    # ---------- 4. Update header ----------
    transfer.Store_from = store_from
    transfer.Store_to   = store_to
    transfer.date       = request.POST.get('date') or transfer.date
    transfer.comment    = (request.POST.get('comment') or '').strip()
    if request.FILES.get('attachment'):
        transfer.Attachment = request.FILES['attachment']
    transfer.save()

    # ---------- 5. Stock check now that old rows are gone ----------
    final_rows = []
    for row in prepared:
        try:
            available = Decimal(str(
                item_store_wise_current_stock(
                    request, row['product'], store_filter=store_from.id
                ) or 0
            ))
        except Exception:
            available = Decimal('0')

        if row['qty_pri'] > available:
            errors.append(
                f"{row['product'].item_name}: requested {row['qty_pri']}, "
                f"available {available}"
            )
            continue
        final_rows.append(row)

    # ---------- 6. Recreate line items ----------
    for row in final_rows:
        StockTransferLineItem.objects.create(
            user=request.user,
            branche=emp.branche,
            transfer=transfer,
            product=row['product'],
            product_description=row['description'],
            quantity_pri=row['qty_pri'],
            UOM_pri=row['product'].pri_uom,
            quantity_sec=row['qty_sec'],
            UOM_sec=row['product'].sec_uom,
        )

    if errors:
        messages.warning(request, "Some items skipped: " + "; ".join(errors))
    else:
        messages.success(request, "Stock Transfer updated successfully.")

    if '_save_print' in request.POST:
        return redirect(f'/api/stock_transfer_print/{transfer.id}/')
    if '_addanother' in request.POST:
        return redirect('/app/stocktransfer/add/')
    if '_continue' in request.POST:
        return redirect(f'/app/stocktransfer/{transfer.id}/change/')
    return redirect('/app/stocktransfer/')


# ------------------------------------------------------------
# 4. DELETE
# ------------------------------------------------------------
@login_required
def stock_transfer_delete(request, pk):
    transfer = data_filter_user_wise(request, StockTransfer, id=pk).first()
    if not transfer:
        raise Http404

    line_ids = list(transfer.line_items.values_list('id', flat=True))
    if line_ids:
        ct = ContentType.objects.get_for_model(StockTransferLineItem)
        StockLadger.objects.filter(
            voucher_type=ct,
            voucher_id__in=line_ids
        ).delete()

    code = transfer.Voucher_Code
    transfer.delete()

    messages.success(request, f"Stock Transfer {code} deleted.")
    return redirect('/app/stocktransfer/')


# ------------------------------------------------------------
# 5. PRINT
# ------------------------------------------------------------
@login_required
def stock_transfer_print(request, pk):
    transfer = data_filter_user_wise(request, StockTransfer, id=pk).first()
    if not transfer:
        raise Http404

    return render(request, 'admin/stock_transfer_print.html', {
        'transfer': transfer,
        'items':    transfer.line_items.select_related(
            'product', 'UOM_pri', 'UOM_sec'
        ).all(),
    })












# ==================  AHMED CODE START ========================= 




# app/views.py
from django.shortcuts import get_object_or_404, render
from app.models import EpsonJob, Employee, Company, data_filter_user_wise


def epson_job_print_html(request, job_id):
    """Render a printable HTML page — user prints to PDF via browser (Ctrl+P)."""

    job = get_object_or_404(
        data_filter_user_wise(request, EpsonJob),
        id=job_id
    )

    # -------- Company info for header --------
    com = None
    try:
        emp = Employee.objects.get(user=request.user)
        com = emp.branche.Branch_Company if emp.branche else None
    except Employee.DoesNotExist:
        com = None
    if com is None:
        com = Company.objects.first()

    context = {
        'job': job,
        'history': job.history.all().order_by('id'),

        'company_name':       com.Company_Name if com else 'Company',
        'company_logo':       com.logo.url if (com and com.logo) else '/media/app/image/no_image.jpg',
        'company_color':      com.Color if com else '#f0a800',
        'company_text_color': com.Text_Color if com else '#000000',
        'company_address':    com.address if com else '',
        'company_email':      com.email if com else '',
        'company_phone':      com.contact_phone if com else '',
        'company_domain':     com.doamin if com else '',
        'admin_url': ADMIN_LINK
    }

    return render(request, 'admin/epson_job_print.html', context)









def cylinder_print_html(request, cyl_id):
    cyl = get_object_or_404(data_filter_user_wise(request, Cylinder), id=cyl_id)

    com = None
    try:
        emp = Employee.objects.get(user=request.user)
        com = emp.branche.Branch_Company if emp.branche else None
    except Employee.DoesNotExist:
        com = None
    if com is None:
        com = Company.objects.first()

    context = {
        'cyl': cyl,
        'company_name':       com.Company_Name if com else 'Company',
        'company_logo':       com.logo.url if (com and com.logo) else '/media/app/image/no_image.jpg',
        'company_color':      com.Color if com else '#f0a800',
        'company_text_color': com.Text_Color if com else '#000000',
        'company_address':    com.address if com else '',
        'company_email':      com.email if com else '',
        'company_phone':      com.contact_phone if com else '',
        'admin_url':          ADMIN_LINK,
    }
    return render(request, 'admin/cylinder_print.html', context)



def purchase_request_print_html(request, pr_id):
    pr = get_object_or_404(data_filter_user_wise(request, PurchaseRequest), id=pr_id)

    com = None
    try:
        emp = Employee.objects.get(user=request.user)
        com = emp.branche.Branch_Company if emp.branche else None
    except Employee.DoesNotExist:
        com = None
    if com is None:
        com = Company.objects.first()

    context = {
        'pr': pr,
        'items': pr.items.select_related('product', 'uom', 'uom2').all(),
        'company_name':       com.Company_Name if com else 'Company',
        'company_logo':       com.logo.url if (com and com.logo) else '/media/app/image/no_image.jpg',
        'company_color':      com.Color if com else '#f0a800',
        'company_text_color': com.Text_Color if com else '#000000',
        'company_address':    com.address if com else '',
        'company_email':      com.email if com else '',
        'company_phone':      com.contact_phone if com else '',
        'admin_url':          ADMIN_LINK,
    }
    return render(request, 'admin/purchase_request_print.html', context)



from django.http import JsonResponse
from app.models import PurchaseRequest  # (already imported at top if you imported models*)

def purchase_order_print_html(request, po_id):
    po = get_object_or_404(data_filter_user_wise(request, PurchaseOrder), id=po_id)

    com = None
    try:
        emp = Employee.objects.get(user=request.user)
        com = emp.branche.Branch_Company if emp.branche else None
    except Employee.DoesNotExist:
        com = None
    if com is None:
        com = Company.objects.first()

    items = po.items.select_related('product', 'uom', 'uom2').all()

    context = {
        'po': po,
        'items': items,
        'total_gross': po.Total_Gross(),
        'total_discount': po.Total_Discount(),
        'total_tax': po.Total_Tax(),
        'total_net': po.Total_Net(),
        'company_name':       com.Company_Name if com else 'Company',
        'company_logo':       com.logo.url if (com and com.logo) else '/media/app/image/no_image.jpg',
        'company_color':      com.Color if com else '#f0a800',
        'company_text_color': com.Text_Color if com else '#000000',
        'company_address':    com.address if com else '',
        'company_email':      com.email if com else '',
        'company_phone':      com.contact_phone if com else '',
        'admin_url':          ADMIN_LINK,
    }
    return render(request, 'admin/purchase_order_print.html', context)


def pr_items_json(request, pr_id):
    """Return PurchaseRequest items + header data as JSON for auto-populating PO."""
    pr = data_filter_user_wise(request, PurchaseRequest, id=pr_id).first()
    if not pr:
        return JsonResponse({'ok': False, 'msg': 'Not found'}, status=404)

    # Optional: exclude current PO from "already ordered" calculation
    # (used by update page so the current PO's qty doesn't count against itself)
    exclude_po_id = request.GET.get('exclude_po')

    items = []
    for it in pr.items.select_related(
        'product', 'product__pri_uom', 'product__sec_uom'
    ).all():
        product = it.product
        if not product:
            continue

        # ── Compute remaining qty EXCLUDING this PO (for update mode) ──
        already_qs = PurchaseOrderItem.objects.filter(
            order__purchase_request=pr,
            product_id=it.product_id,
        )
        if exclude_po_id:
            already_qs = already_qs.exclude(order_id=exclude_po_id)

        already_qty = already_qs.aggregate(
            total=Sum('qty')
        )['total'] or 0

        remaining_qty = float(it.qty) - float(already_qty)

        if remaining_qty <= 0:
            continue

        items.append({
            'request_no':   pr.request_id,
            'product_id':   it.product_id,
            'product_code': it.product_code or (product.Code if product else ''),
            'product_name': product.item_name if product else '',
            'description':  it.product_description or '',
            'qty':          remaining_qty,
            'max_qty':      remaining_qty,          # ⬅️ for JS cap
            'qty2':         float(it.qty2 or 0),
            'uom_id':       product.pri_uom_id if product else None,
            'uom2_id':      product.sec_uom_id if product else None,
            'rate':         0,
        })

    # ── Header autofill ──
    header = {
        'party_account_id':   pr.requested_supplier_id or '',
        'party_account_name': (
            f"{pr.requested_supplier.Account_Name}"
            + (f" | {pr.requested_supplier.Code}" if pr.requested_supplier.Code else "")
            if pr.requested_supplier else ''
        ),
        'party_ref':          pr.reference or pr.request_id or '',
        'order_type':         pr.req_type or '',
        'comments':           pr.remarks or '',
    }

    return JsonResponse({'ok': True, 'items': items, 'header': header})




def get_po_items_json(request, po_id):
    """Return Purchase Order items + header as JSON for auto-populating Challan."""
    po = data_filter_user_wise(request, PurchaseOrder, id=po_id).first()
    if not po:
        return JsonResponse({'ok': False, 'msg': 'Purchase Order not found'}, status=404)

    if po.is_challan_closed():
        return JsonResponse({
            'ok': False,
            'msg': 'This Purchase Order is already closed (>= 95% qty billed).'
        }, status=400)

    exclude_challan_id = request.GET.get('exclude_challan')

    default_store = data_filter_user_wise(request, CompanyUnits).first()
    default_store_id = default_store.id if default_store else None

    items = []
    for it in po.items.select_related('product', 'uom', 'uom2').all():
        already_qs = ExternalChallanItem.objects.filter(
            purchase_order=po,
            product=it.product,
        )
        if exclude_challan_id:
            already_qs = already_qs.exclude(challan_id=exclude_challan_id)

        already_billed = already_qs.aggregate(total=Sum('qty'))['total'] or 0

        remaining_qty = float(it.qty) - float(already_billed)
        if remaining_qty <= 0:
            continue

        items.append({
            'po_id':        po.id,
            'po_no':        po.po_no,
            'product_id':   it.product_id,
            'product_code': it.product_code or (it.product.Code if it.product else ''),
            'product_name': it.product.item_name if it.product else '',
            'description':  it.product_description or '',
            'qty':          remaining_qty,
            'max_qty':      remaining_qty,
            'qty2':         float(it.qty2 or 0),
            'uom_id':       it.uom_id,
            'uom2_id':      it.uom2_id,
            'store_id':     default_store_id,
            'gatepass_no':  '',
        })

    # ── Header autofill payload ──────────────────────────────
    header = {
        'party_account_id':   po.party_account_id or '',
        'party_account_name': (
            f"{po.party_account.Account_Name}"
            + (f" | {po.party_account.Code}" if po.party_account and po.party_account.Code else "")
            if po.party_account else ''
        ),
        'reference':          po.party_ref or po.po_no or '',
        'comments':           po.comments or '',
    }

    return JsonResponse({'ok': True, 'items': items, 'header': header})




def external_challan_print_html(request, ch_id):
    ch = get_object_or_404(data_filter_user_wise(request, ExternalChallan), id=ch_id)
    
    com = None
    try:
        emp = Employee.objects.get(user=request.user)
        com = emp.branche.Branch_Company if emp.branche else None
    except Employee.DoesNotExist:
        pass
    if com is None:
        com = Company.objects.first()

    context = {
        'challan': ch,
        'items': ch.items.select_related('product', 'uom', 'uom2', 'store', 'purchase_order').all(),
        'company_name':       com.Company_Name if com else 'Company',
        'company_logo':       com.logo.url if (com and com.logo) else '/media/app/image/no_image.jpg',
        'company_color':      com.Color if com else '#f0a800',
        'company_text_color': com.Text_Color if com else '#000000',
        'company_address':    com.address if com else '',
        'company_email':      com.email if com else '',
        'company_phone':      com.contact_phone if com else '',
        'admin_url':          ADMIN_LINK,
    }
    return render(request, 'admin/external_challan_print.html', context)




def add_quick_layer_json(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()
            
            if not name:
                return JsonResponse({'ok': False, 'msg': 'Name cannot be empty.'})
            
            # Check if it already exists
            if Layer.objects.filter(name__iexact=name).exists():
                return JsonResponse({'ok': False, 'msg': 'Layer already exists.'})
                
            new_layer = Layer.objects.create(name=name)
            return JsonResponse({'ok': True, 'id': new_layer.id, 'name': new_layer.name})
            
        except Exception as e:
            return JsonResponse({'ok': False, 'msg': str(e)})
            
    return JsonResponse({'ok': False, 'msg': 'Invalid request'})
    

def get_external_challan_items_json(request, ch_id):
    """
    AJAX: return External Challan items + header for auto-populating
    Purchase Invoice (is_stock=No).
    """
    ch = data_filter_user_wise(request, ExternalChallan, id=ch_id).first()
    if not ch:
        return JsonResponse({'ok': False, 'msg': 'Challan not found'}, status=404)

    # Party validation (only if provided)
    party_id = request.GET.get('party_id')
    if party_id and party_id not in ('', 'None', 'null'):
        if str(ch.party_account_id) != str(party_id):
            party_name = ch.party_account.Account_Name if ch.party_account else "—"
            return JsonResponse({
                'ok': False,
                'msg': f'Selected Vendor does not match this Challan\'s party ({party_name}).'
            }, status=400)

    items = []
    for it in ch.items.select_related(
        'product', 'uom', 'uom2', 'store', 'purchase_order'
    ).all():
        product = it.product
        if not product:
            continue

        qty  = float(it.qty  or 0)
        qty2 = float(it.qty2 or 0)

        rate                 = float(product.Purchase_Price or 0)
        discount_percentage  = float(product.discount or 0)
        sales_tax_percentage = float(product.sales_tax or 0)

        if it.purchase_order:
            po_item = PurchaseOrderItem.objects.filter(
                order=it.purchase_order,
                product=it.product
            ).first()
            if po_item:
                rate                 = float(po_item.rate or 0)
                discount_percentage  = float(po_item.discount_percentage or 0)
                sales_tax_percentage = float(po_item.sales_tax_percentage or 0)

        gross_amount      = qty * rate
        discount_amount   = gross_amount * (discount_percentage / 100)
        taxable           = gross_amount - discount_amount
        sales_tax_amount  = taxable * (sales_tax_percentage / 100)
        net_amount        = taxable + sales_tax_amount

        store_id = it.store_id
        if not store_id:
            first_store = data_filter_user_wise(request, CompanyUnits).first()
            store_id = first_store.id if first_store else None

        items.append({
            'product_id':             product.id,
            'product_code':           it.product_code or product.Code or '',
            'product_name':           it.product_name or product.item_name or '',
            'store_id':               store_id,
            'qty':                    qty,
            'qty2':                   qty2,
            'uom_id':                 it.uom_id,
            'uom2_id':                it.uom2_id,
            'uom_label':              (it.uom.unit_value if it.uom else (product.pri_uom.unit_value if product.pri_uom else '')),
            'uom2_label':             (it.uom2.unit_value if it.uom2 else (product.sec_uom.unit_value if product.sec_uom else '')),
            'rate':                   rate,
            # ✅ match HTML names
            'discount_percentage':    discount_percentage,
            'disc_amount':            discount_amount,
            'sale_tax_percentage':    sales_tax_percentage,
            'sale_tax_amount':        sales_tax_amount,
            'further_tax_percentage': 0,
            'further_tax_amount':     0,
            'gross_amount':           gross_amount,
            'net_total':              net_amount,
            'description':            it.product_description or '',
        })

    # ── Header autofill ────────────────────────────────────────
    header = {
        'party_account_id':   ch.party_account_id or '',
        'party_account_name': (
            f"{ch.party_account.Account_Name}"
            + (f" | {ch.party_account.Code}" if ch.party_account and ch.party_account.Code else "")
            if ch.party_account else ''
        ),
        'date':     ch.date.strftime('%Y-%m-%d') if ch.date else '',
        'comments': ch.comments or '',
    }

    return JsonResponse({'ok': True, 'items': items, 'header': header})



# ============================================================
# CUSTOMER SEARCH API (for Epson Job form)
# ============================================================
from django.http import JsonResponse
from django.views.decorators.http import require_GET

@require_GET
def epson_customer_search(request):
    """
    AJAX endpoint: returns customers matching the search term.
    Usage:  /api/epson_customer_search/?q=ah
    """
    if not request.user.is_authenticated or not request.user.is_staff:
        return JsonResponse({'results': []}, status=403)

    query = request.GET.get('q', '').strip()

    # Require at least 1 character (change to 2 if you want stricter)
    if len(query) < 1:
        return JsonResponse({'results': []})

    # Branch-filtered base queryset (same rules as the rest of the app)
    customers = data_filter_user_wise(
        request, OpenAccount, Status="Active"
    ).filter(Account_Name__istartswith=query).order_by('Account_Name')[:50]

    results = [
        {
            'id': c.id,
            'text': f"{c.Account_Name}" + (f" | {c.Code}" if c.Code else ''),
            'name': c.Account_Name,
        }
        for c in customers
    ]
    return JsonResponse({'results': results})



@require_GET
def po_product_search(request):
    """AJAX search for Purchase Order product name."""
    if not request.user.is_authenticated or not request.user.is_staff:
        return JsonResponse({'results': []}, status=403)
    q = request.GET.get('q', '').strip()
    if len(q) < 1:
        return JsonResponse({'results': []})
    products = data_filter_user_wise(request, ProductMaster, status='Active')\
        .filter(Q(item_name__icontains=q) | Q(Code__icontains=q) | Q(category__Account_Title__icontains=q)).order_by('item_name')[:50]
    return JsonResponse({'results': [
        {'id': p.id, 'text': f"{p.item_name}" + (f" | {p.Code}" if p.Code else '')}
        for p in products
    ]})

@require_GET
def pr_product_search(request):
    """AJAX search for Purchase Request product name."""
    if not request.user.is_authenticated or not request.user.is_staff:
        return JsonResponse({'results': []}, status=403)
    q = request.GET.get('q', '').strip()
    if len(q) < 1:
        return JsonResponse({'results': []})
    products = data_filter_user_wise(request, ProductMaster, status='Active')\
        .filter(Q(item_name__icontains=q) | Q(Code__icontains=q) | Q(category__Account_Title__icontains=q)).order_by('item_name')[:50]
    return JsonResponse({'results': [
        {'id': p.id, 'text': f"{p.item_name}" + (f" | {p.Code}" if p.Code else '')}
        for p in products
    ]})


from django.http import JsonResponse
from django.views.decorators.http import require_GET

@require_GET
def po_vendor_search(request):
    """AJAX search for Purchase Order Party Account (Vendors)."""
    if not request.user.is_authenticated or not request.user.is_staff:
        return JsonResponse({'results': []}, status=403)
    q = request.GET.get('q', '').strip()
    if len(q) < 1:
        return JsonResponse({'results': []})
    vendors = data_filter_user_wise(request, OpenAccount, Account_type='Vendor', Status='Active')\
        .filter(Account_Name__istartswith=q).order_by('Account_Name')[:50]
    return JsonResponse({'results': [
        {'id': v.id, 'text': f"{v.Account_Name}" + (f" | {v.Code}" if v.Code else '')}
        for v in vendors
    ]})

@require_GET
def pr_supplier_search(request):
    """AJAX search for Purchase Request Requested Supplier (Vendors)."""
    if not request.user.is_authenticated or not request.user.is_staff:
        return JsonResponse({'results': []}, status=403)
    q = request.GET.get('q', '').strip()

    vendors = data_filter_user_wise(request, OpenAccount, Account_type='Vendor', Status='Active').filter(Account_Name__istartswith=q).order_by('Account_Name')[:50]
    return JsonResponse({'results': [
        {'id': v.id, 'text': f"{v.Account_Name}" + (f" | {v.Code}" if v.Code else '')}
        for v in vendors
    ]})

@require_GET
def po_purchase_request_search(request):
    """AJAX search for Purchase Request # dropdown inside Purchase Order form."""
    if not request.user.is_authenticated or not request.user.is_staff:
        return JsonResponse({'results': []}, status=403)
    q = request.GET.get('q', '').strip()
    if len(q) < 1:
        return JsonResponse({'results': []})
    prs = data_filter_user_wise(request, PurchaseRequest)\
        .filter(request_id__istartswith=q).order_by('-date')[:50]
    return JsonResponse({'results': [
        {'id': p.id, 'text': p.request_id}
        for p in prs
    ]})



from xhtml2pdf import pisa          # ✅ already installed, pure Python
from io import BytesIO


def sale_order_print(request, pk):
    """Sale Order ko PDF form mein render karta hai (xhtml2pdf)."""
    so = get_object_or_404(SaleOrder, pk=pk)

    # Branch-wise permission check
    try:
        allowed = data_filter_user_wise(request, SaleOrder, id=pk).exists()
        if not allowed:
            return HttpResponse("Not allowed", status=403)
    except Exception:
        pass

    company = None
    try:
        if so.branche and so.branche.Branch_Company:
            company = so.branche.Branch_Company
    except Exception:
        pass
    if company is None:
        company = Company.objects.first()

    items = so.items.select_related('product', 'uom', 'uom2').all()

    from decimal import Decimal
    totals = {
        'gross':    sum((i.gross_amount for i in items), Decimal('0')),
        'discount': sum((i.discount_amount for i in items), Decimal('0')),
        'tax':      sum((i.sales_tax_amount for i in items), Decimal('0')),
        'net':      sum((i.net_amount for i in items), Decimal('0')),
    }

    context = {
        'so': so,
        'items': items,
        'company': company,
        'totals': totals,
        'is_print': request.GET.get('print') == '1',
    }

    html = render_to_string('admin/sale_order_print.html', context, request=request)

    result = BytesIO()
    pdf = pisa.CreatePDF(html, dest=result)

    if pdf.err:
        return HttpResponse(f"PDF generation error: {pdf.err}", status=500)

    response = HttpResponse(result.getvalue(), content_type='application/pdf')
    filename = f"SaleOrder_{so.so_no}.pdf"
    response['Content-Disposition'] = f'inline; filename="{filename}"'
    return response



# ── Sale Order Search (for Sale Challan autocomplete) ──
@require_GET
def so_search(request):
    """
    AJAX autocomplete for Sale Orders.
    Used by Sale Challan form.
    """
    q = request.GET.get('q', '').strip()
    if not q:
        return JsonResponse({'results': []})

    try:
        qs = data_filter_user_wise(request, SaleOrder).filter(
            Q(so_no__icontains=q) | Q(customer__Account_Name__icontains=q)
        ).select_related('customer')[:20]
    except Exception:
        qs = SaleOrder.objects.filter(
            Q(so_no__icontains=q) | Q(customer__Account_Name__icontains=q)
        ).select_related('customer')[:20]

    results = []
    for so in qs:
        cust = so.customer.Account_Name if so.customer else ''
        results.append({
            'id': so.id,
            'text': f"{so.so_no} | {cust} | {so.date}",
            'so_no': so.so_no,
            'customer': cust,
        })
    return JsonResponse({'results': results})


# ── Customer Search (missing - used by sale_order.html) ──
@require_GET
def po_Customer_search(request):
    q = request.GET.get('q', '').strip()
    if not q:
        return JsonResponse({'results': []})

    try:
        qs = data_filter_user_wise(request, OpenAccount, Status='Active').filter(
            Q(Account_Name__icontains=q) | Q(Code__icontains=q)
        )[:20]
    except Exception:
        qs = OpenAccount.objects.filter(Status='Active').filter(
            Q(Account_Name__icontains=q) | Q(Code__icontains=q)
        )[:20]

    results = [
        {
            'id': obj.id,
            'text': f"{obj.Account_Name} | {obj.Code}",
            'name': obj.Account_Name,
            'code': obj.Code,
            'account_type': obj.Account_type or '',
        }
        for obj in qs
    ]
    return JsonResponse({'results': results})


# ── SO Items JSON (for Sale Challan auto-fill) ──
def so_items_json(request, so_id):
    """Return Sale Order items + header data as JSON for Sale Challan auto-fill."""
    if not so_id or so_id in ('', 'None', 'null', '0'):
        return JsonResponse({'ok': True, 'items': [], 'header': {}})

    so = data_filter_user_wise(request, SaleOrder, id=so_id).first()
    if not so:
        return JsonResponse({'ok': False, 'msg': 'Sale Order not found'}, status=404)

    # ✅ Optional exclude: update page ke liye apni hi challan ki qty ko exclude karo
    exclude_challan_id = request.GET.get('exclude_challan')

    items = []
    for it in so.items.select_related('product', 'uom', 'uom2').all():
        already_qs = SaleChallanItem.objects.filter(
            sale_order_item=it,
            challan__isnull=False,
        )
        if exclude_challan_id:
            already_qs = already_qs.exclude(challan_id=exclude_challan_id)

        already = already_qs.aggregate(total=Sum('qty'))['total'] or 0

        so_qty    = float(it.qty or 0)
        used_qty  = float(already or 0)
        remaining = so_qty - used_qty
        if remaining <= 0:
            continue

        items.append({
            'so_item_id':   it.id,
            'product_id':   it.product_id,
            'product_code': it.product_code or (it.product.Code if it.product else ''),
            'product_name': it.product_name or (it.product.item_name if it.product else ''),
            'description':  it.product_description or '',
            'qty':          remaining,
            'so_qty':       so_qty,
            'used_qty':     used_qty,
            'qty2':         float(it.qty2 or 0),
            'rate':         float(it.rate or 0),
            'disc_perc':    float(it.discount_percentage or 0),
            'disc_amt':     float(it.discount_amount or 0),
            'tax_perc':     float(it.sales_tax_percentage or 0),
            'tax_amt':      float(it.sales_tax_amount or 0),
            'gross':        float(it.gross_amount or 0),
            'net':          float(it.net_amount or 0),
        })

    earlier_challan = SaleChallan.objects.filter(
        sale_order=so
    ).exclude(store__isnull=True)
    if exclude_challan_id:
        earlier_challan = earlier_challan.exclude(id=exclude_challan_id)
    earlier_challan = earlier_challan.order_by('-id').first()

    if earlier_challan and earlier_challan.store_id:
        store_id = earlier_challan.store_id
    else:
        default_store = data_filter_user_wise(request, CompanyUnits).first()
        store_id = default_store.id if default_store else None

    header = {
        'customer_id':   so.customer_id,
        'customer_name': so.customer.Account_Name if so.customer else '',
        'customer_code': so.customer.Code if so.customer else '',
        'sale_order_id': so.id,
        'sale_order_no': so.so_no,
        'customer_ref':  so.customer_ref or '',
        'comments':      so.comments or '',
        'order_type':    so.order_type or 'Inventory Based',
        'store_id':      store_id,
    }


    return JsonResponse({'ok': True, 'items': items, 'header': header})


def sale_challan_print(request, pk):
    """Sale Challan PDF via xhtml2pdf."""
    ch = get_object_or_404(data_filter_user_wise(request, SaleChallan), pk=pk)

    company = None
    try:
        if ch.branche and ch.branche.Branch_Company:
            company = ch.branche.Branch_Company
    except Exception:
        pass
    if company is None:
        company = Company.objects.first()

    items = ch.items.select_related('product', 'uom', 'uom2').all()

    from decimal import Decimal
    totals = {
        'gross':    sum((i.gross_amount for i in items), Decimal('0')),
        'discount': sum((i.discount_amount for i in items), Decimal('0')),
        'tax':      sum((i.sales_tax_amount for i in items), Decimal('0')),
        'net':      sum((i.net_amount for i in items), Decimal('0')),
    }

    context = {
        'ch': ch,
        'items': items,
        'company': company,
        'totals': totals,
    }

    html = render_to_string('admin/sale_challan_print.html', context, request=request)

    result = BytesIO()
    pdf = pisa.CreatePDF(html, dest=result)
    if pdf.err:
        return HttpResponse(f"PDF generation error: {pdf.err}", status=500)

    response = HttpResponse(result.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="SaleChallan_{ch.challan_id}.pdf"'
    return response



def get_sale_order_items_json(request, so_id):
    """
    AJAX: Return Sale Order items as JSON for auto-populating
    Sale Invoice (is_stock=No) — items are pulled from the Sale Order.
    User can only edit: rate, discount %, discount amount, sale tax %.
    Everything else (Store, Product, Qty, UOM) is read-only from the SO.
    """
    so = data_filter_user_wise(request, SaleOrder, id=so_id).first()
    if not so:
        return JsonResponse({'ok': False, 'msg': 'Sale Order not found'}, status=404)

    if so.status in ('Cancelled', 'Closed'):
        return JsonResponse({
            'ok': False,
            'msg': f'Sale Order {so.so_no} is {so.status} — cannot create invoice.'
        }, status=400)

    # Optional party validation
    party_id = request.GET.get('party_id')
    if party_id and party_id not in ('', 'None', 'null'):
        if str(so.customer_id) != str(party_id):
            cust_name = so.customer.Account_Name if so.customer else "—"
            return JsonResponse({
                'ok': False,
                'msg': f'Selected Customer does not match this Sale Order\'s customer ({cust_name}).'
            }, status=400)

    # Default store for user
    default_store = data_filter_user_wise(request, CompanyUnits).first()
    default_store_id = default_store.id if default_store else None

    items = []
    for it in so.items.select_related('product', 'product__pri_uom', 'product__sec_uom', 'uom', 'uom2').all():
        product = it.product
        if not product:
            continue

        qty  = float(it.qty  or 0)
        qty2 = float(it.qty2 or 0)

        # Rate / Disc / Tax pulled directly from the Sale Order line
        rate        = float(it.rate or 0)
        disc_perc   = float(it.discount_percentage or 0)
        tax_perc    = float(it.sales_tax_percentage or 0)

        # Compute amounts based on SO values
        gross    = qty * rate
        disc_amt = gross * disc_perc / 100
        taxable  = gross - disc_amt
        tax_amt  = taxable * tax_perc / 100
        net      = taxable + tax_amt

        items.append({
            'so_item_id':          it.id,
            'product_id':          product.id,
            'product_code':        it.product_code or product.Code or '',
            'product_name':        it.product_name or product.item_name or '',
            'description':         it.product_description or '',
            'store_id':            default_store_id,
            'qty':                 qty,
            'qty2':                qty2,
            'uom_label':           (it.uom.unit_value  if it.uom  else (product.pri_uom.unit_value if product.pri_uom else '')),
            'uom2_label':          (it.uom2.unit_value if it.uom2 else (product.sec_uom.unit_value if product.sec_uom else '')),
            'rate':                rate,
            'discount_percentage': disc_perc,
            'discount_amount':     disc_amt,
            'sale_tax_percentage': tax_perc,
            'sale_tax_amount':     tax_amt,
            'further_tax_percentage': 0,
            'gross_amount':        gross,
            'net_total':           net,
        })

    return JsonResponse({'ok': True, 'items': items})




def get_sale_challan_items_json(request, ch_id):
    """
    AJAX: return Sale Challan items + header for auto-populating
    Sale Invoice (is_stock=No).
    Only returns items with remaining qty (challan qty − already invoiced).
    """
    ch = data_filter_user_wise(request, SaleChallan, id=ch_id).first()
    if not ch:
        return JsonResponse({'ok': False, 'msg': 'Sale Challan not found'}, status=404)

    # Party validation
    party_id = request.GET.get('party_id')
    if party_id and party_id not in ('', 'None', 'null'):
        if str(ch.customer_id) != str(party_id):
            cust_name = ch.customer.Account_Name if ch.customer else "—"
            return JsonResponse({
                'ok': False,
                'msg': f'Selected Customer does not match this Challan\'s customer ({cust_name}).'
            }, status=400)

    # Optional: exclude current invoice (update mode)
    exclude_invoice_id = request.GET.get('exclude_invoice')

    items = []
    for it in ch.items.select_related('product', 'uom', 'uom2').all():
        if not it.product:
            continue

        already_qs = SaleInvoiceItem.objects.filter(sale_challan_item=it)
        if exclude_invoice_id:
            already_qs = already_qs.exclude(inovice_id=exclude_invoice_id)

        already_invoiced = already_qs.aggregate(total=Sum('Quantity_Primary'))['total'] or 0

        challan_qty = float(it.qty or 0)
        remaining   = challan_qty - float(already_invoiced)

        if remaining <= 0:
            continue

        qty2 = float(it.qty2 or 0)
        rate = float(it.rate or 0)
        disc_perc = float(it.discount_percentage or 0)
        tax_perc  = float(it.sales_tax_percentage or 0)

        gross    = remaining * rate
        disc_amt = gross * disc_perc / 100
        taxable  = gross - disc_amt
        tax_amt  = taxable * tax_perc / 100
        net      = taxable + tax_amt

        items.append({
            'sale_challan_item_id': it.id,
            'product_id':           it.product_id,
            'product_code':         it.product_code or it.product.Code or '',
            'product_name':         it.product_name or it.product.item_name or '',
            'description':          it.product_description or '',
            'store_id':             ch.store_id,
            'store_name':           ch.store.unit_name if ch.store else '',
            'qty':                  remaining,
            'challan_qty':          challan_qty,
            'already_invoiced':     float(already_invoiced),
            'qty2':                 qty2,
            'uom_label':            it.uom.unit_value if it.uom else '',
            'uom2_label':           it.uom2.unit_value if it.uom2 else '',
            'rate':                 rate,
            'discount_percentage':  disc_perc,
            'discount_amount':      disc_amt,
            'sale_tax_percentage':  tax_perc,
            'sale_tax_amount':      tax_amt,
            'further_tax_percentage': 0,
            'gross_amount':         gross,
            'net_total':            net,
        })

    # ── Header autofill — ALWAYS return header even if items empty ──
    so = ch.sale_order
    cust = ch.customer
    header = {
        'customer_id':     ch.customer_id,
        'customer_name':   cust.Account_Name if cust else '',
        'customer_code':   cust.Code if cust else '',
        'customer_tax_percentage': float(cust.Tax_Percentage) if cust and cust.Tax_Percentage else 0,
        'customer_payment_term':   int(cust.Payment_Term_days) if cust and cust.Payment_Term_days else 0,
        'customer_credit_limit':   float(cust.Credit_Limit) if cust and cust.Credit_Limit else 0,
        'customer_tax_236G':       bool(cust.Tax_236G) if cust else False,
        'customer_tax_236H':       bool(cust.Tax_236H) if cust else False,
        'customer_tax_236_perc':   float(
            cust.Tax_236H_Percentage if (cust and cust.Tax_236H)
            else (cust.Tax_236G_Percentage if cust else 0)
        ),
        'sale_order_id':   ch.sale_order_id,
        'sale_order_no':   so.so_no if so else '',
        'challan_id':      ch.id,
        'challan_no':      ch.challan_id,
        'challan_date':    ch.date.strftime('%Y-%m-%d') if ch.date else '',
        'store_id':        ch.store_id,
        'store_name':      ch.store.unit_name if ch.store else '',
        'reference':       ch.reference or '',
        'comments':        ch.comments or '',
        'type1':           ch.type1 or '',
        'type2':           ch.type2 or '',
    }

    # ⚠️ Do NOT fail on empty items — just return ok:true with empty list
    return JsonResponse({
        'ok': True,
        'items': items,
        'header': header,
        'msg': 'This Sale Challan has no remaining quantity to invoice.' if not items else '',
    })



# ============================================================
# Purchase Invoice — Step 5 helper
# ============================================================
def _purchase_receiving_required_for_invoice(request):
    try:
        if request.user.is_authenticated:
            if request.user.is_superuser:
                emp = Employee.objects.filter(user=request.user).first()
                com = emp.branche.Branch_Company if (emp and emp.branche) else Company.objects.first()
            else:
                emp = Employee.objects.get(user=request.user)
                com = emp.branche.Branch_Company if emp.branche else None
            if com:
                if not bool(com.purchase_receiving_is_enable):
                    return False
                return bool(com.purchase_receiving_is_required)
    except Exception:
        pass
    return False


# ============================================================
# Sale Invoice — Step 8 helper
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
                if not bool(com.sale_challan_is_enable):
                    return False
                return bool(com.sale_challan_is_required)
    except Exception:
        pass
    return False






@staff_member_required
def store_wise_products_search(request):
    """
    GET /api/store_wise_products/?store_id=<id>&q=<term>
    Returns products available in the given store ONLY.
    """
    store_id = (request.GET.get('store_id') or '').strip()
    q        = (request.GET.get('q') or '').strip()

    if not store_id:
        return JsonResponse(
            {"results": [], "error": "store_required",
             "message": "Please select the store first."}
        )

    store = data_filter_user_wise(request, CompanyUnits, id=store_id).first()
    if not store:
        return JsonResponse({"results": [], "error": "store_not_found"})

    # base products for this user (optionally name/code filtered)
    base_qs = data_filter_user_wise(request, ProductMaster)
    if q:
        from django.db.models import Q
        base_qs = base_qs.filter(
            Q(item_name__icontains=q) | Q(Code__icontains=q)
        ).distinct()

    results = []
    for p in base_qs:
        try:
            stock = item_store_wise_current_stock(
                request, p, store_filter=store.id
            )
            stock = float(stock or 0)
        except Exception:
            stock = 0.0

        # 🔒 only include products that exist in THIS store (stock > 0)
        if stock <= 0:
            continue

        results.append({
            "id":   p.id,
            "text": f"{p.item_name} | {p.Code}  —  Stock: {stock}",
            "code": p.Code or "",
            "name": p.item_name or "",
            "stock": stock,
        })

        if len(results) >= 300:
            break

    return JsonResponse({"results": results})



# ==================  AHMED CODE End ========================= 