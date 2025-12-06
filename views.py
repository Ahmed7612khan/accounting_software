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


from datetime import datetime , timedelta

from .filters import *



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
            consignees = request.POST.getlist('consignee')
            vendors = request.POST.getlist('vendor')
            sale_accounts = request.POST.getlist('sale_account')
            purchase_accounts = request.POST.getlist('purchase_account')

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

                        get_rate = rate_calulate(vendors[i] , shippers[i] , countries[i] , shipment_types[i]  , weight=weights[i])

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
                                customer=get_customer,
                                consignee_name=consignees[i],
                                sale_account=get_sale_account,
                                purchase_account=get_purchase_account,
                                manifest=manifest,
                                Active="Yes"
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



def invoice_report(request):
    if request.user.is_staff or request.user.is_superuser:
        from_date = request.GET.get('from_date')
        to_date = request.GET.get('to_date')

        try:
            get_emp = Employee.objects.get(user=request.user , status="Deactive")
        except:
            messages.error(request , 'Error Employee Profile Not Found')
            return redirect('/')
        
        if get_emp.Report_lock == "Yes":
            messages.error(request , 'Report Access Not Allow')
            return redirect('/')
        else:

            if request.GET and from_date and to_date:
                pass
            else:
                pass

            params =  {}
            return render(request,  'admin/je_report.html' , params)
    
    else:
        return redirect("/")


    


