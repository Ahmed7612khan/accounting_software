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
from django.db.models import Sum, F, DecimalField
from django.db.models.functions import Coalesce, Cast

import math

from app.cron import my_scheduled_job , my_scheduled_job_payment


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
                                Third_Party_Delivery_charges=tpl_cost[i],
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
            if get_trans.voucher.Voucher_Method == "Receipt Voucher":
                all_unpaid_invoice = filter_unpaid_invoice(PurchaseInvoice , "Purchase" , Party=get_trans.account , Invoice_Type="PURCHASE RETURN")
                invoice_type = "Purchase_Return"
            else:
                all_unpaid_invoice = filter_unpaid_invoice(PurchaseInvoice , "Purchase" ,  Party=get_trans.account , Invoice_Type="PURCHASE")
                invoice_type = "Purchase"


        elif get_trans.account.Account_type  == "Customer":
            if get_trans.voucher.Voucher_Method == "Receipt Voucher":
                all_unpaid_invoice = filter_unpaid_invoice(SaleInvoice , "Sale", Party=get_trans.account , Invoice_Type="SALE")
                invoice_type = "Sale"
            else:
                all_unpaid_invoice = filter_unpaid_invoice(SaleInvoice , "Sale", Party=get_trans.account , Invoice_Type="SALE RETURN")
                invoice_type = "Sale_Return"
        else:
            all_unpaid_invoice = None


        get_all_unpaid_adjustment = filter_unpaid_adjustment_invoice(party_of_adjustment=get_trans.account)

        print("unpaid invoice" , get_all_unpaid_adjustment)

        if request.method == "POST":

            adjust_type = request.POST.get('adjust_type')
            income_tax_acc = request.POST.get('income_tax_acc')
            income_tax_val = request.POST.get('income_tax_val')
            short_payment_acc = request.POST.get('short_payment_acc')
            short_payment_val = request.POST.get('short_payment_val')
            excess_payment_acc = request.POST.get('excess_payment_acc')
            excess_payment_val = request.POST.get('excess_payment_val')
            adjust_date = request.POST.get('adjust_date')

            adjust_select = request.POST.getlist('adjust_select')
            inv_id_val = request.POST.getlist('inv_id_val')
            adjust_amount = request.POST.getlist('adjust_amount')

            ad_adjust_select = request.POST.getlist('ad_adjust_select')
            ad_inv_id_val = request.POST.getlist('ad_inv_id_val')
            ad_adjust_amount = request.POST.getlist('ad_adjust_amount')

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

            for ac , i_id , a_amt in itertools.zip_longest(adjust_select , inv_id_val , adjust_amount):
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
                    if ac == "Yes" and float(a_amt) > 0 and float(a_amt) <= inv_bal and inv_bal > 0:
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

                        create_adjustment_to_be_payment = AdjustmentDetail.objects.create(
                            user=request.user,
                            branche=get_emp.branche,
                            adjustment=create_invoice,
                            adjustment_invoice=create_invoice,
                            adjust_amount=float(a_amt),
                        )


                        log_action(
                            user=request.user,
                            obj=create_adjustment_to_be_payment,
                            action_flag=ADDITION,
                            message=f"Added By {request.user}"
                        )



            for ac , i_id , a_amt in itertools.zip_longest(ad_adjust_select , ad_inv_id_val , ad_adjust_amount):
                
                try:
                    ad_invo = AdjustmentInvoice.objects.get(id=i_id)
                    inv_bal = ad_invo.Balance_num()
                except:
                    inv_bal = 0
                    ad_invo = None
                

                if ad_invo:
                    if ac == "Yes" and float(a_amt) > 0 and float(a_amt) <= inv_bal and inv_bal > 0:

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




            return JsonResponse({"success": True , 'msg':'Adjustment Saved Successfully'})


        params = {
            'get_all_open_acc':get_all_open_acc,
            'all_unpaid_invoice':all_unpaid_invoice,
            'get_all_unpaid_adjustment':get_all_unpaid_adjustment,
            'get_trans':get_trans,
        }
        return render(request , "admin/adjustment_add.html" , params)
    
        
    else:
        messages.error(request , 'Voucher Add Not Allow')
        return redirect(f'/app/bankbook/')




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
    





# def trial_balance_report(request):
#     """Trial Balance Report Main Page"""
#     # Get branches for filter dropdown
#     branches = data_filter_branch_data(request)
    
