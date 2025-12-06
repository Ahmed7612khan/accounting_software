import django_filters

from django_filters import DateFilter
from .models import *


class JeReportFilter(django_filters.FilterSet):
    from_date = DateFilter(field_name="created_at" , lookup_expr="gte")
    to_date = DateFilter(field_name="created_at" , lookup_expr="lte")
    class Meta:
        model = JournalEntry
        fields = ['voucher_type' , 'voucher_id' , 'description']

class AccountFilter(django_filters.FilterSet):
    class Meta:
        model = OpenAccount
        fields = ['id' ,  'branche' , 'Nature' , 'Account_type' , 'Status']



class InvoiceFilter(django_filters.FilterSet):
    from_date = DateFilter(field_name="Shipment_Date" , lookup_expr="gte")
    to_date = DateFilter(field_name="Shipment_Date" , lookup_expr="lte")
    class Meta:
        model = Shipment
        fields = ['AWB_Number' , 'Reference' , 'CN_NUMBER' , 'customer' ,  'consignee_name' , 'destination' , 'branche' ,  'Third_Party_Courier' , 'Type' ,  'Status']

