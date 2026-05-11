
from app.models import *
from django.utils import timezone
from django.db.models import Q


def my_scheduled_job():
    parcels = SaleInvoice.objects.filter(
        DELIVERY_RIDER__isnull=False, DELIVERY_RIDER__Auto_Update_Status="YES"
    ).exclude(Q(Status="Delivered") | Q(Status="RTS Parcel") | Q(Status="Return Received"))


    company = Company.objects.all().first()

    success_CN, error_CN = [], []
    total_done = 0

    delivered_keywords = {
        "delivered", "delivered to customer", "client settled",
        "courier settled", "d-delivered", "shipment - delivered" , "parcel delivered" , "delivered success" , "delivered successfully" , "delivery success" , "delivery done"
    }

    return_keywords = {
        "ready to return", "delivery under review",
        "return to vendor/return to shipper", "return" , "returned" , "return delivery" , "return delivered" , "RTO" ,  "RST" ,  "delivery return" , "delivery returnd"
    }

    attempt_keywords = {
        "pending", "attempt made", "attempt", "unsuccessful delivery attempt",
        "attempted", "delivery unsuccessful", "re-attempt" , "unsuccessful"
    }

    cancel_keywords = {
        "cancelled", "cancel", "refused", "rejected"
    }

    advice_keywords = {
        "shipper advice", "advice", "not responding", "not available",
        "not answering", "no answering", "incomplete",
        "not received", "no received", "missing", "miss"
    }

    dispatched_keywords = {
        "arrival", "arrived", "parcel received", "dispatched", "dispatch" , "arrive" , "pickup done" , "pickup complete" , "picked" , "booking received" , "item received"
    }

    for parcel in parcels:
        try:
            status_data = parcel.ApiTracking()
            if not status_data:
                continue

            api_status = status_data.get('parcel_status', '').strip()
            api_status_lower = api_status.lower()
            api_amount = status_data.get('amount', 0)

            # Log status in ThirdPartyTracking
            last_status = ThirdPartyTracking.objects.filter(parcel=parcel).last()
            if not last_status or last_status.status != api_status:
                ThirdPartyTracking.objects.create(
                    parcel=parcel,
                    status=api_status,
                    status_date=str(timezone.now())
                )

            # Determine updated status
            mark_status = None
            rider = parcel.DELIVERY_RIDER
            tpl_name = rider.Company_Name if rider else "N/A"


            if any(word.lower() in api_status_lower for word in return_keywords):
                if rider.Auto_Update_attempt_and_Return == "YES":
                    mark_status = "Ready to Return" 
            elif any(word.lower() in api_status_lower for word in attempt_keywords):
                if rider.Auto_Update_attempt_and_Return == "YES":
                    mark_status = "Attempted" 

            elif any(word in api_status_lower for word in advice_keywords):
                if rider.Auto_Update_attempt_and_Return == "YES":
                    mark_status = "Shipper Advice" 

            elif any(word.lower() in api_status_lower for word in cancel_keywords):
                if rider.Auto_Update_attempt_and_Return == "YES":
                    mark_status = "TPL Booking Cancelled"
                
            elif any(word.lower() in api_status_lower for word in dispatched_keywords):
                if rider.Auto_Update_attempt_and_Return == "YES":
                    mark_status = "Dispatched"
            
            elif any(word.lower() == api_status_lower for word in delivered_keywords):
                if rider.Auto_Update_Status == "YES":
                    mark_status = "Delivered"


            if mark_status:
                parcel.Status = mark_status
                total_done += 1
                success_CN.append({'CN': parcel.Voucher_Number, 'msg': 'success', 'TPL': tpl_name, 'status': mark_status})
            else:
                success_CN.append({'CN': parcel.Voucher_Number, 'msg': 'info', 'TPL': tpl_name, 'status': parcel.Status})

            if api_amount > 0:
                parcel.TPL_Delivery_charges = api_amount

            parcel.save()

        except Exception as e:
            error_CN.append({'CN': parcel.Voucher_Number, 'msg': str(e), 'TPL': parcel.DELIVERY_RIDER.Company_Name, 'status': parcel.Status})

    if getattr(company, 'CornJob_Logs', "No") == "Yes":
        CornJobs.objects.create(
            job_Title="Job | Status Mark",
            Success_Total=len(success_CN),
            Error_Total=len(error_CN),
            Success_List=success_CN,
            Error_List=error_CN,
            Total_CN=parcels.count(),
            Done_Total=total_done
        )

    return {"request": "complete", "success_cn": success_CN, "error_cn": error_CN}




def my_scheduled_job_payment():
    get_all_parcel = SaleInvoice.objects.filter(Q(Status="Delivered") | Q(Status="RTS Parcel") , DELIVERY_RIDER__isnull=False , DELIVERY_RIDER__Auto_Update_Payment="YES" , TPL_Payment_status="Unpaid" )

    success_CN = []
    error_CN = []
    total_done = 0
    for i in get_all_parcel:
        try:
            get_pay_status_api = i.PAYMENT_STATUS()

            if get_pay_status_api['Status'] == "Paid":
                i.TPL_Payment_status = "Paid"
                total_done += 1
                success_CN.append({'CN':i.Voucher_Number , 'msg':'success' , 'TPL':i.DELIVERY_RIDER.Company_Name , 'status':get_pay_status_api['Status']})
            else:
                success_CN.append({'CN':i.Voucher_Number , 'msg':'info' , 'TPL':i.DELIVERY_RIDER.Company_Name , 'status':get_pay_status_api['Status']})
            
            if get_pay_status_api['amount'] > 0:
                i.TPL_Delivery_charges = get_pay_status_api['amount']

            i.save()

        except Exception as e:
            error_CN.append({'CN':i.Voucher_Number , 'msg':f'{e}' , 'TPL':i.DELIVERY_RIDER.Company_Name , 'status':"Unpaid"}) 
    

    try:
        get_com = Company.objects.all().first().CornJob_Logs
    except:
        get_com = "No"

    if get_com == "Yes":
        create_job_log = CornJobs.objects.create(job_Title="Job | Paid Mark" , Success_Total=len(success_CN) , Error_Total=len(error_CN) , Success_List=success_CN , Error_List=error_CN ,  Total_CN=get_all_parcel.count() , Done_Total=total_done)



    return {"request":"complate" , "success_cn":success_CN , 'error_cn':error_CN}


