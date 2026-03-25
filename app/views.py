from django.shortcuts import render 

from django.http import HttpResponse , JsonResponse
from rest_framework.response import Response 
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
from decimal import Decimal
from django.template.loader import render_to_string
from xhtml2pdf import pisa
import io
import json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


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
        
        count_Acc_obj = Accounts.objects.filter(Control_Account=get_acc).count()
        try:
            last_id = Accounts.objects.all().last().id + 1
        except:
            last_id =  1

        try:
            openacc_last_id = OpenAccount.objects.all().last().id + 1
        except:
            openacc_last_id =  1
        count_open_obj = OpenAccount.objects.filter(Nature=get_acc).count()
        get_Code = settings.self_code_gen(get_acc.Code , count_Acc_obj + count_open_obj)


        return JsonResponse({'reponse_type':'success' ,  'data':{'id':get_acc.id , 'gencode':get_Code , 'nature_name':get_acc.Account_Title , 'parent_code':get_acc.Code , 'last_id':last_id , 'openacc_last_id':openacc_last_id} , 'msg':f'Request Success'})
    else:
        return JsonResponse({"reponse_type":'error' , 'msg':'login_not'})




def updateopenaccountApi(request):
    if request.user.is_authenticated:
        get_id = request.GET.get('child_id')
        try:
            get_pro = UserProfile.objects.get(user=request.user)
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

    
    else:
        return {"call_type":"error" , 'msg': "Login Error"}
    