#     context = {
#         'branches': branches,
#         'page_title': 'Trial Balance Report'
#     }
#     return render(request, 'admin/trial_balance.html', context)

# def trial_balance_data(request):
#     """API endpoint for Trial Balance data (AJAX)"""
#     if request.method == 'GET':
#         try:
#             # Get filter parameters
#             start_date_str = request.GET.get('startDate')
#             end_date_str = request.GET.get('endDate')
#             branch_id = request.GET.get('branch')
#             account_type = request.GET.get('accountType')

#             print('data_str' , start_date_str , end_date_str)

            
#             # Convert dates
#             start_date = None
#             end_date = None
            
#             if start_date_str:
#                 start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
#             if end_date_str:
#                 end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            

#             print('date' , start_date , end_date)
#             # Filter accounts based on user permissions
#             accounts = data_filter_user_wise(request, OpenAccount, Status='Active')
            
#             # Apply additional filters
#             if branch_id:
#                 accounts = accounts.filter(branche_id=branch_id)
            
#             if account_type:
#                 accounts = accounts.filter(Account_type=account_type)
            
#             # Prepare trial balance data
#             trial_balance_data = []
#             total_debit = 0
#             total_credit = 0
            
#             for account in accounts:
#                 # Get opening balance as of start date
#                 opening_balance = 0
#                 if start_date:
#                     opening_balance = float(account.Open_Balance(start_date))
                
#                 # Filter journal entries by date range
#                 journal_entries = JournalEntry.objects.filter(account=account)
                
#                 if start_date and end_date:
#                     journal_entries = journal_entries.filter(
#                         created_at__date__range=[start_date, end_date]
#                 )
#                 elif start_date:
#                     journal_entries = journal_entries.filter(
#                         created_at__date__gte=start_date
#                     )
#                 elif end_date:
#                     journal_entries = journal_entries.filter(
#                         created_at__date__lte=end_date
#                     )
                
#                 # Calculate debit and credit totals for the period
#                 period_debit = journal_entries.aggregate(
#                     total_debit=Sum('debit')
#                 )['total_debit'] or 0
                
#                 period_credit = journal_entries.aggregate(
#                     total_credit=Sum('credit')
#                 )['total_credit'] or 0
                
#                 # Calculate closing balance
#                 closing_balance = opening_balance + float(period_debit) - float(period_credit)
                
#                 # Determine debit/credit columns for trial balance
#                 if closing_balance >= 0:
#                     debit_amount = abs(closing_balance)
#                     credit_amount = 0
#                 else:
#                     debit_amount = 0
#                     credit_amount = abs(closing_balance)
                
#                 total_debit += debit_amount
#                 total_credit += credit_amount
                
#                 trial_balance_data.append({
#                     'code': account.Code,
#                     'name': account.Account_Name,
#                     'type': account.Account_type,
#                     'branch': account.branche.Branche_Name if account.branche else 'N/A',
#                     'debit': debit_amount,
#                     'credit': credit_amount,
#                     'balance': closing_balance
#                 })
            
#             # Sort by account code
#             trial_balance_data.sort(key=lambda x: x['code'])
            
#             response_data = {
#                 'success': True,
#                 'data': trial_balance_data,
#                 'summary': {
#                     'total_debit': total_debit,
#                     'total_credit': total_credit,
#                     'difference': total_debit - total_credit,
#                     'record_count': len(trial_balance_data)
#                 }
#             }
            
#             return JsonResponse(response_data)
            
#         except Exception as e:
#             return JsonResponse({
#                 'success': False,
#                 'error': str(e)
#             }, status=400)
    
#     return JsonResponse({'success': False, 'error': 'Invalid request method'}, status=400)




from django.http import JsonResponse
from django.template.loader import render_to_string
from django.db.models import Sum, Q
from decimal import Decimal
from django.shortcuts import get_object_or_404


