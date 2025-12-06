
from .models import Company , CurrencyList

def ThemeContext(request):
    try:
        com = Company.objects.all().last()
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
            'hls':'ba',
            'bag_weight':30,
            'invoice_method':com.invoice_method,
            'Invoice_Note':com.Invoice_Note
        }
    else:
        params = {
            "com_name" :"",
            "doamin" :"",
            "email": "",
            "contact_phone" :"",
            "com_address":"",
            "currency":'Rs.',
            "logo":"",
            "fav_icon":"",
            'web_color':"#000",
            'hls':'21',
            'bag_weight':30,
            'invoice_method':"FIFO",
            'Invoice_Note':""
        }

    return params

