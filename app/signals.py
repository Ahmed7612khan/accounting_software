from django.db.models.signals import pre_delete
from django.dispatch import receiver
from django.contrib.contenttypes.models import ContentType

from .models import *

@receiver(pre_delete, sender=Shipment)
def delete_related_journal_entries(sender, instance, **kwargs):
    shipment_ct = ContentType.objects.get_for_model(Shipment)
    JournalEntry.objects.filter(voucher_type=shipment_ct, voucher_id=instance.id).delete()



@receiver(pre_delete, sender=BankVoucherTransaction)
def delete_related_bank_journal_entries(sender, instance, **kwargs):
    bank_ct = ContentType.objects.get_for_model(BankVoucherTransaction)
    JournalEntry.objects.filter(voucher_type=bank_ct, voucher_id=instance.id).delete()


@receiver(pre_delete, sender=CashVoucherTransaction)
def delete_related_cash_journal_entries(sender, instance, **kwargs):
    cash_ct = ContentType.objects.get_for_model(CashVoucherTransaction)
    JournalEntry.objects.filter(voucher_type=cash_ct, voucher_id=instance.id).delete()


@receiver(pre_delete, sender=PurchaseInvoice)
def delete_related_purchase_journal_entries(sender, instance, **kwargs):
    purchase_ct = ContentType.objects.get_for_model(PurchaseInvoice)
    JournalEntry.objects.filter(voucher_type=purchase_ct, voucher_id=instance.id).delete()


@receiver(pre_delete, sender=SaleInvoice)
def delete_related_sale_journal_entries(sender, instance, **kwargs):
    sale_ct = ContentType.objects.get_for_model(SaleInvoice)
    JournalEntry.objects.filter(voucher_type=sale_ct, voucher_id=instance.id).delete()




@receiver(pre_delete, sender=PurchaseInvoiceItem)
def delete_related_purchaseitem_stock_entries(sender, instance, **kwargs):
    purchase_team_ct = ContentType.objects.get_for_model(PurchaseInvoiceItem)
    StockLadger.objects.filter(voucher_type=purchase_team_ct, voucher_id=instance.id).delete()



@receiver(pre_delete, sender=SaleInvoiceItem)
def delete_related_saleitem_stock_entries(sender, instance, **kwargs):
    sale_team_ct = ContentType.objects.get_for_model(SaleInvoiceItem)
    StockLadger.objects.filter(voucher_type=sale_team_ct, voucher_id=instance.id).delete()




@receiver(pre_delete, sender=POSInvoice)
def delete_related_posinvoice_journal_entries(sender, instance, **kwargs):
    posinvoice_ct = ContentType.objects.get_for_model(POSInvoice)
    JournalEntry.objects.filter(voucher_type=posinvoice_ct, voucher_id=instance.id).delete()


@receiver(pre_delete, sender=POSInvoiceItem)
def delete_related_posinvoiceitem_stock_entries(sender, instance, **kwargs):
    posinvitem_ct = ContentType.objects.get_for_model(POSInvoiceItem)
    StockLadger.objects.filter(voucher_type=posinvitem_ct, voucher_id=instance.id).delete()



@receiver(pre_delete, sender=AdjustmentInvoice)
def delete_related_adjustment_journal_entries(sender, instance, **kwargs):
    adjustment_ct = ContentType.objects.get_for_model(AdjustmentInvoice)
    JournalEntry.objects.filter(voucher_type=adjustment_ct, voucher_id=instance.id).delete()
    AdjustmentDetail.objects.filter(adjustment__id=instance.id).delete()



@receiver(pre_delete, sender=JournalVoucherEntry)
def delete_related_JournalVoucherEntry_journal_entries(sender, instance, **kwargs):
    jv_ct = ContentType.objects.get_for_model(JournalVoucherEntry)
    JournalEntry.objects.filter(voucher_type=jv_ct, voucher_id=instance.id).delete()


@receiver(pre_delete, sender=InternalChallanLineItem)
def delete_related_interalchallanitems_stock_entries(sender, instance, **kwargs):
    challan_item_ct = ContentType.objects.get_for_model(InternalChallanLineItem)
    StockLadger.objects.filter(voucher_type=challan_item_ct, voucher_id=instance.id).delete()
    DepartmentStockLadger.objects.filter(voucher_type=challan_item_ct, voucher_id=instance.id).delete()



@receiver(pre_delete, sender=StockTransferLineItem)
def delete_related_stocktransferlineitem_stock_entries(sender, instance, **kwargs):
    st_voucher_item_ct = ContentType.objects.get_for_model(StockTransferLineItem)
    StockLadger.objects.filter(voucher_type=st_voucher_item_ct, voucher_id=instance.id).delete()