def accounts_tree(request):
    """Accounts Tree View"""
    branches = data_filter_branch_data(request)
    
    # Get root accounts (accounts without parent)
    root_accounts = data_filter_user_wise(request, Accounts).filter(Control_Account__isnull=True)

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
        show_balances = request.GET.get('show_balances', 'false') == 'true'
        as_of_date = request.GET.get('as_of_date')


        # Filter accounts based on user permissions
        accounts = Accounts.objects.all()
        all_je_entries = data_filter_user_wise(request, JournalEntry)
        open_accounts = data_filter_user_wise(request, OpenAccount, Status='Active')
        branch_id_is = None
        
        if branch_id:
            branch_id_is = branch_id
            all_je_entries = data_filter_user_wise(request, JournalEntry, branche__id=branch_id)

            open_accounts = open_accounts.filter(branche__id=branch_id)
        
        
        # Build tree structure with debit/credit breakdown
        def build_tree(parent_id=None, level=0):
            children = []
            
            # Get child accounts
            child_accounts = accounts.filter(Control_Account_id=parent_id)
            for account in child_accounts:
                # Calculate debit/credit for this account and its children
                debit, credit, balance = calculate_account_debit_credit(account, open_accounts, as_of_date , branch_id_is)
                
                child_data = {
                    'id': f"account_{account.id}",
                    'account_code': account.Code,
                    'account_title': account.Account_Title,
                    'account_type': 'Control',
                    'level': level,
                    'debit': numberformet(float(debit)),
                    'credit': numberformet(float(credit)),
                    'balance': numberformet(float(balance)),
                    'children': build_tree(account.id, level + 1),
                    'is_open_account': False
                }
                
                # Add open accounts under this control account
                open_accs = open_accounts.filter(Nature=account)
                for open_acc in open_accs:
                    open_debit, open_credit, open_balance = calculate_open_account_debit_credit(open_acc, as_of_date , branch_id_is)
                    
                    child_data['children'].append({
                        'id': f"openacc_{open_acc.id}",
                        'account_code': open_acc.Code,
                        'account_title': open_acc.Account_Name,
                        'account_type': open_acc.Account_type,
                        'level': level + 1,
                        'debit': numberformet(float(open_debit)),
                        'credit': numberformet(float(open_credit)),
                        'balance': numberformet(float(open_balance)),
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
            open_debit, open_credit, open_balance = calculate_open_account_debit_credit(open_acc, as_of_date , branch_id_is)
            
            tree_data.append({
                'id': f"openacc_{open_acc.id}",
                'account_code': open_acc.Code,
                'account_title': open_acc.Account_Name,
                'account_type': open_acc.Account_type,
                'level': 0,
                'debit': numberformet(float(open_debit)),
                'credit': numberformet(float(open_credit)),
                'balance': numberformet(float(open_balance)),
                'children': [],
                'is_open_account': True
            })
        

        

        journal_entries = all_je_entries.filter(created_at__date__lte=as_of_date)
        debit_total = journal_entries.aggregate(total_debit=Sum('debit'))['total_debit'] or Decimal('0')
        credit_total = journal_entries.aggregate(total_credit=Sum('credit'))['total_credit'] or Decimal('0')
        differance = credit_total - debit_total

        return JsonResponse({'success': True, 'data': tree_data , 'debit_total':numberformet(debit_total) , 'credit_total':numberformet(credit_total) , 'differance':numberformet(differance) , 'asOfdate':as_of_date})
            
        # except Exception as e:
        #     return JsonResponse({'success': False, 'error': str(e)})

def calculate_account_debit_credit(account, open_accounts, as_of_date=None , branch_id_is=None):
    """Calculate debit/credit breakdown for a control account"""
    total_debit = 0
    total_credit = 0
    
    # Get all open accounts under this control account
    open_accs = open_accounts.filter(Nature=account)
    for open_acc in open_accs:
        debit, credit, balance = calculate_open_account_debit_credit(open_acc, as_of_date , branch_id_is)
        total_debit += debit
        total_credit += credit
    
    # Recursively calculate for child control accounts
    child_accounts = Accounts.objects.filter(Control_Account=account)
    for child_account in child_accounts:
        debit, credit, balance = calculate_account_debit_credit(child_account, open_accounts, as_of_date , branch_id_is)
        total_debit += debit
        total_credit += credit
    
    balance = total_debit - total_credit

    if balance >= 0:
        total_debit = balance
        total_credit = 0
    else:
        total_debit = 0
        total_credit = abs(balance)
    
    return total_debit, total_credit, balance

def calculate_open_account_debit_credit(open_account, as_of_date=None , branch_id_is=None):
    """Calculate debit/credit breakdown for an open account"""
    if branch_id_is:
        journal_entries = JournalEntry.objects.filter(branche__id=branch_id_is , account=open_account)
    else:
        journal_entries = JournalEntry.objects.filter(account=open_account)
    
    if as_of_date:
        journal_entries = journal_entries.filter(created_at__date__lte=as_of_date)
    
    debit_total = journal_entries.aggregate(total_debit=Sum('debit'))['total_debit'] or Decimal('0')
    credit_total = journal_entries.aggregate(total_credit=Sum('credit'))['total_credit'] or Decimal('0')
    
    opening_balance = Decimal(str(open_account.Opening_Balance))
    
    # Determine if opening balance is debit or credit
    if opening_balance >= 0:
        debit_total += opening_balance
    else:
        credit_total += abs(opening_balance)
    
    balance = debit_total - credit_total

    if balance >= 0:
        debit_total = balance
        credit_total = Decimal('0')
    else:
        debit_total = Decimal('0')
        credit_total = abs(balance)

    return float(debit_total), float(credit_total), balance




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

    request_data = accounts_tree_api(request)

    data_parse = json.loads(request_data.content)

    if data_parse['success'] == True:
        data = data_parse['data']
    else:
        return HttpResponse(data_parse)

    # Flatten the nested JSON data
    flattened_data = flatten_data(data , data_parse)
    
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
        worksheet.merge_cells('A1:D1')
        title_cell = worksheet['A1']
        title_cell.value = f"Trial Balance Report | {data_parse['asOfdate']}"
        title_cell.font = Font(size=16, bold=True)
        title_cell.alignment = Alignment(horizontal='center', vertical='center')
        
        # Add total row
        total_row = len(df) + 3  # +3 because we started from row 3 (header title + column headers + data offset)
        
        # Add "Total" label
        worksheet.cell(row=total_row, column=1).value = "TOTAL"
        worksheet.cell(row=total_row, column=1).font = Font(bold=True)
        worksheet.cell(row=total_row, column=1).alignment = Alignment(horizontal='right')
        
        # Add total debit
        worksheet.cell(row=total_row, column=3).value = data_parse['debit_total']
        worksheet.cell(row=total_row, column=3).font = Font(bold=True)
        
        # Add total credit
        worksheet.cell(row=total_row, column=4).value = data_parse['credit_total']
        worksheet.cell(row=total_row, column=4).font = Font(bold=True)
        
        # Format total row
        thin = Side(border_style='thin', color='000000')
        border = Border(top=thin, bottom=thin)
        for col in range(1, 5):  # Columns A to F
            worksheet.cell(row=total_row, column=col).border = border

        
        format_excel_sheet(worksheet, workbook)

        # Apply formatting
    
    return response



def flatten_data(accounts, data=None ,  level=0, flattened=None):


    if flattened is None:
        flattened = []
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

        flattened.append({
            'Account Title': f"{spance_str} {account['account_title']} | {account['account_code']}",
            # 'Account Type': account['account_type'],
            'Level': account['level'],
            'Debit': account['debit'],
            'Credit': account['credit'],
            # 'Balance': account['balance'],
            # 'Is Open Account': account['is_open_account']
        })
        
        # Add children recursively
        if account['children']:
            flatten_data(account['children'], data , level + 1, flattened)
    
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

     # Styles
    header_fill = PatternFill(start_color='FF366092', end_color='FF366092', fill_type='solid')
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
        if cell.value == "Account Title":
            col_idx = cell.column
            break
    if not col_idx:
        return

    # Loop rows (skip header row)
    for row in worksheet.iter_rows(min_row=2):
        level = row[ worksheet.max_column - 3 ].value if "Level" in [c.value for c in worksheet[2]] else None  # try to get "Level" col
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

    

    
    low_stock_products = data_filter_user_wise(request, ProductMaster).annotate(
        # NULL-safe Opening_Balance as Decimal
        opening_balance_decimal=Coalesce(
            Cast('Opening_Balance', DecimalField()), 
            Value(0, output_field=DecimalField())
        ),
        # Sum NULL-safe & Decimal
        total_in=Coalesce(
            Cast(Sum('stockladger__Stock_In'), DecimalField()),
            Value(0, output_field=DecimalField())
        ),
        total_out=Coalesce(
            Cast(Sum('stockladger__Stock_Out'), DecimalField()),
            Value(0, output_field=DecimalField())
        ),
        # ExpressionWrapper ensures arithmetic result is Decimal
        current_stock=ExpressionWrapper(
            F('opening_balance_decimal') + F('total_in') - F('total_out'),
            output_field=DecimalField()
        )
    ).filter(current_stock=0).count()
    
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