def voucher_update(request , Obj , ObjTrans , id):
    if request.user.is_authenticated and request.user.is_staff:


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
            all_unpaid_invoice = filter_unpaid_invoice(PurchaseInvoice , "Purchase" ,  Party=get_trans.account)
            invo_type = "PurchaseInvoice"

        elif get_trans.account.Account_type  == "Customer":
            all_unpaid_invoice = filter_unpaid_invoice(SaleInvoice , "Sale", Party=get_trans.account)
            invo_type = "SaleInvoice"

        else:
            all_unpaid_invoice = None
            invo_type = ""


        get_all_unpaid_adjustment = filter_unpaid_adjustment_invoice(party_of_adjustment=get_trans.account , adjust_type="Advance")

        get_all_unpaid_shipemt = filter_unpaid_shipment_invoice(Shipment , customer=get_trans.account)

        all_unpaid_invoice = all_unpaid_invoice.annotate(sort_date=F('invoice_date'))
        get_all_unpaid_adjustment = get_all_unpaid_adjustment.annotate(sort_date=F('date'))
        get_all_unpaid_shipemt = get_all_unpaid_shipemt.annotate(sort_date=F('Shipment_Date'))

    
        def normalize_date(d):
            if isinstance(d, date) and not isinstance(d, datetime):
                return datetime.combine(d, datetime.min.time())
            return d


        combined_invoices = sorted(
            chain(
                all_unpaid_invoice,
                get_all_unpaid_adjustment,
                get_all_unpaid_shipemt
            ),
            key=lambda x: normalize_date(x.sort_date),
            reverse=False
        )
        



        # print("unpaid invoice" , get_all_unpaid_adjustment)

        if request.method == "POST":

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
                            if float(a_amt) > 0 and float(a_amt) <= inv_bal and inv_bal > 0:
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
                            if float(a_amt) > 0 and float(a_amt) <= inv_bal and inv_bal > 0:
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
                            if float(a_amt) > 0 and float(a_amt) <= inv_bal and inv_bal > 0:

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


            save_type = request.POST.get('save_type','')
            
            if save_type == "Save":
                return JsonResponse({"success": True , 'msg':'Adjustment Saved Successfully'})
            elif save_type == "Save & Print":
                return JsonResponse({"success": True , 'msg':'Print' , 'inv_id':create_invoice.id})
            else:
                return JsonResponse({"success": True , 'msg':'Adjustment Saved Successfully'})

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

    # Branch filter
    if get_brance:
        invoice_filters['branche'] = get_brance
        adjustment_filters['branche'] = get_brance
        shipment_filters['branche'] = get_brance

    # Party filter
    if get_party:
        invoice_filters['Party'] = get_party
        adjustment_filters['party_of_adjustment'] = get_party
        shipment_filters['customer'] = get_party  # apne model ke hisaab se change karein



    if date_from:
        date_from = datetime.strptime(date_from, "%Y-%m-%d")
        invoice_filters['invoice_date__gte'] = date_from
        adjustment_filters['date__gte'] = date_from
        shipment_filters['Shipment_Date__gte'] = date_from

    if date_to:
        date_to = datetime.strptime(date_to, "%Y-%m-%d")
        invoice_filters['invoice_date__lte'] = date_to
        adjustment_filters['date__lte'] = date_to
        shipment_filters['Shipment_Date__lte'] = date_to

   


    get_all_open_acc = data_filter_user_wise(request , OpenAccount , Status="Active") 
    get_all_open_acc_branch = data_filter_branch_data(request) 

    if get_party:
        all_purchase_unpaid_invoice = filter_unpaid_invoice(PurchaseInvoice ,  "Purchase" , status=invoice_status, **invoice_filters).filter(Q(Voucher_Number__icontains=search_query) | Q(Comments__icontains=search_query))
        all_sale_unpaid_invoice = filter_unpaid_invoice(SaleInvoice , "Sale" ,  status=invoice_status, **invoice_filters).filter(Q(Voucher_Number__icontains=search_query) | Q(Comments__icontains=search_query))
    

        get_all_unpaid_adjustment = filter_unpaid_adjustment_invoice(status=invoice_status, adjust_type="Advance" , **adjustment_filters).filter(Q(voucher_number__icontains=search_query))

        get_all_unpaid_shipemt = filter_unpaid_shipment_invoice(Shipment , status=invoice_status, **shipment_filters).filter(Q(AWB_Number__icontains=search_query) | Q(CN_NUMBER__icontains=search_query) )

        all_purchase_unpaid_invoice = all_purchase_unpaid_invoice.annotate(sort_date=F('invoice_date'))
        all_sale_unpaid_invoice = all_sale_unpaid_invoice.annotate(sort_date=F('invoice_date'))
        get_all_unpaid_adjustment = get_all_unpaid_adjustment.annotate(sort_date=F('date'))
        get_all_unpaid_shipemt = get_all_unpaid_shipemt.annotate(sort_date=F('Shipment_Date'))


        def normalize_date(d):
            if isinstance(d, date) and not isinstance(d, datetime):
                return datetime.combine(d, datetime.min.time())
            return d


        combined_invoices = sorted(
            chain(
                all_purchase_unpaid_invoice,
                all_sale_unpaid_invoice,
                get_all_unpaid_adjustment,
                get_all_unpaid_shipemt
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

        combined_qs = purchase_qs.union(sale_qs, adjust_qs, shipment_qs)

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
    last_com = Company.objects.all().last()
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
        adjustment = get_object_or_404(AdjustmentInvoice, id=adjustment_id)
        
        # Get company details (assuming single company)
        company = Company.objects.first()
        
        # Get adjustment details
        adjustment_details = AdjustmentDetail.objects.filter(adjustment=adjustment)
        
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
        company = Company.objects.first()
        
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
                    filter_je_data = JeReportFilter(request.GET , queryset=filter_all_je_account_wise.order_by('created_at'))
                    acc = OpenAccount.objects.filter(id=i.id).last()
                    acc.opening = opening_bal
                    acc.je_data = filter_je_data.qs
                    account_list.append(acc)
            else:
                opening_date = "00-00-0000"
                all_acc = OpenAccount.objects.none()
                all_acc_form  = AccountFilter(request.GET , queryset=all_acc)


            filterclass =  JeReportFilter(request.GET)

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
        accounts = Accounts.objects.all()
        open_accounts = data_filter_user_wise(request, OpenAccount, Status='Active')
        branch_id_is = None
        
        if branch_id:
            open_accounts = open_accounts.filter(branche__id=branch_id)
        
        
        # Build tree structure with debit/credit breakdown
        def build_tree(parent_id=None, level=0):
            children = []
            
            # Get child accounts
            child_accounts = accounts.filter(Control_Account_id=parent_id)
            for account in child_accounts:
                # Calculate debit/credit for this account and its children
                opening_bal , debit, credit, closing_balance = calculate_account_debit_credit(account, open_accounts, fromdate, as_of_date, branch_id_is, With_Opeing_and_Closing)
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
                    opening_bal , open_debit, open_credit, closing_balance = calculate_open_account_debit_credit(open_acc, fromdate, as_of_date , branch_id_is ,  None , with_oc=With_Opeing_and_Closing)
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
            opening_bal ,open_debit, open_credit, closing_balance = calculate_open_account_debit_credit(open_acc, fromdate , as_of_date , branch_id_is , None , with_oc=With_Opeing_and_Closing)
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
    

        grand_opening_bal ,grand_debit, grand_credit, grand_closing_balance = calculate_open_account_debit_credit(all_je_entries , fromdate , as_of_date , branch_id_is , type="all_je" , with_oc=With_Opeing_and_Closing)

     
        return JsonResponse({'success': True, 'data': tree_data , 'from_date': fromdate , 'asOfdate':as_of_date, 'grand_opening_bal': numberformet(grand_opening_bal), 'grand_debit': numberformet(grand_debit), 'grand_credit': numberformet(grand_credit), 'grand_closing_balance': numberformet(grand_closing_balance)})
            
        # except Exception as e:
        #     return JsonResponse({'success': False, 'error': str(e)})





def calculate_account_debit_credit(account, open_accounts, from_date=None ,  as_of_date=None , branch_id_is=None , with_oc=False):
    """Calculate debit/credit breakdown for a control account"""
    total_debit = 0
    total_credit = 0
    total_opening_balance = 0
    
    
    # Get all open accounts under this control account
    open_accs = open_accounts.filter(Nature=account)
    for open_acc in open_accs:
        opening_balance , debit, credit, closing_balance = calculate_open_account_debit_credit(open_acc, from_date, as_of_date , branch_id_is ,  None , with_oc=with_oc)
        total_debit += debit
        total_credit += credit
        total_opening_balance += opening_balance
        # total_closing_balance += closing_balance
    
    # Recursively calculate for child control accounts
    child_accounts = Accounts.objects.filter(Control_Account=account)
    for child_account in child_accounts:
        opening_balance ,debit, credit, closing_balance = calculate_account_debit_credit(child_account, open_accounts, from_date, as_of_date , branch_id_is , with_oc)
        total_debit += debit
        total_credit += credit
        total_opening_balance += opening_balance
        # total_closing_balance += closing_balance
    

    if with_oc: 
        total_closing_balance = total_opening_balance + total_debit - total_credit
        return  abs(total_opening_balance),  abs(total_debit),  abs(total_credit), total_closing_balance
    else:
        balance = total_debit - total_credit
        if balance >= 0:
            total_debit = balance
            total_credit = 0
        else:
            total_debit = 0
            total_credit = abs(balance)

        return 0 , total_debit, total_credit, 0



def calculate_open_account_debit_credit(open_account=None, from_date=None, as_of_date=None, branch_id_is=None, type=None , with_oc=False):

    if open_account and type is None:
        qs = JournalEntry.objects.filter(account=open_account)
        create_opening_for = "Account"
    else:
        qs = open_account
        create_opening_for = "All"

    if branch_id_is:
        qs = qs.filter(branche__id=branch_id_is)

    data = qs.aggregate(

        opening_debit=Coalesce(Sum(
            Case(
                When(created_at__lt=from_date, then=F("debit")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        opening_credit=Coalesce(Sum(
            Case(
                When(created_at__lt=from_date, then=F("credit")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        period_debit=Coalesce(Sum(
            Case(
                When(created_at__range=(from_date, as_of_date), then=F("debit")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        period_credit=Coalesce(Sum(
            Case(
                When(created_at__range=(from_date, as_of_date), then=F("credit")),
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
            float(abs(opening_balance)),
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

    print('get_store' , get_store)
    
    # Get root accounts (accounts without parent)
    root_accounts = Accounts.objects.filter(Control_Account__isnull=True)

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
        accounts = Category.objects.all()
        get_store = data_filter_user_wise(request , CompanyUnits)
        open_accounts = ProductMaster.objects.filter(unitlistproductmaster__unit__in=get_store).distinct()
        branch_id_is = store_id
        
        if store_id:
            open_accounts = open_accounts.filter(unitlistproductmaster__unit__id=store_id)
        
        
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
    child_accounts = Category.objects.filter(Control_Account=account)
    for child_account in child_accounts:
        opening_balance ,debit, credit, closing_balance = stock_calculate_account_debit_credit(child_account, open_accounts, from_date, as_of_date , branch_id_is , with_oc  , request=request)
        total_debit += debit
        total_credit += credit
        total_opening_balance += opening_balance
        # total_closing_balance += closing_balance
    

    if with_oc: 
        total_closing_balance = total_opening_balance + total_debit - total_credit
        return  abs(total_opening_balance),  abs(total_debit),  abs(total_credit), total_closing_balance
    else:
        balance = total_debit - total_credit
        if balance >= 0:
            total_debit = balance
            total_credit = 0
        else:
            total_debit = 0
            total_credit = abs(balance)

        total_closing_balance = total_opening_balance + total_debit - total_credit
        return abs(total_opening_balance) , total_debit, total_credit, total_closing_balance



def stock_calculate_open_account_debit_credit(open_account=None, from_date=None, as_of_date=None, branch_id_is=None, type=None , with_oc=False , request=None):

    if open_account and type is None:
        qs = StockLadger.objects.filter(item=open_account)
        create_opening_for = "Account"
    else:
        qs = open_account
        get_store = data_filter_user_wise(request , CompanyUnits)
        all_prod_balance = ProductMaster.objects.filter(unitlistproductmaster__unit__in=get_store).distinct()
        create_opening_for = "All"
        if branch_id_is:
            all_prod_balance = all_prod_balance.filter(unitlistproductmaster__unit__id=branch_id_is)

    if branch_id_is:
        qs = qs.filter(Store__id=branch_id_is)

    data = qs.aggregate(

        opening_debit=Coalesce(Sum(
            Case(
                When(created_at__lt=from_date, then=F("Stock_In")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        opening_credit=Coalesce(Sum(
            Case(
                When(created_at__lt=from_date, then=F("Stock_Out")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        period_debit=Coalesce(Sum(
            Case(
                When(created_at__range=(from_date, as_of_date), then=F("Stock_In")),
                output_field=models.FloatField()
            )
        ), Value(0)),

        period_credit=Coalesce(Sum(
            Case(
                When(created_at__range=(from_date, as_of_date), then=F("Stock_Out")),
                output_field=models.FloatField()
            )
        ), Value(0)),
    )

    if create_opening_for == "All":
        total_direct_opening_bal = all_prod_balance.aggregate(total_direct_opening_bal=Coalesce(Sum('Opening_Balance'), Value(0)))
        opening_balance = (
            total_direct_opening_bal['total_direct_opening_bal']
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
            float(abs(opening_balance)),
            float(data['period_debit']),
            float(data['period_credit']),
            float(closing_balance)
        )
    else:
        if create_opening_for == "All":
            return float(abs(opening_balance)), float(data['period_debit']), float(data['period_credit']), float(closing_balance)
        else:
            balance = data['period_debit'] - data['period_credit']
            if balance >= 0:
                total_debit = balance
                total_credit = 0
            else:
                total_debit = 0
                total_credit = abs(balance)

            return float(abs(opening_balance)) , total_debit, total_credit, float(closing_balance)
    





# ==================== PROFIT & LOSS REPORT ====================

@login_required
def profit_loss_report(request):
    """Profit & Loss Report View"""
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
    
    if from_date and to_date:
        try:
            from_date_obj = datetime.strptime(from_date, '%Y-%m-%d').date()
            to_date_obj = datetime.strptime(to_date, '%Y-%m-%d').date()
            
            # Calculate previous period for comparison
            days_diff = (to_date_obj - from_date_obj).days
            prev_from_date = from_date_obj - timedelta(days=days_diff)
            prev_to_date = from_date_obj - timedelta(days=1)
            
            # Get all active accounts
            accounts = data_filter_user_wise(request, OpenAccount, Status='Active')
            
            if branch_id:
                accounts = accounts.filter(branche_id=branch_id)
            
            # Income Accounts (Sale/Revenue)
            income_accounts = accounts.filter(
                Q(Account_type='Sale') | 
                Q(Account_type='Sale/Revenue') |
                Q(Nature__Account_Title__icontains='Revenue') |
                Q(Nature__Account_Title__icontains='Sale')
            )
            
            # Expense Accounts
            expense_accounts = accounts.filter(
                Q(Account_type='Expense') |
                Q(Nature__Account_Title__icontains='Expense')
            )
            
            # Calculate income
            income_data = []
            total_income = 0
            prev_total_income = 0
            
            for account in income_accounts:
                # Current period
                current_credit = JournalEntry.objects.filter(
                    account=account,
                    created_at__date__range=[from_date_obj, to_date_obj]
                ).aggregate(total=Coalesce(Sum('credit'), 0))['total']
                
                current_debit = JournalEntry.objects.filter(
                    account=account,
                    created_at__date__range=[from_date_obj, to_date_obj]
                ).aggregate(total=Coalesce(Sum('debit'), 0))['total']
                
                current_balance =  float(current_credit) - float(current_debit)
                
                # Previous period
                prev_credit = JournalEntry.objects.filter(
                    account=account,
                    created_at__date__range=[prev_from_date, prev_to_date]
                ).aggregate(total=Coalesce(Sum('credit'), 0))['total']
                
                prev_debit = JournalEntry.objects.filter(
                    account=account,
                    created_at__date__range=[prev_from_date, prev_to_date]
                ).aggregate(total=Coalesce(Sum('debit'), 0))['total']
                
                prev_balance = float(prev_credit) - float(prev_debit)

                if current_balance != 0 or prev_balance != 0:
                    income_data.append({
                        'code': account.Code,
                        'name': account.Account_Name,
                        'current_amount':current_balance,
                        'previous_amount': prev_balance,
                        'increase_decrease': current_balance - prev_balance,
                        'current_amount_comma':numberformet(current_balance),
                        'previous_amount_comma': numberformet(prev_balance),
                        'increase_decrease_comma': numberformet(current_balance - prev_balance),
                        'percentage': ((current_balance - prev_balance) / prev_balance * 100) if prev_balance != 0 else 0
                    })
                    
                    total_income += current_balance
                    prev_total_income += prev_balance
            
            # Calculate expenses
            expense_data = []
            total_expense = 0
            prev_total_expense = 0
            
            for account in expense_accounts:
                # Current period
                current_debit = JournalEntry.objects.filter(
                    account=account,
                    created_at__date__range=[from_date_obj, to_date_obj]
                ).aggregate(total=Coalesce(Sum('debit'), 0))['total']
                
                current_credit = JournalEntry.objects.filter(
                    account=account,
                    created_at__date__range=[from_date_obj, to_date_obj]
                ).aggregate(total=Coalesce(Sum('credit'), 0))['total']
                
                current_balance = float(current_debit) - float(current_credit)
                
                # Previous period
                prev_debit = JournalEntry.objects.filter(
                    account=account,
                    created_at__date__range=[prev_from_date, prev_to_date]
                ).aggregate(total=Coalesce(Sum('debit'), 0))['total']
                
                prev_credit = JournalEntry.objects.filter(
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
                        'current_amount_comma':numberformet(current_balance),
                        'previous_amount_comma': numberformet(prev_balance),
                        'increase_decrease_comma': numberformet(current_balance - prev_balance),
                        'percentage': ((current_balance - prev_balance) / prev_balance * 100) if prev_balance != 0 else 0
                    })
                    
                    total_expense += current_balance
                    prev_total_expense += prev_balance
            
            # Calculate Net Profit/Loss
            net_profit = total_income - total_expense
            prev_net_profit = prev_total_income - prev_total_expense
            
            # Get company details
            company = Company.objects.first()
            
            report_data = {
                'income_accounts': income_data,
                'expense_accounts': expense_data,
                'total_income': total_income,
                'total_expense': total_expense, 
                'net_profit': net_profit,
                'prev_total_income': prev_total_income,
                'prev_total_expense': prev_total_expense,
                'prev_net_profit': prev_net_profit,
                'total_income_plus_prev_income':total_income - prev_total_income,
                'total_expense_plus_prev_expense':total_expense - prev_total_expense,

                'total_income_comma':numberformet(total_income),
                'total_expense_comma': numberformet(total_expense), 
                'net_profit_comma': numberformet(net_profit),
                'prev_total_income_comma': numberformet(prev_total_income),
                'prev_total_expense_comma': numberformet(prev_total_expense),
                'prev_net_profit_comma': numberformet(prev_net_profit),
                'total_income_plus_prev_income_comma':numberformet(total_income - prev_total_income),

                'total_expense_plus_prev_expense_comma':numberformet(total_expense - prev_total_expense),

                'from_date': from_date_obj,
                'to_date': to_date_obj,
                'prev_from_date': prev_from_date,
                'prev_to_date': prev_to_date,
                'company': company,
                'branch': Branche.objects.get(id=branch_id) if branch_id else None
            }
            
            summary = {
                'total_income': total_income,
                'total_expense': total_expense,
                'net_profit': net_profit,
                'net_profit_inc_dec':numberformet(net_profit + report_data['prev_net_profit']),

                'total_income_comma':numberformet(total_income),
                'total_expense_comma':numberformet(total_expense),
                'net_profit_comma':numberformet(net_profit),
                'net_profit_inc_dec_comma':numberformet(net_profit + report_data['prev_net_profit']),

                'profit_margin': (net_profit / total_income * 100) if total_income != 0 else 0
            }
            
        except Exception as e:
            messages.error(request, f'Error generating report: {str(e)}')
    
    context = {
        'branches': branches,
        'report_data': report_data,
        'summary': summary,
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
    company = report_data.get('company', Company.objects.first())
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
        'company': report_data.get('company', Company.objects.first()),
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

            accounts = Accounts.objects.all()
            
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
                    balance = calculate_account_balance(account, 'CA-01' ,  as_of_date_obj , branch_id )
                    if balance != 0:
                        assets.append({
                            'code': account.Code,
                            'name': account.Account_Title,
                            'balance': abs(balance) if balance < 0 else balance,
                            'balance_comma': numberformet(abs(balance) if balance < 0 else balance)
                        })
                        total_assets += abs(balance) if balance < 0 else balance
                    
                elif account.Code.startswith('CA-02'):
                    balance = calculate_account_balance(account, 'CA-02' , as_of_date_obj  , branch_id)
                    if balance != 0:
                        liabilities.append({
                            'code': account.Code,
                            'name': account.Account_Title,
                            'balance': abs(balance) if balance < 0 else balance,
                            'balance_comma': numberformet(abs(balance) if balance < 0 else balance)
                        })
                        total_liabilities += abs(balance) if balance < 0 else balance
                
                elif account.Code.startswith('CA-03'):
                    balance = calculate_account_balance(account, 'CA-03' , as_of_date_obj  , branch_id)
                    total_income += abs(balance) if balance < 0 else balance

                
                elif account.Code.startswith('CA-04'):
                    balance = calculate_account_balance(account, 'CA-04' , as_of_date_obj  , branch_id)
                    total_expense += abs(balance) if balance < 0 else balance
                    
                elif account.Code.startswith('CA-05'):

                    balance = calculate_account_balance(account, 'CA-05' , as_of_date_obj  , branch_id)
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
            #     created_at__date__lte=as_of_date_obj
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
            company = Company.objects.first()
            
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


def calculate_account_balance(account, start_code , as_of_date ,  branch_id=None):
    """Helper function to calculate account balance up to a date"""
    journal_entries = JournalEntry.objects.filter(
        account__Nature=account,
        created_at__date__lte=as_of_date
    )

    filter_Open_accounts = OpenAccount.objects.filter(Nature=account , Status="Active")

    if branch_id:
        journal_entries = journal_entries.filter(branche__id=branch_id)
        filter_Open_accounts = filter_Open_accounts.filter(branche__id=branch_id)

    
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
    company = report_data.get('company', Company.objects.first())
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
        'company': report_data.get('company', Company.objects.first()),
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



    get_com = Company.objects.first()
    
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

        
        format_excel_sheet(worksheet, workbook)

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



    get_com = Company.objects.first()
    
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

        
        format_excel_sheet(worksheet, workbook)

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




def format_excel_sheet(worksheet, workbook):
    # Apply basic formatting
    # header_fill = workbook.add_format({
    #     'bold': True,
    #     'text_wrap': True,
    #     'valign': 'top',
    #     'fg_color': '#366092',
    #     'font_color': 'white',
    #     'border': 1
    # })

    get_com = Company.objects.first()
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
        
        count_Acc_obj = Category.objects.filter(Control_Account=get_acc).count()
        try:
            last_id = Category.objects.all().last().id + 1
        except:
            last_id =  1

        try:
            openacc_last_id = ProductMaster.objects.all().last().id + 1
        except:
            openacc_last_id =  1
        count_open_obj = ProductMaster.objects.filter(category=get_acc).count()
        get_Code = settings.self_code_gen(get_acc.Code , count_Acc_obj + count_open_obj)


        return JsonResponse({'reponse_type':'success' ,  'data':{'id':get_acc.id , 'gencode':get_Code , 'nature_name':get_acc.Account_Title , 'parent_code':get_acc.Code , 'last_id':last_id , 'openacc_last_id':openacc_last_id} , 'msg':f'Request Success'})
    else:
        return JsonResponse({"reponse_type":'error' , 'msg':'login_not'})


def get_product_detail(request):
    prod_id = request.GET.get("prod_id")
    # try:
    get_prod = ProductMaster.objects.get(id=prod_id)
    
    if get_prod.sec_uom:
        sec_uom = get_prod.sec_uom.unit_value
    else:
        sec_uom = None

    get_prod_dict = {'id':get_prod.id , 'Code':get_prod.Code,  'item_name': get_prod.item_name, 'pri_uom': get_prod.pri_uom.unit_value, 'sec_uom':sec_uom , 'Purchase_Price': get_prod.Purchase_Price, 'sales_Price': get_prod.sales_Price, 'sales_tax': get_prod.sales_tax, 'discount': get_prod.discount, 'Expiry': get_prod.Expiry , 'min_stock': get_prod.min_stock, 'max_stock': get_prod.max_stock,}

    return JsonResponse({"data": get_prod_dict})
    # except:
    #     return JsonResponse({"error" : "Product Not Found"})
    
# End API 




def purchaseinvoice_add(request):
    if request.user.is_authenticated and request.user.is_staff:
        invoice_type = request.GET.get('invoice_type')
        if request.method == "POST":

            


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

            purchase_ac_id = request.POST.get('purchase_ac_id')
            vendor_id = request.POST.get('vendor_id')
            due_date = request.POST.get('due_date')
            invoice_date = request.POST.get('invoice_date')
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
            sale_tax_per = request.POST.getlist('sale_tax_per')


            try:
                get_party = OpenAccount.objects.get(id=vendor_id , Status="Active")
            except:
                messages.error(request , 'Party Not Found!')
                return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
            

            try:
                get_purchase = OpenAccount.objects.get(id=purchase_ac_id , Status="Active")
            except:
                messages.error(request , 'Purchase A/C Not Found!')
                return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
            
        
            invoice_created =  PurchaseInvoice.objects.create(
                user=request.user,
                branche=get_user.branche,
                Voucher_Number=invoice_number,
                Purchase_Ac=get_purchase,
                Party=get_party,
                Sale_Tax_type=sale_tax_type,
                invoice_date=invoice_date,
                invoice_due_date=due_date,
                GST=gst,
                Credit_days=round(credit_days , 0),
                Terms=round(Terms, 0),
                Invoice_Type=auto_invoice_type,
                Comments=Comments,
                Attachment=attachment
            )

            log_action(
                user=invoice_created.user,
                obj=invoice_created,
                action_flag=ADDITION,
                message=f"Added By {invoice_created.user}"
            )



            for st, pd , q1 , q2 , rt , dis , slt in itertools.zip_longest(store_name , product , qty_pri , qty_sec , rate , discount_percentage , sale_tax_per):
                try:
                    get_item = ProductMaster.objects.get(id=pd , status="Active")
                    get_store = CompanyUnits.objects.get(id=st)
                
                    iqty = float("{0:.2f}".format(float(q1)))
                    iqty2 = float("{0:.2f}".format(float(q2)))
                    irate = float("{0:.2f}".format(float(rt.replace(',' , ''))))
                    dis_per = float("{0:.2f}".format(float(dis)))
                    sale_tax_per = float("{0:.3f}".format(float(slt))) 

                    if get_item.sec_uom:
                        items_sec_uom = get_item.sec_uom
                    else:
                        items_sec_uom = None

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
                        Sale_Tax_Percentage=sale_tax_per,

                    )

                    log_action(
                        user=create_item.user,
                        obj=create_item,
                        action_flag=ADDITION,
                        message=f"Added By {create_item.user}"
                    )
   

                except Exception as e:
                    messages.error(request , e)
                    return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
                 
    
            PurchaseInvoice.objects.get(id=invoice_created.id).save()
            messages.success(request , 'Purchase Invoice Successfully Created')

            _save = request.POST.get('_save','')
            _addanother = request.POST.get('_addanother','')
            _continue = request.POST.get('_continue','')


            if _save == "Save":
                return redirect('/app/purchaseinvoice/')
            elif _addanother == "Save and add another":
                return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
            elif _continue == "Save and continue editing":
                return redirect(f'/app/purchaseinvoice/{invoice_created.id}/change/')
            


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
                get_invoice =  PurchaseInvoice.objects.get(id=id)
            except:
                messages.error(request , f'Inovice {id} is Not Found')
                return redirect(f'/app/purchaseinvoice/')

        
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
            sale_tax_per = request.POST.getlist('sale_tax_per')


            try:
                get_party = OpenAccount.objects.get(id=vendor_id , Status="Active")
            except:
                messages.error(request , 'Party Not Found!')
                return redirect(f'/app/purchaseinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')
            
            
            try:
                get_purchase = OpenAccount.objects.get(id=purchase_ac_id , Status="Active")
            except:
                messages.error(request , 'Purchase A/C Not Found!')
                return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
            

            if attachment:
                fss = FileSystemStorage(location=settings.UPLOAD_ROOT , base_url='app/attachmnt')
                filename = fss.save(attachment.name,attachment)
                attachment = f"app/attachmnt/{filename}"
            else:
                attachment = get_invoice.Attachment
        
            invoice_created =  PurchaseInvoice.objects.filter(id=id).update(
                Purchase_Ac=get_purchase,
                Party=get_party,
                Sale_Tax_type=sale_tax_type,
                invoice_date=invoice_date,
                invoice_due_date=due_date,
                GST=gst,
                Credit_days=credit_days,
                Terms=Terms,
                Comments=Comments,
                Attachment=attachment
            )


            try:
                new_get_invoice =  PurchaseInvoice.objects.get(id=id)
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


            for pid , did , st, pd , q1 , q2 , rt , dis , slt in itertools.zip_longest(productitem_id , del_row , store_name , product , qty_pri , qty_sec , rate , discount_percentage , sale_tax_per , fillvalue=None):
                
                    try:
                        get_item = ProductMaster.objects.get(id=pd , status="Active")
                        get_store = CompanyUnits.objects.get(id=st)

                        if pid not in del_row:
                            iqty = float("{0:.3f}".format(float(q1)))
                            iqty2 = float("{0:.3f}".format(float(q2)))
                            irate = float("{0:.3f}".format(float(rt.replace(',' , ''))))
                            dis_per = float("{0:.3f}".format(float(dis)))
                            sale_tax_per = float("{0:.3f}".format(float(slt))) 
                            # gross_amt = float("{0:.2f}".format(float(iqty) * float(irate)))
                            # dis_amo_num = float("{0:.2f}".format((gross_amt * dis_per) / 100))
                            # excl_amo_num = float("{0:.2f}".format(gross_amt - dis_amo_num)) 
                            # sale_tax_amt = float("{0:.2f}".format((excl_amo_num * sale_tax_per) / 100))
                            # net_amt = float("{0:.2f}".format(excl_amo_num - sale_tax_amt)) 

                            if get_item.sec_uom:
                                items_sec_uom = get_item.sec_uom
                            else:
                                items_sec_uom = None

                            try:
                                get_old_item = PurchaseInvoiceItem.objects.get(id=pid, inovice=get_invoice)
                            except:
                                get_old_item = None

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
      

                                }

                            )


                            update_item.save()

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
                                get_del_item_obj = PurchaseInvoiceItem.objects.get(id=pid, inovice=get_invoice)
                                log_action(
                                    user=request.user,
                                    obj=get_del_item_obj,
                                    action_flag=DELETION,
                                    message=f"Deleted {get_del_item_obj.Product.item_name} | {get_del_item_obj.inovice.Voucher_Number}",
                                )
                                PurchaseInvoiceItem.objects.filter(id=pid, inovice=get_invoice).delete()
                            except:
                                pass
                            
                            # StockLadger.objects.filter(voucher_id=pid).delete()


                    except Exception as e:
                        messages.error(request , e)
                        return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
                
            

            PurchaseInvoice.objects.get(id=id).save()

            _save = request.POST.get('_save','')
            _addanother = request.POST.get('_addanother','')
            _continue = request.POST.get('_continue','')

            messages.success(request , 'Purchase Invoice Successfully Updated')

            if _save == "Save":
                return redirect('/app/purchaseinvoice/')
            elif _addanother == "Save and add another":
                return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
            elif _continue == "Save and continue editing":
                return redirect(f'/app/purchaseinvoice/{id}/change/')

        else:
            messages.error(request , 'Invalid Request')
            return redirect(f'/app/purchaseinvoice/')
    else:
        messages.error(request , 'Sorry User is Not Authenticated')
        return redirect(f'/app/purchaseinvoice/')




def saleinvoice_add(request):
    if request.user.is_authenticated and request.user.is_staff:
        invoice_type = request.GET.get('invoice_type')
        if request.method == "POST":


            try:
                get_user = Employee.objects.get(user=request.user , status="Active")
            except:
                messages.error(request , 'User Profile Not Found')
                return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')
            # invoice details 
            

            if invoice_type == "Sale":
                invoice_number =  settings.modal_code_gen("SI" , SaleInvoice)
                auto_invoice_type = "SALE"
            elif invoice_type == "Sale_Return":
                invoice_number =  settings.modal_code_gen("SRI" , SaleInvoice)
                auto_invoice_type = "SALE RETURN"
            else:
                messages.error(request , 'Invoice Type Not Found')
                return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')

            
            sale_ac_id = request.POST.get('sale_ac_id')
            vendor_id = request.POST.get('vendor_id')
            due_date = request.POST.get('due_date')
            invoice_date = request.POST.get('invoice_date')
            sale_tax_type = request.POST.get('sale_tax_type')
            gst = request.POST.get('gst')
            credit_days =  float(request.POST.get('credit_days' , 0))
            Terms =  float(request.POST.get('Terms' , 0))
            Comments = request.POST.get('Comments' , '')
            attachment = request.FILES.get('attachment')

            destination_id = request.POST.get('destination_id')
            delivery_courier = request.POST.get('delivery_courier')
            service_type_id = request.POST.get('service_type_id')

            api_cn =  request.POST.get('api_cn')

            # invoice Item Details 
            store_name = request.POST.getlist('store_name')
            product = request.POST.getlist('product')
            qty_pri = request.POST.getlist('qty_pri')
            qty_sec = request.POST.getlist('qty_sec')
            rate = request.POST.getlist('rate')
            discount_percentage = request.POST.getlist('discount_percentage')
            sale_tax_per = request.POST.getlist('sale_tax_per')


            try:
                get_party = OpenAccount.objects.get(id=vendor_id , Status="Active")
            except:
                messages.error(request , 'Party Not Found!')
                return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')
        

            try:
                sale_ac_id = OpenAccount.objects.get(id=sale_ac_id , Status="Active")
            except:
                messages.error(request , 'Sale A/C Not Found!')
                return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')
            

            try:
                get_destination = Destination.objects.get(id=destination_id)
            except:
                messages.error(request , 'Destination Not Found!')
                return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')

            try:
                get_courier = CourierServiceProvider.objects.get(id=delivery_courier)
            except:
                get_courier = None
            
            
        
            invoice_created =  SaleInvoice.objects.create(
                user=request.user,
                branche=get_user.branche,
                Voucher_Number=invoice_number,
                Sale_Ac=sale_ac_id, 
                Party=get_party,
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
                Comments=Comments,
                Attachment=attachment
            )

            log_action(
                user=invoice_created.user,
                obj=invoice_created,
                action_flag=ADDITION,
                message=f"Added By {invoice_created.user}"
            )



            for st, pd , q1 , q2 , rt , dis , slt in itertools.zip_longest(store_name , product , qty_pri , qty_sec , rate , discount_percentage , sale_tax_per):
                try:
                    get_item = ProductMaster.objects.get(id=pd , status="Active")
                    get_store = CompanyUnits.objects.get(id=st)
                
                    iqty = float("{0:.3f}".format(float(q1)))
                    iqty2 = float("{0:.3f}".format(float(q2)))
                    irate = float("{0:.3f}".format(float(rt.replace(',' , ''))))
                    dis_per = float("{0:.3f}".format(float(dis)))
                    sale_tax_per = float("{0:.3f}".format(float(slt))) 


                    if get_item.sec_uom:
                        items_sec_uom = get_item.sec_uom
                    else:
                        items_sec_uom = None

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
                        Sale_Tax_Percentage=sale_tax_per,

                    )

                    log_action(
                        user=create_item.user,
                        obj=create_item,
                        action_flag=ADDITION,
                        message=f"Added By {create_item.user}"
                    )


                except Exception as e:
                    messages.error(request , e)
                    return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')
                 
                
            
            SaleInvoice.objects.get(id=invoice_created.id).save()
            messages.success(request , 'Sale Invoice Successfully Created')

            _save = request.POST.get('_save','')
            _addanother = request.POST.get('_addanother','')
            _continue = request.POST.get('_continue','')

            if _save == "Save":
                return redirect('/app/saleinvoice/')
            elif _addanother == "Save and add another":
                return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')
            elif _continue == "Save and continue editing":
                return redirect(f'/app/saleinvoice/{invoice_created.id}/change/')


        else:
            messages.error(request , 'Invalid Request')
            return redirect(f'/app/saleinvoice/')
    else:
        messages.error(request , 'Sorry User is Not Authenticated')
        return redirect(f'/app/saleinvoice/')
    





def saleinvoice_update(request , id):
    if request.user.is_authenticated and request.user.is_staff:
        if request.method == "POST":

            try:
                get_invoice =  SaleInvoice.objects.get(id=id)
            except:
                messages.error(request , f'Inovice {id} is Not Found')
                return redirect(f'/app/saleinvoice/')

        
            if get_invoice.Invoice_Type == "SALE":
                invoice_type = "Sale"
            elif get_invoice.Invoice_Type == "SALE RETURN":
                invoice_type = "Sale_Return"
            else:
                messages.error(request , 'Invoice Type Not Found')
                return redirect(f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')

            try:
                get_user = Employee.objects.get(user=request.user , status="Active")
            except:
                messages.error(request , 'User Profile Not Found')
                return redirect(f'/app/purchaseinvoice/add/?invoice_type={invoice_type}')

            # invoice details 
          
            sale_ac_id = request.POST.get('sale_ac_id')
            vendor_id = request.POST.get('vendor_id')
            due_date = request.POST.get('due_date')
            invoice_date = request.POST.get('invoice_date')
            sale_tax_type = request.POST.get('sale_tax_type')
            gst = request.POST.get('gst')
            credit_days =  float(request.POST.get('credit_days' , 0))
            Terms =  float(request.POST.get('Terms' , 0))
            Comments = request.POST.get('Comments' , '')
            attachment = request.FILES.get('attachment')

            destination_id = request.POST.get('destination_id')
            delivery_courier = request.POST.get('delivery_courier')
            service_type_id = request.POST.get('service_type_id')

            api_cn =  request.POST.get('api_cn')

            # invoice Item Details 
            productitem_id = request.POST.getlist('productitem_id')
            del_row = request.POST.getlist('del_row_id')
            store_name = request.POST.getlist('store_name')
            product = request.POST.getlist('product')
            qty_pri = request.POST.getlist('qty_pri')
            qty_sec = request.POST.getlist('qty_sec')
            rate = request.POST.getlist('rate')
            discount_percentage = request.POST.getlist('discount_percentage')
            sale_tax_per = request.POST.getlist('sale_tax_per')


            try:
                get_party = OpenAccount.objects.get(id=vendor_id , Status="Active")
            except:
                messages.error(request , 'Party Not Found!')
                return redirect(f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')
            
            try:
                sale_ac_id = OpenAccount.objects.get(id=sale_ac_id , Status="Active")
            except:
                messages.error(request , 'Sale A/C Not Found!')
                return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')
            
            
            if attachment:
                fss = FileSystemStorage(location=settings.UPLOAD_ROOT , base_url='app/attachmnt')
                filename = fss.save(attachment.name,attachment)
                attachment = f"app/attachmnt/{filename}"
            else:
                attachment = get_invoice.Attachment


            try:
                get_destination = Destination.objects.get(id=destination_id)
            except:
                messages.error(request , 'Destination Not Found!')
                return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')

            try:
                get_courier = CourierServiceProvider.objects.get(id=delivery_courier)
            except:
                get_courier = None


        
            invoice_created =  SaleInvoice.objects.filter(id=id).update(
                Sale_Ac=sale_ac_id, 
                Party=get_party,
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
                Comments=Comments,
                Attachment=attachment
            )


            try:
                new_get_invoice =  SaleInvoice.objects.get(id=id)
            except:
                messages.error(request , f'Inovice {id} is Not Found')
                return redirect(f'/app/saleinvoice/')
            

            change_msg = get_change_message(get_invoice, new_get_invoice)
            if change_msg != "No changes detected":
                log_action(
                    user=request.user,
                    obj=get_invoice,
                    action_flag=CHANGE,
                    message=change_msg,
                )


            for pid , did , st, pd , q1 , q2 , rt , dis , slt in itertools.zip_longest(productitem_id , del_row , store_name , product , qty_pri , qty_sec , rate , discount_percentage , sale_tax_per , fillvalue=None):
                
                    try:
                        get_item = ProductMaster.objects.get(id=pd , status="Active")
                        get_store = CompanyUnits.objects.get(id=st)

                        if pid not in del_row:
                            iqty = float("{0:.3f}".format(float(q1)))
                            iqty2 = float("{0:.3f}".format(float(q2)))
                            irate = float("{0:.3f}".format(float(rt.replace(',' , ''))))
                            dis_per = float("{0:.3f}".format(float(dis)))
                            sale_tax_per = float("{0:.3f}".format(float(slt))) 

                            if get_item.sec_uom:
                                items_sec_uom = get_item.sec_uom
                            else:
                                items_sec_uom = None

                            try:
                                get_old_item = SaleInvoiceItem.objects.get(id=pid, inovice=get_invoice)
                            except:
                                get_old_item = None


                            update_item , create_item = SaleInvoiceItem.objects.update_or_create(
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

                                }

                            )


                            update_item.save()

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
                                get_del_item_obj = SaleInvoiceItem.objects.get(id=pid, inovice=get_invoice)
                                log_action(
                                    user=request.user,
                                    obj=get_del_item_obj,
                                    action_flag=DELETION,
                                    message=f"Deleted {get_del_item_obj.Product.item_name} | {get_del_item_obj.inovice.Voucher_Number}",
                                )
                                SaleInvoiceItem.objects.filter(id=pid, inovice=get_invoice).delete()
                            except:
                                pass
                            # StockLadger.objects.filter(voucher_id=pid).delete()


                    except Exception as e:
                        messages.error(request , e)
                        return redirect(f'/app/saleinvoice/{get_invoice.id}/change/?invoice_type={invoice_type}')
                
            


            SaleInvoice.objects.get(id=get_invoice.id).save()
            messages.success(request , 'Sale Invoice Successfully Updated')


            _save = request.POST.get('_save','')
            _addanother = request.POST.get('_addanother','')
            _continue = request.POST.get('_continue','')

            if _save == "Save":
                return redirect('/app/saleinvoice/')
            elif _addanother == "Save and add another":
                return redirect(f'/app/saleinvoice/add/?invoice_type={invoice_type}')
            elif _continue == "Save and continue editing":
                return redirect(f'/app/saleinvoice/{get_invoice.id}/change/')


        else:
            messages.error(request , 'Invalid Request')
            return redirect(f'/app/saleinvoice/')
    else:
        messages.error(request , 'Sorry User is Not Authenticated')
        return redirect(f'/app/saleinvoice/')
    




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
    open_session = POSSession.objects.filter(
        user=request.user, 
        status='Open',
        branche=branch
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


 
    all_sale_of_pos_count = data_filter_user_wise(request ,POSInvoice , session=open_session).count()

    total_item =   data_filter_user_wise(request , ProductMaster).count()

    try:
        low_stock_products = data_filter_user_wise(request , ProductMaster).annotate(
            total_in=Coalesce(Sum('stockladger__Stock_In'), 0, output_field=DecimalField()),
            total_out=Coalesce(Sum('stockladger__Stock_Out'), 0, output_field=DecimalField()),
            opening_balance_decimal=Cast('Opening_Balance', DecimalField()),
            current_stock=F('opening_balance_decimal') + F('total_in') - F('total_out')
        ).filter(current_stock=0).count()

    except:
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
            POSSession.objects.filter(
                user=request.user, 
                status='Open',
                branche=branch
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
        # try:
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
            
            # total_gross += pos_item.total_gross_amount
            # total_discount += pos_item.discount_amount
            # total_tax += pos_item.tax_amount
        
        # Apply global discount
        # total_discount += global_discount
        
        # # Update invoice totals
        # pos_invoice.gross_amount = total_gross
        # pos_invoice.discount_amount = total_discount
        # pos_invoice.tax_amount = total_tax
        # pos_invoice.net_total = total_gross - total_discount + total_tax

        # pos_invoice.save()
        
        # Update stock ledger and journal entries with cash account selection
        # update_inventory_and_accounts(pos_invoice, data)
        
        # Update session totals
        # session.calculate_totals()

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
            
        # except Exception as e:
        #     return JsonResponse({
        #         'success': False,
        #         'message': f'Error processing sale: {str(e)}'
        #     })
    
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
        product = ProductMaster.objects.get(id=product_id)
        

        return JsonResponse({
            'success': True,
            'product': {
                'id': product.id,
                'name': product.item_name,
                'code': product.Code,
                'sales_price': float(product.sales_Price),
                'sales_tax': float(product.sales_tax),
                'current_stock': product.current_stock(),
                'opening_balance': product.Opening_Balance,
                'uom': product.pri_uom.unit_value if product.pri_uom else ''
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
    invoices = POSInvoice.objects.filter(session=session)
    
    context = {
        'session': session,
        'invoices': invoices,
    }
    
    return render(request, 'pos/session_report.html', context)



@login_required
def get_pos_products(request):
    page = int(request.GET.get("page", 1))
    search = request.GET.get("search", "")

    queryset =  data_filter_user_wise(request, ProductMaster , status="Active")

    if search:
        queryset = queryset.filter(
            Q(item_name__icontains=search) |
            Q(Code=search) |
            Q(category__Account_Title__icontains=search)
        )

    paginator = Paginator(queryset, 20)  # 20 items per page
    products_page = paginator.get_page(page)

    try:
        comp_currency = Company.objects.all().last().currency_type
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
        all_item = POSInvoiceItem.objects.filter(invoice=sale_inv)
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
            
            
            get_awb_design = Company.objects.all().last().AWB_design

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
# from weasyprint import HTML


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
        "categories": Category.objects.all(),
        'as_of_date':date,
        'branch':branch,
        'category':category,
        'search':search,
        'get_branch':get_branch,
        'get_cate':get_cate,
    }

    return render(request, "admin/stock_report.html", context)



from django.http import JsonResponse
from .models import UnitListProductMaster

def get_store_products(request):
    store_id = request.GET.get('store_id')

    products = UnitListProductMaster.objects.filter(
        unit_id=store_id
    ).select_related('product_master')

    data = []

    for p in products:
        data.append({
            "id": p.product_master.id,
            "name": p.product_master.item_name,
            "code": p.product_master.Code,
            'stock': p.product_master.current_stock()
        })

    return JsonResponse({"products": data})






def print_invoice_pdf(request, pk , inv_type):

    try:
        if inv_type == "purchaseinvoice":
            invoice = PurchaseInvoice.objects.get(id=pk)
            items = PurchaseInvoiceItem.objects.filter(inovice=invoice)
        elif inv_type == "saleinvoice":
            invoice = SaleInvoice.objects.get(id=pk)
            items = SaleInvoiceItem.objects.filter(inovice=invoice)
        else:
            invoice = None
            items = None

    except Exception as e:
        messages.error(request , f'Error: {e}')
        return redirect('/')


    if invoice:
        pass
    else:
        messages.error(request , 'Invoice Not Found Please try again')
        return redirect('/')


    print(items , 'items')

    template = get_template("admin/purchase_invoice_export.html")

    context = {
        "logo_url": request.build_absolute_uri(invoice.branche.Branch_Company.logo.url),
        "com_name": invoice.branche.Branch_Company.Company_Name,
        "com_address": invoice.branche.Branch_Company.address,

        "invoice_type": invoice.Invoice_Type,
        "invoice_number": invoice.Voucher_Number,
        "invoice_date": invoice.invoice_date,
        "main_invoice": invoice,
        "main_company": invoice.branche.Branch_Company,
        "DEVELOPED_BY":DEVELOPED_BY,
        "DEVELOPED_BY_URL":DEVELOPED_BY_URL,

        "party": invoice.Party,

        "items": items,

        "gross_total": invoice.Total_Get()['invoice_Gross_total'],
        "disc_total": invoice.Total_Get()['invoice_Discount_Amount_Total'],
        "tax_total": invoice.Total_Get()['invoice_Sale_Tax_Amount_Total'],
        "net_total": invoice.Total_Get()['invoice_Net_Total'],

        'inv_obj_type':inv_type
    }

    return render(request , "admin/purchase_invoice_export.html" , context)
    # html = template.render(context)
    

    # response = HttpResponse(content_type='application/pdf')
    # response['Content-Disposition'] = f'filename=invoice_{pk}.pdf'

    # pisa.CreatePDF(html, dest=response)

    # return response




