
from .models import Company , Employee

def ThemeContext(request):
    try:
        emp = Employee.objects.get(user=request.user)
        emp_branch = emp.branche
        # 🔹 Get company from branch
        com = emp_branch.Branch_Company if emp_branch else None
    except:
        com = None


    if com:
        params = {
            "com_name" :com.Company_Name,
            "doamin" :com.doamin,
            "email": com.email,
            "contact_phone" :com.contact_phone,
            "com_address":com.address,
            "currency":com.currency_type,
            "logo":com.logo,
            "fav_icon":com.Fav_Icon,
            'web_color':com.Color,
            'text_color':com.Text_Color,
            'hls':'ba',
            'bag_weight':30,
            'invoice_method':com.invoice_method,
            'Invoice_Note':com.Invoice_Note,
            "Purchase_module_is":com.Purchase_module_is,
            "Sale_module_is":com.Sale_module_is,
            "Inventory_module_is":com.Inventory_module_is,
            "Shipment_module_is":com.Shipment_module_is,
            "Payment_module_is":com.Payment_module_is,
            "POS_module_is":com.POS_module_is,
            "direct_Purchase_module_is" : com.direct_Purchase_module_is,
            "direct_Sale_module_is":com.direct_Sale_module_is,
            
        }
    else:
        params = {
            "com_name" :"",
            "doamin" :"",
            "email": "",
            "contact_phone" :"",
            "com_address":"",
            "currency":'Rs.',
            "logo":"https://iepsnetwork.com/assets/img/ieps%20logo%20concept.png",
            "fav_icon":"",
            'web_color':"#000",
            'text_color':"#fff",
            'hls':'21',
            'bag_weight':30,
            'invoice_method':"FIFO",
            'Invoice_Note':"",
            "Purchase_module_is":True,
            "Sale_module_is":True,
            "Inventory_module_is":True,
            "Shipment_module_is":True,
            "Payment_module_is":True,
            "POS_module_is":True,
            "direct_Purchase_module_is" : True,
            "direct_Sale_module_is":True,
        }

    return params

