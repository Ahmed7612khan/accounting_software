from django.db import models
from django.contrib.auth.models import User
from datetime import date, datetime
from ibp import settings
from django.utils import timezone
from django.db.models import Sum , Count
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
# from Payment.models import *
from django.utils.html import mark_safe

from location_field.models.plain import PlainLocationField
from django.shortcuts import redirect
from barcode import EAN13 ,Code128
from barcode.writer import ImageWriter
import qrcode
from ibp.settings import MEDIA_ROOT

from ibp.settings import modal_code_gen

from ibp.settings import numberformet

from tablib import Dataset

from django.contrib.admin.models import LogEntry, CHANGE, ADDITION, DELETION
from django.utils.encoding import force_str
from decimal import Decimal , ROUND_HALF_UP , ROUND_DOWN

import requests
from ibp.settings import MEDIA_ROOT  , DOMAIN , ADMIN_LINK
from django.test import RequestFactory
from django.contrib.messages.storage.fallback import FallbackStorage

from django.db.models import Sum, F, DecimalField, ExpressionWrapper, Q , Value, Case, When
from django.db.models.functions import Coalesce
from django.db.models import Func , OuterRef, Subquery
from django.db.backends.signals import connection_created



DEVELOPED_BY = "IEPS NETWORK"
DEVELOPED_BY_URL = "https://iepsnetwork.com/"





def calculate_cogs_for_product(request, product_id, quantity_sold, from_date=None, to_date=None):
    """
    Calculate COGS for a specific product using FIFO method.

    FIFO layers:
    1. Opening Stock from UnitListProductMaster
    2. Purchase Invoice Items

    Returns:
        {
            'total_cogs': float,
            'details': list,
            'quantity_tracked': float
        }
    """

    from decimal import Decimal
    from django.db.models import Sum

    remaining_quantity = Decimal(str(quantity_sold))
    total_cogs = Decimal('0.00')
    cogs_details = []

    # ---------------------------------------------------------
    # 1. GET PRODUCT OPENING STOCK
    # ---------------------------------------------------------

    product = ProductMaster.objects.get(id=product_id)

    opening_stocks = UnitListProductMaster.objects.filter(
        product_master=product
    )


    for opening_stock in opening_stocks:

        if remaining_quantity <= 0:
            break

        opening_qty = Decimal(str(
            opening_stock.Opening_Balance_1 or 0
        ))

        opening_amount = Decimal(str(
            opening_stock.Opening_Amount or 0
        ))

        if opening_qty <= 0:
            continue

        opening_rate = opening_amount / opening_qty

        quantity_used = min(
            opening_qty,
            remaining_quantity
        )

        cogs_amount = quantity_used * opening_rate

        total_cogs += cogs_amount

        cogs_details.append({
            'purchase_invoice': 'Opening Stock',
            'purchase_date': None,
            'quantity_used': float(quantity_used),
            'rate_per_unit': float(opening_rate),
            'total_cost': float(cogs_amount),
            'product': product.item_name,
            'store': opening_stock.unit.unit_name if opening_stock.unit else None,
        })

        remaining_quantity -= quantity_used

    # ---------------------------------------------------------
    # 2. GET PURCHASE INVOICE ITEMS
    # ---------------------------------------------------------

    if remaining_quantity > 0:

        purchase_items = data_filter_user_wise(
            request,
            PurchaseInvoiceItem
        ).filter(
            Product_id=product_id,
            Quantity_Primary__gt=0,
            inovice__Invoice_Type='PURCHASE'
        )

        # IMPORTANT:
        # If from_date is supplied, don't only look at purchases
        # inside the report period.
        #
        # For FIFO, we need previous purchases as inventory layers.
        # Therefore only use to_date as the upper limit.

        if to_date:
            purchase_items = purchase_items.filter(
                inovice__invoice_date__lte=to_date
            )

        purchase_items = purchase_items.select_related(
            'Product',
            'inovice'
        ).order_by(
            'inovice__invoice_date',
            'id'
        )

        # -----------------------------------------------------
        # 3. FIFO PURCHASE LAYERS
        # -----------------------------------------------------

        for item in purchase_items:

            if remaining_quantity <= 0:
                break

            item_qty = Decimal(str(
                item.Quantity_Primary
            ))

            item_rate = Decimal(str(
                item.Rate
            ))

            if item_qty <= 0:
                continue

            quantity_used = min(
                item_qty,
                remaining_quantity
            )

            cogs_amount = (
                quantity_used * item_rate
            )

            total_cogs += cogs_amount

            cogs_details.append({
                'purchase_invoice': item.inovice.Voucher_Number,
                'purchase_date': item.inovice.invoice_date,
                'quantity_used': float(quantity_used),
                'rate_per_unit': float(item_rate),
                'total_cost': float(cogs_amount),
                'product': item.Product.item_name
            })

            remaining_quantity -= quantity_used

    # ---------------------------------------------------------
    # 4. IF STOCK IS STILL NOT AVAILABLE
    # ---------------------------------------------------------

    if remaining_quantity > 0:

        current_stock = item_store_wise_current_stock(
            request,
            product
        )

        if current_stock > 0:

            last_purchase = purchase_items.order_by(
                '-inovice__invoice_date'
            ).first()

            if last_purchase:

                avg_rate = Decimal(str(
                    last_purchase.Rate
                ))

                cogs_amount = (
                    remaining_quantity * avg_rate
                )

                total_cogs += cogs_amount

                cogs_details.append({
                    'purchase_invoice': 'Current Stock (Estimate)',
                    'purchase_date': None,
                    'quantity_used': float(remaining_quantity),
                    'rate_per_unit': float(avg_rate),
                    'total_cost': float(cogs_amount),
                    'product': product.item_name
                })

                remaining_quantity = Decimal('0.00')

    return {
        'total_cogs': float(total_cogs),
        'details': cogs_details,
        'quantity_tracked': float(quantity_sold) - float(remaining_quantity)
    }




def calculate_cogs_report(request, from_date, to_date, branch_id=None):
    """
    Calculate COGS report using UNION of SaleInvoiceItem and POSInvoiceItem
    """

    # --- Regular SaleInvoiceItem ---
    sale_items = data_filter_user_wise(request, SaleInvoiceItem).filter(
        inovice__invoice_date__range=[from_date, to_date],
        inovice__Invoice_Type='SALE'
    )

    # --- POSInvoiceItem ---
    pos_sale_items = data_filter_user_wise(request, POSInvoiceItem).filter(
        invoice__invoice_date__date__range=[from_date, to_date],
        invoice__invoice_type='SALE'
    )

    if branch_id:
        sale_items = sale_items.filter(branche_id=branch_id)
        pos_sale_items = pos_sale_items.filter(branche_id=branch_id)

    # --- Annotate regular items ---
    regular_qs = sale_items.annotate(
        product_id=F('Product__id'),
        product_name=F('Product__item_name'),
        product_code=F('Product__Code'),
        qty=F('Quantity_Primary'),
        sale_amt=ExpressionWrapper(
            F('Rate') * F('Quantity_Primary') - F('Discount_Amount'),
            output_field=DecimalField(max_digits=20, decimal_places=2)
        ),
    ).values('product_id', 'product_name', 'product_code', 'qty', 'sale_amt')

    # --- Annotate POS items ---
    pos_qs = pos_sale_items.annotate(
        product_ids=F('product__id'),
        product_name=F('product__item_name'),
        product_code=F('product__Code'),
        qty=F('quantity'),
        sale_amt=ExpressionWrapper(
            F('unit_price') * F('quantity') - F('discount_amount'),
            output_field=DecimalField(max_digits=20, decimal_places=2)
        ),
    ).values('product_ids', 'product_name', 'product_code', 'qty', 'sale_amt')

    # --- Combine with union ---
    combined = regular_qs.union(pos_qs, all=True)

    # --- Aggregate by product ---
    from collections import defaultdict
    product_totals = defaultdict(lambda: {
        'product_name': '',
        'product_code': '',
        'total_quantity': Decimal('0.00'),
        'sale_amount': Decimal('0.00'),
    })

    for row in combined:
        pid = row['product_id']
        product_totals[pid]['product_name'] = row['product_name']
        product_totals[pid]['product_code'] = row['product_code']
        product_totals[pid]['total_quantity'] += Decimal(str(row['qty'] or 0))
        product_totals[pid]['sale_amount'] += Decimal(str(row['sale_amt'] or 0))

    # --- Calculate COGS for each product ---
    cogs_report = []
    total_cogs = Decimal('0.00')
    total_sale_amount = Decimal('0.00')

    for pid, data in product_totals.items():
        quantity_sold = data['total_quantity']
        sale_total = data['sale_amount']

        if quantity_sold <= 0:
            continue

        cogs_result = calculate_cogs_for_product(
            request, pid, quantity_sold,
            from_date=from_date, to_date=to_date
        )

        if cogs_result['total_cogs'] == 0 and quantity_sold > 0:
            cogs_result = calculate_cogs_for_product(
                request, pid, quantity_sold, to_date=to_date
            )

        profit = float(sale_total) - cogs_result['total_cogs']

        cogs_report.append({
            'product_code': data['product_code'],
            'product_name': data['product_name'],
            'product_id': pid,
            'quantity_sold': float(quantity_sold),
            'sale_amount': float(sale_total),
            'cogs': cogs_result['total_cogs'],
            'gross_profit': profit,
            'profit_margin': (profit / float(sale_total) * 100) if sale_total > 0 else 0,
            'cogs_details': cogs_result['details']
        })

        total_cogs += Decimal(str(cogs_result['total_cogs']))
        total_sale_amount += sale_total

    return {
        'products': cogs_report,
        'total_sale_amount': float(total_sale_amount),
        'total_cogs': float(total_cogs),
        'total_gross_profit': float(total_sale_amount - total_cogs),
        'overall_margin': (
            (float(total_sale_amount - total_cogs)) / float(total_sale_amount) * 100
        ) if total_sale_amount > 0 else 0
    }

def code_increment(prefix , current_code , ctrl_obj , child_obj):

    last_code = None

    if ctrl_obj and child_obj:
        last_code = max(ctrl_obj.Code, child_obj.Code)
    elif ctrl_obj:
        last_code = ctrl_obj.Code
    elif child_obj:
        last_code = child_obj.Code
    else:
        last_code = f"{current_code}01"
        return last_code

    num_part = last_code.replace(prefix, "")
    new_num = int(num_part) + 1
    return prefix + str(new_num).zfill(len(num_part))


def clean_decimal(val):
    if val == 0:
        return 0
    else:
        return format(val.normalize(), 'f').rstrip('0').rstrip('.')

def create_request(url):
    factory = RequestFactory()
    request = factory.get(url)
    setattr(request, 'session', 'session')
    messages = FallbackStorage(request)
    setattr(request, '_messages', messages)
    return request



TYPE = (
    ('Raw Material' , 'Raw Material'),
    ('Finish Goods' , 'Finish Goods'),
    ('Service Base' , 'Service Base'),
)



STATUS = (
    ('Active' , 'Active'),
    ('Deactive' , 'Deactive'),
)


PRICE_LIST = (
    ('Whole Sale' , 'Whole Sale'),
    ('Retail' , 'Retail'),
)



YES_OR_NO = (
    ('YES' , "YES"),
    ('NO' , 'NO')
)




class Round(Func):
    function = 'ROUND'
    arity = 2


class TruncateDown(Func):
    """
    SQL equivalent of Decimal.quantize(Decimal('0.01'), rounding=ROUND_DOWN).
    MySQL's TRUNCATE(x, d) cuts off extra decimal digits instead of rounding
    to nearest, i.e. it always rounds toward zero - matching ROUND_DOWN.
    (Python's decimal.ROUND_DOWN can't be used directly here since these
    values are computed in SQL by the DB, not in Python.)

    SQLite has no built-in TRUNCATE function, so one is registered below
    (via connection_created) backed by real Decimal.quantize(ROUND_DOWN),
    letting this same ORM code run unchanged on MySQL and local SQLite.
    """
    function = 'TRUNCATE'
    arity = 2


def _sqlite_truncate(value, decimals=0):
    """Python implementation of MySQL's TRUNCATE(value, decimals) for SQLite."""
    if value is None:
        return None
    try:
        decimals = int(decimals)
    except (TypeError, ValueError):
        decimals = 0
    quant = Decimal('1').scaleb(-decimals)  # e.g. Decimal('0.01') for decimals=2
    return float(Decimal(str(value)).quantize(quant, rounding=ROUND_DOWN))


def _register_sqlite_functions(sender, connection, **kwargs):
    if connection.vendor == 'sqlite':
        connection.connection.create_function('TRUNCATE', 2, _sqlite_truncate)


connection_created.connect(_register_sqlite_functions)





# def filter_unpaid_invoice(Obj, inv_type, request, status="unpaid", **kwargs):
#     """
#     Filter invoices with on-the-fly calculation using single subquery
#     """
#     if inv_type == "Purchase":
#         item_model = data_filter_user_wise(request , PurchaseInvoiceItem) 
#         invoice_id_field = "inovice"  # Note: Your field has a typo 'inovice'
#     elif inv_type == "Sale":
#         item_model = data_filter_user_wise(request, SaleInvoiceItem) 
#         invoice_id_field = "inovice"
#     else:
#         return None
    
#     qs_obj = data_filter_user_wise(request, Obj)
    
#     # Single subquery that calculates invoice total
#     invoice_total_subquery = Subquery(
#         item_model.filter(
#             **{invoice_id_field: OuterRef('pk')}
#         ).values(invoice_id_field)  # Group by invoice
#         .annotate(
#             # Calculate per item net total and sum them
#             total=Sum(
#                 ExpressionWrapper(
#                     (F('Rate') * F('Quantity_Primary')) -
#                     ((F('Rate') * F('Quantity_Primary')) * F('Discount_Percentage') / Value(Decimal('100.00'))) +
#                     (((F('Rate') * F('Quantity_Primary')) -
#                       ((F('Rate') * F('Quantity_Primary')) * F('Discount_Percentage') / Value(Decimal('100.00'))))
#                      * F('Sale_Tax_Percentage') / Value(Decimal('100.00'))),
#                     output_field=DecimalField(max_digits=20, decimal_places=2)
#                 )
#             )
#         ).values('total')[:1]
#     )
    
#     invoices = (
#         qs_obj.filter(**kwargs)
#         .annotate(
#             # Get invoice total from subquery
#             invoice_total=Coalesce(
#                 invoice_total_subquery,
#                 Value(Decimal('0.00'), output_field=DecimalField(max_digits=20, decimal_places=2))
#             ),
            
#             # Total adjusted amount
#             total_adjusted=Coalesce(
#                 Sum("adjustmentdetail__adjust_amount", output_field=DecimalField(max_digits=20, decimal_places=2)),
#                 Value(Decimal('0.00'), output_field=DecimalField(max_digits=20, decimal_places=2))
#             ),
            
#             # Final balance
#             balance=Round(
#                 F('invoice_total') - F('total_adjusted'),
#                 2,
#                 output_field=DecimalField(max_digits=20, decimal_places=2)
#             ),
#         )
#     )
    
#     if status == "paid":
#         return invoices.filter(balance=Decimal('0.00'))
#     elif status == "unpaid":
#         return invoices.filter(balance__gt=Decimal('0.00'))
#     elif status == "all":
#         return invoices
    
#     return invoices




def filter_unpaid_invoice(Obj, inv_type, request, status="unpaid", **kwargs):

    if inv_type == "Purchase":
        item_model = data_filter_user_wise(request, PurchaseInvoiceItem)
        invoice_id_field = "inovice"
        adjustment_field = "purchase_invoice"

    elif inv_type == "Sale":
        item_model = data_filter_user_wise(request, SaleInvoiceItem)
        invoice_id_field = "inovice"
        adjustment_field = "sales_invoice"

    else:
        return None

    qs_obj = data_filter_user_wise(request, Obj)

    # Item total same as Total_Net_total_num()
    invoice_total_subquery = Subquery(
        item_model.filter(
            **{invoice_id_field: OuterRef('pk')}
        )
        .values(invoice_id_field)
        .annotate(
            total=Sum(
                ExpressionWrapper(
                    (
                        # Excl Sale Tax
                        ((F('Rate') * F('Quantity_Primary')) - F('Discount_Amount'))

                        # Sale Tax (rounded down to 2dp, like ROUND_DOWN)
                        + TruncateDown(
                            ((F('Rate') * F('Quantity_Primary')) - F('Discount_Amount'))
                            * F('Sale_Tax_Percentage') / Value(Decimal('100.00')),
                            2
                        )

                        # Further Tax (rounded down to 2dp, like ROUND_DOWN)
                        + TruncateDown(
                            ((F('Rate') * F('Quantity_Primary')) - F('Discount_Amount'))
                            * F('further_Tax_Percentage') / Value(Decimal('100.00')),
                            2
                        )
                    ),
                    output_field=DecimalField(max_digits=20, decimal_places=2)
                )
            )
        )
        .values('total')[:1]
    )

    # Paid adjustments, computed as a correlated Subquery instead of an
    # outer Sum(...) annotation. Using Sum() directly on qs_obj forces
    # Django to add a GROUP BY on every other selected column, and once
    # a later .filter(balance=...) depends on that aggregate, Django has
    # to inline the whole dependent expression chain (balance ->
    # invoice_total -> sum_with_236_tax_amount -> Advance_Tax_236_percentage)
    # into a HAVING clause. MySQL then can't resolve that raw column there
    # because it isn't part of GROUP BY or wrapped in an aggregate, which
    # is exactly the "Unknown column ... in 'having clause'" error.
    # A Subquery is correlated per-row and never triggers GROUP BY/HAVING
    # on the outer query, so the whole problem goes away.
    total_adjusted_subquery = Subquery(
        AdjustmentDetail.objects.filter(
            **{adjustment_field: OuterRef('pk')}
        )
        .values(adjustment_field)
        .annotate(
            total=Sum(
                'adjust_amount',
                output_field=DecimalField(max_digits=20, decimal_places=2)
            )
        )
        .values('total')[:1]
    )

    invoices = (
        qs_obj.filter(**kwargs)
        .annotate(
            # Total items net total
            invoice_sub_total=Coalesce(
                invoice_total_subquery,
                Value(Decimal('0.00')),
            ),
        )
        .annotate(
            # 236 tax same as Total_Get() (rounded down to 2dp, like ROUND_DOWN)
            sum_with_236_tax_amount=TruncateDown(
                F('invoice_sub_total') * F('Advance_Tax_236_percentage') / Value(Decimal('100.00')),
                2
            ),
        )
        .annotate(
            # Final invoice total
            invoice_total=Round(
                F('invoice_sub_total') + F('sum_with_236_tax_amount'),
                2
            ),
        )
        .annotate(
            # Paid adjustments (Subquery, no GROUP BY needed)
            total_adjusted=Coalesce(
                total_adjusted_subquery,
                Value(Decimal('0.00')),
            ),
        )
        .annotate(
            # Remaining balance
            balance=Round(
                F('invoice_total') - F('total_adjusted'),
                2
            ),
        )
    )

    if status == "paid":
        return invoices.filter(balance=Decimal('0.00'))

    elif status == "unpaid":
        return invoices.filter(balance__gt=Decimal('0.00'))

    elif status == "all":
        return invoices

    return invoices


def filter_unpaid_shipment_invoice(Obj, request, status="unpaid", **kwargs):
    """
    Filter shipment invoices by payment status
    """
    qs_obj = data_filter_user_wise(request, Obj)
    
    invoices = (
        qs_obj.filter(**kwargs)
        .annotate(
            invoice_total=F("Total_Delivery_charges"),
            
            total_adjusted=Coalesce(
                Sum("adjustmentdetail__adjust_amount", output_field=DecimalField(max_digits=20, decimal_places=2)),
                Value(Decimal('0.00'), output_field=DecimalField(max_digits=20, decimal_places=2))
            ),
            
            # Balance with Round (mandatory field name)
            balance=Round(
                F("invoice_total") - F("total_adjusted"),
                2,
                output_field=DecimalField(max_digits=20, decimal_places=2)
            ),
        )
    )
    
    # Filter by status using balance field
    if status == "paid":
        return invoices.filter(balance=Decimal('0.00'))
    elif status == "unpaid":
        return invoices.filter(balance__gt=Decimal('0.00'))
    elif status == "all":
        return invoices
    
    return invoices



def filter_unpaid_Openinig_invoice(Obj, request, status="unpaid", **kwargs):
    """
    Filter shipment invoices by payment status
    """
    qs_obj = data_filter_user_wise(request, Obj)
    
    invoices = (
        qs_obj.filter(**kwargs)
        .annotate(
            invoice_total=F("bill_amount"),
            
            total_adjusted=Coalesce(
                Sum("adjustmentdetail__adjust_amount", output_field=DecimalField(max_digits=20, decimal_places=2)),
                Value(Decimal('0.00'), output_field=DecimalField(max_digits=20, decimal_places=2))
            ),
            
            # Balance with Round (mandatory field name)
            balance=Round(
                F("invoice_total") - F("total_adjusted"),
                2,
                output_field=DecimalField(max_digits=20, decimal_places=2)
            ),
        )
    )
    
    # Filter by status using balance field
    if status == "paid":
        return invoices.filter(balance=Decimal('0.00'))
    elif status == "unpaid":
        return invoices.filter(balance__gt=Decimal('0.00'))
    elif status == "all":
        return invoices
    
    return invoices




def filter_unpaid_adjustment_invoice(request, status="unpaid", **kwargs):
    """
    Filter adjustment invoices by payment status
    """
    # Subquery for total adjusted amount per invoice
    adjusted_subquery = (
        data_filter_user_wise(request ,AdjustmentInvoice)
        .filter(id=OuterRef('id'))
        .values('id')
        .annotate(
            total=Coalesce(
                Sum('adjustment_invoice__adjust_amount', output_field=DecimalField(max_digits=20, decimal_places=2)),
                Value(Decimal('0.00'), output_field=DecimalField(max_digits=20, decimal_places=2))
            )
        )
        .values('total')[:1]
    )
    
    qs_obj = data_filter_user_wise(request, AdjustmentInvoice)
    
    invoices = (
        qs_obj.filter(**kwargs)
        # Bank and cash amounts
        .annotate(
            bank_amt=F('party_voucher_for_bank__amount'),
            cash_amt=F('party_voucher_for_cash__amount'),
        )
        # Net adjustment amount
        .annotate(
            net_adjust=Case(
                When(party_voucher_for_bank__isnull=False, then=F('bank_amt')),
                When(party_voucher_for_cash__isnull=False, then=F('cash_amt')),
                default=Value(Decimal('0.00'), output_field=DecimalField(max_digits=20, decimal_places=2)),
                output_field=DecimalField(max_digits=20, decimal_places=2)
            )
        )
        # Invoice total including taxes
        .annotate(
            invoice_total=ExpressionWrapper(
                Coalesce(F('net_adjust'), Value(Decimal('0.00')))
                + Coalesce(F('income_tax'), Value(Decimal('0.00')))
                + Coalesce(F('short_payment'), Value(Decimal('0.00')))
                + Coalesce(F('excess_payment'), Value(Decimal('0.00'))),
                output_field=DecimalField(max_digits=20, decimal_places=2)
            )
        )
        # Total adjusted from subquery
        .annotate(
            total_adjusted=Coalesce(
                Subquery(adjusted_subquery),
                Value(Decimal('0.00'), output_field=DecimalField(max_digits=20, decimal_places=2))
            )
        )
        # Balance with Round (mandatory field name)
        .annotate(
            balance=Round(
                F('invoice_total') - F('total_adjusted'),
                2,
                output_field=DecimalField(max_digits=20, decimal_places=2)
            )
        )
    )
    
    # Filter by status using balance field
    if status == "paid":
        return invoices.filter(balance=Decimal('0.00'))
    elif status == "unpaid":
        return invoices.filter(balance__gt=Decimal('0.00'))
    elif status == "all":
        return invoices
    
    return invoices







# my fload adjustment function 

# def filter_unpaid_invoice(Obj , inv_type , request ,  status="unpaid", **kwargs):
#     if inv_type == "Purchase":
#         inv_item_child_model = "purchaseinvoiceitem"
#     elif inv_type == "Sale":
#         inv_item_child_model = "saleinvoiceitem"
#     else:
#         return None
    
#     qs_obj = data_filter_user_wise(request , Obj)

#     invoices = (
#         qs_obj.filter(**kwargs)
#         .annotate(

#             # 1) Item Level Calculations
#             gross_amount = Sum(F(f"{inv_item_child_model}__Rate") * F(f"{inv_item_child_model}__Quantity_Primary")),
#             discount_amount = Sum(
#                 (F(f"{inv_item_child_model}__Rate") * F(f"{inv_item_child_model}__Quantity_Primary")) 
#                 * F(f"{inv_item_child_model}__Discount_Percentage") / 100
#             ),
#             value_ex_tax = ExpressionWrapper(
#                 F("gross_amount") - F("discount_amount"),
#                 output_field=DecimalField()
#             ),
#             sale_tax_amount = Sum(
#                 (
#                     (F(f"{inv_item_child_model}__Rate") * F(f"{inv_item_child_model}__Quantity_Primary")) 
#                     - 
#                     ((F(f"{inv_item_child_model}__Rate") * F(f"{inv_item_child_model}__Quantity_Primary")) 
#                     * F(f"{inv_item_child_model}__Discount_Percentage") / 100)
#                 ) 
#                 * F(f"{inv_item_child_model}__Sale_Tax_Percentage") / 100
#             ),

#             # 2) Net Total
#             invoice_total = ExpressionWrapper(
#                 Round(F("value_ex_tax") + F("sale_tax_amount"), 2),
#                 output_field=models.FloatField()
#             ),

#             # 3) Total Adjusted amount
#             total_adjusted = ExpressionWrapper(
#                 Round(Coalesce(Sum("adjustmentdetail__adjust_amount"), 0), 2),
#                 output_field=models.FloatField()
#             ),

#             # 4) Balance
#             balance = ExpressionWrapper(
#                 Round(Coalesce(F("invoice_total"), 0) - Coalesce(F("total_adjusted"), 0), 2),
#                 output_field=models.FloatField()
#             ),
#         )
#         # FILTER: balance != 0s
        
#     )



#     if status == "paid":
#         return invoices.filter(balance=0)
#     elif status == "unpaid":
#         return invoices.filter(balance__gt=0)
#     elif status == "all":
#         return invoices

#     return invoices


# def filter_unpaid_shipment_invoice(Obj, request , status="unpaid", **kwargs):

#     qs_obj = data_filter_user_wise(request , Obj)
#     invoices = (
#         qs_obj.filter(**kwargs)
#         .annotate(
#             invoice_total=ExpressionWrapper(
#                 Round(Sum('Total_Delivery_charges'), 2), 
#                 output_field=models.FloatField()
#             ),

#             total_adjusted=ExpressionWrapper(
#                 Round(Coalesce(Sum("adjustmentdetail__adjust_amount"), 0), 2), 
#                 output_field=models.FloatField()
#             ),

#             balance=ExpressionWrapper(
#                 Round(Coalesce(F("invoice_total"), 0) - Coalesce(F("total_adjusted"), 0),2),
#                 output_field=models.FloatField()
#             ),
#         )
#     )


    
#     if status == "paid":
#         return invoices.filter(balance=0)
#     elif status == "unpaid":
#         return invoices.filter(balance__gt=0)
#     elif status == "all":
#         return invoices

#     return invoices


# def filter_sum_of_invoice(Obj , inv_type):
#     if inv_type == "Purchase":
#         inv_item_child_model = "purchaseinvoiceitem"
#     elif inv_type == "Sale":
#         inv_item_child_model = "saleinvoiceitem"
#     else:
#         return None
    
#     invoices = (
#         Obj.annotate(

#             # 1) Item Level Calculations
#             gross_amount = Sum(F(f"{inv_item_child_model}__Rate") * F(f"{inv_item_child_model}__Quantity_Primary")),
#             discount_amount = Sum(
#                 (F(f"{inv_item_child_model}__Rate") * F(f"{inv_item_child_model}__Quantity_Primary")) 
#                 * F(f"{inv_item_child_model}__Discount_Percentage") / 100
#             ),
#             value_ex_tax = ExpressionWrapper(
#                 F("gross_amount") - F("discount_amount"),
#                 output_field=DecimalField()
#             ),
#             sale_tax_amount = Sum(
#                 (
#                     (F(f"{inv_item_child_model}__Rate") * F(f"{inv_item_child_model}__Quantity_Primary")) 
#                     - 
#                     ((F(f"{inv_item_child_model}__Rate") * F(f"{inv_item_child_model}__Quantity_Primary")) 
#                     * F(f"{inv_item_child_model}__Discount_Percentage") / 100)
#                 ) 
#                 * F(f"{inv_item_child_model}__Sale_Tax_Percentage") / 100
#             ),

#             # 2) Net Total
#             invoice_total = ExpressionWrapper(
#                 Round(F("value_ex_tax") - F("sale_tax_amount"), 2),
#                 output_field=models.FloatField()
#             ),

#             # 3) Total Adjusted amount
#             total_adjusted = ExpressionWrapper(
#                 Round(Coalesce(Sum("adjustmentdetail__adjust_amount"), 0), 2),
#                 output_field=models.FloatField()
#             ),

#             # 4) Balance
#             balance = ExpressionWrapper(
#                 Round(Coalesce(F("invoice_total"), 0) - Coalesce(F("total_adjusted"), 0), 2),
#                 output_field=models.FloatField()
#             ),
#         )
  
        
#     )

#     return invoices
  




# def filter_unpaid_adjustment_invoice(request ,  status="unpaid", **kwargs):

#     # 🔹 Subquery: total adjusted amount per invoice
    
#     adjusted_subquery = (
#         AdjustmentInvoice.objects
#         .filter(id=OuterRef('id'))
#         .values('id')
#         .annotate(
#             total=Coalesce(
#                 Sum('adjustment_invoice__adjust_amount'),
#                 Value(0)
#             )
#         )
#         .values('total')[:1]
#     )

#     qs_obj = data_filter_user_wise(request , AdjustmentInvoice)
#     invoices = (
#         qs_obj.filter(**kwargs)

#         # 🔹 Bank / Cash Amount
#         .annotate(
#             bank_amt=F('party_voucher_for_bank__amount'),
#             cash_amt=F('party_voucher_for_cash__amount'),
#         )

#         # 🔹 Net Adjust (Bank or Cash)
#         .annotate(
#             net_adjust=ExpressionWrapper(
#                 Case(
#                     When(party_voucher_for_bank__isnull=False, then=F('bank_amt')),
#                     When(party_voucher_for_cash__isnull=False, then=F('cash_amt')),
#                     default=Value(0),
#                     output_field=DecimalField(max_digits=18, decimal_places=2)
#                 ),
#                 output_field=DecimalField(max_digits=18, decimal_places=2)
#             )
#         )

#         # 🔹 Invoice Total
#         .annotate(
#             invoice_total=ExpressionWrapper(
#                 Round(
#                     Coalesce(F('net_adjust'), 0)
#                     + Coalesce(F('income_tax'), 0)
#                     + Coalesce(F('short_payment'), 0)
#                     + Coalesce(F('excess_payment'), 0),
#                     2
#                 ),
#                 output_field=DecimalField(max_digits=18, decimal_places=2)
#             )
#         )

#         # 🔹 Total Adjusted via Subquery
#         .annotate(
#             total_adjusted=ExpressionWrapper(
#                 Round(
#                     Coalesce(
#                         Subquery(adjusted_subquery),
#                         Value(0)
#                     ),
#                     2
#                 ),
#                 output_field=DecimalField(max_digits=18, decimal_places=2)
#             )
#         )

#         # 🔹 Final Balance
#         .annotate(
#             balance=ExpressionWrapper(
#                 Round(
#                     F('invoice_total') - F('total_adjusted'),
#                     2
#                 ),
#                 output_field=DecimalField(max_digits=18, decimal_places=2)
#             )
#         )
#     )

#     # 🔹 Status Filter
#     if status == "paid":
#         invoices = invoices.filter(balance__lte=0)

#     elif status == "unpaid":
#         invoices = invoices.filter(balance__gt=0)

#     elif status == "all":
#         pass

#     return invoices

# end my fload adjustment function 


def log_action(user, obj, action_flag, message=''):
    LogEntry.objects.log_action(
        user_id=user.pk,
        content_type_id=ContentType.objects.get_for_model(obj).pk,
        object_id=obj.pk,
        object_repr=force_str(obj),
        action_flag=action_flag,
        change_message=message
    )


def get_change_message(old_obj, new_obj):
    changes = []

    for field in new_obj._meta.fields:
        field_name = field.name
        old_value = getattr(old_obj, field_name)
        new_value = getattr(new_obj, field_name)

        if old_value != new_value:
            changes.append(f"{field.verbose_name} changed from '{old_value}' to '{new_value}'")

    return "; ".join(changes) if changes else "No changes detected"



def item_store_wise_current_stock(request , single_item , store_filter=None):
        # Calculate current stock from StockLadger
        stock_entries = data_filter_user_wise(request , StockLadger , item=single_item)
        item_store_opening = UnitListProductMaster.objects.filter(product_master=single_item)
        
        if store_filter:
            stock_entries = stock_entries.filter(Store__id=store_filter)
            item_store_opening = item_store_opening.filter(unit__id=store_filter)
            
        item_store_opening = item_store_opening.aggregate(total_opening=Sum('Opening_Balance_1'))['total_opening'] or 0
        stock_in = stock_entries.aggregate(total_in=Sum('Stock_In'))['total_in'] or 0
        stock_out = stock_entries.aggregate(total_out=Sum('Stock_Out'))['total_out'] or 0


        # Calculate current stock: Opening_Balance + Stock_In - Stock_Out
        _current_stock = item_store_opening + stock_in - stock_out
        return round(_current_stock , 2) 




def data_filter_user_wise(request, obj, **kwargs):

    if request.user.is_authenticated and request.user.is_superuser:
        return obj.objects.filter(**kwargs)
    elif request.user.is_authenticated and request.user.is_staff:
        try:
            emp = Employee.objects.get(user=request.user)

            # 🔹 Get employee branch
            emp_branch = emp.branche

            # 🔹 Get company from branch
            emp_company = emp_branch.Branch_Company if emp_branch else None

            # 🔹 🔥 SUPER ADMIN (custom logic - NOT using is_superuser)
            if emp.Data_Access == "Full Data":
                if emp_company:
                    if obj.__name__ ==  "Accounts":
                        return obj.objects.filter(
                            **kwargs,
                            company=emp_company
                        )
                    
                    if obj.__name__ == "Branche":
                        return obj.objects.filter(
                            **kwargs,
                            Branch_Company=emp_company
                        )
                    
                    if obj.__name__ == "Company":
                        return obj.objects.filter(
                            **kwargs,
                            id=emp_company.id
                        )
            
                    return obj.objects.filter(**kwargs , branche__Branch_Company=emp_company)
                else:
                    return obj.objects.none()
            # =========================
            # ✅ COMPANY LEVEL FILTER
            # =========================

            if obj.__name__ ==  "Accounts":
                return obj.objects.filter(
                    **kwargs,
                    company=emp_company
                )


            company_models = [
                OpenAccount, ProductMaster,
                Category, Department, Units,
            ]

            if obj in company_models:
                if emp_company:
                    return obj.objects.filter(
                        **kwargs,
                        branche__Branch_Company=emp_company
                    )
                return obj.objects.none()

            # =========================
            # ✅ STOCK LEDGER (STORE BASED)
            # =========================
            if obj.__name__ == "StockLadger":

                # 🔹 get stores linked with employee branch
                branch_stores = CompanyUnits.objects.filter(branche=emp_branch)

                return obj.objects.filter(
                    **kwargs,
                    Store__in=branch_stores
                )

            if obj.__name__ == "Branche":
                return obj.objects.filter(
                    **kwargs,
                    Branch_Company=emp_company
                )

            if obj.__name__ == "Company":
                return obj.objects.filter(
                    **kwargs,
                    id=emp_company.id
                )
            
            # =========================
            # ✅ DEFAULT FILTER (Branch based)
            # =========================
            return obj.objects.filter(
                **kwargs,
                branche=emp_branch
            )

        except Employee.DoesNotExist:
            return obj.objects.none()

    else:
        return obj.objects.none()


def data_filter_branch_data(request):

    if request.user.is_authenticated and request.user.is_superuser:
        return Branche.objects.all()
    elif request.user.is_authenticated and request.user.is_staff:
        try:
            emp = Employee.objects.get(user=request.user)

            # 🔹 Get employee branch
            emp_branch = emp.branche

            # 🔹 Get company from branch
            emp_company = emp_branch.Branch_Company if emp_branch else None

            # 🔹 SUPER ADMIN (Employee level)
            if emp.Data_Access == "Full Data":
                return Branche.objects.filter(Branch_Company=emp_company)

            # 🔹 BRANCH LEVEL ACCESS (default)
            return Branche.objects.filter(
                id=emp.branche.id
            )

        except Employee.DoesNotExist:
            return Branche.objects.none()
    else:
        return Branche.objects.none()



def rate_calulate(courier_id , shipper_id , destination_id , shipment_type , weight=1 , tpl_charges=0):
    try:
        vendor = OpenAccount.objects.get(id=courier_id)
    except:
        return {'status':'error' , 'msg':'vendor Not Found'}

    try:
        customer = OpenAccount.objects.get(id=shipper_id)
    except:
        return {'status':'error' , 'msg':'Customer Not Found'}
    
    find_rate_template = VendorRating.objects.filter(Third_Party_Courier=vendor).last()

    if find_rate_template:
        try:
            vendors_rate = 0
            if tpl_charges == 0:
                get_desti = Destination.objects.get(id=destination_id ,Status="Active")
                if find_rate_template.calculate_type == "Country Wise":
                    filter_rate = RateTemplate.objects.get(Vendor_Rating=find_rate_template , destination=get_desti , Type=shipment_type, Weight=weight)

                else:
                    filter_rate = RateTemplate.objects.get(Vendor_Rating=find_rate_template , Zone__zonecountry__country=get_desti , Type=shipment_type, Weight=weight)
                
                vendors_rate = filter_rate.Rate
            else:
                vendors_rate = float(tpl_charges)

            try:
                get_customer_rates = CustomerRating.objects.filter(Customer=customer).last()
                if get_customer_rates:
                    get_rate_list = CustomerRatingList.objects.get(customer_template=get_customer_rates , Courier=vendor)
                    customer_charges_percent = get_rate_list.Delivery_Charge_percentage
                else:
                    customer_charges_percent = customer.Delivery_Charge_percentage
            except:
                customer_charges_percent = customer.Delivery_Charge_percentage

            # print(type(vendors_rate))
            parcentage_amt = (vendors_rate * customer_charges_percent / 100)
            delivery_charges =  vendors_rate + parcentage_amt

            vendor_two_decimal = "{:.2f}".format(vendors_rate)

            return {'status':'success' , 'msg':'Rate Success' , 'data':{'vendor_charges':vendor_two_decimal, 'customer_percentage':customer_charges_percent,
            'parcentage_amt':parcentage_amt,
            'delivery_charges':delivery_charges,
            } }

        except Exception as e:
            return {'status':'error' , 'msg':f'{e}'}

    else:
        return {'status':'error' , 'msg':'Rate Template Not Found'}


# call_fun = rate_calulate()


# print(call_fun)

adjust_method = (
    ('FIFO' , 'FIFO'),
    ('LIFO' , 'LIFO'),
    ('Bill Adjust' , 'Bill Adjust'),
)







API_SHIPMENT_TYPE = (
    ("" , "----------" ),
    ("Normal" , "Normal" ),
    ('1','Rush Trax | overnight (Digi)'),
    ('2','Saver plus Trax | detain (Digi)'),
    ('3','Swift Trax | overland (Digi)'),
    ('4','Same day Trax'),
    ('COD','COD'),
    ('Non COD' , 'Non COD'),
    ('Detain' , 'Detain'),
    ('Overland (Non COD)' , 'Overland (Non COD)'),
    ('overland COD' , 'overland COD'),
    ('Bulk' , 'Bulk'),
    ('Overnight' , 'Overnight M&P'),
    ('SecondDay' , 'SecondDay M&P'),
    ('O' , 'Express'),
    ('D' , 'Economy Express'),
    ('MYO' , 'MYO (SELF COLLECTION)'),
    ('DETAIN' , 'DETAIN'),
    ('OVERLAND' , 'OVERLAND'),
    ('OVERNIGHT' , 'OVERNIGHT'),
    ('BG','BLUE CARGO (BG)'),
    ('BT','BLUE TRUNK (BT)'),
    ('BE','BLUE EDGE (BE)'),


)




class CourierServiceProvider(models.Model):
    Company_Name = models.CharField(max_length=100 , default="")
    Company_Display_Name = models.CharField(max_length=100 , default="")
    Api_Key = models.TextField(default="")
    Api_password =  models.CharField(max_length=100 , default="" , blank=True , null=True)
    Account_No = models.CharField(max_length=100 , default="" , blank=True , null=True)
    Account_Password = models.CharField(max_length=100 , default="" , blank=True , null=True)
    CallBack_URL =  models.TextField(default="" , blank=True , null=True)
    Domain = models.CharField(max_length=100 , default="")
    Company_bank_name =  models.CharField(max_length=100 , default="" , blank=True , null=True)
    Company_Bank_title = models.CharField(max_length=100 , default="" , blank=True , null=True)
    Company_Bank_AC =  models.CharField(max_length=100 , default="000xxxxxxxxxxx" , blank=True , null=True)
    Company_bank_IBN_Number = models.CharField(max_length=100 , default="000xxxxxxxxxxx" , blank=True , null=True)

    Origin_Code = models.CharField(max_length=100 , default="" , blank=True , null=True)
    Origin_City_Name = models.CharField(max_length=100 , default="" , blank=True , null=True)

    Extra_Domain = models.CharField(max_length=100 , default=""  , blank=True , null=True)

    Label_Show = models.CharField(choices=YES_OR_NO,  max_length=50 , default='No')
    Auto_Update_Status = models.CharField(choices=YES_OR_NO,  max_length=50 , default='No')
    Auto_Update_attempt_and_Return = models.CharField(choices=YES_OR_NO,  max_length=50 , default='No')
    Auto_Update_Payment = models.CharField(choices=YES_OR_NO,  max_length=50 , default='No')

    logo = models.ImageField(upload_to="app/image", default='app/image/no_image.jpg' , blank=True, null=True , max_length=1000)
    Status = models.CharField(choices=STATUS,  max_length=50 , default='Inactive')


    Date = models.DateTimeField(auto_now_add=True)
    

    def __str__(self):
        return self.Company_Name
    

    def LOGO(self):
        if self.logo:
            return mark_safe(f'<img src="{self.logo.url}" width="50" height="50"/>')
        else:
            return mark_safe(f'<img src="/media/app/image/no_image.jpg" width="50" height="50"/>')
    

    def get_origin_code(self):
        if self.id:
            if self.Domain == "digidokaan.pk":
                return mark_safe(f'<a class="cost_center_btn" target="_blank" href="/get_pickup_location/{self.id}/">Get Pickup</a>')
            elif self.Domain == "tcscourier.com":
                return mark_safe(f'<a class="cost_center_btn" target="_blank" href="/get_cost_centers/{self.id}/">Get Origin</a>')
        else:
            return mark_safe(f'<a class="cost_center_btn" href="#">Get Origin</a>')
        

    class Meta:
        verbose_name_plural = '02 Third Party Riders'


    

class CurrencyList(models.Model):
    Currency_name = models.CharField(max_length=255)
    Country_Code = models.CharField(max_length=255 , default='' , blank=True , null=True)
    date = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return self.Currency_name

    class Meta:
        verbose_name_plural = 'Currency List'


AWB_DESIGN = (
    ('1' , 'Design 1'),
    ('2' , 'Design 2'),
)


CRON_JOBS = (
    ('Yes' , 'Yes'),
    ('No' , 'No')
)


class Company(models.Model):
    Company_Name = models.CharField(max_length=255)
    currency_type = models.ForeignKey(CurrencyList , on_delete=models.SET_NULL , default=1 , blank=True , null=True)
    doamin = models.CharField(max_length=100 , default="")
    email = models.CharField(max_length=100 , default="")
    contact_phone = models.CharField(max_length=100 , default="")
    invoice_method = models.CharField(choices=adjust_method ,  max_length=100 , default="FIFO")
    address = models.TextField(default='')
    Color = models.CharField(max_length=255 , default="#000")
    Text_Color = models.CharField(max_length=255 , default="#fff" , blank=True, null=True)
    Fav_Icon = models.ImageField(upload_to="app/image", default=None , blank=True, null=True , max_length=1000)
    Invoice_Note = models.TextField(max_length=10000 ,  default="")
    AWB_design =  models.CharField(max_length=255 , choices=AWB_DESIGN , default="1")
    CornJob_Logs = models.CharField(max_length=255 , choices=CRON_JOBS , default="Yes")
    logo = models.ImageField(upload_to="app/image", default=None , blank=True, null=True , max_length=1000)

        

    Purchase_module_is = models.BooleanField(default=True)
    direct_Purchase_module_is = models.BooleanField(default=True)
    Sale_module_is = models.BooleanField(default=True)
    direct_Sale_module_is = models.BooleanField(default=True)

    Inventory_module_is = models.BooleanField(default=True)
    Shipment_module_is = models.BooleanField(default=True)
    Payment_module_is = models.BooleanField(default=True)
    POS_module_is = models.BooleanField(default=True)
    EpsonJob_module_is = models.BooleanField(default=True)


    purchase_request_is_enable   = models.BooleanField(default=False)
    purchase_request_is_required = models.BooleanField(default=False)

    purchase_order_is_enable     = models.BooleanField(default=False)
    purchase_order_is_required   = models.BooleanField(default=False)

    purchase_receiving_is_enable   = models.BooleanField(default=False)
    purchase_receiving_is_required = models.BooleanField(default=False)

    # Sales Workflow Configuration
    sale_order_is_enable   = models.BooleanField(default=False)
    sale_order_is_required = models.BooleanField(default=False)

    sale_challan_is_enable   = models.BooleanField(default=False)
    sale_challan_is_required = models.BooleanField(default=False)


    def __str__(self):
        return self.Company_Name

    def save(self, *args, **kwargs):
        # Enforce: Required=True must always Enable=True
        if self.purchase_request_is_required:
            self.purchase_request_is_enable = True
        if self.purchase_order_is_required:
            self.purchase_order_is_enable = True
        if self.purchase_receiving_is_required:
            self.purchase_receiving_is_enable = True
        if self.sale_order_is_required:
            self.sale_order_is_enable = True
        if self.sale_challan_is_required:
            self.sale_challan_is_enable = True
        super().save(*args, **kwargs)

    def workflow_config(self):
        """Return a plain dict of workflow flags for template/view use."""
        return {
            'purchase_request_is_enable':   self.purchase_request_is_enable,
            'purchase_request_is_required': self.purchase_request_is_required,
            'purchase_order_is_enable':     self.purchase_order_is_enable,
            'purchase_order_is_required':   self.purchase_order_is_required,
            'purchase_receiving_is_enable': self.purchase_receiving_is_enable,
            'purchase_receiving_is_required': self.purchase_receiving_is_required,
            'sale_order_is_enable':         self.sale_order_is_enable,
            'sale_order_is_required':       self.sale_order_is_required,
            'sale_challan_is_enable':       self.sale_challan_is_enable,
            'sale_challan_is_required':     self.sale_challan_is_required,
        }
    
    class Meta:
        verbose_name_plural  = 'Company'

class Zone(models.Model):
    Zone_title =  models.CharField(max_length=255)
    ZoneCountry_FIle = models.FileField(upload_to="app/files",  max_length=1000 , default=None , blank=True , null=True)
    Active = models.CharField(choices=YES_OR_NO,  max_length=50 , default='No')

    def __str__(self):
        return str(self.Zone_title)
    
    def No_of_Countries(self):
        get_all_rate = ZoneCountry.objects.filter(zone=self).count()
        return f"{get_all_rate} Countries"

    def save(self, *args, **kwargs):
        super(Zone, self).save(*args, **kwargs)

        dataset = Dataset()
        new_file = self.ZoneCountry_FIle

        if new_file:
            check_already = ZoneCountry.objects.filter(zone=self)
            if check_already:
                pass
            else:
                if new_file.name.endswith('xlsx') or new_file.name.endswith('XLSX'):
                    file_format = 'xlsx'
                elif new_file.name.endswith('xls') or new_file.name.endswith('XLS'):
                    file_format = 'xls'
                elif new_file.name.endswith('csv') or new_file.name.endswith('CSV'):
                    file_format = 'csv'
                else:
                    Zone.objects.filter(id=self.id).delete()
                    raise ValueError("Wrong Format")
                
                imported_data = dataset.load(new_file.read() , format=file_format)
                
                for data in imported_data:
                    try:
                        destination_name = data[0].strip()
                        if destination_name:
                            find_desti = Destination.objects.filter(name=destination_name).last()
                            if find_desti:
                                pass
                            else:
                                find_desti = Destination.objects.create(name=destination_name , short_name=destination_name , address=destination_name)

                            ZoneCountry.objects.create(
                                zone=self,
                                country=find_desti,
                            )
                            
                    except Exception as e:
                        Zone.objects.filter(id=self.id).delete()
                        raise ValueError(f"{e}")


class Destination(models.Model):
    name = models.CharField(max_length=100 , default="")
    short_name = models.CharField(max_length=255 , blank=True , null=True , default="")
    address = models.CharField(max_length=500 , blank=True , null=True , default="")
    location = PlainLocationField(based_fields=['address'], zoom=12 , blank=True , null=True , default="0.0")
    Zone =  models.ForeignKey(Zone, on_delete=models.SET_NULL , default=None  , blank=True , null=True  )
    date = models.DateTimeField(auto_now_add=True)
    Status = models.CharField(choices=STATUS,  max_length=50 , default='Active')


    def __str__(self):
        return self.name
    
    class Meta:
        verbose_name_plural = '13 Destinations'



class ZoneCountry(models.Model):
    zone = models.ForeignKey(Zone ,  on_delete=models.CASCADE , default=None , blank=True , null=True)
    country = models.ForeignKey(Destination ,  on_delete=models.CASCADE , default=None , blank=True , null=True)
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.zone.Zone_title
    
    class Meta:
        verbose_name_plural = '13 Zone Country'



class City(models.Model):
    name = models.CharField(max_length=100 , default="")
    short_name = models.CharField(max_length=10 , blank=True , null=True , default="")
    address = models.CharField(max_length=500 , blank=True , null=True , default="")
    location = PlainLocationField(based_fields=['address'], zoom=12 , blank=True , null=True , default="0.0")
    # Zone =  models.CharField(choices=ZONE,  max_length=50 ,  blank=True , null=True , default="")
    date = models.DateTimeField(auto_now_add=True)
    Status = models.CharField(choices=STATUS,  max_length=50 , default='Active')


    def __str__(self):
        return self.name
    
    class Meta:
        verbose_name_plural = '14 City'


class Branche(models.Model):
    Branch_Company  = models.ForeignKey(Company , on_delete=models.SET_DEFAULT , default=None , null=True , blank=True)
    Branche_Name = models.CharField(max_length=200 , default="" , verbose_name="Branch Name")
    Branche_Code = models.CharField(max_length=200 , default="" , blank=True , null=True , verbose_name="Branch Code")
    Loaction = models.ForeignKey(City, on_delete=models.SET_DEFAULT , default=None , blank=True , null=True)
    Branche_Address = models.TextField(max_length=200 , default="" , blank=True , null=True , verbose_name="Branch Address")
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.Branche_Name
    
    class Meta:
        verbose_name_plural = '22  Branches'



class Designation(models.Model):
    designation_name = models.CharField(max_length=200 , default="")
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.designation_name
    
    class Meta:
        verbose_name_plural = '12 Designations'

class CompanyUnits(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    unit_name = models.CharField(max_length=255)
    Unit_Address = models.TextField(default='' , blank=True , null=True)
    date = models.DateTimeField(auto_now_add=True)


    def __str__(self):
        return self.unit_name

    class Meta:
        verbose_name_plural = 'Company Units'



class Department(models.Model):
    department_name = models.CharField(max_length=200 , default="")
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    unit = models.ForeignKey(CompanyUnits , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.department_name
    
    class Meta:
        verbose_name_plural = '14 Departments'



DATA_ACCESS = (
    ("Branch Data" , "Branch Data"),
    ("City Data" , "City Data"),
    ("Full Data" , "Full Data")
)

class Employee(models.Model):
    user = models.ForeignKey(User ,  on_delete=models.CASCADE , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    name = models.CharField(max_length=100 , default="")
    department = models.ForeignKey(Department ,  on_delete=models.CASCADE)
    designation = models.ForeignKey(Designation ,  on_delete=models.CASCADE)
    cnic = models.CharField(max_length=100 , default="")
    Email_address = models.CharField(max_length=100 , default="" , blank=True , null=True)
    phone_number = models.CharField(max_length=13 , default="+92")
    phone_number2 = models.CharField(max_length=13 , default="+92" , blank=True , null=True)
    # Landline_Number = models.CharField(max_length=50 , default="" , blank=True , null=True)
    date_of_joining = models.DateField(auto_now_add=False)
    date_of_release = models.DateField(auto_now_add=False ,  blank=True , null=True)
    duty_timing_in = models.TimeField(auto_now_add=False)
    duty_timing_out = models.TimeField(auto_now_add=False)
    status = models.CharField(choices=STATUS,  max_length=50 , default='Active')
    Data_Access = models.CharField(choices=DATA_ACCESS,  max_length=50 , default='Branch Data')
    Photo = models.ImageField(upload_to="app/image", default='app/image/no_image.jpg' , blank=True, null=True , max_length=1000)
    Dashboard_lock = models.CharField(max_length=255 , choices=YES_OR_NO , default="Yes")
    Report_lock = models.CharField(max_length=255 , choices=YES_OR_NO , default="Yes")
    

    def __str__(self):
        if self.designation:
            return f'{self.id} - {self.name} | {self.designation.designation_name}' 
        else:
            return f'{self.id} - {self.name}' 
        

    def photo(self):
        if self.Photo:
            return mark_safe(f'<img src="{self.Photo.url}" width="50" height="50"/>')
        else:
            return mark_safe(f'<img src="/media/app/image/no_image.jpg" width="50" height="50"/>')
    

    class Meta:
        verbose_name_plural = '09 Employees'












class Category(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    Code = models.CharField(max_length=255 , default="" , blank=True , null=True)
    Control_Account = models.ForeignKey('self' , on_delete=models.CASCADE , default=None, blank=True , null=True)
    Account_Title = models.CharField(max_length=250)
    date = models.DateTimeField(auto_now_add=True , null=True , blank=True)

    def __str__(self):
        return self.Account_Title
    
    # def save(self , *args , **kwargs):
    #     if self.Code:
    #         pass
    #     else:
    #         if self.Control_Account:
    #             category_obj = Category.objects.filter(Control_Account=self.Control_Account).count()
    #             count_prodMaster_obj = ProductMaster.objects.filter(category=self.Control_Account).count()
    #             self.Code = settings.self_code_gen(self.Control_Account.Code , category_obj+count_prodMaster_obj)
    #         else:
    #             category_obj = Category.objects.filter(Control_Account=None).count()
    #             self.Code =  settings.self_code_gen("PM-" , category_obj)
           
    #     super(Category , self).save(*args , **kwargs)
    
    class Meta:
        verbose_name_plural = 'Categories'


UNIT_TYPE = (
    ('Primary UOM' , 'Primary UOM'),
    ('Secondary UOM' , 'Secondary UOM'),
    ('Territory UOM' , 'Territory UOM')
)

class Units(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    unit_value = models.CharField(max_length=250 , default='')
    unit_type = models.CharField(max_length=255 , choices=UNIT_TYPE , default="Primary UOM")
    date = models.DateTimeField(auto_now_add=True , null=True , blank=True)

    def __str__(self):
        return self.unit_value
    
    class Meta:
        verbose_name_plural = 'UOM'





ACCOUNT_TYPE = (
    ('Assets' , 'Assets'),
    ('Liabilities' , 'Liabilities'),
    ('Expense' , 'Expense'),
    ('Sale/Revenue' , 'Sale/Revenue'),
    ('Capitals' ,'Capitals')
)




class Accounts(models.Model):
    Code = models.CharField(max_length=255 , default="" , blank=True , null=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL , default=None , blank=True , null=True)
    company = models.ForeignKey(Company , on_delete=models.SET_DEFAULT , default=None , null=True , blank=True)
    Control_Account = models.ForeignKey('self' , on_delete=models.CASCADE , default=None , blank=True , null=True )
    # Account_type = models.CharField(max_length=255 , choices=ACCOUNT_TYPE , default='Assets')
    Account_Title = models.CharField(max_length=255 , default='')
    date = models.DateField(auto_now_add=True)

    def __str__(self):
        return self.Account_Title
    
    class Meta:
        verbose_name_plural = 'Chart Of Accounts'
    

    # def save(self , *args , **kwargs):
    #     if self.Code:
    #         pass
    #     else:
    #         if self.Control_Account:
    #             Accounts_obj = Accounts.objects.filter(Control_Account=self.Control_Account).count()
    #             count_open_obj = OpenAccount.objects.filter(Nature=self.Control_Account).count()
    #             self.Code = settings.self_code_gen(self.Control_Account.Code , Accounts_obj+count_open_obj)
    #         else:
    #             Accounts_obj = Accounts.objects.filter(Control_Account=None).count()
    #             self.Code =  settings.self_code_gen("CA-" , Accounts_obj)

    #     super(Accounts , self).save(*args , **kwargs)



ACC_TYPE = (
    ('Customer' , 'Customer'),
    ('Vendor' , 'Vendor'),
    ('Sale' , 'Sale'),
    ('Purchase' , 'Purchase'),
    ('Expense' , 'Expense'),
    ('Tax' , 'Tax'),
    ('Further_Tax' , 'Further_Tax'),
    ('236_Tax' , '236_Tax'),
    ('Other' , 'Other')
)

TAX_TYPE = (
    ('Registered' , 'Registered '),
    ('Unregistered ' , 'Unregistered')
)

BALANCE_SHEET_NATURE = (
    ('Assets' , 'Assets'),
    ('Liabilities' , 'Liabilities'),
    ('Equity' , 'Equity'),
    ('Capitals' , 'Capitals')
)
# Balance_Sheet_Nature

class OpenAccount(models.Model):
    Code  = models.CharField(max_length=255 , default="" , blank=True , null=True)
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    Nature = models.ForeignKey(Accounts , on_delete=models.CASCADE)

    Delivery_Charge_percentage = models.FloatField(default=0)

    Account_Name =  models.CharField(max_length=255 , default='')
    Business_Name = models.CharField(max_length=255 , default='' , blank=True , null=True)
    Account_type = models.CharField(max_length=255 , default='Other' , choices=ACC_TYPE , blank=True , null=True)
    # Balance_Sheet_Nature = models.CharField(max_length=255 , default='Other' , choices=ACC_TYPE , blank=True , null=True)
    Phone = models.CharField(max_length=255 , default='' , blank=True , null=True)
    Email = models.CharField(max_length=255 , default='' , blank=True , null=True)
    Website =  models.CharField(max_length=255 , default='' , blank=True , null=True)
    # bill info 
    Address = models.TextField(max_length=1500 , default='' , blank=True , null=True)
    City = models.CharField(max_length=255 , default='' , blank=True , null=True)
    Country = models.CharField(max_length=255 , default='' , blank=True , null=True)
    Postal_Code = models.CharField(max_length=255 , default='' , blank=True , null=True)
    State = models.CharField(max_length=255 , default='' , blank=True , null=True)
    # Tax info 
    NTN = models.CharField(max_length=255 , default='' , blank=True , null=True)
    CNIC = models.CharField(max_length=255 , default='' , blank=True , null=True)
    STN = models.CharField(max_length=255 , default='' , blank=True , null=True)
    Tax_Type = models.CharField(max_length=255 , choices=TAX_TYPE , default="Registered" , blank=True , null=True)
    Tax_Percentage = models.FloatField(default=18)
    # payment terms
    Payment_Term_days = models.PositiveIntegerField(default=30)
    Credit_Limit = models.FloatField(default=0.0)
    Opening_Date = models.DateField(auto_now_add=False , default=timezone.now)
    Opening_Balance = models.FloatField(default=0.0)
    Closing_Balance = models.FloatField(default=0.0)

    Tax_236G = models.BooleanField(default=False)
    Tax_236G_Percentage = models.DecimalField(max_digits=18, decimal_places=1 , default=0.5)

    Tax_236H = models.BooleanField(default=False)
    Tax_236H_Percentage = models.DecimalField(max_digits=18, decimal_places=1 , default=0.5)

    Status = models.CharField(max_length=255 , default='Active' , choices=STATUS)
    Created_date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        if self.Account_Name:
            return f"{self.Account_Name} | {self.Code}"
        else:
            return self.Code
        
    def Total_credit(self):
        get_all_je = JournalEntry.objects.filter(account__id=self.id).aggregate(total=Sum("credit"))

        if get_all_je['total']:
            get_all_je = get_all_je['total']
        else:
             get_all_je = 0
        
        return get_all_je


    def Total_debit(self):
        get_all_je = JournalEntry.objects.filter(account__id=self.id).aggregate(total=Sum("debit"))

        if get_all_je['total']:
            get_all_je = get_all_je['total']
        else:
             get_all_je = 0
        return get_all_je
    

    def balance(self):
        bal = self.Total_debit() - self.Total_credit()
        add_open_bal = float(bal) + float(self.Opening_Balance)
        return add_open_bal
    
    def balance_num(self):
        return numberformet(self.balance())
    

    def current_balance(self):
        if self.branche:
            Currency_name = self.branche.Branch_Company.currency_type.Currency_name
        else:
            Currency_name = "Rs."
        if self.balance() >= 0:
            return mark_safe(f'<div class="account_current_bal green">{Currency_name}{numberformet(self.balance())}</div>') 
        else:
            return mark_safe(f'<div class="account_current_bal red">{Currency_name}{numberformet(self.balance())}</div>') 
        
    
    
    def Open_Balance(self , to_date):
        all_je = JournalEntry.objects.filter(account__id=self.id , created_at__date__lt=to_date)
        debit = all_je.aggregate(Total_Debit=Sum('debit'))
        crebit = all_je.aggregate(Total_Crebit=Sum('credit'))

        if debit['Total_Debit']:
            debit = debit['Total_Debit']
        else:
            debit = 0

        if crebit['Total_Crebit']:
            crebit = crebit['Total_Crebit']
        else:
            crebit = 0
        
        debit_with_open_bal = debit + Decimal(self.Opening_Balance)
        acc_bal = debit_with_open_bal - crebit
        return acc_bal




    # def save(self , *args , **kwargs):
    #     if self.Code:
    #         pass
    #     else:
    #         count_Acc_obj = Accounts.objects.filter(Control_Account=self.Nature).count()
    #         count_open_obj = OpenAccount.objects.filter(Nature=self.Nature).count()

    #         self.Code = settings.self_code_gen(self.Nature.Code , count_Acc_obj+count_open_obj)
        

    #     super(OpenAccount , self).save(*args , **kwargs)


    
    class Meta:
        verbose_name_plural = 'Open Accounts'






class ProductMaster(models.Model):
    Code = models.CharField(max_length=255 , default="" , blank=True , null=True)
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    status = models.CharField( max_length=255 , choices=STATUS)
    item_name = models.CharField(max_length=255)
    pri_uom = models.ForeignKey(Units, on_delete=models.CASCADE , related_name='PriceUOM')
    sec_uom = models.ForeignKey(Units, on_delete=models.CASCADE , related_name='SecUOM' , default=None , blank=True , null=True)
    territory_uom = models.ForeignKey(Units, on_delete=models.CASCADE , related_name='TerritoryUOM' , default=None , blank=True , null=True )
    price_list = models.CharField( max_length=255 , choices=PRICE_LIST)
    Purchase_Price = models.FloatField(default=0 , verbose_name="Purchase Price")
    sales_Price = models.FloatField(default=0 , verbose_name="Sale Price")
    sales_tax = models.FloatField(default=0 , verbose_name="Sale Tax %")
    discount = models.FloatField(default=0 , verbose_name="Discount %")
    currency =  models.ForeignKey(CurrencyList , on_delete=models.SET_NULL , default=1 , blank=True , null=True )
    Expiry = models.DateField(auto_now_add=False , default=None , null=True , blank=True)
    purchase_party = models.ForeignKey(OpenAccount, on_delete=models.SET_NULL , default=None , blank=True , null=True)
    min_stock = models.PositiveIntegerField(default=0)
    max_stock = models.PositiveIntegerField(default=0)
    Opening_Balance = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    Closing_Balance = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    re_order_level = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    demand_order = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    slow_moving = models.BooleanField(default=False)
    dead = models.BooleanField(default=False)
    Item_Image = models.ImageField(upload_to="app/image" , max_length=10000 , default='app/image/default_img.jpg' , blank=True , null=True)
    item_weight = models.FloatField(default=0.5)
    date = models.DateTimeField(auto_now_add=True , null=True , blank=True)


    def __str__(self):
        return self.item_name
    
    class Meta:
        verbose_name_plural = 'Product Master'


    def current_stock(self):
        # Calculate current stock from StockLadger
        stock_entries = StockLadger.objects.filter(item=self)
        stock_in = stock_entries.aggregate(total_in=Sum('Stock_In'))['total_in'] or 0
        stock_out = stock_entries.aggregate(total_out=Sum('Stock_Out'))['total_out'] or 0

        item_opening = UnitListProductMaster.objects.filter(product_master=self).aggregate(total_opening=Sum('Opening_Balance_1'))['total_opening'] or 0
        
        # Calculate current stock: Opening_Balance + Stock_In - Stock_Out
        _current_stock = item_opening + stock_in - stock_out

        return round(_current_stock , 2) 


    # def save(self , *args , **kwargs):
    #     if self.Code:
    #         pass
    #     else:
    #         count_cate_obj = Category.objects.filter(Control_Account=self.category).count()
    #         count_prodMaster_obj = ProductMaster.objects.filter(category=self.category).count()
    #         self.Code = settings.self_code_gen(self.category.Code , count_cate_obj+count_prodMaster_obj)

    #     super(ProductMaster , self).save(*args , **kwargs)


# Create your models here.




class UnitListProductMaster(models.Model):
    product_master = models.ForeignKey(ProductMaster , on_delete=models.CASCADE)
    unit = models.ForeignKey(CompanyUnits , on_delete=models.CASCADE  , default=None , blank=True , null=True)
    Opening_Balance_1 = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    Opening_Balance_2 = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    Opening_Amount = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    Closing_Balance = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    Closing_Amount = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    date = models.DateField(auto_now_add=True)

    def __str__(self):
        return self.unit.unit_name
    
    class Meta:
        verbose_name_plural = 'Unit List'



class DepartmentListProductMaster(models.Model):
    department = models.ForeignKey(Department , on_delete=models.CASCADE  , default=None , blank=True , null=True)
    product_master = models.ForeignKey(ProductMaster , on_delete=models.CASCADE)
    date = models.DateField(auto_now_add=True)

    def __str__(self):
        return self.department.department_name
    
    class Meta:
        verbose_name_plural = 'Department List'





class JournalEntry(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    account = models.ForeignKey(OpenAccount , on_delete=models.CASCADE , related_name='account_entries')
    party_account = models.ForeignKey(OpenAccount , on_delete=models.CASCADE , related_name='party_account' , default=None , blank=True , null=True)
    voucher_type = models.ForeignKey(ContentType , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    voucher_id = models.PositiveIntegerField()
    create_index = models.PositiveIntegerField(default=0)
    voucher = GenericForeignKey('voucher_type', 'voucher_id' )
    description = models.CharField(max_length=255 , default='' , blank=True , null=True)
    debit = models.DecimalField(max_digits=18, decimal_places=2, default=0.00) 
    credit = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    created_at = models.DateTimeField(auto_now_add=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.account.Account_Name}: Debit {self.debit}, Credit {self.credit}"
    
    def DEBIT(self):
        return mark_safe(f'<div class="dabit_badge">{numberformet(self.debit)}</div>')
    
    def CREDIT(self):
        return mark_safe(f'<div class="credit_badge">{numberformet(self.credit)}</div>')
    
    def DEBIT_TEXT(self):
        return mark_safe(f'{numberformet(self.debit)}')
    
    def CREDIT_TEXT(self):
        return mark_safe(f'{numberformet(self.credit)}')
    
    def Voucher_No(self):
        try:
            return self.voucher.voucher_code()
        except:
            return '-------'
    

    # def party(self):
    #     if self.account.Account_type == "Customer":
    #         return self.voucher.sale_account
    #     elif self.account.Account_type == "Vendor":
    #         return self.voucher.purchase_account
    #     elif self.account.Account_type == "Sale":
    #         return self.voucher.customer
    #     elif self.account.Account_type == "Purchase":
    #         return self.voucher.Third_Party_Courier
    #     else:
    #         return self.voucher.party()

        

        







MODE_OF_PARCEL = (
    ('proper' , 'proper'),
    ('transit' , 'transit'),
)

class Manifest(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True  , verbose_name="Branch")
    Code =  models.CharField(max_length=255 , default="" , null=True , blank=True)
    Remarks = models.CharField(max_length=50 , default="" , blank=True, null=True)
    QR_code = models.ImageField(upload_to="app/qr_code", default=None , blank=True, null=True , max_length=1000)
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.Code
    
    def Print_Sheet(self):
        if self.id:
            return mark_safe(f'<div class="btn-div"> <a class="address_label_a" href="/menifest_print/{self.id}">Print Sheet</a></div>')
        else:
            return mark_safe(f'<div class="btn-div"> <a class="address_label_a" href="#">Print Sheet</a></div>')
        
    def QR_CODE(self):
        if self.QR_code:
            return mark_safe(f'<a href="{self.QR_code.url}" download><img src="{self.QR_code.url}" width="50" height="50"/></a>')
        else:
            return mark_safe(f'<img src="/media/app/image/no_image.jpg" width="50" height="50"/>')
        


    def Total_Weight_num(self):
        get_all_parcel =  Shipment.objects.filter(manifest__id=self.id).aggregate(Total_Weight=Sum("Total_Weight"))
        if get_all_parcel['Total_Weight']:
            get_all_parcel = get_all_parcel['Total_Weight']
        else:
            get_all_parcel = 0
        return round(get_all_parcel, 2)
    

    def Total_Pcs_num(self):
        get_all_parcel =  Shipment.objects.filter(manifest__id=self.id).aggregate(Total_Pcs=Sum("Number_of_Pisces"))
        if get_all_parcel['Total_Pcs']:
            get_all_parcel = get_all_parcel['Total_Pcs']
        else:
            get_all_parcel = 0
        return round(get_all_parcel, 2)
    
    def Total_Parcel_num(self):
        get_all_parcel =  Shipment.objects.filter(manifest__id=self.id).count()
        return round(get_all_parcel, 2)
    

    def Total_Weight(self):
        return mark_safe(f"<div class='mani_weg'>{self.Total_Weight_num()} KG</div>")

    def Total_Pcs(self):
        return mark_safe(f"<div class='mani_pcs'>{self.Total_Pcs_num()} PCS</div>")

    def Total_Parcel(self):
        return mark_safe(f"<div class='mani_count'>{self.Total_Parcel_num()} Total</div>")

    
    def save(self, *args, **kwargs):
        manifestCode = modal_code_gen("MF" , Manifest)
        if self.Code:
            pass
        else:
            self.Code = manifestCode

        if self.QR_code:
            pass
        else:
            qr = qrcode.QRCode(
                version=1, 
                error_correction=qrcode.constants.ERROR_CORRECT_L,
                box_size=20,
                border=1,
            )

            qr.add_data(manifestCode)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            img.save(f"{MEDIA_ROOT}/app/qr_code/{manifestCode}.jpg")
            self.QR_code = f"/app/qr_code/{manifestCode}.jpg"


        super(Manifest, self).save(*args, **kwargs)
    
    class Meta:
        verbose_name_plural = '04 Manifest'

SHIPTYPE = (
    ('Dox' , 'Dox'),
    ('WPX' , 'WPX'),
    ('Parcel' , 'Parcel'),
    ('Freight' , 'Freight')
)







PARCEL_STATUS = (
    ('Order' , 'Order'),
    ('Pickup Done','Pickup Done'),
    ('Arrival','Arrival'),
    ('Manifest','Manifest'),
    ('Loading','Loading'),
    ('Out For Delivery' , 'Out For Delivery'),
    ('On Route' , 'On Route'),
    ('On Route For Return' , 'On Route For Return'),
    ('Return On Route' , 'Return On Route'),
    ('Attempted' , 'Attempted'),
    ('Re-Attempt' , 'Re-Attempt'),
    ('Shipper Advice' , 'Shipper Advice'),
    ('Reached AT Destination' , 'Reached AT Destination'),
    ('Unloading','Unloading'),
    ('Incomplete Address','Incomplete Address'),
    ('Not Answering','Not Answering'),
    ('Confirmed','Confirmed'),
    ('Ready For Pack','Ready For Pack'),
    ('Ready For Dispatch','Ready For Dispatch'),
    ('Duplicate','Duplicate'),
    ('Customer Cancel','Customer Cancel'),
    ('Stock Awaiting','Stock Awaiting'),
    ('Lost','Lost'),
    ('Parcel Not Available','Parcel Not Available'),
    ('Wrong Order','Wrong Order'),
    ('Hold For Self Collection','Hold For Self Collection'),
    ('Cash Not Available','Cash Not Available'),
    ('Customer Not Available','Customer Not Available'),
    ('Hold By Consignee','Hold By Consignee'),
    ('Customer Not Responding','Customer Not Responding'),
    ('Shipper Not Available','Shipper Not Available'),
    ('Shipper Not Responding','Shipper Not Responding'),
    ('Shipper Issue','Shipper Issue'),
    ('Return In Transit','Return In Transit'),
    ('Return At Origin','Return At Origin'),
    ('Being Return' , 'Being Return'),
    ('De Manifest','De Manifest'),
    ('Return Arrived at Origin','Return Arrived at Origin'),
    ('Delivered' , 'Delivered'),
    ('Undelivered' , 'Undelivered'),
    ('Return Received' , 'Return Received'),
    ('Return Confirm' , 'Return Confirm'),
    ('Ready to Return' , 'Ready to Return'),
    ('RTS Parcel' , 'RTS Parcel'),
    ('NSA' , 'NSA'),
    ('RTO' , 'RTO'),
    ('Shifted' , 'Shifted'),
    ('Dispatched', 'Dispatched'),
    ('Arrived at Station', 'Arrived at Station'),
    ('Returned to Sender', 'Returned to Sender'),
    ('Payment Issue' , 'Payment Issue'),
    ('Refused' , 'Refused'),
    ('TPL Booking Cancelled' , 'TPL Booking Cancelled'),
    ('Auto Booking Stop' , 'Auto Booking Stop'),
    ('Cancelled' , 'Cancelled'),
    ('Return' , 'Return'),
    ('Cancelled and Return' , 'Cancelled and Return'),
    ('Critical' , 'Critical'),
)



INVOICE_STATUS = (
    ('Paid' , 'Paid'),
    ('Unpaid' , 'Unpaid'),

)

class Shipment(models.Model):
    purchase_account = models.ForeignKey(OpenAccount , on_delete=models.SET_NULL , default=None , blank=True , null=True , related_name="purchase_account")
    Third_Party_Courier = models.ForeignKey(OpenAccount , on_delete=models.SET_NULL , default=None , blank=True , null=True , related_name="Third_Party_Courier")
    sale_account = models.ForeignKey(OpenAccount , on_delete=models.SET_NULL , default=None , blank=True , null=True , related_name="sale_account")
    customer = models.ForeignKey(OpenAccount , on_delete=models.SET_NULL , default=None , blank=True , null=True , related_name="customer")

    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")

    CN_NUMBER = models.CharField(max_length=255 , default="" , unique=True , blank=True , null=True , verbose_name="CN")
    AWB_Number = models.CharField(max_length=255 , default="" , blank=True , null=True , verbose_name="AWB Number")
    manifest = models.ForeignKey(Manifest , on_delete=models.SET_NULL , default=None , blank=True , null=True , verbose_name="manifest")

    Type = models.CharField(max_length=255, choices=SHIPTYPE , default=None)
    
    order_number = models.CharField(max_length=255 , default="", blank=True , null=True)

    consignee_name = models.CharField(max_length=100 , default="" , verbose_name="Consignee")
    consignee_phone = models.CharField(max_length=50 , default="" , blank=True , null=True , verbose_name="Consignee Phone")

    Reference = models.CharField(max_length=100 , default="" , verbose_name="Reference" , blank=True , null=True)

    Product = models.TextField(max_length=500 , default="No" , blank=True , null=True)
    Instructions = models.TextField(max_length=500 , default="No" , blank=True , null=True)
    Total_Weight = models.FloatField(default=0)
    Number_of_Pisces = models.FloatField(default=1 , verbose_name="Number of Pieces")

    Total_Delivery_charges = models.FloatField(default=0 , verbose_name='Delivery Charges')
    Total_Delivery_percent = models.FloatField(default=0 , verbose_name='Delivery Percent')
    Third_Party_Delivery_charges = models.FloatField(default=0 , verbose_name='3PL Charges')
    
    Net_Profit = models.FloatField(default=0 , verbose_name='Net Profit')

    message_box = models.TextField(default="" , blank=True, null=True)

    QR_code = models.ImageField(upload_to="app/qr_code", default=None , blank=True, null=True , max_length=1000)
    Bar_code = models.ImageField(upload_to="app/qr_code", default=None , blank=True, null=True , max_length=1000)
    destination = models.ForeignKey(Destination , on_delete=models.SET_NULL , default=None , blank=True , null=True )
    Active = models.CharField(choices=YES_OR_NO,  max_length=50 , default='No')
    Address = models.TextField(max_length=5000 , default="" , blank=True , null=True)
    location = PlainLocationField(based_fields=['Address'], zoom=12 , default="" , blank=True , null=True)
    Delivery_Date = models.DateTimeField(auto_now_add=False , blank=True , null=True)
    Last_Update = models.DateTimeField(auto_now=True)
    payment_status = models.CharField(choices=INVOICE_STATUS , max_length=100 , default="Unpaid" , blank=True , null=True)
    Status = models.CharField(choices=PARCEL_STATUS,  max_length=50 , default='Order')
    Shipment_Date = models.DateTimeField(auto_now_add=False)

    

    def __str__(self):
        return self.CN_NUMBER

    class Meta:
        verbose_name_plural = '03 Shipments'

    def charge(self):
        return numberformet(self.Total_Delivery_charges)
        
    def cost(self):
        return numberformet(self.Third_Party_Delivery_charges)


    def invoicecommondetails(self):
        if self.Reference:
            ref = self.Reference
        else:
            ref = "N/A"
        return {
            'invoice_no':self.AWB_Number,
            'invoice_amount':self.charge(),
            'date':str(self.Shipment_Date.date()),
            'due_date':'--/--/--',
            'invoice_type':f'shipment ({self.Type})',
            'url':'shipment',
            'invoice_details':f"Ref: {ref} - Consignee: {self.consignee_name} - desti: {self.destination.name} - W:{self.Total_Weight}kg"
        }
    

  
    def inv_Effact(self):
        return "minus"

    
    def voucher_code(self):
        return mark_safe(f"<div><a href='/app/shipment/{self.id}/change/'>{self.AWB_Number}</a></div>")
    

    def party(self):
        return mark_safe(f"{self.Account.Account_Name}")



    def QR_CODE(self):
        if self.QR_code:
            return mark_safe(f'<a href="{self.QR_code.url}" download><img src="{self.QR_code.url}" width="50" height="50"/></a>')
        else:
            return mark_safe(f'<span>No QR Code</span>')
            
        
    def BAR_CODE(self):
        if self.Bar_code:
            return mark_safe(f'<a href="{self.Bar_code.url}" download><img src="{self.Bar_code.url}" width="70" height="50"/></a>')
        else:
            return mark_safe(f'<span>No Bar Code</span>')
        
    
    def Payment_Status(self):
        if self.payment_status == "Paid":
            return mark_safe(f'<p style="color: #005423;white-space: nowrap; background: #9affa1;padding: 4px 12px;border-radius: 10px;margin: 0px 0px;text-align: center;">{self.payment_status}</p>')
            
        else:
            return mark_safe(f'<p style="color: #540000; white-space: nowrap;background: #ff9a9a;padding: 4px 12px;border-radius: 10px;margin: 0px 0px; text-align: center; ">{self.payment_status}</p>')
    
    
    
    def Net_total(self):
        return self.charge()
    
    def net_profit(self):
        if self.Net_Profit > 0:
            return mark_safe(f'<p style="color: #1b8900;white-space: nowrap ;padding: 4px 7px;border-radius: 10px;margin: 0px 0px;text-align: center;">{numberformet(self.Net_Profit)} <i class="fas fa-long-arrow-alt-up"></i> </p>')
        else:
            return mark_safe(f'<p style="color: #f30c0c; white-space: nowrap;padding: 4px 7px;border-radius: 10px;margin: 0px 0px; text-align: center; ">{numberformet(self.Net_Profit)} <i class="fas fa-long-arrow-alt-down"></i></p>')

    def Invoice_Amount(self):
        return numberformet(self.Total_Delivery_charges)


    def Pay_Amount_num(self):
        get_all_adjust_invoice = AdjustmentDetail.objects.filter(shipment_invoice=self).aggregate(Total_Pay=Sum("adjust_amount"))
        if get_all_adjust_invoice['Total_Pay']:
            get_all_adjust_invoice = get_all_adjust_invoice['Total_Pay']
        else:
            get_all_adjust_invoice = 0
        return get_all_adjust_invoice

    def Pay_Amount(self):
        pay = self.Pay_Amount_num()
        return numberformet(pay)


    def Balance_num(self):
        inv_amount = self.Total_Delivery_charges
        pay_amount = self.Pay_Amount_num()
        bal = float(inv_amount) - float(pay_amount) 
        return bal


    def Balance(self):
        final_bal = self.Balance_num()
        return numberformet(final_bal)
       
    
    def Percentage(self):
        return mark_safe(f'<div class="profile_percent">{self.Total_Delivery_percent} %</div>')

    def save(self, *args, **kwargs):
        cn_number = modal_code_gen("ZSP" , Shipment)
           
        if self.QR_code:
            pass
        else:
            qr = qrcode.QRCode(
                version=1, 
                error_correction=qrcode.constants.ERROR_CORRECT_L,
                box_size=20,
                border=1,
            )

            qr.add_data(cn_number)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            img.save(f"{MEDIA_ROOT}/app/qr_code/{cn_number}.jpg")
            self.QR_code = f"/app/qr_code/{cn_number}.jpg"

        
        if self.Bar_code:
            pass
        else:
            my_code = Code128(cn_number , writer=ImageWriter())
            my_code.save(f"{MEDIA_ROOT}/app/qr_code/bar_code_{cn_number}" , {"module_width":0.35, "module_height":10, "font_size": 18, "text_distance": -3, "quiet_zone": 1 , "write_text": False})
            self.Bar_code = f"/app/qr_code/bar_code_{cn_number}.png"

            
        if self.CN_NUMBER:
            pass
        else:
            self.CN_NUMBER = cn_number


        if self.Total_Delivery_charges == 0:
            get_rate = rate_calulate(self.Third_Party_Courier.id , self.customer.id , self.destination.id , self.Type , weight=self.Total_Weight , tpl_charges=self.Third_Party_Delivery_charges)

            if get_rate['status'] == "success":
                self.Total_Delivery_percent = get_rate['data']['customer_percentage']
                self.Total_Delivery_charges = get_rate['data']['delivery_charges']
                # self.Third_Party_Delivery_charges = get_rate['data']['vendor_charges']
                self.Net_Profit = get_rate['data']['parcentage_amt']
            else:
                self.message_box = get_rate['msg']

        else:
            total_net = float(self.Total_Delivery_charges) - float(self.Third_Party_Delivery_charges)
            self.Net_Profit = total_net


        super(Shipment, self).save(*args, **kwargs)

        self.sync_journal_entry()

       

    def sync_journal_entry(self):
        # Update or create journal entry for delivery charges
        shipment_ct = ContentType.objects.get_for_model(Shipment)

         # Customer pays (debit)
        JournalEntry.objects.update_or_create(
            voucher_type=shipment_ct,
            voucher_id=self.id,
            create_index=1,
            defaults={
                'user': self.user,
                'branche': self.branche,
                'account':self.customer,
                'party_account':self.sale_account,
                'voucher_type':shipment_ct,
                'voucher_id':self.id,
                'create_index':1,
                'description': f"Customer Shipment Charges",
                'debit': self.Total_Delivery_charges,
                'credit': 0,
                'created_at':self.Shipment_Date
            }
        )

        # Sale income (credit)
        JournalEntry.objects.update_or_create(
            voucher_type=shipment_ct,
            voucher_id=self.id,
            create_index=2,
            defaults={
                'user': self.user,
                'branche': self.branche,
                'account':self.sale_account,
                'party_account':self.customer,
                'voucher_type':shipment_ct,
                'voucher_id':self.id,
                'create_index':2,
                'description': f"Sale Service Charges",
                'debit': 0,
                'credit': self.Total_Delivery_charges,
                'created_at':self.Shipment_Date
            }
        )

         # Purchase expense debit (courier payout)
        JournalEntry.objects.update_or_create(
            voucher_type=shipment_ct,
            voucher_id=self.id,
            create_index=3,
            defaults={
                'user': self.user,
                'branche': self.branche,
                'account':self.purchase_account,
                'party_account':self.Third_Party_Courier,
                'voucher_type':shipment_ct,
                'voucher_id':self.id,
                'create_index':3,
                'description': f"Courier Service Charges",
                'debit': self.Third_Party_Delivery_charges,
                'credit': 0,
                'created_at':self.Shipment_Date
            }
        )


        # Courier account (credited)
        JournalEntry.objects.update_or_create(
            voucher_type=shipment_ct,
            voucher_id=self.id,
            create_index=4,
            defaults={
                'user': self.user,
                'branche': self.branche,
                'account':self.Third_Party_Courier,
                'party_account':self.purchase_account,
                'voucher_type':shipment_ct,
                'voucher_id':self.id,
                'create_index':4,
                'description': f"Courier Shipment Charges",
                'debit': 0,
                'credit': self.Third_Party_Delivery_charges,
                'created_at':self.Shipment_Date
            }
        )



CHARGE_TYPE = (
    ('Weight' , 'Weight'),
    ('Additional' , 'Additional'),
    ('Flat Rate' , 'Flat Rate'),
)


CALCULATE_TYPE = (
    ('Zone Wise' , 'Zone Wise'),
    ('Country Wise' , 'Country Wise'),
)


class VendorRating(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    Rating_Title = models.CharField(max_length=255)
    Third_Party_Courier = models.ForeignKey(OpenAccount , on_delete=models.CASCADE , default=None , blank=True , null=True)
    calculate_type = models.CharField(choices=CALCULATE_TYPE , max_length=255 , default="Country Wise" , blank=True , null=True)
    Upload_Rating_CSV_File = models.FileField(upload_to="app/files",  max_length=1000 , default=None , blank=True , null=True)
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return str(self.Rating_Title)
    


    def No_of_Entry(self):
        get_all_rate = RateTemplate.objects.filter(Vendor_Rating=self).count()
        return f"{get_all_rate} Rate Entries"


    def save(self, *args, **kwargs):
        super(VendorRating, self).save(*args, **kwargs)

        dataset = Dataset()
        new_file = self.Upload_Rating_CSV_File

        if new_file:
            vender_id = VendorRating.objects.get(id=self.id)
            check_already = RateTemplate.objects.filter(Vendor_Rating=vender_id)
            if check_already:
                pass
            else:
                if new_file.name.endswith('xlsx') or new_file.name.endswith('XLSX'):
                    file_format = 'xlsx'
                elif new_file.name.endswith('xls') or new_file.name.endswith('XLS'):
                    file_format = 'xls'
                elif new_file.name.endswith('csv') or new_file.name.endswith('CSV'):
                    file_format = 'csv'
                else:
                    VendorRating.objects.filter(id=self.id).delete()
                    raise ValueError("Wrong Format")
                
                imported_data = dataset.load(new_file.read() , format=file_format)
                
                for data in imported_data:
                    try:
                        destination_or_zone = data[0].strip()
                        weight = data[1]
                        rate = data[2]
                        sp_type = data[3]
                        if destination_or_zone:
                        
                            if self.calculate_type == "Country Wise":
                                find_desti = Destination.objects.filter(name=destination_or_zone).last()
                                if find_desti:
                                    pass
                                else:
                                    find_desti = Destination.objects.create(name=destination_or_zone , short_name=destination_or_zone , address=destination_or_zone)


                                RateTemplate.objects.create(
                                    Vendor_Rating=vender_id,
                                    destination=find_desti,
                                    Weight=weight,
                                    Rate=round(rate, 2),
                                    Type=sp_type,
                                )
                            else:
                                find_zone = Zone.objects.get(Zone_title=destination_or_zone)
                                RateTemplate.objects.create(
                                    Vendor_Rating=vender_id,
                                    Zone=find_zone,
                                    Weight=weight,
                                    Rate=round(rate, 2),
                                    Type=sp_type,
                                )
                    except:
                        VendorRating.objects.filter(id=self.id).delete()
                        raise ValueError("invalid Rate File Upload Again")

       

    
    



class RateTemplate(models.Model):
    Vendor_Rating = models.ForeignKey(VendorRating , on_delete=models.CASCADE , default=None , blank=True , null=True)
    destination = models.ForeignKey(Destination , max_length=255 , on_delete=models.CASCADE , default=None , blank=True , null=True)
    Zone = models.ForeignKey(Zone , max_length=255 , on_delete=models.CASCADE , default=None , blank=True , null=True)
    Charge_Type = models.CharField(choices=CHARGE_TYPE,  max_length=50 , default='Weight')
    Type = models.CharField(max_length=255, choices=SHIPTYPE , default="Parcel" )
    Weight = models.FloatField(default=0)
    Rate = models.FloatField(default=0)
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return str(self.date)





class CustomerRating(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    Rating_Title = models.CharField(max_length=255)
    Customer = models.ForeignKey(OpenAccount , on_delete=models.CASCADE , default=None , blank=True , null=True)
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return str(self.Rating_Title)
    

class CustomerRatingList(models.Model):
    customer_template = models.ForeignKey(CustomerRating , on_delete=models.CASCADE)
    Courier = models.ForeignKey(OpenAccount , on_delete=models.CASCADE , default=None , blank=True , null=True)
    Delivery_Charge_percentage = models.FloatField(default=0)
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return str(self.customer_template.Rating_Title)

    


STATUS = (
    ('Active' , 'Active'),
    ('Deactive' , 'Deactive'),
)


VOUCHER_METHOD = (
    ('Receipt Voucher' , 'Receipt Voucher'),
    ('Payment Voucher' , 'Payment Voucher'),
)


class BankBook(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    Bank_Voucher_code = models.CharField(max_length=255 , default=None , blank=True , null=True)
    Account = models.ForeignKey(OpenAccount , on_delete=models.SET_DEFAULT , default=None  ,  blank=True , null=True)
    Description = models.TextField(max_length=1000 , default="" , blank=True , null=True)
    Date = models.DateField(auto_now_add=False)
    Signature_image = models.TextField(default=None  , blank=True , null=True)
    Voucher_Method = models.CharField(max_length=255 , default='Receipt Voucher' , choices=VOUCHER_METHOD)
    bar_Code  = models.ImageField(upload_to="app/qr_code", default=None , blank=True, null=True , max_length=1000)
    Create_date = models.DateField(auto_now_add=True)

    def __str__(self):
        return self.Bank_Voucher_code
    
    def Exports(self):
        return mark_safe(f"<div class='voucher_export_btn'><a class='pdf_vc_btn' href='/api/reports/bankbook/pdf/?voucher_code={self.Bank_Voucher_code}'>PDF</a><a  class='excel_vc_btn' href='/api/reports/bankbook/excel/?voucher_code={self.Bank_Voucher_code}'>Excel</a> </div>")
    
    def party(self):
        return mark_safe(f"{self.Account.Account_Name}")
    
    
    def Bar_Code(self):
        return mark_safe(f"<img width='75' height='40' src='{self.bar_Code.url}'>")

    def voucher_code(self):
        return mark_safe(f"<div><a href='/app/bankbook/{self.id}/change/'>{self.Bank_Voucher_code}</a></div>")


    def Voucher_Total_Num(self):
        voucher_total  = BankVoucherTransaction.objects.filter(voucher=self).aggregate(Total=Sum('amount'))

        if voucher_total['Total']:
            voucher_total = voucher_total['Total']
        else:
            voucher_total = 0
        
        return voucher_total
    
    
    def Voucher_Total(self):
        total = self.Voucher_Total_Num()
        return mark_safe(f'{numberformet(total)}')
   
    
    def save(self, *args, **kwargs):
        if self.Bank_Voucher_code:
            now = date.today()
            str_date = now.strftime("%Y")
            if self.Voucher_Method == 'Receipt Voucher':
                new_code = f'BRV-{str_date}{self.id}'
            else:
                new_code = f'BPV-{str_date}{self.id}'

            self.Bank_Voucher_code = new_code
        else:
            if self.Voucher_Method == 'Receipt Voucher':
                new_code = modal_code_gen("BRV" , BankBook)
            else:
                new_code = modal_code_gen("BPV" , BankBook)

            self.Bank_Voucher_code = new_code
        
        if self.bar_Code:
            pass
        else:
            my_code = Code128(self.Bank_Voucher_code , writer=ImageWriter())
            my_code.save(f"{MEDIA_ROOT}/app/qr_code/{self.Bank_Voucher_code}" , {"module_width":0.35, "module_height":10, "font_size": 18, "text_distance": -3, "quiet_zone": 1 , "write_text": False})
            self.bar_Code = f"/app/qr_code/{self.Bank_Voucher_code}.png"

        super(BankBook, self).save(*args, **kwargs)

        # is_new = self.id is None
        # if is_new:
        #     old_obj = self
        # else:
        #     old_obj = None

        # super(Shipment, self).save(*args, **kwargs)

        # self.sync_journal_entry()

        # if hasattr(self, 'user'):  # assuming `user` is set from view
        #     if old_obj:
        #         log_message = get_change_message(old_obj, self)
        #     else:
        #         log_message = f"Added By {self.user}"

        #     log_action(
        #         user=self.user,
        #         obj=self,
        #         action_flag=ADDITION if is_new else CHANGE,
        #         message=log_message
        #     )


    class Meta:
        verbose_name_plural = '01 Bank Book'



class CashBook(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    cash_Voucher_code = models.CharField(max_length=255 , default=None , blank=True , null=True)
    Account = models.ForeignKey(OpenAccount , on_delete=models.SET_DEFAULT , default=None  ,  blank=True , null=True)
    Description = models.TextField(max_length=1000 , default="" , blank=True , null=True)
    Date = models.DateField(auto_now_add=False)
    Signature_image = models.TextField(default=None  , blank=True , null=True)
    Voucher_Method = models.CharField(max_length=255 , default='Receipt Voucher' , choices=VOUCHER_METHOD)
    bar_Code  = models.ImageField(upload_to="app/qr_code", default=None , blank=True, null=True , max_length=1000)
    Create_date = models.DateField(auto_now_add=True)

    def __str__(self):
        return self.cash_Voucher_code
    
    def Bar_Code(self):
        return mark_safe(f"<img width='75' height='40' src='{self.bar_Code.url}'>")
    
    def Exports(self):
        return mark_safe(f"<div class='voucher_export_btn'><a class='pdf_vc_btn' href='/api/reports/cashbook/pdf/?voucher_code={self.cash_Voucher_code}'>PDF</a><a  class='excel_vc_btn' href='/api/reports/cashbook/excel/?voucher_code={self.cash_Voucher_code}'>Excel</a> </div>")
    
    def party(self):
        return mark_safe(f"{self.Account.Account_Name}")

    def voucher_code(self):
        return mark_safe(f"<div><a href='/app/cashbook/{self.id}/change/'>{self.cash_Voucher_code}</a></div>")
    

    def Voucher_Total_Num(self):
        voucher_total  = CashVoucherTransaction.objects.filter(voucher=self).aggregate(Total=Sum('amount'))
        if voucher_total['Total']:
            voucher_total = voucher_total['Total']
        else:
            voucher_total = 0
        return voucher_total
    

    def Voucher_Total(self):
        total = self.Voucher_Total_Num()
        return mark_safe(f'{numberformet(total)}')

    


    
    def save(self, *args, **kwargs):
        if self.cash_Voucher_code:

            now = date.today()
            str_date = now.strftime("%Y")
            if self.Voucher_Method == 'Receipt Voucher':
                new_code = f'CRV-{str_date}{self.id}'
            else:
                new_code = f'CPV-{str_date}{self.id}'

            self.cash_Voucher_code = new_code

        else:
            if self.Voucher_Method == 'Receipt Voucher':
                new_code = modal_code_gen("CRV" , CashBook)
            else:
                new_code = modal_code_gen("CPV" , CashBook)

            self.cash_Voucher_code = new_code
        
        if self.bar_Code:
            pass
        else:
            my_code = Code128(self.cash_Voucher_code , writer=ImageWriter())
            my_code.save(f"{MEDIA_ROOT}/app/qr_code/{self.cash_Voucher_code}" , {"module_width":0.35, "module_height":10, "font_size": 18, "text_distance": -3, "quiet_zone": 1 , "write_text": False})
            self.bar_Code = f"/app/qr_code/{self.cash_Voucher_code}.png"


        super(CashBook, self).save(*args, **kwargs)

    class Meta:
        verbose_name_plural = '02 Cash Book'
    





def sync_voucher_journal_entry(obj):

    # Update or create journal entry for delivery charges
    voucher_ct = ContentType.objects.get_for_model(obj)

    if obj.voucher.Voucher_Method == "Receipt Voucher":
        voucher_debit = obj.amount
        voucher_credit = 0
        party_credit = obj.amount
        party_debit = 0
    else:
        voucher_debit = 0
        voucher_credit = obj.amount
        party_credit = 0
        party_debit = obj.amount

    # for Voucher
    JournalEntry.objects.update_or_create(
        voucher_type=voucher_ct,
        voucher_id=obj.id,
        create_index=1,
        defaults={
            'user': obj.voucher.user,
            'branche': obj.voucher.branche,
            'account':obj.voucher.Account,
            'party_account':obj.account,
            'voucher_type':voucher_ct,
            'voucher_id':obj.id,
            'create_index':1,
            'description': obj.voucher.Description,
            'debit': voucher_debit,
            'credit': voucher_credit,
            'created_at':obj.voucher.Date
        }
    )

    # for party
    JournalEntry.objects.update_or_create(
        voucher_type=voucher_ct,
        voucher_id=obj.id,
        create_index = 2,
        defaults={
            'user': obj.voucher.user,
            'branche': obj.voucher.branche,
            'account':obj.account,
            'party_account':obj.voucher.Account,
            'voucher_type':voucher_ct,
            'voucher_id':obj.id,
            'create_index':2,
            'description': obj.description,
            'debit': party_debit,
            'credit': party_credit,
            'created_at':obj.voucher.Date
        }
    )


    

class BankVoucherTransaction(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    voucher = models.ForeignKey(BankBook, on_delete=models.CASCADE)
    account = models.ForeignKey(OpenAccount, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    description = models.CharField(max_length=255, blank=True, null=True)
    ChequeNo = models.CharField(max_length=255, blank=True, null=True)
    ChequeDate = models.DateField(auto_now_add=True)
    Method = models.CharField(choices=adjust_method, max_length=50 , default="FIFO")
    # adjustment_receipt = models.ForeignKey(AdjustmentInvoice ,  on_delete=models.SET_NULL , default=None , blank=True , null=True)
    date = models.DateField(auto_now_add=False)

    
    def voucher_code(self):
        return mark_safe(f"<div><a href='/app/bankbook/{self.voucher.id}/change/'>{self.voucher.Bank_Voucher_code}</a></div>")
    
    
    

    def party(self):
        return mark_safe(f"{self.voucher.Account.Account_Name}")


    def amount_in_humnaize(self):
        return mark_safe(f'{numberformet(self.amount)}')

    def __str__(self):
        return self.voucher.Bank_Voucher_code
    
    def save(self, *args, **kwargs):
        super(BankVoucherTransaction, self).save(*args, **kwargs)
        sync_voucher_journal_entry(self)




class CashVoucherTransaction(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    voucher = models.ForeignKey(CashBook, on_delete=models.CASCADE)
    account = models.ForeignKey(OpenAccount, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    description = models.CharField(max_length=255, blank=True, null=True)
    ChequeNo = models.CharField(max_length=255, blank=True, null=True)
    ChequeDate = models.DateField(auto_now_add=True)
    Method = models.CharField(choices=adjust_method, max_length=50 , default="FIFO")
    # adjustment_receipt = models.ForeignKey(AdjustmentInvoice ,  on_delete=models.SET_NULL , default=None , blank=True , null=True)
    date = models.DateField(auto_now_add=False)

    def amount_in_humnaize(self):
        return mark_safe(f'{numberformet(self.amount)}')

    def __str__(self):
        return self.voucher.cash_Voucher_code
    

    def voucher_code(self):
        return mark_safe(f"<div><a href='/app/cashbook/{self.voucher.id}/change/'>{self.voucher.cash_Voucher_code}</a></div>")
    

    def party(self):
        return mark_safe(f"{self.voucher.Account.Account_Name}")
    

    def save(self, *args, **kwargs):
        super(CashVoucherTransaction, self).save(*args, **kwargs)
        sync_voucher_journal_entry(self)

   







class SaleTaxType(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    Tax_title = models.CharField(max_length=255)
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        if self.Tax_title:
            return self.Tax_title
        else:
            return "---------"






class OpeningBills(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    Party = models.ForeignKey(OpenAccount,on_delete=models.CASCADE, default=None,)
    bill_no = models.CharField(max_length=50, blank=True, null=True)
    date = models.DateField(blank=True, null=True)
    tran_no = models.CharField(max_length=50, blank=True, null=True)

    BOOK_TYPE_CHOICES = (
        ('PB', 'PB'),
        ('SB', 'SB'),
    )
    book_type = models.CharField(max_length=10, choices=BOOK_TYPE_CHOICES, blank=True, null=True)

    TYPE_CHOICES = (
        ('Credit', 'Credit'),
        ('Debit', 'Debit'),
    )
    bill_type = models.CharField(max_length=10, choices=TYPE_CHOICES, blank=True, null=True)

    salesman = models.CharField(max_length=100, blank=True, null=True)
    commission = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    credit_days = models.IntegerField(default=0)
    bill_amount = models.DecimalField(max_digits=15, decimal_places=2, default=0.00)

    def __str__(self):
        return f"{self.bill_no} - {self.Party}"
    

    def voucher_code(self):
        return mark_safe(f"<div><a href='/app/openaccount/{self.Party.id}/change/'>{self.bill_no}</a></div>")
    

    def invoicecommondetails(self):
        if self.tran_no:
            comm = self.tran_no
        else:
            comm = "N/A"
        return {
            'invoice_no':self.bill_no,
            'invoice_amount':self.bill_amount,
            'date':self.date,
            'due_date':'--/--/--',
            'invoice_type':self.book_type,
            'url':'openaccount',
            'invoice_details':f"Descriptions: {comm}"

            
        }

    def inv_Effact(self):
        if self.bill_type == "Debit":
            return "plus"
        elif self.bill_type == "Credit":
            return "minus"
    
    def Pay_Amount_num(self):
        get_all_adjust_invoice = AdjustmentDetail.objects.filter(openingbills=self).aggregate(Total_Pay=Sum("adjust_amount"))
        if get_all_adjust_invoice['Total_Pay']:
            get_all_adjust_invoice = get_all_adjust_invoice['Total_Pay']
        else:
            get_all_adjust_invoice = 0
        return get_all_adjust_invoice

    def Pay_Amount(self):
        pay = self.Pay_Amount_num()
        return numberformet(pay)


    def Balance_num(self):
        inv_amount = self.bill_amount
        pay_amount = self.Pay_Amount_num()
        bal = inv_amount - pay_amount
        return round(bal , 2) 


    def Balance(self):
        final_bal = self.Balance_num()
        return numberformet (final_bal)
    






# ==================== Ahmed Code start ====================

class Layer(models.Model):
    name = models.CharField(max_length=255)
    date = models.DateField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Layers'
        ordering = ('name',)

    def __str__(self):
        return self.name

# ============================================================
# EPSON JOB MODULE
# ============================================================

EPSON_JOB_STATUS = (
    ('Pending', 'Pending'),
    ('Working', 'Working'),
    ('Completed', 'Completed'),
    ('On Hold', 'On Hold'),
    ('Cancelled', 'Cancelled'),
)

METHOD_OF_PRINTING = (
    ('Reverse', 'Reverse'),
    ('Surface', 'Surface'),
)

class EpsonJob(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL,
                             default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT,
                                default=None, blank=True, null=True,
                                verbose_name="Branch")

    # Changed to editable=False so it is removed from the form validation entirely
    JobNo = models.CharField(max_length=255, unique=True, blank=True, null=True, editable=False)
    
    job_name = models.CharField(max_length=255, default="",
                                blank=True, null=True,
                                verbose_name="Job Name")
    epson_no = models.CharField(max_length=255, default="",
                                blank=True, null=True,
                                verbose_name="Epson No (Manual)")

    customer = models.ForeignKey(OpenAccount, on_delete=models.CASCADE)
    Comments = models.TextField(default="", max_length=5000,
                                blank=True, null=True)

    unit_width = models.CharField(max_length=255, default="",
                                  blank=True, null=True,
                                  verbose_name="Unit Width")
    unit_height = models.CharField(max_length=255, default="",
                                   blank=True, null=True,
                                   verbose_name="Unit Height")

    vendor = models.CharField(max_length=255, default="",
                              blank=True, null=True,
                              verbose_name="Vendor")  
                              
    sample = models.CharField(max_length=255, default="",
                              blank=True, null=True,
                              verbose_name="Sample")
    
    cd = models.CharField(max_length=10, choices=YES_OR_NO, default='NO',
                          blank=True, null=True, verbose_name="CD")
                          
    client_color_print = models.CharField(max_length=10, choices=YES_OR_NO, default='NO',
                                          blank=True, null=True, verbose_name="Client Color Print")
                                          
    printing_material = models.CharField(max_length=10, choices=YES_OR_NO, default='NO',
                                         blank=True, null=True, verbose_name="Printing Material")
                                         
    method_of_printing = models.CharField(max_length=50, choices=METHOD_OF_PRINTING,
                                          default='Reverse', blank=True, null=True,
                                          verbose_name="Method of Printing")

    # Color Sequence Slots
    color_seq_1 = models.CharField(max_length=100, default="", blank=True, null=True)
    color_seq_2 = models.CharField(max_length=100, default="", blank=True, null=True)
    color_seq_3 = models.CharField(max_length=100, default="", blank=True, null=True)
    color_seq_4 = models.CharField(max_length=100, default="", blank=True, null=True)
    color_seq_5 = models.CharField(max_length=100, default="", blank=True, null=True)
    color_seq_6 = models.CharField(max_length=100, default="", blank=True, null=True)
    color_seq_7 = models.CharField(max_length=100, default="", blank=True, null=True)
    color_seq_8 = models.CharField(max_length=100, default="", blank=True, null=True)

    seamless = models.CharField(max_length=10, choices=YES_OR_NO, default='NO',
                                blank=True, null=True, verbose_name="Seamless")
    logo = models.CharField(max_length=10, choices=YES_OR_NO, default='NO',
                            blank=True, null=True, verbose_name="Logo")

    # Photo cell mark
    photo_cell_mark   = models.CharField(max_length=10, choices=YES_OR_NO, default='NO',
                                         blank=True, null=True, verbose_name="Photo Cell Mark")
    photo_cell_width  = models.CharField(max_length=100, default="", blank=True, null=True,
                                         verbose_name="Photo Cell Width")
    photo_cell_height = models.CharField(max_length=100, default="", blank=True, null=True,
                                         verbose_name="Photo Cell Height")
    photo_cell_color  = models.CharField(max_length=100, default="", blank=True, null=True,
                                         verbose_name="Photo Cell Color")                              

    status = models.CharField(max_length=50, choices=EPSON_JOB_STATUS,
                              default="Pending", blank=True, null=True)
    date = models.DateField(auto_now_add=False, default=timezone.now, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Epson Jobs'
        ordering = ('-date', '-id')

    def __str__(self):
        return self.JobNo if self.JobNo else f"Job-{self.id}"

    def save(self, *args, **kwargs):
        if not self.JobNo:
            try:
                # Attempt to generate code using modal_code_gen
                base_code = modal_code_gen("TT", EpsonJob)
                new_code = base_code
                counter = 1
                # Ensure it's 100% unique, just in case
                while EpsonJob.objects.filter(JobNo=new_code).exists():
                    new_code = f"{base_code}-{counter}"
                    counter += 1
                self.JobNo = new_code
            except Exception:
                self.JobNo = None # Fallback if modal_code_gen fails

        is_new = self.pk is None
        super(EpsonJob, self).save(*args, **kwargs)
        
        # Ultimate fallback: If modal_code_gen returned empty, use database ID
        if is_new and not self.JobNo:
            self.JobNo = f"TT-{self.pk:04d}"
            EpsonJob.objects.filter(pk=self.pk).update(JobNo=self.JobNo)

    def print_pdf(self):
        if self.id:
            return mark_safe(
                f'<div class="btn-div">'
                f'<a class="address_label_a" target="_blank" '
                f'href="/api/epson_job_print/{self.id}/">Print PDF</a>'
                f'</div>'
            )
        return mark_safe('------')

    def customer_name(self):
        return self.customer.Account_Name if self.customer else '-----'

    def voucher_code(self):
        return mark_safe(
            f"<div><a href='/app/epsonjob/{self.id}/change/'>{self.JobNo}</a></div>"
        )


class EpsonJobLayer(models.Model):
    epson_job = models.ForeignKey(EpsonJob, on_delete=models.CASCADE, related_name='layers')
    layer = models.ForeignKey(Layer, on_delete=models.SET_NULL, default=None, blank=True, null=True, verbose_name="Layer Name")
    text = models.CharField(max_length=255, default="", blank=True, null=True)
    date = models.DateField(default=timezone.now, blank=True, null=True)

    class Meta:
        verbose_name_plural = 'Epson Job Layers'
        ordering = ('id',)

    def __str__(self):
        if self.layer:
            return f"{self.epson_job.JobNo} - {self.layer.name}"
        return f"{self.epson_job.JobNo} - {self.text}"


class EpsonJobHistory(models.Model):
    epson_line_id = models.ForeignKey(EpsonJob, on_delete=models.CASCADE,
                                      related_name='history')
    working_descriptions = models.TextField(default="", max_length=5000,
                                            blank=True, null=True)
    attachment = models.FileField(upload_to="app/epson_attachment",
                                  max_length=1000, default=None,
                                  blank=True, null=True)

    vendor_sent_date = models.DateField(auto_now_add=False, blank=True, null=True,
                                        verbose_name="Vendor Sent Date")
    vendor_received_date = models.DateField(auto_now_add=False, blank=True, null=True,
                                            verbose_name="Vendor Received Date")
    customer_sent_date = models.DateField(auto_now_add=False, blank=True, null=True,
                                          verbose_name="Customer Sent Date")
    customer_received_date = models.DateField(auto_now_add=False, blank=True, null=True,
                                              verbose_name="Customer Received Date")

    date_of_line_history = models.DateField(default=timezone.now, blank=True, null=True)

    class Meta:
        verbose_name_plural = '35 Epson Job History'
        ordering = ('id',)

    def __str__(self):
        return f"{self.epson_line_id.JobNo} - {self.date_of_line_history}"

# ==================== Cylinder ==========================


# ============================================================
# CYLINDER MODULE  (Gravure Cylinder Order Sheet)
# ============================================================

CYLINDER_PATTERN_TYPE = (
    ('half_tone', 'Half Tone'),
    ('solid', 'Solid'),
)

CYLINDER_MAKING_METHOD = (
    ('new', 'New'),
    ('repeat', 'Repeat'),
    ('correcting', 'Correcting'),
)

CYLINDER_BRIEF = (
    ('hollow', 'Hollow'),
    ('new', 'New'),
    ('prepared', 'Prepared'),
)

CYLINDER_MARK_LINE = (
    ('standard', 'Standard'),
    ('special', 'Special'),
)

CYLINDER_PRINT_METHOD = (
    ('reverse', 'Reverse'),
    ('surface', 'Surface'),
)


class Cylinder(models.Model):
    # ---------- Auto ----------
    user = models.ForeignKey(User, on_delete=models.SET_NULL,
                             default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT,
                                default=None, blank=True, null=True,
                                verbose_name="Branch")
    cylinder_code = models.CharField(max_length=255, default="", unique=True,
                                     blank=True, null=True,
                                     verbose_name="Cylinder Code")

    # ---------- Top section ----------
    epson_job = models.ForeignKey(EpsonJob, on_delete=models.SET_NULL,
                                  default=None, blank=True, null=True,
                                  related_name='cylinders',
                                  verbose_name="Epson No")
    design_product = models.CharField(max_length=255, default="",
                                      blank=True, null=True,
                                      verbose_name="Design / Product")
    cylinder_no = models.CharField(max_length=255, default="",
                                   blank=True, null=True,
                                   verbose_name="Cylinder No")
    customer_name = models.CharField(max_length=255, default="",
                                     blank=True, null=True,
                                     verbose_name="Customer Name")

    pattern_type = models.CharField(max_length=50, choices=CYLINDER_PATTERN_TYPE,
                                    default="", blank=True, null=True,
                                    verbose_name="Pattern Type")
    making_method = models.CharField(max_length=50, choices=CYLINDER_MAKING_METHOD,
                                     default="", blank=True, null=True,
                                     verbose_name="Making Method")
    cylinder_brief = models.CharField(max_length=50, choices=CYLINDER_BRIEF,
                                      default="", blank=True, null=True,
                                      verbose_name="Cylinder Brief")
    customers_pip_inf = models.CharField(max_length=255, default="",
                                         blank=True, null=True,
                                         verbose_name="Customers Pipe Inf")

    # ---------- Layout ----------
    slitting_line_color = models.CharField(max_length=255, default="",
                                           blank=True, null=True,
                                           verbose_name="Slitting Line 2mm Color")

    pattern_width_1 = models.DecimalField(max_digits=10, decimal_places=2,
                                          default=0, blank=True, null=True)
    pattern_width_2 = models.DecimalField(max_digits=10, decimal_places=2,
                                          default=0, blank=True, null=True)
    pattern_width_add = models.DecimalField(max_digits=10, decimal_places=2,
                                            default=0, blank=True, null=True)
    pattern_width_total = models.DecimalField(max_digits=12, decimal_places=2,
                                              default=0, blank=True, null=True,
                                              verbose_name="Pattern Width Total (mm)")

    media_width = models.DecimalField(max_digits=10, decimal_places=2,
                                      default=0, blank=True, null=True,
                                      verbose_name="Media Width (mm)")
    engraving_width = models.DecimalField(max_digits=10, decimal_places=2,
                                          default=0, blank=True, null=True,
                                          verbose_name="Engraving Width (mm)")

    cir_1 = models.DecimalField(max_digits=10, decimal_places=2,
                                default=0, blank=True, null=True)
    cir_2 = models.DecimalField(max_digits=10, decimal_places=2,
                                default=0, blank=True, null=True)
    cir_total = models.DecimalField(max_digits=12, decimal_places=2,
                                    default=0, blank=True, null=True,
                                    verbose_name="Circumference Total (mm)")

    mark_line = models.CharField(max_length=50, choices=CYLINDER_MARK_LINE,
                                 default="", blank=True, null=True,
                                 verbose_name="Mark Line")

    # ---------- Print / size / qty ----------
    print_media = models.CharField(max_length=255, default="",
                                   blank=True, null=True,
                                   verbose_name="Print Media")
    cylinder_size_length = models.CharField(max_length=255, default="",
                                            blank=True, null=True,
                                            verbose_name="Cylinder Length")
    cylinder_size_cir = models.CharField(max_length=255, default="",
                                         blank=True, null=True,
                                         verbose_name="Cylinder Cir")
    quantity_color = models.CharField(max_length=50, default="",
                                      blank=True, null=True,
                                      verbose_name="Quantity Colors")
    quantity_pieces = models.CharField(max_length=50, default="",
                                       blank=True, null=True,
                                       verbose_name="Quantity Pieces")
    method_of_print = models.CharField(max_length=50,
                                       choices=CYLINDER_PRINT_METHOD,
                                       default="", blank=True, null=True,
                                       verbose_name="Method of Print")

    common_no = models.CharField(max_length=255, default="",
                                 blank=True, null=True,
                                 verbose_name="Common No")
    seamless = models.BooleanField(default=False, verbose_name="Seamless")
    increase_by_diameter = models.CharField(max_length=50, default="",
                                            blank=True, null=True,
                                            verbose_name="Increase by Diameter")

    # ---------- Casing cap ----------
    outer_diameter = models.CharField(max_length=255, default="",
                                      blank=True, null=True,
                                      verbose_name="Outer Diameter")
    inner_diameter = models.CharField(max_length=255, default="",
                                      blank=True, null=True,
                                      verbose_name="Inner Diameter")
    taper = models.CharField(max_length=255, default="", blank=True, null=True)
    flange = models.CharField(max_length=255, default="", blank=True, null=True)
    key_way = models.CharField(max_length=255, default="", blank=True, null=True,
                               verbose_name="Key Way")
    key_way_x = models.CharField(max_length=255, default="", blank=True, null=True,
                                 verbose_name="Key Way X")

    # ---------- Outer bleeding ----------
    outer_bleeding_l = models.CharField(max_length=255, default="",
                                        blank=True, null=True,
                                        verbose_name="Outer Bleeding L")
    outer_bleeding_r = models.CharField(max_length=255, default="",
                                        blank=True, null=True,
                                        verbose_name="Outer Bleeding R")

    # ---------- Eye mark ----------
    eye_mark_color = models.CharField(max_length=255, default="",
                                      blank=True, null=True,
                                      verbose_name="Eye Mark Color")
    eye_mark_size = models.CharField(max_length=255, default="",
                                     blank=True, null=True,
                                     verbose_name="Eye Mark Size")
    eye_mark_size_x = models.CharField(max_length=255, default="",
                                       blank=True, null=True,
                                       verbose_name="Eye Mark Size X")

    # ---------- Special requirement ----------
    special_requirement = models.TextField(default="", max_length=5000,
                                           blank=True, null=True,
                                           verbose_name="Special Requirement")

    # ---------- Sign date ----------
    sign_year = models.CharField(max_length=10, default="",
                                 blank=True, null=True)
    sign_month = models.CharField(max_length=10, default="",
                                  blank=True, null=True)
    sign_day = models.CharField(max_length=10, default="",
                                blank=True, null=True)

    # ---------- 10-column grid (color / quantity / common) ----------
    grid_data = models.JSONField(default=dict, blank=True, null=True,
                                 verbose_name="Print Grid Data")

    date = models.DateField(auto_now_add=False, default=timezone.now,
                            blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = '36 Cylinders'
        ordering = ('-date', '-id')

    def __str__(self):
        return self.cylinder_code or f"Cyl-{self.id}"

    def save(self, *args, **kwargs):
        if not self.cylinder_code:
            self.cylinder_code = modal_code_gen("CYL", Cylinder)

        if self.epson_job and self.epson_job.customer:
            if not self.customer_name:
                self.customer_name = self.epson_job.customer.Account_Name

        super(Cylinder, self).save(*args, **kwargs)

    # ---------- Admin helpers ----------
    def print_pdf(self):
        if self.id:
            return mark_safe(
                f'<div class="btn-div">'
                f'<a class="address_label_a" target="_blank" '
                f'href="/api/cylinder_print/{self.id}/">Print PDF</a>'
                f'</div>'
            )
        return mark_safe('------')

    def voucher_code(self):
        return mark_safe(
            f"<div><a href='/app/cylinder/{self.id}/change/'>{self.cylinder_code}</a></div>"
        )

    def grid_color_cells(self):
        """Returns list of 10 values for the 'color' row."""
        if not self.grid_data:
            return [''] * 10
        vals = self.grid_data.get('color', [])
        return (vals + [''] * 10)[:10]

    def grid_quantity_cells(self):
        if not self.grid_data:
            return [''] * 10
        vals = self.grid_data.get('quantity', [])
        return (vals + [''] * 10)[:10]

    def grid_common_cells(self):
        if not self.grid_data:
            return [''] * 10
        vals = self.grid_data.get('common', [])
        return (vals + [''] * 10)[:10]
        




# ============================================================
# PURCHASE REQUEST MODULE
# ============================================================

PURCHASE_REQUEST_TYPE = (
    ('Inventory Based', 'Inventory Based'),
    ('Manufacturing',     'Manufacturing Based'),
)

PURCHASE_TRANS_TYPE = (
    ('General',   'General'),
    ('Urgent',    'Urgent'),
    ('Emergency', 'Emergency'),
    ('Routine',   'Routine'),
)

PURCHASE_OPEN_TYPE = (
    ('Open Market', 'Open Market'),
    ('Contracted',  'Contracted'),
    ('Direct',      'Direct'),
    ('Tender',      'Tender'),
)

PURCHASE_REQUEST_STATUS = (
    ('Pending',   'Pending'),
    ('Approved',  'Approved'),
    ('Rejected',  'Rejected'),
    ('Completed', 'Completed'),
)


class PurchaseRequest(models.Model):
    # ---------- Auto ----------
    user    = models.ForeignKey(User, on_delete=models.SET_NULL,
                                default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT,
                                default=None, blank=True, null=True,
                                verbose_name="Branch")

    request_id = models.CharField(max_length=255, default="", unique=True,
                                  blank=True, null=True,
                                  verbose_name="Request #")

    # ---------- Header fields ----------
    department = models.ForeignKey(Department, on_delete=models.SET_NULL,
                                   default=None, blank=True, null=True)

    requested_supplier = models.ForeignKey(
        OpenAccount, on_delete=models.SET_NULL,
        default=None, blank=True, null=True,
        related_name='purchase_requests',
        verbose_name="Requested Supplier"
    )

    reference          = models.CharField(max_length=255, default="",
                                          blank=True, null=True)
    basis_of_purchase  = models.CharField(max_length=500, default="",
                                          blank=True, null=True)
    remarks            = models.TextField(max_length=5000, default="",
                                          blank=True, null=True)

    req_type = models.CharField(max_length=50, choices=PURCHASE_REQUEST_TYPE,
                                default='Inventory Based',
                                blank=True, null=True,     
                                verbose_name="Type")
    trans_type = models.CharField(max_length=50, choices=PURCHASE_TRANS_TYPE,
                                  default='General',
                                  blank=True, null=True,    
                                  verbose_name="Trans. Type")
    purchase_type = models.CharField(max_length=50, choices=PURCHASE_OPEN_TYPE,
                                     default='Open Market',
                                     blank=True, null=True, 
                                     verbose_name="Purchase Type")

    date = models.DateField(auto_now_add=False, default=timezone.now)

    mir  = models.CharField(max_length=255, default="", blank=True, null=True,
                            verbose_name="MIR #")


    status = models.CharField(max_length=50, choices=PURCHASE_REQUEST_STATUS,
                              default='Pending',
                              blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = '37 Purchase Requests'
        ordering = ('-date', '-id')

    def __str__(self):
        return self.request_id or f"PR-{self.id}"

    def save(self, *args, **kwargs):
        if not self.request_id:
            base_code = modal_code_gen("PR", PurchaseRequest)
            new_code = base_code
            counter = 1
            
            # Check karein ke generated code DB me pehle se to nahi hai
            while PurchaseRequest.objects.filter(request_id=new_code).exists():
                new_code = f"{base_code}-{counter}"
                counter += 1
                
            self.request_id = new_code
            
        super(PurchaseRequest, self).save(*args, **kwargs)

    # ---------- Admin helpers ----------
    def print_pdf(self):
        if self.id:
            return mark_safe(
                f'<div class="btn-div">'
                f'<a class="address_label_a" target="_blank" '
                f'href="/api/purchase_request_print/{self.id}/">Print PDF</a>'
                f'</div>'
            )
        return mark_safe('------')

    def voucher_code(self):
        return mark_safe(
            f"<div><a href='/app/purchaserequest/{self.id}/change/'>{self.request_id}</a></div>"
        )

    def Total_Items(self):
        return self.items.count() if hasattr(self, 'items') else 0

    def Total_Qty(self):
        agg = PurchaseRequestItem.objects.filter(request=self).aggregate(
            total=Sum('qty')
        )
        return agg['total'] or 0

    def BALANCE(self):
        get_item = PurchaseRequestItem.objects.filter(request=self)
    
        total_bal = 0
        for i in get_item:
            total_bal += round(i.balance_qty()['qty1'], 3)

        return mark_safe(f"<div class='remain_qty'>Remain Qty : {total_bal}</div>")

    @property
    def balance_qty_total(self):
        total = Decimal('0.000')

        for item in self.items.all():
            balance = item.balance_qty()
            total += balance['qty1'] + balance['qty2']

        return total

    @property
    def used_qty_total(self):
        total = Decimal('0.000')

        for item in self.items.all():
            po_qty = PurchaseOrderItem.objects.filter(
                order__purchase_request=self,
                product=item.product
            ).aggregate(
                total=Coalesce(Sum('qty'), Value(0))
            )['total']

            total += po_qty or Decimal('0.000')

        return total

    


class PurchaseRequestItem(models.Model):
    user    = models.ForeignKey(User, on_delete=models.SET_NULL,
                                default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT,
                                default=None, blank=True, null=True,
                                verbose_name="Branch")

    request = models.ForeignKey(PurchaseRequest, on_delete=models.CASCADE,
                                related_name='items')

    product      = models.ForeignKey(ProductMaster, on_delete=models.CASCADE)
    product_code = models.CharField(max_length=255, default="",
                                    blank=True, null=True)

    qty  = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    uom = models.ForeignKey(Units, on_delete=models.SET_NULL,
                             default=None, blank=True, null=True,
                             related_name='PR_UOM_1')


    qty2 = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    uom2 = models.ForeignKey(Units, on_delete=models.SET_NULL,
                             default=None, blank=True, null=True,
                             related_name='PR_UOM_2')

    product_description = models.CharField(max_length=500, default="",
                                           blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = '38 Purchase Request Items'
        ordering = ('id',)


    def balance_qty(self):
        get_pr_po_all_sum_qty =  PurchaseOrderItem.objects.filter(order__purchase_request=self.request , product=self.product).aggregate(
            total_qty1=Coalesce(Sum("qty"), Value(0)),
            total_qty2=Coalesce(Sum("qty2"), Value(0)),
        )
    
        bal_qty1 = self.qty - get_pr_po_all_sum_qty['total_qty1'] 
        bal_qty2 = self.qty2 - get_pr_po_all_sum_qty['total_qty2'] 

        return {'qty1':bal_qty1 , 'qty2':bal_qty2}


    


    def __str__(self):
        return f"{self.request.request_id} - {self.product.item_name}"        





# ============================================================
# PURCHASE ORDER MODULE
# ============================================================

PURCHASE_ORDER_TYPE = (
    ('Inventory Based', 'Inventory Based'),
    ('Manufacturing Based',     'Manufacturing Based'),
)

PURCHASE_ORDER_STATUS = (
    ('Draft',     'Draft'),
    ('Approved',  'Approved'),
    ('Closed',    'Closed'),
    ('Cancelled', 'Cancelled'),
)

class PurchaseOrder(models.Model):
    # ---------- Auto ----------
    user    = models.ForeignKey(User, on_delete=models.SET_NULL,
                                default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT,
                                default=None, blank=True, null=True,
                                verbose_name="Branch")

    po_no = models.CharField(max_length=255, default="", unique=True,
                             blank=True, null=True,
                             verbose_name="Purchase Order #")

    status = models.CharField(max_length=50, choices=PURCHASE_ORDER_STATUS,
                              default='Approved',
                              blank=True, null=True)

    # ---------- Header fields ----------
    party_account = models.ForeignKey(
        OpenAccount, on_delete=models.SET_NULL,
        default=None, blank=True, null=True,
        related_name='purchase_orders',
        verbose_name="Party Account"
    )
    party_ref = models.CharField(max_length=255, default="",
                                 blank=True, null=True,
                                 verbose_name="Party Ref")

    date = models.DateField(auto_now_add=False, default=timezone.now,
                            blank=True, null=True)

    comments = models.TextField(max_length=5000, default="",
                                blank=True, null=True)

    purchase_request = models.ForeignKey(
        PurchaseRequest, on_delete=models.SET_NULL,
        default=None, blank=True, null=True,
        related_name='purchase_orders',
        verbose_name="Purchase Request"
    )

    order_type = models.CharField(max_length=50, choices=PURCHASE_ORDER_TYPE,
                                  default='Inventory Based',
                                  blank=True, null=True,
                                  verbose_name="Type")

    address = models.CharField(max_length=500,blank=True,null=True,verbose_name="Address",help_text="Delivery / receiving address for this challan")

    close_date = models.DateField(auto_now_add=False, blank=True, null=True,
                                  verbose_name="Close Date")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = '39 Purchase Orders'


    def __str__(self):
        return self.po_no or f"PO-{self.id}"

    def save(self, *args, **kwargs):
        if not self.po_no:
            self.po_no = modal_code_gen("PO", PurchaseOrder)
        super(PurchaseOrder, self).save(*args, **kwargs)

    # ---------- Admin helpers ----------
    def print_pdf(self):
        if self.id:
            return mark_safe(
                f'<div class="btn-div">'
                f'<a class="address_label_a" target="_blank" '
                f'href="/api/purchase_order_print/{self.id}/">Print PDF</a>'
                f'</div>'
            )
        return mark_safe('------')

    def voucher_code(self):
        return mark_safe(
            f"<div><a href='/app/purchaseorder/{self.id}/change/'>{self.po_no}</a></div>"
        )

    def Total_Items(self):
        return self.items.count() if hasattr(self, 'items') else 0

    def Total_Qty(self):
        return self.items.aggregate(
            total=Coalesce(Sum('qty'), Value(0))
        )['total'] or 0

    def Total_Gross(self):
        return sum((it.gross_amount or 0) for it in self.items.all())

    def Total_Discount(self):
        return sum((it.discount_amount or 0) for it in self.items.all())

    def Total_Tax(self):
        return sum((it.sales_tax_amount or 0) for it in self.items.all())

    def Total_Net(self):
        return sum((it.net_amount or 0) for it in self.items.all())

    def is_challan_closed(self):
        """
        Returns True if the total qty in external challans 
        is >= 95% of the total purchase order qty.
        """
        # Sum of all PO item quantities
        po_total_qty = self.items.aggregate(total=Sum('qty'))['total'] or 0
        
        if po_total_qty <= 0:
            return False

        # Sum of all challan item quantities linked to this PO
        challan_total_qty = ExternalChallanItem.objects.filter(
            purchase_order=self
        ).aggregate(total=Sum('qty'))['total'] or 0

        # 95% threshold
        threshold = po_total_qty * Decimal('0.95')
        
        return challan_total_qty >= threshold

    def challan_status(self):
        """For admin display"""
        if self.is_challan_closed():
            return "Closed"
        
        po_total_qty = self.items.aggregate(total=Sum('qty'))['total'] or 0
        challan_total_qty = ExternalChallanItem.objects.filter(
            purchase_order=self
        ).aggregate(total=Sum('qty'))['total'] or 0

        if challan_total_qty > 0:
            return "Partial"
        return "Open"


class PurchaseOrderItem(models.Model):
    user    = models.ForeignKey(User, on_delete=models.SET_NULL,
                                default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT,
                                default=None, blank=True, null=True,
                                verbose_name="Branch")

    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE,
                              related_name='items')

    request_no  = models.CharField(max_length=255, default="",
                                   blank=True, null=True,
                                   verbose_name="Req. No")

    product      = models.ForeignKey(ProductMaster, on_delete=models.CASCADE)
    product_code = models.CharField(max_length=255, default="",
                                    blank=True, null=True)
    product_name = models.CharField(max_length=255, default="",
                                    blank=True, null=True)

    product_description = models.CharField(max_length=500, default="",
                                           blank=True, null=True)

    qty  = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    uom = models.ForeignKey(Units, on_delete=models.SET_NULL,
                             default=None, blank=True, null=True,
                             related_name='PO_UOM_1')

    qty2 = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    uom2 = models.ForeignKey(Units, on_delete=models.SET_NULL,
                             default=None, blank=True, null=True,
                             related_name='PO_UOM_2')

    rate = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)

    # ---------- Financials ----------
    gross_amount          = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    discount_percentage   = models.DecimalField(max_digits=5, decimal_places=2, default=0.00,
                                                verbose_name="Discount %")
    discount_amount       = models.DecimalField(max_digits=18, decimal_places=2, default=0.00,
                                                verbose_name="Discount Amount")
    sales_tax_percentage  = models.DecimalField(max_digits=5, decimal_places=2, default=18.00,
                                                verbose_name="Sales Tax %")
    sales_tax_amount      = models.DecimalField(max_digits=18, decimal_places=2, default=0.00,
                                                verbose_name="Sales Tax Amount")
    net_amount            = models.DecimalField(max_digits=18, decimal_places=2, default=0.00,
                                                verbose_name="Net Amount")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = '40 Purchase Order Items'
        ordering = ('id',)

    def __str__(self):
        return f"{self.order.po_no} - {self.product.item_name if self.product else ''}"

    def save(self, *args, **kwargs):
        # Auto-calc line items
        self.gross_amount = float(self.qty or 0) * float(self.rate or 0)
        self.discount_amount = self.gross_amount * (float(self.discount_percentage or 0) / 100)
        taxable = self.gross_amount - self.discount_amount
        self.sales_tax_amount = taxable * (float(self.sales_tax_percentage or 0) / 100)
        self.net_amount = taxable + self.sales_tax_amount

        super(PurchaseOrderItem, self).save(*args, **kwargs)




# ============================================================
# EXTERNAL CHALLAN MODULE
# ============================================================

CHALLAN_TYPE_1 = (
    ('Inventory Based', 'Inventory Based'),
    ('Manufacturing Based', 'Manufacturing Based'),
)

CHALLAN_TYPE_2 = (
    ('Local', 'Local'),
    ('Import', 'Import'),
)

class ExternalChallan(models.Model):
    # ---------- Auto ----------
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True, verbose_name="Branch")

    
    
    challan_id = models.CharField(max_length=255, default="", unique=True, blank=True, null=True, verbose_name="Challan #")
    date = models.DateField(auto_now_add=False, default=timezone.now, blank=True, null=True)


    # ---------- Header fields ----------
    party_account = models.ForeignKey(
        OpenAccount, on_delete=models.SET_NULL,
        default=None, blank=True, null=True,
        related_name='external_challans',
        verbose_name="Party Account"
    )



    reference = models.CharField(max_length=255, default="", blank=True, null=True)
    comments = models.TextField(max_length=5000, default="", blank=True, null=True)
    
    type1 = models.CharField(max_length=50, choices=CHALLAN_TYPE_1, default='Inventory Based', blank=True, null=True, verbose_name="Type (Inventory/Store)")
    type2 = models.CharField(max_length=50, choices=CHALLAN_TYPE_2, default='Local', blank=True, null=True, verbose_name="Type (Local/Import)")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = '41 External Challans'
    

    def __str__(self):
        return self.challan_id or f"CH-{self.id}"

    def save(self, *args, **kwargs):
        if not self.challan_id:
            self.challan_id = modal_code_gen("CH", ExternalChallan)
        super(ExternalChallan, self).save(*args, **kwargs)

    def print_pdf(self):
        if self.id:
            return mark_safe(
                f'<div class="btn-div">'
                f'<a class="address_label_a" target="_blank" '
                f'href="/api/external_challan_print/{self.id}/">Print PDF</a>'
                f'</div>'
            )
        return mark_safe('------')

    def voucher_code(self):
        return mark_safe(
            f"<div><a href='/app/externalchallan/{self.id}/change/'>{self.challan_id}</a></div>"
        )


class ExternalChallanItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True, verbose_name="Branch")
    
    challan = models.ForeignKey(ExternalChallan, on_delete=models.CASCADE, related_name='items')
    store = models.ForeignKey(CompanyUnits, on_delete=models.SET_NULL, default=None, blank=True, null=True, verbose_name="Store")
    
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.SET_NULL, default=None, blank=True, null=True, verbose_name="Order #")
    gatepass_no = models.CharField(max_length=255, default="", blank=True, null=True, verbose_name="Gatepass #")

    product = models.ForeignKey(ProductMaster, on_delete=models.CASCADE)
    product_code = models.CharField(max_length=255, default="", blank=True, null=True)
    product_name = models.CharField(max_length=255, default="", blank=True, null=True)
    product_description = models.CharField(max_length=500, default="", blank=True, null=True)

    qty = models.DecimalField(max_digits=18, decimal_places=3, default=0.00, verbose_name="Quantity")
    uom = models.ForeignKey(Units, on_delete=models.SET_NULL, default=None, blank=True, null=True, related_name='Challan_UOM_1')
    
    qty2 = models.DecimalField(max_digits=18, decimal_places=3, default=0.00, verbose_name="Quantity-2")
    uom2 = models.ForeignKey(Units, on_delete=models.SET_NULL, default=None, blank=True, null=True, related_name='Challan_UOM_2')

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = '42 External Challan Items'
        ordering = ('id',)

    def __str__(self):
        return f"{self.challan.challan_id} - {self.product.item_name if self.product else ''}"

        


# ============================================================
# SALE ORDER MODULE
# ============================================================

SALE_ORDER_TYPE = (
    ('Inventory Based', 'Inventory Based'),
    ('Manufacturing Based',     'Manufacturing Based'),
)

SALE_ORDER_STATUS = (
    ('Draft',     'Draft'),
    ('Approved',  'Approved'),
    ('Closed',    'Closed'),
    ('Cancelled', 'Cancelled'),
)


class SaleOrder(models.Model):
    # ---------- Auto ----------
    user    = models.ForeignKey(User, on_delete=models.SET_NULL,
                                default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT,
                                default=None, blank=True, null=True,
                                verbose_name="Branch")

    so_no = models.CharField(max_length=255, default="", unique=True,
                             blank=True, null=True,
                             verbose_name="Sale Order #")

    status = models.CharField(max_length=50, choices=SALE_ORDER_STATUS,
                              default='Approved',
                              blank=True, null=True)

    # ---------- Header fields ----------
    customer = models.ForeignKey(
        OpenAccount, on_delete=models.SET_NULL,
        default=None, blank=True, null=True,
        related_name='sale_orders',
        verbose_name="Customer"
    )
    customer_ref = models.CharField(max_length=255, default="",
                                    blank=True, null=True,
                                    verbose_name="Customer Ref")

    date = models.DateField(auto_now_add=False, default=timezone.now,
                            blank=True, null=True)

    delivery_date = models.DateField(auto_now_add=False, blank=True, null=True,
                                     verbose_name="Expected Delivery Date")

    comments = models.TextField(max_length=5000, default="",
                                blank=True, null=True)

    order_type = models.CharField(max_length=50, choices=SALE_ORDER_TYPE,
                                  default='Inventory Based',
                                  blank=True, null=True,
                                  verbose_name="Type")

    close_date = models.DateField(auto_now_add=False, blank=True, null=True,
                                  verbose_name="Close Date")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = '43 Sale Orders'
        ordering = ('-date', '-id')

    def __str__(self):
        return self.so_no or f"SO-{self.id}"

    def save(self, *args, **kwargs):
        if not self.so_no:
            base_code = modal_code_gen("SO", SaleOrder)
            new_code = base_code
            counter = 1
            while SaleOrder.objects.filter(so_no=new_code).exists():
                new_code = f"{base_code}-{counter}"
                counter += 1
            self.so_no = new_code
        super(SaleOrder, self).save(*args, **kwargs)

    # ---------- Admin helpers ----------
    def print_pdf(self):
        if self.id:
            return mark_safe(
                f'<div class="btn-div">'
                f'<a class="address_label_a" target="_blank" '
                f'href="/api/sale_order_print/{self.id}/">Print PDF</a>'
                f'</div>'
            )
        return mark_safe('------')

    def voucher_code(self):
        return mark_safe(
            f"<div><a href='/app/saleorder/{self.id}/change/'>{self.so_no}</a></div>"
        )

    def Total_Items(self):
        return self.items.count() if hasattr(self, 'items') else 0

    def Total_Gross(self):
        return sum((it.gross_amount or 0) for it in self.items.all())

    def Total_Discount(self):
        return sum((it.discount_amount or 0) for it in self.items.all())

    def Total_Tax(self):
        return sum((it.sales_tax_amount or 0) for it in self.items.all())

    def Total_Net(self):
        return sum((it.net_amount or 0) for it in self.items.all())


class SaleOrderItem(models.Model):
    user    = models.ForeignKey(User, on_delete=models.SET_NULL,
                                default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT,
                                default=None, blank=True, null=True,
                                verbose_name="Branch")

    order = models.ForeignKey(SaleOrder, on_delete=models.CASCADE,
                              related_name='items')

    product      = models.ForeignKey(ProductMaster, on_delete=models.CASCADE)
    product_code = models.CharField(max_length=255, default="",
                                    blank=True, null=True)
    product_name = models.CharField(max_length=255, default="",
                                    blank=True, null=True)

    product_description = models.CharField(max_length=500, default="",
                                           blank=True, null=True)

    qty  = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    uom = models.ForeignKey(Units, on_delete=models.SET_NULL,
                             default=None, blank=True, null=True,
                             related_name='SO_UOM_1')

    qty2 = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    uom2 = models.ForeignKey(Units, on_delete=models.SET_NULL,
                             default=None, blank=True, null=True,
                             related_name='SO_UOM_2')

    rate = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)

    # ---------- Financials ----------
    gross_amount          = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    discount_percentage   = models.DecimalField(max_digits=5, decimal_places=2, default=0.00,
                                                verbose_name="Discount %")
    discount_amount       = models.DecimalField(max_digits=18, decimal_places=2, default=0.00,
                                                verbose_name="Discount Amount")
    sales_tax_percentage  = models.DecimalField(max_digits=5, decimal_places=2, default=18.00,
                                                verbose_name="Sales Tax %")
    sales_tax_amount      = models.DecimalField(max_digits=18, decimal_places=2, default=0.00,
                                                verbose_name="Sales Tax Amount")
    net_amount            = models.DecimalField(max_digits=18, decimal_places=2, default=0.00,
                                                verbose_name="Net Amount")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = '44 Sale Order Items'
        ordering = ('id',)

    def __str__(self):
        return f"{self.order.so_no} - {self.product.item_name if self.product else ''}"

    def save(self, *args, **kwargs):
        # Auto-calc line items (same logic as PurchaseOrderItem)
        self.gross_amount = float(self.qty or 0) * float(self.rate or 0)
        self.discount_amount = self.gross_amount * (float(self.discount_percentage or 0) / 100)
        taxable = self.gross_amount - self.discount_amount
        self.sales_tax_amount = taxable * (float(self.sales_tax_percentage or 0) / 100)
        self.net_amount = taxable + self.sales_tax_amount

        super(SaleOrderItem, self).save(*args, **kwargs)




# ============================================================
# SALE CHALLAN MODULE (against Sale Order)
# ============================================================

SALE_CHALLAN_TYPE_1 = (
    ('Inventory Based', 'Inventory Based'),
    ('Manufacturing Based', 'Manufacturing Based'),
)

SALE_CHALLAN_TYPE_2 = (
    ('Local', 'Local'),
    ('Export', 'Export'),
)


class SaleChallan(models.Model):
    # ---------- Auto ----------
    user    = models.ForeignKey(User, on_delete=models.SET_NULL,
                                default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT,
                                default=None, blank=True, null=True,
                                verbose_name="Branch")

    challan_id = models.CharField(max_length=255, default="", unique=True,
                                  blank=True, null=True,
                                  verbose_name="Challan #")
    date = models.DateField(auto_now_add=False, default=timezone.now,
                            blank=True, null=True)

    # ---------- Header ----------
    customer = models.ForeignKey(
        OpenAccount, on_delete=models.SET_NULL,
        default=None, blank=True, null=True,
        related_name='sale_challans',
        verbose_name="Customer"
    )

    sale_order = models.ForeignKey(
        SaleOrder, on_delete=models.SET_NULL,
        default=None, blank=True, null=True,
        related_name='sale_challans',
        verbose_name="Sale Order"
    )

    store = models.ForeignKey(CompanyUnits, on_delete=models.SET_NULL,
                              default=None, blank=True, null=True,
                              verbose_name="Dispatch Store")

    reference = models.CharField(max_length=255, default="",
                                 blank=True, null=True)
    comments  = models.TextField(max_length=5000, default="",
                                 blank=True, null=True)

    type1 = models.CharField(max_length=50, choices=SALE_CHALLAN_TYPE_1,
                             default='Inventory Based',
                             blank=True, null=True,
                             verbose_name="Type (Inventory/Store)")
    type2 = models.CharField(max_length=50, choices=SALE_CHALLAN_TYPE_2,
                             default='Local',
                             blank=True, null=True,
                             verbose_name="Type (Local/Export)")

    # ---------- Amount totals (calculated in save_items) ----------
    gross_total    = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    discount_total = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    tax_total      = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    net_total      = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = '45 Sale Challans'
        ordering = ('-date', '-id')

    def __str__(self):
        return self.challan_id or f"SC-{self.id}"

    def save(self, *args, **kwargs):
        if not self.challan_id:
            base_code = modal_code_gen("SC", SaleChallan)
            new_code = base_code
            counter = 1
            while SaleChallan.objects.filter(challan_id=new_code).exists():
                new_code = f"{base_code}-{counter}"
                counter += 1
            self.challan_id = new_code
        super(SaleChallan, self).save(*args, **kwargs)

    def recalc_totals(self):
        """Recompute gross/discount/tax/net totals from items."""
        from decimal import Decimal
        items = self.items.all()
        self.gross_total    = sum((i.gross_amount for i in items), Decimal('0'))
        self.discount_total = sum((i.discount_amount for i in items), Decimal('0'))
        self.tax_total      = sum((i.sales_tax_amount for i in items), Decimal('0'))
        self.net_total      = sum((i.net_amount for i in items), Decimal('0'))
        SaleChallan.objects.filter(pk=self.pk).update(
            gross_total=self.gross_total,
            discount_total=self.discount_total,
            tax_total=self.tax_total,
            net_total=self.net_total,
        )

    # ---------- Admin helpers ----------
    def print_pdf(self):
        if self.id:
            return mark_safe(
                f'<div class="btn-div">'
                f'<a class="address_label_a" target="_blank" '
                f'href="/api/sale_challan_print/{self.id}/">Print PDF</a>'
                f'</div>'
            )
        return mark_safe('------')

    def voucher_code(self):
        return mark_safe(
            f"<div><a href='/app/salechallan/{self.id}/change/'>{self.challan_id}</a></div>"
        )


class SaleChallanItem(models.Model):
    user    = models.ForeignKey(User, on_delete=models.SET_NULL,
                                default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT,
                                default=None, blank=True, null=True,
                                verbose_name="Branch")

    challan = models.ForeignKey(SaleChallan, on_delete=models.CASCADE,
                                related_name='items')

    sale_order_item = models.ForeignKey(
        SaleOrderItem, on_delete=models.SET_NULL,
        default=None, blank=True, null=True,
        related_name='challan_items',
        verbose_name="SO Item"
    )

    product      = models.ForeignKey(ProductMaster, on_delete=models.CASCADE)
    product_code = models.CharField(max_length=255, default="",
                                    blank=True, null=True)
    product_name = models.CharField(max_length=255, default="",
                                    blank=True, null=True)
    product_description = models.CharField(max_length=500, default="",
                                           blank=True, null=True)

    qty  = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    uom  = models.ForeignKey(Units, on_delete=models.SET_NULL,
                              default=None, blank=True, null=True,
                              related_name='SC_UOM_1')

    qty2 = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    uom2 = models.ForeignKey(Units, on_delete=models.SET_NULL,
                              default=None, blank=True, null=True,
                              related_name='SC_UOM_2')

    rate = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)

    # ---------- Financials ----------
    gross_amount         = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    discount_percentage  = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    discount_amount      = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    sales_tax_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    sales_tax_amount     = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    net_amount           = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = '46 Sale Challan Items'
        ordering = ('id',)

    def __str__(self):
        return f"{self.challan.challan_id} - {self.product.item_name if self.product else ''}"

    # ---------- Calculations ----------
    def save(self, *args, **kwargs):
        self.gross_amount = float(self.qty or 0) * float(self.rate or 0)
        self.discount_amount = self.gross_amount * (float(self.discount_percentage or 0) / 100)
        taxable = self.gross_amount - self.discount_amount
        self.sales_tax_amount = taxable * (float(self.sales_tax_percentage or 0) / 100)
        self.net_amount = taxable + self.sales_tax_amount

        super(SaleChallanItem, self).save(*args, **kwargs)

        # 🔻 Stock update — SALE OUT entry
        self.sync_stockladger_entry()

        # 🔻 Update parent totals
        try:
            self.challan.recalc_totals()
        except Exception:
            pass

    def sync_stockladger_entry(self):
        """Sale Challan item → stock OUT from dispatch store."""
        challan_item_ct = ContentType.objects.get_for_model(SaleChallanItem)
        StockLadger.objects.update_or_create(
            voucher_type=challan_item_ct,
            voucher_id=self.id,
            defaults={
                'user': self.user,
                'branche': self.branche,
                'Store': self.challan.store,
                'department': None,
                'item': self.product,
                'voucher_type': challan_item_ct,
                'voucher_id': self.id,
                'description': f"Sale Challan {self.challan.challan_id}",
                'Stock_In': 0,
                'Stock_Out': self.qty,
                'date': self.challan.date,
            }
        )


# ==================== Ahmed Code end ====================








YES_OR_NO = (
    ('YES' , "YES"),
    ('NO' , 'NO')
)


PURCHASE_INVOICE_TPYE = (
    ('PURCHASE' , "PURCHASE"),
    ('PURCHASE RETURN' , 'PURCHASE RETURN'),
)

INVOICE_TAX_TYPE = (
    ('Item Wise Tax' , "Item Wise Tax"),
    ('Party Wise Tax' , 'Party Wise Tax'),
    ('Manually Enter Tax' , 'Manually Enter Tax'),
    
)


class PurchaseInvoice(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    Transaction_No =  models.CharField(max_length=255 , default="" , null=True , blank=True)
    Voucher_Number = models.CharField(max_length=255 , default="" , null=True , blank=True)
    Purchase_Ac = models.ForeignKey(OpenAccount, on_delete=models.CASCADE , default=None , related_name="Purchase_Ac")
    Party = models.ForeignKey(OpenAccount, on_delete=models.CASCADE , default=None )
    Purchase_Tax_Ac = models.ForeignKey(OpenAccount, on_delete=models.CASCADE , default=None , related_name="Purchase_Tax_Ac" , blank=True , null=True)
    Purchase_further_Tax_Ac = models.ForeignKey(OpenAccount, on_delete=models.CASCADE , default=None , related_name="Purchase_further_Tax_Ac" , blank=True , null=True)
    Purchase_Advance_Tax_Ac = models.ForeignKey(OpenAccount, on_delete=models.CASCADE , default=None , related_name="Purchase_Advance_Tax_Ac" , blank=True , null=True)
    Sale_Tax_type = models.CharField(max_length=255 , choices=INVOICE_TAX_TYPE ,  default="Item Wise Tax" , blank=True , null=True)
    invoice_date = models.DateField(auto_now_add=False)
    invoice_due_date = models.DateField(auto_now_add=False)
    GST = models.CharField(choices=YES_OR_NO , max_length=255 , default="NO")
    Credit_days = models.PositiveIntegerField(default=0)
    Terms = models.PositiveIntegerField(default=0)
    Invoice_Type =  models.CharField(max_length=255 , choices=PURCHASE_INVOICE_TPYE)

    is_stock = models.CharField(choices=YES_OR_NO , max_length=255 , default="Yes")

    # ahmed code start
    external_challan = models.ForeignKey(ExternalChallan, on_delete=models.SET_NULL, default=None, blank=True, null=True, related_name='purchase_invoices', verbose_name="Purchase Receiving")
    # ahmed code end

    Gross_Amount_Total = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Discount_Amount_Total = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Sale_Tax_Amount_Total = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)

    Advance_Tax_236_percentage = models.DecimalField(max_digits=18, decimal_places=1 , default=0.0)

    Net_Total = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)

    Attachment = models.ImageField( upload_to="app/attachmnt", max_length=1000 , default=None , blank=True , null=True)
    Comments = models.TextField(default="" , max_length=5000 , blank=True , null=True)
    date = models.DateTimeField(auto_now_add=True)
  

    def __str__(self):
        if self.Voucher_Number:
            return self.Voucher_Number
        else:
            return "---------"

    def voucher_code(self):
        return mark_safe(f"<div><a href='/app/purchaseinvoice/{self.id}/change/'>{self.Voucher_Number}</a></div>")
    

    def invoicecommondetails(self):
        if self.Comments:
            comm = self.Comments
        else:
            comm = "N/A"
        return {
            'invoice_no':self.Voucher_Number,
            'invoice_amount':self.Total_Get()['invoice_Net_Total'],
            'date':self.invoice_date,
            'due_date':self.invoice_due_date,
            'invoice_type':self.Invoice_Type,
            'url':'purchaseinvoice',
            'invoice_details':f"Descriptions: {comm}"

            
        }



    def INVOICE_PRINT(self):
        if self.id:
            return mark_safe(f'<div class="invoice_view_btn"><a target="_blank" href="/api/print-invoice/{self.id}/purchaseinvoice/pdf"> <i class="fa fa-file-pdf" aria-hidden="true"></i> View Invoice </a></div>')
        else:
            return mark_safe('------')
        
    
    def INVOICE_TYPE(self):
        stock_badge = ''
        if self.is_stock == "No":
            stock_badge = ' <small style="color:#c0392b;">(No Stock)</small>'
        
        if self.Invoice_Type == 'PURCHASE':
            return mark_safe(f'<div style="padding: 7px;" class="Product_stock_andicate _product_stock_down">Purchase <i style="margin-left:4px;" class="fa fa-arrow-down" aria-hidden="true"></i>{stock_badge}</div>')
        else:
            return mark_safe(f'<div style="padding: 7px;" class="Product_stock_andicate _product_stock_up"> Purchase Return <i style="margin-left:4px;" class="fa fa-arrow-up" aria-hidden="true"></i>{stock_badge}</div>')    

    def INVOICE_Status(self):
        return mark_safe(f'<div style="padding: 7px;" class="Product_stock_andicate _product_stock_down">Unpaid <i style="margin-left:4px;" class="fa fa-arrow-down" aria-hidden="true"></i> </div>')




    def Total_Get(self):
        get_all_parcel = PurchaseInvoiceItem.objects.filter(inovice=self)

        invoice_Gross_total = 0
        invoice_Discount_Amount_Total = 0
        invoice_Excl_total = 0
        invoice_Sale_Tax_Amount_Total = 0
        invoice_further_Tax_Amount_Total = 0
        invoice_Net_Total = 0

        for i in get_all_parcel:
            invoice_Gross_total += i.Total_Gross_Amount_num()
            invoice_Discount_Amount_Total += i.Total_Discount_Amount_num()
            invoice_Excl_total += i.Total_Val_Excl_Sale_Tax_num()
            invoice_Sale_Tax_Amount_Total += i.Total_Sale_tax_Amount_num()
            invoice_further_Tax_Amount_Total += i.Total_further_tax_Amount_num()
            invoice_Net_Total += i.Total_Net_total_num()

        
        invoice_sub_total = invoice_Net_Total

        sum_with_236_tax_amount = (
            Decimal(invoice_Net_Total) *
            Decimal(self.Advance_Tax_236_percentage) /
            Decimal('100')
        ).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

        invoice_Net_Total += sum_with_236_tax_amount

            
        return {
            'invoice_Gross_total':numberformet(invoice_Gross_total),
            "invoice_Gross_total_num":invoice_Gross_total,
            'invoice_Discount_Amount_Total':numberformet(invoice_Discount_Amount_Total),
            "invoice_Discount_Amount_Total_num":invoice_Discount_Amount_Total,
            "invoice_Excl_total":numberformet(invoice_Excl_total),
            "invoice_Excl_total_num":invoice_Excl_total,
            'invoice_Sale_Tax_Amount_Total':numberformet(invoice_Sale_Tax_Amount_Total),
            "invoice_Sale_Tax_Amount_Total_num":invoice_Sale_Tax_Amount_Total,
            'invoice_further_Tax_Amount_Total':numberformet(invoice_further_Tax_Amount_Total),
            "invoice_further_Tax_Amount_Total_num":invoice_further_Tax_Amount_Total,
            "invoice_sub_total": numberformet(invoice_sub_total),
            "invoice_sub_total_num":invoice_sub_total,
            'sum_with_236_tax_amount':numberformet(sum_with_236_tax_amount),
            'sum_with_236_tax_amount_num':sum_with_236_tax_amount,
            'invoice_Net_Total':numberformet(invoice_Net_Total),
            "invoice_Net_Total_num":invoice_Net_Total,

            } 
    

    def Invoice_Amount(self):
        return numberformet(self.Total_Get()['invoice_Net_Total_num'])

    def Pay_Amount_num(self):
        get_all_adjust_invoice = AdjustmentDetail.objects.filter(purchase_invoice=self).aggregate(Total_Pay=Sum("adjust_amount"))
        if get_all_adjust_invoice['Total_Pay']:
            get_all_adjust_invoice = get_all_adjust_invoice['Total_Pay']
        else:
            get_all_adjust_invoice = 0
        return get_all_adjust_invoice

    def Pay_Amount(self):
        pay = self.Pay_Amount_num()
        return numberformet(pay)


    def Balance_num(self):
        inv_amount = self.Total_Get()['invoice_Net_Total_num']
        pay_amount = self.Pay_Amount_num()
        bal = inv_amount - pay_amount
        return round(bal , 2) 


    def Balance(self):
        final_bal = self.Balance_num()
        return numberformet (final_bal)
    

    def save(self, *args, **kwargs):
        super(PurchaseInvoice, self).save(*args, **kwargs)
        self.sync_journal_entry()

    
    
    def inv_Effact(self):
        if self.Invoice_Type == "PURCHASE":
            return "plus"
        elif self.Invoice_Type == "PURCHASE RETURN":
            return "minus"

       
    def sync_journal_entry(self):
        # Update or create journal entry for delivery charges
        purchase_ct = ContentType.objects.get_for_model(PurchaseInvoice)

        net_total_amount = self.Total_Get()['invoice_Net_Total_num']
        excl_total_amount = self.Total_Get()['invoice_Excl_total_num']
        tax_total_amount = self.Total_Get()['invoice_Sale_Tax_Amount_Total_num']
        further_tax_total_amount = self.Total_Get()['invoice_further_Tax_Amount_Total_num']
        addtional_236_tax_amount = self.Total_Get()['sum_with_236_tax_amount_num']



        if self.Invoice_Type == "PURCHASE":
            purchase_credit = 0
            purchase_debit = excl_total_amount 
            tax_credit = 0
            tax_debit = tax_total_amount
            further_credit = 0
            further_debit = further_tax_total_amount
            addtional_credit = 0
            addtional_debit = addtional_236_tax_amount

        elif self.Invoice_Type == "PURCHASE RETURN":
            purchase_credit = excl_total_amount 
            purchase_debit = 0
            tax_credit = tax_total_amount
            tax_debit = 0
            further_credit = further_tax_total_amount
            further_debit = 0
            addtional_credit = addtional_236_tax_amount
            addtional_debit = 0
        else:
            raise ValueError("Error In Invoice Type")
        

        if self.Invoice_Type == "PURCHASE":
            party_credit = net_total_amount 
            party_debit = 0
        elif self.Invoice_Type == "PURCHASE RETURN":
            party_credit = 0
            party_debit = net_total_amount
        else:
            raise ValueError("Error In Invoice Type")

        #Purchase A/C
        JournalEntry.objects.update_or_create(
            voucher_type=purchase_ct,
            voucher_id=self.id,
            create_index=1,
            defaults={
                'user': self.user,
                'branche': self.branche,
                'account':self.Purchase_Ac,
                'party_account':self.Party,
                'voucher_type':purchase_ct,
                'voucher_id':self.id,
                'create_index':1,
                'description': f"{self.Comments}",
                'debit': purchase_debit,
                'credit': purchase_credit,
                'created_at':self.invoice_date
            }
        )

        # Party account 
        JournalEntry.objects.update_or_create(
            voucher_type=purchase_ct,
            voucher_id=self.id,
            create_index=2,
            defaults={
                'user': self.user,
                'branche': self.branche,
                'account':self.Party,
                'party_account':self.Purchase_Ac,
                'voucher_type':purchase_ct,
                'voucher_id':self.id,
                'create_index':2,
                'description': f"{self.Comments}",
                'debit': party_debit,
                'credit': party_credit,
                'created_at':self.invoice_date
            }
        )


        if tax_debit > 0 or tax_credit > 0:
            if self.Purchase_Tax_Ac:
                tax_account = self.Purchase_Tax_Ac
            else:
                tax_account = OpenAccount.objects.filter(branche__Branch_Company=self.branche.Branch_Company , Account_type="Tax" , Status="Active").first()
            #Purchase Tax  A/C
            JournalEntry.objects.update_or_create(
                voucher_type=purchase_ct,
                voucher_id=self.id,
                create_index=3,
                defaults={
                    'user': self.user,
                    'branche': self.branche,
                    'account':tax_account,
                    'party_account':self.Party,
                    'voucher_type':purchase_ct,
                    'voucher_id':self.id,
                    'create_index':3,
                    'description': f"{self.Comments}",
                    'debit': tax_debit,
                    'credit': tax_credit,
                    'created_at':self.invoice_date
                }
            )
        

        if further_debit > 0 or further_credit > 0:
            if self.Purchase_further_Tax_Ac:
                further_tax_account = self.Purchase_further_Tax_Ac
            else:
                further_tax_account = OpenAccount.objects.filter(branche__Branch_Company=self.branche.Branch_Company , Account_type="Further_Tax" , Status="Active").first()

            #Purchase further Tax  A/C
            JournalEntry.objects.update_or_create(
                voucher_type=purchase_ct,
                voucher_id=self.id,
                create_index=4,
                defaults={
                    'user': self.user,
                    'branche': self.branche,
                    'account':further_tax_account,
                    'party_account':self.Party,
                    'voucher_type':purchase_ct,
                    'voucher_id':self.id,
                    'create_index':4,
                    'description': f"{self.Comments}",
                    'debit': further_debit,
                    'credit': further_credit,
                    'created_at':self.invoice_date
                }
            )


        if addtional_debit > 0 or addtional_credit > 0:
            if self.Purchase_Advance_Tax_Ac:
                addti_tax_account = self.Purchase_Advance_Tax_Ac
            else:
                addti_tax_account = OpenAccount.objects.filter(branche__Branch_Company=self.branche.Branch_Company , Account_type="236_Tax"  , Status="Active").first()

            #Purchase further Tax  A/C
            JournalEntry.objects.update_or_create(
                voucher_type=purchase_ct,
                voucher_id=self.id,
                create_index=5,
                defaults={
                    'user': self.user,
                    'branche': self.branche,
                    'account':addti_tax_account,
                    'party_account':self.Party,
                    'voucher_type':purchase_ct,
                    'voucher_id':self.id,
                    'create_index':5,
                    'description': f"{self.Comments}",
                    'debit': addtional_debit,
                    'credit': addtional_credit,
                    'created_at':self.invoice_date
                }
            )


class PurchaseInvoiceItem(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    inovice = models.ForeignKey(PurchaseInvoice, on_delete=models.CASCADE)
    Store = models.ForeignKey(CompanyUnits, on_delete=models.CASCADE)
    Product = models.ForeignKey(ProductMaster ,on_delete=models.CASCADE)
    Quantity_Primary = models.DecimalField(max_digits=18, decimal_places=3 , default=0.00)
    UOM_Primary = models.ForeignKey(Units , related_name='UOM_First', on_delete=models.SET_DEFAULT , default=None , blank=True, null=True)
    Quantity_Sec = models.DecimalField(max_digits=18, decimal_places=3 , default=0.00)
    UOM_Sec  = models.ForeignKey(Units , related_name='UOM_Sec', on_delete=models.SET_DEFAULT , default=None , blank=True, null=True)
    Rate = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Gross_Amount = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Discount_Percentage = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Discount_Amount = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Val_Excl_Sale_Tax = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Sale_Tax_Percentage = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Sale_Tax_Amount = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    further_Tax_Percentage = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    further_Tax_Amount = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Net_total = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    date = models.DateTimeField(auto_now_add=True)
    Expiry_date = models.DateField(auto_now_add=False , default=None , blank=True , null=True)


    def __str__(self):
        if self.Product:
            return f"{self.Product.item_name} | {self.Product.Code}"
        else:
            return "---------"
        
    

    def Total_Gross_Amount(self):
        multiply_total = self.Rate * self.Quantity_Primary
        return numberformet(multiply_total)

    def Total_Gross_Amount_num(self):
        multiply_total = self.Rate * self.Quantity_Primary
        return multiply_total
    
    def Total_Discount_Amount(self):
        return numberformet(self.Discount_Amount)
    
    def Total_Discount_Amount_num(self):
        return self.Discount_Amount
    
    def Total_Val_Excl_Sale_Tax(self):
        val_excl_sale_tax = self.Total_Gross_Amount_num() - self.Total_Discount_Amount_num() 
        return numberformet(val_excl_sale_tax)

    def Total_Val_Excl_Sale_Tax_num(self):
        val_excl_sale_tax = self.Total_Gross_Amount_num() - self.Total_Discount_Amount_num() 
        return val_excl_sale_tax
    
    # def Total_Sale_tax_Amount(self):
    #     sale_tax_amount = self.Total_Val_Excl_Sale_Tax_num() * self.Sale_Tax_Percentage / 100 
    #     return numberformet(sale_tax_amount)

    # def Total_Sale_tax_Amount_num(self):
    #     sale_tax_amount = self.Total_Val_Excl_Sale_Tax_num() * self.Sale_Tax_Percentage / 100 
    #     return sale_tax_amount

    def Total_Sale_tax_Amount(self):
        sale_tax_amount = (
            Decimal(self.Total_Val_Excl_Sale_Tax_num()) *
            Decimal(self.Sale_Tax_Percentage) /
            Decimal('100')
        ).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
        
        return numberformet(sale_tax_amount)

    def Total_Sale_tax_Amount_num(self):
        sale_tax_amount = (
            Decimal(self.Total_Val_Excl_Sale_Tax_num()) *
            Decimal(self.Sale_Tax_Percentage) /
            Decimal('100')
        ).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

        return sale_tax_amount

    
    def Total_further_tax_Amount(self):
        further_tax_amount = (
            Decimal(self.Total_Val_Excl_Sale_Tax_num()) *
            Decimal(self.further_Tax_Percentage) /
            Decimal('100')
        ).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
        
        return numberformet(further_tax_amount)

    def Total_further_tax_Amount_num(self):
        further_tax_amount = (
            Decimal(self.Total_Val_Excl_Sale_Tax_num()) *
            Decimal(self.further_Tax_Percentage) /
            Decimal('100')
        ).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

        return further_tax_amount

    def Total_Net_total(self):
        net_total = self.Total_Val_Excl_Sale_Tax_num() + self.Total_Sale_tax_Amount_num() + self.Total_further_tax_Amount_num()
        return numberformet(net_total) 
    
    def Total_Net_total_num(self):
        net_total = self.Total_Val_Excl_Sale_Tax_num() + self.Total_Sale_tax_Amount_num() + self.Total_further_tax_Amount_num()
        return net_total

        
    def save(self, *args, **kwargs):
        super(PurchaseInvoiceItem, self).save(*args, **kwargs)
        if self.inovice and self.inovice.is_stock == "Yes":
            self.sync_stockladger_entry()


       
    def sync_stockladger_entry(self):
        # Update or create journal entry for delivery charges
        purchase_item_ct = ContentType.objects.get_for_model(PurchaseInvoiceItem)

        if self.inovice.Invoice_Type == "PURCHASE":
            stock_In = self.Quantity_Primary
            stock_out = 0
        elif self.inovice.Invoice_Type == "PURCHASE RETURN":
            stock_In = 0 
            stock_out = self.Quantity_Primary
        else:
            raise ValueError("Error In Invoice Type")
        
        StockLadger.objects.update_or_create(
            voucher_type=purchase_item_ct,
            voucher_id=self.id,
            defaults={
                'user':self.user,
                'branche':self.branche,
                'Store':self.Store,
                'item':self.Product,
                'voucher_type':purchase_item_ct,
                'voucher_id':self.id,
                'Stock_In':stock_In,
                'Stock_Out':stock_out,
                'date':self.inovice.invoice_date,
                'Expiry_date':self.Expiry_date
            }
        )

       


SALE_INVOICE_TPYE = (
    ('SALE' , "SALE"),
    ('SALE RETURN' , 'SALE RETURN'),
)






class SaleInvoice(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    Transaction_No =  models.CharField(max_length=255 , default="" , null=True , blank=True)
    Voucher_Number = models.CharField(max_length=255 , default="" , null=True , blank=True)
    Sale_Ac = models.ForeignKey(OpenAccount, on_delete=models.CASCADE , default=None , related_name="Sale_Ac")
    Party = models.ForeignKey(OpenAccount, on_delete=models.CASCADE , default=None)
    Sale_Tax_Ac = models.ForeignKey(OpenAccount, on_delete=models.CASCADE , default=None , related_name="Sale_Tax_Ac" , blank=True , null=True)
    Sale_further_Tax_Ac = models.ForeignKey(OpenAccount, on_delete=models.CASCADE , default=None , related_name="Sale_further_Tax_Ac" , blank=True , null=True)
    Sale_Advance_Tax_Ac = models.ForeignKey(OpenAccount, on_delete=models.CASCADE , default=None , related_name="Sale_Advance_Tax_Ac" , blank=True , null=True)
    Sale_Tax_type = models.CharField(max_length=255 , choices=INVOICE_TAX_TYPE ,  default="Item Wise Tax" , blank=True , null=True)
    invoice_date = models.DateField(auto_now_add=False)
    invoice_due_date = models.DateField(auto_now_add=False)
    GST = models.CharField(choices=YES_OR_NO , max_length=255 , default="NO")
    Credit_days = models.PositiveIntegerField(default=0)
    Terms = models.PositiveIntegerField(default=0)
    Invoice_Type =  models.CharField(max_length=255 , choices=SALE_INVOICE_TPYE)
    is_stock = models.CharField(choices=YES_OR_NO, max_length=255, default="Yes")
    sale_challan = models.ForeignKey(SaleChallan,on_delete=models.SET_NULL,default=None, blank=True, null=True,related_name='sale_invoices',verbose_name="Sale Challan")

    DELIVERY_RIDER = models.ForeignKey(CourierServiceProvider , on_delete=models.SET_NULL , default=None , blank=True , null=True , verbose_name='Select Courier For Delivery')
    Api_Sp_Type = models.CharField(choices=API_SHIPMENT_TYPE,  max_length=50 , default='COD' , blank=True , null=True)
    TPL_Payment_status = models.CharField(choices=INVOICE_STATUS , max_length=100 , default="Unpaid" , blank=True , null=True)
    TPL_Delivery_charges = models.FloatField(default=0 , verbose_name='Thrid Party Charge')

    Api_Tracking_No = models.CharField(max_length=255 , default=None , blank=True , null=True)
    slip_link = models.TextField(default="",max_length=5000, null=True, blank=True)
    message = models.TextField(default="",max_length=5000, null=True, blank=True)
    destination = models.ForeignKey(Destination , on_delete=models.SET_NULL , default=None , blank=True , null=True )
    issue_destination = models.CharField(max_length=255 , default="" , blank=True , null=True )

    Status = models.CharField(choices=PARCEL_STATUS,  max_length=50 , default='Order')
    PL_QR_code = models.ImageField(upload_to="app/qr_code", default=None , blank=True, null=True , max_length=1000)
    PL_Bar_code = models.ImageField(upload_to="app/qr_code", default=None , blank=True, null=True , max_length=1000)


    
    Gross_Amount_Total = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Discount_Amount_Total = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Sale_Tax_Amount_Total = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)

    Advance_Tax_236_percentage = models.DecimalField(max_digits=18, decimal_places=1 , default=0.0)

    Net_Total = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)

    Attachment = models.ImageField( upload_to="app/attachmnt", max_length=1000 , default=None , blank=True , null=True)
    Comments = models.TextField(default="" , max_length=5000 , blank=True , null=True)
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        if self.Voucher_Number:
            return self.Voucher_Number
        else:
            return "---------"


    def voucher_code(self):
        return mark_safe(f"<div><a href='/app/saleinvoice/{self.id}/change/'>{self.Voucher_Number}</a></div>")

    def invoicecommondetails(self):
        if self.Comments:
            comm = self.Comments
        else:
            comm = "N/A"
        return {
            'invoice_no':self.Voucher_Number,
            'invoice_amount':self.Total_Get()['invoice_Net_Total'],
            'date':self.invoice_date,
            'due_date':self.invoice_due_date,
            'invoice_type':self.Invoice_Type,
            'url':'saleinvoice',
            'invoice_details':f"Descriptions: {comm}"
        }



    def INVOICE_PRINT(self):
        if self.id:
            return mark_safe(f'<div class="invoice_view_btn"><a target="_blank" href="/api/print-invoice/{self.id}/saleinvoice/pdf/"> <i class="fa fa-file-pdf" aria-hidden="true"></i> View Invoice </a></div>')
        else:
            return mark_safe('------')


    
    def INVOICE_TYPE(self):
        if self.Invoice_Type == 'SALE RETURN':
            return mark_safe(f'<div style="padding: 7px;" class="Product_stock_andicate _product_stock_down">Sale Return <i style="margin-left:4px;" class="fa fa-arrow-down" aria-hidden="true"></i> </div>')
        else:
            return mark_safe(f'<div style="padding: 7px;" class="Product_stock_andicate _product_stock_up"> Sale <i style="margin-left:4px;" class="fa fa-arrow-up" aria-hidden="true"></i></div>') 
    

    def INVOICE_Status(self):
        return mark_safe(f'<div style="padding: 7px;" class="Product_stock_andicate _product_stock_down">Unpaid <i style="margin-left:4px;" class="fa fa-arrow-down" aria-hidden="true"></i> </div>')


    def Total_Item_details(self):
        get_all_parcel = SaleInvoiceItem.objects.filter(inovice=self).aggregate(total_pcs=Sum('Quantity_Primary') , total_wg=Sum('Product__item_weight'))
        if get_all_parcel['total_pcs']:
            total_pcs = get_all_parcel['total_pcs']
        else:
            total_pcs = 0

        if get_all_parcel['total_wg']:
            total_wg = get_all_parcel['total_wg']
        else:
            total_wg = 0

        return {'total_pcs':total_pcs  , 'total_wg':total_wg}




    def Total_Get(self):
        get_all_parcel = SaleInvoiceItem.objects.filter(inovice=self)

        invoice_Gross_total = 0
        invoice_Discount_Amount_Total = 0
        invoice_Excl_total = 0
        invoice_Sale_Tax_Amount_Total = 0
        invoice_Net_Total = 0
        invoice_further_Tax_Amount_Total = 0

        for i in get_all_parcel:
            invoice_Gross_total += i.Total_Gross_Amount_num()
            invoice_Discount_Amount_Total += i.Total_Discount_Amount_num()
            invoice_Excl_total += i.Total_Val_Excl_Sale_Tax_num()
            invoice_Sale_Tax_Amount_Total += i.Total_Sale_tax_Amount_num()
            invoice_further_Tax_Amount_Total += i.Total_further_tax_Amount_num()
            invoice_Net_Total += i.Total_Net_total_num()
            
        invoice_sub_total = invoice_Net_Total
        
        sum_with_236_tax_amount = (
            Decimal(invoice_Net_Total) *
            Decimal(self.Advance_Tax_236_percentage) /
            Decimal('100')
        ).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

        invoice_Net_Total += sum_with_236_tax_amount


        return {
            'invoice_Gross_total':numberformet(invoice_Gross_total),
            "invoice_Gross_total_num":invoice_Gross_total,
            'invoice_Discount_Amount_Total':numberformet(invoice_Discount_Amount_Total),
            "invoice_Discount_Amount_Total_num":invoice_Discount_Amount_Total,
            "invoice_Excl_total":numberformet(invoice_Excl_total),
            "invoice_Excl_total_num":invoice_Excl_total,
            'invoice_Sale_Tax_Amount_Total':numberformet(invoice_Sale_Tax_Amount_Total),
            "invoice_Sale_Tax_Amount_Total_num":invoice_Sale_Tax_Amount_Total,
            'invoice_further_Tax_Amount_Total':numberformet(invoice_further_Tax_Amount_Total),
            "invoice_further_Tax_Amount_Total_num":invoice_further_Tax_Amount_Total,
            "invoice_sub_total": numberformet(invoice_sub_total),
            "invoice_sub_total_num":invoice_sub_total,
            'sum_with_236_tax_amount':numberformet(sum_with_236_tax_amount),
            'sum_with_236_tax_amount_num':sum_with_236_tax_amount,
            'invoice_Net_Total':numberformet(invoice_Net_Total),
            "invoice_Net_Total_num":invoice_Net_Total,
            } 
    


    def Invoice_Amount(self):
        return numberformet(self.Total_Get()['invoice_Net_Total_num'])

    def Pay_Amount_num(self):
        get_all_adjust_invoice = AdjustmentDetail.objects.filter(sales_invoice=self).aggregate(Total_Pay=Sum("adjust_amount"))
        if get_all_adjust_invoice['Total_Pay']:
            get_all_adjust_invoice = get_all_adjust_invoice['Total_Pay']
        else:
            get_all_adjust_invoice = 0
        return get_all_adjust_invoice

    def Pay_Amount(self):
        pay = self.Pay_Amount_num()
        return numberformet(pay)


    def Balance_num(self):
        inv_amount = self.Total_Get()['invoice_Net_Total_num']
        pay_amount = self.Pay_Amount_num()
        bal = inv_amount - pay_amount
        return bal


    def Balance(self):
        final_bal = self.Balance_num()
        return numberformet (final_bal)


    def BookedParcelAPi(self , Api , domain , Url , Pwd=None , Acc_No=None , Acc_Pwd=None):

        total_pcs = 0
        total_weight = 0
        product_list = ""
        get_all_parcel = SaleInvoiceItem.objects.filter(inovice=self)

        for i in get_all_parcel:
            product_list += f"Qty: {i.Quantity_Primary} X {i.Product.item_name} | " 
            total_pcs += i.Quantity_Primary
            total_weight += i.Product.item_weight

        cod_amount = float(self.Total_Get()['invoice_Net_Total_num'])

        if domain == 'leopardscourier.com':
            try:
                url = "https://merchantapi.leopardscourier.com/api/getAllCities/format/json/"
                querystring = {"api_key":Api,"api_password":Pwd}
                response = requests.request("GET", url, params=querystring)
                api_city = response.json()
                origin_city_id = None
                desti_city_id = None
                for i in api_city['city_list']:
                    if i['name'].upper() == self.customer.Customer_branche.City.name.upper():
                        origin_city_id = i['id']
                        break

                for i in api_city['city_list']:
                    if i['name'].upper() == self.destination.name.upper():
                        desti_city_id = i['id']
                        break

                url = f"/{ADMIN_URL}app/customerparcel/"
                request = create_request(url)


                if origin_city_id and desti_city_id:
                    
                    kg_to_grams = self.Total_Weight * 1000

                    Booked_url = Url

                    sp_intr = f"{self.Product} {self.Instructions}"
                
                    querystring = {"api_key":Api,"api_password":Pwd,"booked_packet_weight":kg_to_grams,"booked_packet_no_piece":self.Number_of_Pisces,"booked_packet_collect_amount":self.receive_cash,"booked_packet_order_id":self.customer_parcel_CN_NUMBER,"origin_city":f"{origin_city_id}","destination_city":f"{desti_city_id}","shipment_name_eng":self.customer.Customer_branche.Branch_Company.name,"shipment_email":self.customer.Customer_branche.Branch_Company.email,"shipment_phone":self.customer.Customer_branche.Branch_Company.contact_phone,"shipment_address":self.customer.Customer_branche.Branche_Address,"consignment_name_eng":self.reciver_name,"consignment_phone":self.reciver_phone,"consignment_address":self.Address,"special_instructions":sp_intr , "shipment_type":self.Api_Sp_Type}
                    booked_response = requests.request("GET", Booked_url, params=querystring)
                    
                    if booked_response.json()['status'] == 1:

                        url = "https://merchantapi.leopardscourier.com/api/getShippingCharges/format/json/"
                        querystring = {"api_key":Api,"api_password":Pwd , "cn_numbers":booked_response.json()['track_number']}
                        charges_response = requests.request("GET", url, params=querystring).json()
                        if charges_response['status'] == 1:
                            TPL_Charge = charges_response['data'][0]['gross_charges']
                        else:
                            TPL_Charge = 0

                        return_list = {'msg':'success' , 'track_number':booked_response.json()['track_number'] , 'slip_link':booked_response.json()['slip_link'] ,'error':booked_response.json()['error'] , 'charges':TPL_Charge}

                        # tpl_tracking_number = booked_response.json()['track_number']
                        
                        return return_list
                    else:
                        return_list = {'msg':'error' , 'error':booked_response.json()['error']}
                        return return_list
                
                else:
                    return_list = {'msg':'error' , 'error':"Destination Not Match"}
                    return return_list
            
            except Exception as e:
                return_list = {'msg':'error' , 'error':e}
                return return_list

        elif domain == "postex.pk":


            url = "https://api.postex.pk/services/integration/api/order/v2/get-operational-city"

            headers = {"token": Api}

            response = requests.request("GET", url, headers=headers)

            api_city = response.json()
            desti_city_name = ''
            for i in api_city['dist']:
                if i['operationalCityName'].upper() == self.destination.name.upper():
                    desti_city_name = i['operationalCityName']
                    break

            # print(response.text)

            if desti_city_name:
                get_pickup_url = "https://api.postex.pk/services/integration/api/order/v1/get-merchant-address"
                pickup_headers = {"token": Api}
                pickup_response = requests.request("GET", get_pickup_url, headers=pickup_headers)
                api_pickup_resp = pickup_response.json()
                pickAddrcode = None
                for i in api_pickup_resp['dist']:
                    if i['address'] == self.customer.Customer_branche.Branche_Address:
                        pickAddrcode = i["addressCode"]
                        break

                if pickAddrcode:
                    pass
                else:
                    create_pickup_url = "https://api.postex.pk/services/integration/api/order/v2/create-merchant-address"
                    create_pickup_headers = {"token": Api}
                    create_pickup_payload = {
                        "address": self.customer.Customer_branche.Branche_Address,
                        "addressTypeId": 2,
                        "cityName": self.customer.Customer_branche.City.name,
                        "contactPersonName": self.customer.Customer_branche.Branche_Name,
                        "phone1": self.customer.Customer_branche.Branch_Company.contact_phone,
                        "phone2":  self.customer.Customer_branche.Branch_Company.contact_phone,
                        "wareHouseManagerName": self.customer.Customer_branche.Branche_Name
                    }
                    create_pickup_response = requests.request("POST", create_pickup_url, json=create_pickup_payload, headers=create_pickup_headers)
                    create_api_pickup_resp = create_pickup_response.json()

                    if create_api_pickup_resp['statusCode'] == '200':
                        pickAddrcode = create_api_pickup_resp['dist']['pickupAddressCode']

                if pickAddrcode:
                    payload = {
                        "cityName": desti_city_name,
                        "customerName": self.reciver_name,
                        "customerPhone": self.reciver_phone,
                        "deliveryAddress": self.Address,
                        "invoiceDivision": 1,
                        "invoicePayment": self.receive_cash,
                        "items": int(self.Number_of_Pisces),
                        "orderDetail": f"{self.Product}",
                        "orderRefNumber":  self.customer_parcel_CN_NUMBER,
                        "orderType": self.Api_Sp_Type,
                        "pickupAddressCode":pickAddrcode,
                        'transactionNotes':f"{self.Instructions}",
                    }
                    headers = {"token": Api}

                    order_response = requests.request("POST", Url, json=payload, headers=headers)
                    api_order_resp = order_response.json()

                    if api_order_resp['statusCode'] == "200":
                        tracking_CN = api_order_resp["dist"]['trackingNumber']
                        url = f"https://api.postex.pk/services/integration/api/order/v1/track-order/{tracking_CN}"
                        
                        headers = {"token": Api}
                        response = requests.request("GET", url, headers=headers)
                        json_resp = response.json()
                        if json_resp["statusCode"] == "200":
                            transactionFee = json_resp["dist"]["transactionFee"]
                            transactionTax = json_resp["dist"]["transactionTax"]
                            reversalTax = json_resp["dist"]["reversalTax"]
                            reversalFee = json_resp["dist"]["reversalFee"]
                            TPL_Charge = transactionFee + transactionTax + reversalTax + reversalFee
                        else:
                            TPL_Charge = 0

                        return_list = {'msg':'success' , 'track_number':api_order_resp["dist"]['trackingNumber'] , 'slip_link':" ",'error':"" , 'charges':TPL_Charge}
                        return return_list
                    
                    else:
                        return_list = {'msg':'error' , 'error':api_order_resp['statusMessage']}
                        return return_list
                else:
                    return_list = {'msg':'error' , 'error':"Pickup Address Code Not Found In PostEX"}
                    return return_list
            else:
                return_list = {'msg':'error' , 'error':"Destination Not Match"}
                return return_list
            

        elif domain == "sonic.pk":

            url = "https://sonic.pk/api/cities"
            headers = {"Authorization": Api}
            response = requests.request("GET", url, headers=headers)
            api_city = response.json()
            desti_city_name = ''
            branch_city_id = 202
            if api_city['status'] == 0:
                for i in api_city['cities']:
                    if i['name'].upper() == self.destination.name.upper():
                        desti_city_name = i['id']
                        break
            else:
                return_list = {'msg':'error' , 'error':"Destination Not Found"}
                return return_list

            if desti_city_name:
                
                url = "https://sonic.pk/api/pickup_addresses"
                headers = {"Authorization":Api}
                pickup_response = requests.request("GET", url, headers=headers)
                api_pickup_resp = pickup_response.json()
                pickAddrcode = None
                if api_pickup_resp['status'] == 0:
                    for i in api_pickup_resp['pickup_addresses']:
                        if i['address'] == self.customer.Customer_branche.Branche_Address:
                            pickAddrcode = i["id"]
                            break

                if pickAddrcode:
                    pass
                else:
                    create_pickup_url = "https://sonic.pk/api/pickup_address/add"
                    create_pickup_headers = {"Authorization": Api}
                    if api_city['status'] == 0:
                        for i in api_city['cities']:
                            if i['name'].upper() == self.customer.Customer_branche.City.name.upper():
                                branch_city_id = i['id']
                                break

                    create_pickup_payload = {
                        "address": self.customer.Customer_branche.Branche_Address,
                        "city_id": branch_city_id,
                        "person_of_contact": self.customer.Customer_branche.Branche_Name,
                        "phone_number": self.customer.Customer_branche.Branch_Company.contact_phone,
                        "email_address":  self.customer.Customer_branche.Branch_Company.email,

                    }
                    create_pickup_response = requests.request("POST", create_pickup_url, json=create_pickup_payload, headers=create_pickup_headers)
                    create_api_pickup_resp = create_pickup_response.json()
                    if create_api_pickup_resp['status'] == 0:
                        pickAddrcode = create_api_pickup_resp['id']

                if pickAddrcode:
                    if self.Service_type == "COD" or self.Service_type == "overland COD":
                        payment_mode_type = 1
                    else:
                        payment_mode_type = 4

                    if float(self.receive_cash) > 0:
                        amount_cod = float(self.receive_cash)
                    else:
                        amount_cod = 1

                    payload = {
                        "service_type_id":1,
                        "pickup_address_id":pickAddrcode,
                        "information_display":1,
                        "consignee_city_id": desti_city_name,
                        "consignee_name": self.reciver_name,
                        "consignee_address": self.Address,
                        "consignee_phone_number_1": self.reciver_phone,
                        "consignee_email_address":self.customer.Customer_branche.Branch_Company.email,
                        "order_id": self.customer_parcel_CN_NUMBER,
                        "item_product_type_id": 24,
                        "item_description": self.Product,
                        "item_quantity": self.Number_of_Pisces,
                        "item_insurance": 0,
                        "pickup_date":datetime.today().strftime('%Y-%m-%d'),
                        "special_instructions":self.Instructions,
                        "estimated_weight":self.Total_Weight,
                        "shipping_mode_id":int(self.Api_Sp_Type),
                        "amount":amount_cod,
                        "payment_mode_id":payment_mode_type,
                        "charges_mode_id":4,
                        "shipper_reference_number_1":self.customer.Customer_phone_Number,
                        "shipper_reference_number_2":self.customer_parcel_CN_NUMBER,
                        "shipper_reference_number_3":self.customer.Customer_name,
                        "shipper_reference_number_4":self.customer.Customer_brand_name,

                    }
                    headers = {"Authorization": Api}

                    order_response = requests.request("POST", Url, json=payload, headers=headers)
                    api_order_resp = order_response.json()

                    if api_order_resp['status'] == 0:
                        url = f"https://sonic.pk/api/shipment/charges"
                        headers = {"Authorization": Api}
                        payload = {"tracking_number":api_order_resp["tracking_number"],}
                        response = requests.request("GET", url, json=payload, headers=headers)
                        json_resp = response.json()
                        if json_resp["status"] == 0:
                            total_chr = json_resp["charges"]['total_charges']
                            total_gst = json_resp["charges"]['gst']
                            TPL_Charge =  float(total_chr) + float(total_gst)
                        else:
                            TPL_Charge = 0
                            
                        return_list = {'msg':'success' , 'track_number':api_order_resp["tracking_number"] , 'slip_link':"",'error':"" , 'charges':TPL_Charge}
                        return return_list
                    
                    else:
                        return_list = {'msg':'error' , 'error':api_order_resp}
                        return return_list
                else:
                    return_list = {'msg':'error' , 'error':"Pickup Address Code Not Found In Trax"}
                    return return_list
            else:
                return_list = {'msg':'error' , 'error':"Destination Not Match"}
                return return_list
        

        elif domain == "kangaroo.pk":
            try:
                url = "https://api.kangaroo.pk/auth/login"
                payload = {
                    "username": Api,
                    "password": Pwd
                }
                headers = {
                    "Client-Service": "kangaroo",
                    "Auth-Key": "kangaroo",
                    "Content-Type": "application/json"
                }

                response = requests.request("POST", url, json=payload, headers=headers).json()

                try:
                    if response["status"] == 200:
                        user_id = response["id"]
                        key_id = response["key"]

                    else:
                        return_list = {'msg':'error' , 'error':"Username or Password is Wrong Login Error"}
                        return return_list
                except Exception as e:
                    return_list = {'msg':'error' , 'error':f"{e}"}
                    return return_list


                url = "https://api.kangaroo.pk/order/create"

                payload = {"orders": [
                        {
                            "Customername": self.reciver_name,
                            "Customeraddress": self.Address,
                            "Customernumber": self.reciver_phone,
                            "Amount": self.receive_cash,
                            "Invoice": self.customer_parcel_CN_NUMBER,
                            "City": self.destination.name,
                        }
                    ]}
                headers = {
                    "Content-Type": "application/json",
                    "Client-Service": "kangaroo",
                    "Auth-Key": "kangaroo",
                    "User-ID": user_id,
                    "Auth-Token": key_id
                }

                response_order = requests.request("POST", url, json=payload, headers=headers).json()
                
                try:
                    if response_order["status"] == 201:
                        # Get the dynamic order ID (first key from the orders dictionary)
                        order_key = list(response_order["result"]["orders"].keys())[0]
                        print_url = response_order["result"]["orders"][order_key]["print"]
                        TPL_Charge =  response_order["request"]["orders"][0]["Shipping"]
                        return_list = {'msg':'success' , 'track_number':order_key , 'slip_link':print_url ,'error':'' , 'charges':TPL_Charge}
                        return return_list
                    else:
                        return_list = {'msg':'error' , 'error':"Order Api Response Error"}
                        return return_list
                
                except Exception as e:
                    return_list = {'msg':'error' , 'error':f"{e}"}
                    return return_list
            
            except Exception as e:
                return_list = {'msg':'error' , 'error':f"{e}"}
                return return_list
        
        elif domain == "dodeliver.com.pk":

            url = "https://portal.dodeliver.com.pk/api/pickup/locations"

            querystring = {"api_key":Api}

            pickup_response = requests.request("GET", url, params=querystring).json()

            pickup_id = 0
            try:
                if pickup_response['status'] == True:
                    for i in pickup_response['locations']:
                        if i['address'] == self.customer.Customer_branche.Branche_Address:
                            pickup_id = i['id']
                            break
                else:
                    return_list = {'msg':'error' , 'error':'Pickup Address Not Found'}
                    return return_list
                
            except Exception as e: 
                return_list = {'msg':'error' , 'error':f"{e}"}
                return return_list


            querystring_order = {"api_key":Api}

            if self.Instructions:
                advice = self.Instructions
            else:
                advice =  "N/A"

            order_payload = {
                "consignee_name": self.reciver_name,
                "consignee_contact_no": self.reciver_phone,
                "consignee_address": self.Address,
                "area": self.Address,
                "city": self.destination.name,
                "product_name": self.Product,
                "pieces": self.Number_of_Pisces,
                "cod": self.receive_cash,
                "customer_reference": self.customer_parcel_CN_NUMBER,
                "weight": self.Total_Weight,
                "advice": advice,
                "pickup_location_id": pickup_id
            }
            order_response = requests.request("POST", Url, json=order_payload, params=querystring_order).json()

            try:
                if order_response['status'] == True:

                    return_list = {'msg':'success' , 'track_number':order_response["order"]['tracking_id'] , 'slip_link':" ",'error':"" , 'charges':order_response["order"]['cod_amount']}
                    return return_list
                else:
                    
                    error_key = list(order_response["error"].keys())[0]
                    api_error = order_response["error"][error_key][0]
                    return_list = {'msg':'error' , 'error':api_error}
                    return return_list

            except Exception as e: 
                return_list = {'msg':'error' , 'error':f"{e}"}
                return return_list


        elif domain == "blue-ex.com":

            try:
                url = "https://bigazure.com/api/demo/json/cities/serverjson.php"
                querystring = {"acno":Api}
                city_response = requests.request("GET", url , params=querystring).json()
                shipper_origion_city = ''
                desti_city_code = ''
                if city_response['status'] == "1":
                    for i in city_response['0']:
                        if i['city_name']['0'].upper() == self.destination.name.upper():
                            desti_city_code = i['city_code']['0']
                            break

                    for i in city_response['0']:
                        if i['city_name']['0'].upper() == self.customer.Customer_branche.City.name.upper():
                            shipper_origion_city = i['city_code']['0']
                            break


                else:
                    return {'msg':'error' , 'error':city_response['Error_message']}
                

                # Encode to Base64 for Basic Auth header
                credentials = f"{Api}:{Pwd}"
                encoded_credentials = base64.b64encode(credentials.encode()).decode()

                # print(response)

                if desti_city_code:

                    url = Url
                    headers = {"Content-Type": "application/json" , "Authorization": f"Basic {encoded_credentials}"}

                    payload = {
                        "shipper_name": self.customer.Customer_branche.Branch_Company.name,
                        "shipper_email": self.customer.Customer_branche.Branch_Company.email,
                        "shipper_contact":  self.customer.Customer_branche.Branch_Company.contact_phone,
                        "shipper_address": self.customer.Customer_branche.Branche_Address,
                        "shipper_city": shipper_origion_city,
                        "customer_name": self.reciver_name,
                        "customer_email": self.customer.Customer_branche.Branch_Company.email,
                        "customer_contact": self.reciver_phone,
                        "customer_address": self.Address,
                        "customer_city": desti_city_code,
                        "customer_country": "PK",
                        "customer_comment": self.Instructions,
                        "shipping_charges": 0,
                        "payment_type": "COD",
                        "service_code": self.Api_Sp_Type,
                        "total_order_amount": self.receive_cash,
                        "total_order_weight": self.Total_Weight,
                        "order_refernce_code": self.customer_parcel_CN_NUMBER,
                        "fragile": "N",
                        "parcel_type": "P",
                        "insurance_require" : "N",
                        "insurance_value" : "0",
                        "testbit": "Y",
                        "cn_generate": "Y",
                        "multi_pickup": "Y",
                        "products_detail": [
                            {
                            "product_code": self.order_number,
                            "product_name": self.Product,
                            "product_price": self.receive_cash,
                            "product_weight": self.Total_Weight,
                            "product_quantity": self.Number_of_Pisces,
                            "product_variations": "",
                            "sku_code": self.order_number
                            }
                        ]
                        }

                    order_response = requests.request("POST", url, json=payload, headers=headers).json()


                    if order_response['status'] == '1':

                        url = "https://bigazure.com/api/json_v3/tariff/get_tariff.php"

                        tariff_payload = {
                            "acno": Api,
                            "origin": shipper_origion_city,
                            "destination": desti_city_code,
                            "service": self.Api_Sp_Type,
                            "weight": self.Total_Weight,
                            "cod_amount": self.receive_cash,
                        }

                        tariff_response = requests.request("POST", url, json=tariff_payload, headers=headers).json()

                        if tariff_response['status'] == '1':
                            return_list = {'msg':'success' , 'track_number':order_response["cn"] , 'slip_link':" ",'error':"" , 'charges':tariff_response['response']['weight_charges']}
                            return return_list
                        else:
                            return_list = {'msg':'error' , 'error':"Delivery Charges Api Error"}
                            return return_list
                    else:
                        return_list = {'msg':'error' , 'error':order_response['response']}
                        return return_list

                else:
                    return_list = {'msg':'error' , 'error':'Destination Not Match!'}
                    return return_list

            except Exception as e: 
                return_list = {'msg':'error' , 'error':f"{e}"}
                return return_list
            
        elif domain == "nextstepcourier.com":
            try:

                # === CONFIG ===
                API_KEY = Api
                headers = {
                    "Authorization": f"Bearer {API_KEY}",
                    "Content-Type": "application/json"
                }


                # === STEP 1: Get the pickup location _id ===
                pickup_url = "https://api.nextstepcourier.com/api/webhooks/get/pickup/locations"
                pickup_response = requests.get(pickup_url, headers=headers)

                if pickup_response.status_code != 200:
                    return {'msg':'error' , 'error':"Failed to fetch pickup locations."}

                pickup_data = pickup_response.json()
                if not pickup_data.get("success") or not pickup_data.get("result"):
                    return {'msg':'error' , 'error':"No pickup locations found."}
                

                url = "https://api.nextstepcourier.com/api/webhooks/get/cities"

                # payload = {"search": self.destination.name}
                # city_response = requests.request("POST", url, json=payload, headers=headers).json()

                # if city_response['success'] == True:
                #     if city_response['result']:
                #         pass
                #     else:
                #         return {'msg':'error' , 'error':"Destination Not Match"}
                # else:
                #     return {'msg':'error' , 'error':"Destination Not Match"}


                pickup_id = pickup_data["result"][0]["_id"]  # Use the first pickup location

                # === STEP 2: Create Order ===
                booking_url = Url

                order_payload = {
                    "location_id": pickup_id,
                    "orders": [
                        {
                            "ref_no": self.customer_parcel_CN_NUMBER,
                            "c_name": self.reciver_name,
                            "c_contact": self.reciver_phone,
                            "c_address": self.Address,
                            "c_city": self.destination.name,
                            "c_reference": f"{self.customer_parcel_CN_NUMBER}",
                            "c_remarks": f"{self.Instructions}",
                            "product": f"{self.Product}",
                            "quantity": self.Number_of_Pisces,
                            "cod": self.receive_cash,
                            "weight": self.Total_Weight,
                        }
                    ]
                }

                booking_response = requests.post(booking_url, json=order_payload, headers=headers).json()

                
                try:
                    if booking_response['success'] == True:
                        order_cn = booking_response['result']['orders'][0]['tracking_id']
                        url = f"https://api.nextstepcourier.com/api/webhooks/get/finance/{order_cn}"
                        finince_response = requests.request("GET", url, headers=headers).json()

                        if finince_response['success'] == True:
                            TPL_Charge = finince_response['result']['charges']
                        else:
                            TPL_Charge = 0

                        return_list = {'msg':'success' , 'track_number':order_cn , 'slip_link':"" ,'error':"" , 'charges':TPL_Charge}
                        return return_list
                    else:
                        return {'msg':'error' , 'error':f'Booking Error: {booking_response}'}
                except:
                    return {'msg':'error' , 'error':f'(E1) Booking Error: {booking_response}'}    
            
            except Exception as e:
                return {'msg':'error' , 'error':f'(E2) Booking Error: {e}'}    
        

        elif domain == "tcscourier.com":
            try:
                url = "https://ociconnect.tcscourier.com/ecom/api/authentication/token"
                querystring = {"username":Acc_No ,"password":Acc_Pwd}
                headers = {
                    "Authorization": f"Bearer {Api}",
                    "Content-Type":"application/json-patch+json",
                    "accept": "*/*",

                }
                auth_response = requests.request("GET", url, headers=headers, params=querystring).json()
                accesstoken = None

                try:
                    if auth_response['message'] == "success" or auth_response['message'] ==  "SUCCESS":
                        accesstoken = auth_response['accesstoken']
                    else:
                        return {'msg':'error' , 'error':auth_response}
                except:
                    return {'msg':'error' , 'error':auth_response}
                
                url = "https://ociconnect.tcscourier.com/ecom/api/setup/citylistbycountry"

                querystring = {"countrycode":"PK"}
                city_response = requests.request("GET", url, headers=headers, params=querystring).json()

                city_name = ''
                if city_response['message'] == "SUCCESS":
                    for i in city_response['data']:
                        if i['cityname'].upper() == self.destination.name.upper():
                            city_name = i['cityname']
                            break

                if accesstoken:
                    if city_name:
                        url = Url
                        payload = {
                            "accessToken": accesstoken,
                            "consignmentno": "",
                            "shipperinfo": {
                                "tcsaccount": Pwd,
                                "shippername": self.customer.Customer_brand_name,
                                "address1": self.customer.Customer_Address,
                                "address2": self.customer.Customer_Pickup_Address,
                                "address3": "",
                                "zip": "75800",
                                "countrycode": "PK",
                                "countryname": "Pakistan",
                                "citycode": "",
                                "cityname": self.DELIVERY_RIDER.Origin_City_Name,
                                "mobile": self.customer.Customer_phone_Number,
                            },
                            "consigneeinfo": {
                                "consigneecode": self.order_number,
                                "firstname": self.reciver_name,
                                "middlename": self.reciver_name,
                                "lastname": "",
                                "address1": self.Address,
                                "address2": "",
                                "address3": "",
                                "zip": "75800",
                                "countrycode": "PK",
                                "countryname": "Pakistan",
                                "citycode": "",
                                "cityname": city_name,
                                "email": "",
                                "areacode": "",
                                "areaname": "",
                                "blockcode": "",
                                "blockname": "",
                                "lat": "",
                                "lng": "",
                                "landmark": "",
                                "mobile": self.reciver_phone
                            },
                            "vendorinfo": {
                                "name": self.customer.Customer_branche.Branch_Company.name,
                                "address1": self.customer.Customer_branche.Branch_Company.Address,
                                "address2": "",
                                "address3": "",
                                "citycode": "",
                                "cityname": self.customer.Customer_branche.City.name,
                                "mobile": self.customer.Customer_branche.Branch_Company.contact_phone,
                            },
                            "shipmentinfo": {
                                "costcentercode": self.DELIVERY_RIDER.Origin_Code,
                                "referenceno": self.customer_parcel_CN_NUMBER,
                                "contentdesc": f"{self.Product}",
                                "servicecode": self.Api_Sp_Type,
                                "parametertype": "Parameter Type",
                                "shipmentdate": f"07-31-2025",
                                "shippingtype": "",
                                "currency": "PKR",
                                "codamount": int(self.receive_cash),
                                "declaredvalue":None,
                                "insuredvalue":None,
                                "transactiontype":"",
                                "dsflag": "",
                                "carrierslug": "",
                                "weightinkg": float(self.Total_Weight),
                                "pieces": int(self.Number_of_Pisces),
                                "remarks": f"{self.Instructions}",
                                "fragile": False,
                                "skus": [
                                    {
                                        "description": f"{self.Product}",
                                        "quantity": int(self.Number_of_Pisces),
                                        "weight": float(self.Total_Weight),
                                        "uom": "KG",
                                        "unitprice": int(self.receive_cash),
                                        "declaredvalue": None,
                                        "insuredvalue": None,
                                    }
                                ]
                            }
                            }
                        
                        json_payload = json.dumps(payload)
                        booking_response = requests.request("POST", url, data=json_payload, headers=headers).json()

                        try:
                            if booking_response['message'] == "SUCCESS":
                                order_cn = booking_response['consignmentNo']
                                return_list = {'msg':'success' , 'track_number':order_cn , 'slip_link':"" ,'error':"" , 'charges':0}
                                return return_list
                            else:
                                return {'msg':'error' , 'error':booking_response}
                        except:
                            return {'msg':'error' , 'error':booking_response}
                        

                    return {'msg':'error' , 'error':"Destination Not Match"}  

                return {'msg':'error' , 'error':"Api Token Not Found"}  


            except Exception as e:
                return {'msg':'error' , 'error':f'Booking Error: {e}'}

        elif domain == "iepsnetwork.com":

            try:
                url = f"{self.DELIVERY_RIDER.Extra_Domain}/find-designation/{Api}/{self.destination.name}"

                city_response = requests.request("GET", url).json()

                if city_response['response_type'] == 'success':
                    city_id = city_response['data'][0]['id']
                else:
                    return {'msg':'error' , 'error':f'City Error: {city_response}'}
                
                url = f"{self.DELIVERY_RIDER.Extra_Domain}/book-parcel/{Api}/"

                

                payload = {
                    "reciver_name": self.Party.Account_Name,
                    "reciver_phone": self.Party.Phone,
                    "reciver_alt_phone":"",
                    "reciver_CNIC": self.Party.CNIC,
                    "Order_id": self.Voucher_Number,
                    "cod": cod_amount,
                    "Replacement": "No",
                    "destination_id": city_id,
                    "Product": product_list,
                    "Instructions": "Handle With Care",
                    "Parcel_Weight": float(total_weight),
                    "Number_of_pisces": float(total_pcs),
                    "address": self.Party.Address,
                    "Service_type": self.Api_Sp_Type,
                }

            
                book_response = requests.request("POST", url, json=payload).json()
            

                try:
                    if book_response['response_type'] == "success":
                        Tracking = book_response["data"]["Tracking_Number"]
                        Charges = book_response["data"]["Charges"]['Net_Charges']
                        return_list = {'msg':'success' , 'track_number':Tracking , 'slip_link':"" ,'error':"" , 'charges':Charges}
                        return return_list
                    else:
                        return {'msg':'error' , 'error':f'Booking Error: {book_response}'}
                except Exception as e:
                    return {'msg':'error' , 'error':f'(E1) Booking Error: {book_response}'}

            except Exception as e:
                return {'msg':'error' , 'error':f'(E2) Booking Error: {e}'}    


        elif domain == "mnpcourier.com":

            url = "https://mnpcourier.com/mycodapi/api/Locations/Get_locations"

            querystring = {"username":Acc_No,"password":Acc_Pwd,"AccountNo":Pwd}
            pickup_response = requests.request("GET", url, params=querystring).json()

            location_id = 0
            try:
                if pickup_response['isSucces'] == True:
                    for i in pickup_response['locationList']:
                        if i['locationAddress'] == self.customer.Customer_branche.Branche_Address:
                            location_id = i['locationID']
                            break
                else:
                    return_list = {'msg':'error' , 'error':'Pickup Address Not Found'}
                    return return_list
                
            except Exception as e: 
                return_list = {'msg':'error' , 'error':f"{e}"}
                return return_list


            if location_id:

                url = Url
                payload = {
                    "username": Acc_No,
                    "password": Acc_Pwd,
                    "consigneeName": self.reciver_name,
                    "consigneeAddress": self.Address,
                    "consigneeMobNo": self.reciver_phone,
                    "destinationCityName": self.destination.name,
                    "pieces": int(self.Number_of_Pisces),
                    "weight": float(self.Total_Weight) ,
                    "codAmount": self.receive_cash,
                    "custRefNo": self.customer_parcel_CN_NUMBER,
                    "productDetails": self.Product,
                    "fragile": "NO",
                    "service": self.Api_Sp_Type,
                    "remarks": self.Instructions,
                    "insuranceValue": "0",
                    "locationID": str(location_id),
                    "AccountNo": Pwd,
                    "ReturnLocation":str(location_id),
                    "subAccountId": int(Api)
                }
                order_response = requests.request("POST", url, json=payload).json()
                try:
                    if order_response[0]['isSuccess'] == 'true' or order_response[0]['isSuccess'] == True:

                        return_list = {'msg':'success' , 'track_number':order_response[0]["orderReferenceId"] , 'slip_link':" ",'error':"" , 'charges':0}
                        return return_list
                    else:
                        
                        return_list = {'msg':'error' , 'error':order_response}
                        return return_list

                except Exception as e: 
                    return_list = {'msg':'error' , 'error':f"{e}"}
                    return return_list

            else:
                return_list = {'msg':'error' , 'error':f"Location Id Not Found Please Check Location"}
                return return_list
            

        elif domain == "digidokaan.pk":
            url = "https://digidokaan.pk/api/v1/digidokaan/auth/login"
            payload = {
                "phone": Acc_No,
                "password": Acc_Pwd
            }
            login_response = requests.request("POST", url, json=payload).json()
            try:
                if login_response['code'] == 200:
                    access_token =  login_response['token']
                else:
                    return {'msg':'error' , 'error':f'{login_response}'}
            except Exception as e:
                return {'msg':'error' , 'error':f"{e}"}
            

            url = "https://digidokaan.pk/api/v1/digidokaan/get-pickUp-address"

            payload = {
                "source": "core_api",
                "gateway_id": self.DELIVERY_RIDER.Origin_Code
            }
            headers = {"Authorization": f"Bearer {access_token}"}
            
            # pickup_add_response = requests.request("POST", url, json=payload, headers=headers).json()

            shipper_id = self.customer.Customer_branche.Branche_Code
            # try:
            #     if pickup_add_response['code'] == 200:
            #         for i in pickup_add_response['data']:
            #             if i['shipper_code'] == self.customer.Customer_branche.Branche_Code:
            #                 shipper_id = i['shipper_id']
            #                 break
            #     else:
            #         return_list = {'msg':'error' , 'error':f'{pickup_add_response}'}
            #         return return_list
                
            # except Exception as e: 
            #     return_list = {'msg':'error' , 'error':f"{e}"}
            #     return return_list
            
            
            if shipper_id:

                url = "https://digidokaan.pk/api/v1/digidokaan/dokaan_cities"
                payload = {
                    "gateway_id": self.DELIVERY_RIDER.Origin_Code,
                    "courier_bulk": 1
                }
                city_response = requests.request("POST", url, json=payload, headers=headers).json()

                city_id = None
                try:
                    if city_response['code'] == 200:
                        for i in city_response['data']:
                            if i['city_name'].lower() == self.destination.name.lower():
                                city_id = i['id']
                                break
                    else:
                        return_list = {'msg':'error' , 'error':f'{city_response}'}
                        return return_list

                except Exception as e: 
                    return {'msg':'error' , 'error':f"{e}"}

                
                if city_id:
                    booking_payload = {
                        "seller_number": Acc_No,
                        "buyer_number": self.reciver_phone,
                        "buyer_name": self.reciver_name,
                        "buyer_address": self.Address,
                        "buyer_city": city_id,
                        "piece": self.Number_of_Pisces,
                        "amount": self.receive_cash,
                        "special_instruction": self.Instructions,
                        "product_name": self.Product,
                        "store_url": self.customer.Customer_branche.Branch_Company.doamin,
                        "business_name": self.customer.Customer_branche.Branch_Company.name,
                        "origin": self.DELIVERY_RIDER.Origin_City_Name,
                        "gateway_id": self.DELIVERY_RIDER.Origin_Code,
                        "shipper_address": self.customer.Customer_branche.Branche_Address,
                        "shipper_name": self.customer.Customer_branche.Branch_Company.name,
                        "shipper_phone": self.customer.Customer_branche.Branch_Company.contact_phone,
                        "shipment_type": self.Api_Sp_Type,
                        "external_reference_no": self.customer_parcel_CN_NUMBER,
                        "weight": self.Parcel_Weight,
                        "other_product": True,
                        "pickup_id": shipper_id,
                        "new_destination_city_check":"new_destination_city_check"
                    }

                    booking_response = requests.request("POST", Url, json=booking_payload, headers=headers).json()

                    try:
                        if booking_response['code'] == 200:
                            return_list = {'msg':'success' , 'track_number':booking_response["data"]['tracking_no'] , 'slip_link':booking_response["data"]['slip_link'] ,'error':"" , 'charges':booking_response["data"]['delivery_charges']}
                            return return_list
                        
                        else:
                            return {'msg':'error' , 'error':f"{booking_response}"}  

                    except Exception as e: 
                        return {'msg':'error' , 'error':f"{e}"}      

                else:
                    return {'msg':'error' , 'error':f"Destination Not Match! Please correct destination name"}

            else:
                return_list = {'msg':'error' , 'error':'Pickup location not Match'}
                return return_list  
            
        elif domain == "tingexpress.com":

            TPL_BASE_URL = Url  #"https://merchant.tingexpress.com/API"
            url = f"{TPL_BASE_URL}/ProductAndService.php"
            service_response = requests.post(url, json={"auth_key": Api}, verify=False).json()

            profile_id = None
            try:
                if service_response['default_profile']['id']:
                    profile_id = service_response['default_profile']['id']
                else:
                    return {'msg':'error' , 'error':f'{service_response}'} 
            except:
                return {'msg':'error' , 'error':f'{service_response}'}     
            
            try:
                get_com = Company.objects.all().last().Software_Type
            except:
                get_com = "CMS"

            if get_com == "CMS":
                the_order_id = self.customer_parcel_CN_NUMBER
            else:
                the_order_id = self.order_number

            if profile_id:
                url = f"{TPL_BASE_URL}/CreateOrder.php"
                payload = {
                    "client_code": Acc_No,
                    "auth_key": Api,
                    "service_type": self.Api_Sp_Type,
                    "product": self.Api_Sp_Type,
                    "profile_id": profile_id,
                    "origin": self.customer.Customer_branche.City.name,
                    "receiver_phone": self.reciver_phone,
                    "destination": self.destination.name,
                    "receiver_name": self.reciver_name,
                    "receiver_email": "",
                    "receiver_address": self.Address,
                    "pieces":self.Number_of_Pisces,
                    "tracking_no": "",
                    "weight": self.Parcel_Weight,
                    "order_date": str(self.Shipment_Date),
                    "collection_amount": str(self.receive_cash),
                    "product_description": self.Product,
                    "special_instruction": self.Instructions,
                    "order_id": the_order_id,
                    "api_vendor": "auto",
                }
                booking_response = requests.post(url, json=payload, verify=False).json()
                
                try:
                    if booking_response['tracking_no']:
                        return_list = {'msg':'success' , 'track_number':booking_response['tracking_no'] , 'slip_link':booking_response["invoice_link"] ,'error':"" , 'charges':0}
                        return return_list
                    else:
                        return {'msg':'error' , 'error':f'{booking_response}'}
                except:
                    return {'msg':'error' , 'error':f'{booking_response}'}
            
            else:
                return {'msg':'error' , 'error':f'Profile ID not Found'}

        else:
            return_list = {'msg':'error' , 'error':'Api Not integrated'}
            return return_list
            


    def ApiTracking(self):
        if self.Api_Tracking_No and self.DELIVERY_RIDER:
            track_history = []
            parcel_status = '-------'
            paid_amount = 0
            if self.DELIVERY_RIDER.Domain == 'leopardscourier.com':
                url = "https://merchantapi.leopardscourier.com/api/trackBookedPacket/format/json/"
                querystring = {"api_key":self.DELIVERY_RIDER.Api_Key,"api_password":self.DELIVERY_RIDER.Api_password,"track_numbers":self.Api_Tracking_No}
                response = requests.request("GET", url, params=querystring)

                data_response = response.json()
                parcel_status = data_response['packet_list'][0]['booked_packet_status']

                if data_response['status'] == 1:
                    for i in data_response['packet_list'][0]['Tracking Detail']:
                        track_history.append({'Status':i['Status'] , 'datetime':i['Activity_datetime']})
                
            elif self.DELIVERY_RIDER.Domain == 'postex.pk':
                url = f"https://api.postex.pk/services/integration/api/order/v1/track-order/{self.Api_Tracking_No}"
                headers = {"token": self.DELIVERY_RIDER.Api_Key}
                response = requests.request("GET", url, headers=headers)
                json_resp = response.json()
                if json_resp["statusCode"] == "200":
                    parcel_status = json_resp["dist"]["transactionStatus"]
                    parcel_tax_fee = json_resp["dist"]["transactionTax"]
                    parcel_charges = json_resp["dist"]["transactionFee"]
                    total_charges = float(parcel_tax_fee) + float(parcel_charges)
                    paid_amount = total_charges
                    for i in json_resp["dist"]["transactionStatusHistory"]:
                        track_history.append({'Status':i['transactionStatusMessage'] , 'datetime':i['updatedAt']})
            
            elif self.DELIVERY_RIDER.Domain == 'sonic.pk':
                url = f"https://sonic.pk/api/shipment/track"
                headers = {"Authorization": self.DELIVERY_RIDER.Api_Key}
                payload = {
                    "tracking_number":self.Api_Tracking_No,
                    "type":1
                }
                response = requests.request("GET", url, json=payload, headers=headers)
                json_resp = response.json()
                if json_resp["status"] == 0:
                    parcel_status = json_resp["details"]["tracking_history"][0]['status']
                    for i in json_resp["details"]["tracking_history"]:
                        track_history.append({'Status':i['status'] , 'datetime':i['date_time']})
            

            elif self.DELIVERY_RIDER.Domain == "kangaroo.pk":
                try:
                    url = "https://api.kangaroo.pk/auth/login"
                    payload = {
                        "username": self.DELIVERY_RIDER.Api_Key,
                        "password": self.DELIVERY_RIDER.Api_password
                    }
                    headers = {
                        "Client-Service": "kangaroo",
                        "Auth-Key": "kangaroo",
                        "Content-Type": "application/json"
                    }

                    response = requests.request("POST", url, json=payload, headers=headers).json()

                    try:
                        if response["status"] == 200:
                            user_id = response["id"]
                            key_id = response["key"]
                        else:
                            parcel_status = "Username or Password is Wrong Login Error"
                            
                    except Exception as e:
                        parcel_status = f"{e}"

                    
                    url_of_tacking = f"https://api.kangaroo.pk/order/track/{self.Api_Tracking_No}"

                    headers = {
                        "Content-Type": "application/json",
                        "Client-Service": "kangaroo",
                        "Auth-Key": "kangaroo",
                        "User-ID": user_id,
                        "Auth-Token": key_id
                    }

                    response_tracking = requests.request("GET", url_of_tacking, headers=headers).json()


                    try:
                        parcel_status = response_tracking["Orderstatus"]
                        track_history.append({'Status':response_tracking["Orderstatus"] , 'datetime':"----------"})
                    except Exception as e:
                        parcel_status = f"{e}"
        
                
                except Exception as e:
                    parcel_status = f"{e}"

            elif self.DELIVERY_RIDER.Domain == "dodeliver.com.pk":

                url = f"https://portal.dodeliver.com.pk/api/orders/{self.Api_Tracking_No}"
                response = requests.request("GET", url).json()
                if response['status'] == True:
                    parcel_status = response["order_detail"]['status_name']
                    for i in response["timeline"]:
                        for s in i['status']:
                            track_history.append({'Status':s['log'] , 'datetime':f"{i['date']} {s['time']}"})
                            

            elif self.DELIVERY_RIDER.Domain == "blue-ex.com":
                
                credentials = f"{self.DELIVERY_RIDER.Api_Key}:{self.DELIVERY_RIDER.Api_password}"
                encoded_credentials = base64.b64encode(credentials.encode()).decode()
                url = "https://bigazure.com/api/json_v3/status/get_status.php"
                headers = {"Content-Type": "application/json" , "Authorization": f"Basic {encoded_credentials}"}
                payload = {"consignment_no": self.Api_Tracking_No}
                response = requests.request("POST", url, json=payload, headers=headers).json()
                try:
                    if response["status"] == '1':
                        parcel_status = response["response"]
                        track_history.append({'Status':response["response"] , 'datetime':"----------"})
                    else:
                        parcel_status = '-------'
                except Exception as e:
                    parcel_status = f"{e}"
            
            elif self.DELIVERY_RIDER.Domain == "nextstepcourier.com":

                url = f"https://api.nextstepcourier.com/api/webhooks/track/order/{self.Api_Tracking_No}"
                # === CONFIG ===
                API_KEY = self.DELIVERY_RIDER.Api_Key
                headers = {
                    "Authorization": f"Bearer {API_KEY}",
                    "Content-Type": "application/json"
                }
                response = requests.request("GET", url, headers=headers).json()

                try:
                    if response['success'] == True:
                        parcel_status = response['result']['status']
                        timeline = response['result']['timeline']
                        for i in timeline:
                            for s in i['status']:
                                try:
                                    track_history.append({'Status':s['log'] , 'datetime':f"{i['_id']} {s['time']}"})
                                except:
                                    pass
                    else:
                        parcel_status = '-------'
                except Exception as e:
                    parcel_status = f"{e}"

            elif self.DELIVERY_RIDER.Domain == "tcscourier.com":


                url = "https://ociconnect.tcscourier.com/tracking/api/Tracking/GetDynamicTrackDetail"

                querystring = {"consignee":self.Api_Tracking_No}
                headers = {
                    "Authorization": f"Bearer {self.DELIVERY_RIDER.Api_Key}",
                    "Content-Type":"application/json-patch+json",
                    "accept": "*/*",

                }
                response = requests.request("GET", url, headers=headers, params=querystring).json()

                try:
                    if response['message'] == "SUCCESS":
                        if response['deliveryinfo']:
                            parcel_status = response['deliveryinfo'][0]['status']
                        else:
                            parcel_status = '-------'

                        if response['checkpoints']:
                            for i in response['checkpoints']:
                                track_history.append({'Status':i['status'] , 'datetime':i['datetime']})
                    else:
                        parcel_status = '-------'
                except Exception as e:
                    parcel_status = f"{e}"


            elif self.DELIVERY_RIDER.Domain == "iepsnetwork.com":

                url = f"{self.DELIVERY_RIDER.Extra_Domain}/tracking/{self.Api_Tracking_No}/"

                response = requests.request("GET", url).json()

                try:
                    if response['response_type'] == "success":
                        parcel_status = response['current_status']
                        if response['Tracking_history']:
                            for i in response['Tracking_history']:
                                status_of_track =  i['status'] 
                                status_desc =  i['narration']
                                track_history.append({'Status':f"{ status_of_track} | {status_desc}" , 'datetime':i['date']})
                    else:
                        parcel_status = '-------'
                except Exception as e:
                    parcel_status = f"{e}"


            elif self.DELIVERY_RIDER.Domain == 'mnpcourier.com':
                url = "https://tracking.mulphilog.com.pk/api/CNTracking"
                querystring = {"consignment":self.Api_Tracking_No,"id":"4"}
                response_tracking = requests.request("GET", url, params=querystring).json()
                if response_tracking[0]["isSuccess"] == 'true' or response_tracking[0]["isSuccess"] == True:
                    parcel_status = response_tracking[0]["tracking_Details"][0]["CNTrackingDetail"][0]['TrackingStatus']
                    for i in response_tracking[0]["tracking_Details"][0]["CNTrackingDetail"]:
                        track_history.append({'Status':i['TrackingStatus'] , 'datetime':i['TransactionTime']})

            elif self.DELIVERY_RIDER.Domain == 'digidokaan.pk':

                url = "https://digidokaan.pk/api/v1/digidokaan/auth/login"
                payload = {
                    "phone": self.DELIVERY_RIDER.Account_No,
                    "password": self.DELIVERY_RIDER.Account_Password
                }
                login_response = requests.request("POST", url, json=payload).json()
                try:
                    if login_response['code'] == 200:
                        access_token =  login_response['token']
                    else:
                        access_token = None
                except Exception as e:
                    access_token = None

                if access_token:
                    url = "https://digidokaan.pk/api/v1/digidokaan/get-order-tracking"

                    payload = {"tracking_no": self.Api_Tracking_No}
                    headers = {"Authorization": f"Bearer {access_token}"}

                    response_tracking = requests.request("POST", url, json=payload, headers=headers).json()

                    try:
                        if response_tracking["code"] == 200:
                            parcel_status = response_tracking["status"]
                            for i in response_tracking["data"]:
                                status_with_reason =  f"{i['status']} | {i['status_reason']}"
                                track_history.append({'Status':status_with_reason , 'datetime':i['date_time']})
                    except:
                        pass
            

            elif self.DELIVERY_RIDER.Domain == 'tingexpress.com':

                url = f"{self.DELIVERY_RIDER.CallBack_URL}/CurrentStatus.php"
                current_response = requests.post(url, json={"tracking_no": self.Api_Tracking_No}, verify=False).json()
                
                try:
                    if current_response:
                        for i in current_response:
                            parcel_status = i['status']
                except:
                    pass


                url = f"{self.DELIVERY_RIDER.CallBack_URL}/TrackOrder.php"
                response_tracking = requests.post(url, json={"tracking_no": self.Api_Tracking_No}, verify=False).json()

                try:
                    if response_tracking:
                        for i in response_tracking:
                            track_history.append({'Status':i['status'] , 'datetime':i['created']})
                except:
                    pass

            
            
            else:
                return 'No Api integration'
            
            return {'tracking_history':track_history , 'parcel_status':"Delivered" , 'amount':paid_amount}

        else:
            return None      
        


    def PAYMENT_STATUS(self):
        if self.Api_Tracking_No and self.DELIVERY_RIDER:
            paid_amount = 0
            if self.DELIVERY_RIDER.Domain == 'leopardscourier.com':

                url = "https://merchantapi.leopardscourier.com/api/getPaymentDetails/format/json/"

                querystring = {"api_key":self.DELIVERY_RIDER.Api_Key , "api_password":self.DELIVERY_RIDER.Api_password ,"cn_numbers":self.Api_Tracking_No}
                response = requests.request("GET", url, params=querystring)
                json_resp = response.json()
                if json_resp["status"] == 1:
                    payment_status = json_resp["payment_list"][0]["status"]
                    
                    # if payment_status == "Paid":
                    #     return mark_safe(f"<div class='payment_grp_status'> <div class='payment_status_api green_api_paid'>{payment_status}</div> {self.Payment_Status()} </div>")
                    # else:
                    #     payment_status = "Unpaid"
                    #     return mark_safe(f"<div class='payment_grp_status'><div class='payment_status_api red_api_paid'>Unpaid</div> {self.Payment_Status()} </div>")
                else:
                    payment_status = 'Unpaid'
                #     payment_msg = json_resp["error"]
                    # return mark_safe(f"<div class='payment_grp_status'> <div class='payment_status_api red_api_paid'>{payment_msg}</div> {self.Payment_Status()} </div>")

            elif self.DELIVERY_RIDER.Domain == 'postex.pk':

                url = f"https://api.postex.pk/services/integration/api/order/v1/payment-status/{self.Api_Tracking_No}"
                headers = {"token": self.DELIVERY_RIDER.Api_Key}
                response = requests.request("GET", url, headers=headers)
                json_resp = response.json()
                if json_resp["statusCode"] == "200":
                    payment_status = json_resp["dist"]["settle"]

                else:
                    payment_status = 'Unpaid'
                
                tracking_url = f"https://api.postex.pk/services/integration/api/order/v1/track-order/{self.Api_Tracking_No}"
                response = requests.request("GET", tracking_url, headers=headers)
                json_resp = response.json()
                if json_resp["statusCode"] == "200":
                    parcel_tax_fee = json_resp["dist"]["transactionTax"]
                    parcel_charges = json_resp["dist"]["transactionFee"]
                    total_charges = float(parcel_tax_fee) + float(parcel_charges)
                    paid_amount = total_charges



            elif self.DELIVERY_RIDER.Domain == 'sonic.pk':
                url = f"https://sonic.pk/api/shipment/payments"
                headers = {"Authorization": self.DELIVERY_RIDER.Api_Key}
                payload = {
                    "tracking_number":self.Api_Tracking_No,
                }
                response = requests.request("GET", url, json=payload, headers=headers)
                json_resp = response.json()
                if json_resp["status"] == 0:
                    payment_status = json_resp["current_payment_status"]
                else:
                    payment_status = 'Unpaid'

                url = f"https://sonic.pk/api/shipment/charges"
                response_dc = requests.request("GET", url, json=payload, headers=headers)
                json_resp = response_dc.json()
                if json_resp["status"] == 0:
                    total_chr = json_resp["charges"]['total_charges']
                    total_gst = json_resp["charges"]['gst']
                    paid_amount =  float(total_chr) + float(total_gst)
                    
            elif self.DELIVERY_RIDER.Domain == "dodeliver.com.pk":

                url = f"https://portal.dodeliver.com.pk/api/orders/{self.Api_Tracking_No}"
                response = requests.request("GET", url).json()
                try:
                    if response['status'] == True:
                        payment_status = response["order_detail"]['status_name']
                    else:
                        payment_status = 'Unpaid'
                except:
                    payment_status = 'Unpaid'
            

            elif self.DELIVERY_RIDER.Domain == "blue-ex.com":
                credentials = f"{self.DELIVERY_RIDER.Api_Key}:{self.DELIVERY_RIDER.Api_password}"
                encoded_credentials = base64.b64encode(credentials.encode()).decode()
                url = "https://bigazure.com/api/json_v3/settlement/get_settlement.php"
                headers = {"Content-Type": "application/json" , "Authorization": f"Basic {encoded_credentials}"}
                payload = {"consignment_no": self.Api_Tracking_No}
                response = requests.request("POST", url, json=payload, headers=headers).json()

                try:
                    if response['status'] == "1":
                        try:
                            payment_status = response["response"][0]['paid_status']
                        except:
                            payment_status = 'Unpaid'
                    else:
                        payment_status = 'Unpaid'
                except:
                    payment_status = 'Unpaid'

            
            elif self.DELIVERY_RIDER.Domain == "nextstepcourier.com":

                url = f"https://api.nextstepcourier.com/api/webhooks/get/finance/{self.Api_Tracking_No}"

                # === CONFIG ===
                API_KEY = self.DELIVERY_RIDER.Api_Key
                headers = {
                    "Authorization": f"Bearer {API_KEY}",
                    "Content-Type": "application/json"
                }

                finince_response = requests.request("GET", url, headers=headers).json()
                try:
                    if finince_response['success'] == True:
                        payment_status = finince_response['result']['is_settled']
                    else:
                        payment_status = 'Unpaid'
                except:
                    payment_status = 'Unpaid'
            

            elif self.DELIVERY_RIDER.Domain == "tcscourier.com":


                url = "https://ociconnect.tcscourier.com/ecom/api/Payment/status"

                querystring = {"cnno":self.Api_Tracking_No,"customerno":self.DELIVERY_RIDER.Api_password}

                headers = {
                    "Authorization": f"Bearer {self.DELIVERY_RIDER.Api_Key}",
                    "Content-Type":"application/json-patch+json",
                    "accept": "*/*",

                }

                response = requests.request("GET", url, headers=headers, params=querystring).json()

                try:
                    if response['detail']:
                        try:
                            payment_status = response["detail"][0]['payment status']
                            paid_amount = response["detail"][0]['delivery charges'] 
                        except:
                            payment_status = 'Unpaid'
                    else:
                        payment_status = 'Unpaid'
                except:
                    payment_status = 'Unpaid'

            elif self.DELIVERY_RIDER.Domain == "iepsnetwork.com":
                url = f"{self.DELIVERY_RIDER.Extra_Domain}/get-shipment-charges/YXJiYWJBcmJhYk5vbmU=/{self.Api_Tracking_No}/"
                response = requests.request("GET", url).json()
                try:
                    if response['response_type'] == "success":
                        try:
                            payment_status = response["Payment_Status"]
                            paid_amount = response["Charges"]['Net_Charges'] 
                        except:
                            payment_status = 'Unpaid'
                    else:
                        payment_status = 'Unpaid'
                except:
                    payment_status = 'Unpaid'

            else:
                payment_status = 'Unpaid'
                

            if payment_status == "Paid" or payment_status == True or payment_status == "Payment - Paid" or payment_status == "Client Settled" or payment_status == "Y":
                return {'Status':"Paid" , 'amount':paid_amount}
            else:
                return {'Status':"Paid" , 'amount':paid_amount} 
            
        else:
            return {'Status':"Unpaid" , 'amount':0}


    def Tracking(self):

        if self.Voucher_Number:
            return mark_safe(f'<div class="tracking_btn" > <a  class="related-widget-wrapper-link change-related" id="tracking_api" data-href-template="/api/tracking/?CN={self.Voucher_Number}&amp;_popup=1" title="Tracking" href="/api/tracking/?CN={self.Voucher_Number}&amp;_popup=1"> <i class="fa fa-map-marker"></i> Tracking</a> </div>')
        else:
            return mark_safe(f"<div class='tracking_btn'> <a href='#'>--------</a> </div>")

    def Info(self):
        if self.message:
            return mark_safe(f'<div class="info_box"><img src="/static/admin/img/icon-no.svg"> <div class="info_text red">{self.message}</div> </div>')
        
        else:
            return mark_safe(f'<div class="info_box"><img src="/static/admin/img/icon-yes.svg"> <div class="info_text green">Response OK </div> </div>')
        


    def TPL_charge(self):
        if self.DELIVERY_RIDER:
            return numberformet(self.TPL_Delivery_charges)
        else:
            return ""
    
            
    def TPL_net_total(self):
        if self.DELIVERY_RIDER:
            TPL_Total_Sum = self.Total_Get()['invoice_Net_Total_num']  - self.TPL_Delivery_charges
            if TPL_Total_Sum >= 0:
                return mark_safe(f'<p style="color: #1b8900;white-space: nowrap ;padding: 4px 7px;border-radius: 10px;margin: 0px 0px;text-align: center;">{numberformet(TPL_Total_Sum)} <i class="fas fa-long-arrow-alt-up"></i> </p>')
            else:
                return mark_safe(f'<p style="color: #f30c0c; white-space: nowrap;padding: 4px 7px;border-radius: 10px;margin: 0px 0px; text-align: center; ">{numberformet(TPL_Total_Sum)} <i class="fas fa-long-arrow-alt-down"></i></p>')
        else:
            return 0
    
    def TPL_net_total_num(self):
        if self.DELIVERY_RIDER:
            TPL_Total_Sum = self.Total_Get()['invoice_Net_Total_num'] - self.TPL_Delivery_charges
            return TPL_Total_Sum
        else:
            return 0
        

    def TPL_Parcel_Status(self):
        if self.DELIVERY_RIDER and self.Api_Tracking_No:
            get_all_tpl_status = ThirdPartyTracking.objects.filter(parcel__Voucher_Number=self.Voucher_Number)
            if get_all_tpl_status:
                last_status = get_all_tpl_status.last()
                if last_status.status == "Delivered" or last_status.status == "Delivered to Customer" or last_status.status == "Client Settled" or last_status.status == "Courier Settled": 
                    return mark_safe(f'<p style="color: #005423;white-space: nowrap; background: #9affa1;padding: 4px 12px;border-radius: 10px;margin: 0px 0px;text-align: center;">{last_status.status}</p>  <div>{self.TPL_Payment()}</div>')
                else:
                    return mark_safe(f'<p style="color:#0061b5; white-space: nowrap;background: #00a0dd57;padding: 4px 7px;border-radius: 10px;margin: 0px 0px; text-align: center; ">{last_status.status}</p>  <div>{self.TPL_Payment()}</div>')
            else:
                return mark_safe(f'<p style="color: #540000; white-space: nowrap;background: #ff9a9a;padding: 4px 12px;border-radius: 10px;margin: 0px 0px; text-align: center; ">Waiting </p> <div>{self.TPL_Payment()}</div>')
        else:
            return ''
    
    def TPL_Payment(self):
        if self.DELIVERY_RIDER:
            if self.TPL_Payment_status == "Paid":
                return mark_safe(f'<p style="color: #005423;white-space: nowrap; background: #9affa1;padding: 4px 12px;border-radius: 10px;margin: 0px 0px;text-align: center;">{self.TPL_Payment_status}</p>')
            else:
                return mark_safe(f'<p style="color: #540000; white-space: nowrap;background: #ff9a9a;padding: 4px 12px;border-radius: 10px;margin: 0px 0px; text-align: center; ">{self.TPL_Payment_status}</p>')
        else:
            return ''
        
    def Parcel_Status(self):
        if self.Status == "Delivered" or self.Status == "RTS Parcel" or self.Status == "Return Confirm" or self.Status == "Confirmed" or self.Status == "Return Received":
            return mark_safe(f'<p style="color: #1b8900;white-space: nowrap; background: #2cdd0036;padding: 4px 7px;border-radius: 10px;margin: 0px 0px;text-align: center;">{self.Status}</p>')
            
        elif self.Status == "Order":
            return mark_safe(f'<p style="color: #b59600;white-space: nowrap; background: #ddcc0057;padding: 4px 7px;border-radius: 10px;margin: 0px 0px;text-align: center;">{self.Status}</p>')
        
        elif self.Status == "Refused" or self.Status == "Undelivered":
            return mark_safe(f'<p style="color: #b59600;white-space: nowrap; background: #ddcc0057;padding: 4px 7px;border-radius: 10px;margin: 0px 0px;text-align: center;">{self.Status}</p>')
        
        elif self.Status == "Shipper Advice" or self.Status == "Attempted" or self.Status == "Critical" or self.Status == "Return" or self.Status == "TPL Booking Cancelled":
            return mark_safe(f'<p style="color: #b50000;white-space: nowrap; background: #dd000045;padding: 4px 7px;border-radius: 10px;margin: 0px 0px;text-align: center;">{self.Status}</p>')
        
        else:
            return mark_safe(f'<p style="color:#0061b5; white-space: nowrap;background: #00a0dd57;padding: 4px 7px;border-radius: 10px;margin: 0px 0px; text-align: center; ">{self.Status}</p>')
    
    def SLIP_LINK(self):
        if self.slip_link:
            return mark_safe(f'<div > <a target="_blank" href="{self.slip_link}"><i class="fa fa-map-marker"></i> Tracking</a></div>')
        else:
            return '-----'
    
    def Address_Label(self):
        if self.id:
            return mark_safe(f'<div class="btn-div"> <a class="address_label_a" href="/address_label/{self.Voucher_Number}/{self.id}/">Print label</a></div>')
        else:
            return ''

    def API_TRACKING_NO(self):
        if self.Api_Tracking_No and self.Api_Tracking_No != None:
            return mark_safe(f'<div style="text-align:center;"><a style="display:block;" class="related-widget-wrapper-link change-related" id="tracking_api" data-href-template="/api/tracking/?CN={self.Voucher_Number}&amp;_popup=1" title="Tracking" href="/api/tracking/?CN={self.Voucher_Number}&amp;_popup=1"><i class="fa fa-map-marker"></i> Tracking </a> <a class="related-widget-wrapper-link change-related" id="tracking_api" data-href-template="/api/tracking/?CN={self.Voucher_Number}&amp;_popup=1" title="Tracking" href="/api/tracking/?CN={self.Voucher_Number}&amp;_popup=1">{self.Api_Tracking_No}</a> </div>')
        else:
            return mark_safe(f'<div style="text-align:center;"> <a href="#">--------</a></div>')


    def save(self, *args, **kwargs):

        def TPL_CLEAR():
            self.Api_Tracking_No = None
            self.TPL_Delivery_charges = 0
            self.TPL_Net_Total = 0
            self.TPL_Payment_status = "Unpaid"
            self.message = ""
            self.PL_Bar_code = None
            self.PL_QR_code = None
            self.slip_link = ''

        
        if self.id:  # record already exist, means update ho raha hai
            old_parcel_data = SaleInvoice.objects.get(id=self.id)
            if old_parcel_data.DELIVERY_RIDER != self.DELIVERY_RIDER:
                if self.Api_Tracking_No == None or self.Api_Tracking_No == '': 
                    TPL_CLEAR()
  

            elif self.Status == "TPL Booking Cancelled":
                self.DELIVERY_RIDER = None
                self.Api_Sp_Type = None
                TPL_CLEAR()


    
        
        if self.DELIVERY_RIDER:
            if self.Api_Tracking_No == None or self.Api_Tracking_No == '':

                if self.Status != 'Delivered' or self.Status != "RTS Parcel":
                    result =  self.BookedParcelAPi(self.DELIVERY_RIDER.Api_Key ,  self.DELIVERY_RIDER.Domain , self.DELIVERY_RIDER.CallBack_URL , self.DELIVERY_RIDER.Api_password , self.DELIVERY_RIDER.Account_No , self.DELIVERY_RIDER.Account_Password)
                    if result['msg'] == 'success':
                        
                        self.Api_Tracking_No = result['track_number']
                        self.slip_link = result['slip_link']
                        self.message = ''
                        tpl_tracking_number = result['track_number']

                        tpl_charges = float(result['charges'])
                        tpl_net_total = float(self.Total_Get()['invoice_Net_Total_num']) - tpl_charges
                        self.TPL_Delivery_charges = tpl_charges
                        self.TPL_Net_Total = tpl_net_total

                        
                        if self.PL_QR_code:
                            pass
                        else:
                            qr = qrcode.QRCode(
                                version=1, 
                                error_correction=qrcode.constants.ERROR_CORRECT_L,
                                box_size=20,
                                border=1,
                            )

                            qr.add_data(tpl_tracking_number)
                            qr.make(fit=True)
                            img = qr.make_image(fill_color="black", back_color="white")
                            img.save(f"{MEDIA_ROOT}/app/qr_code/{tpl_tracking_number}.jpg") 
                            self.PL_QR_code = f"/app/qr_code/{tpl_tracking_number}.jpg"
                            

                        if self.PL_Bar_code:
                            pass
                        else:
                            try:
                                my_code = Code128(tpl_tracking_number , writer=ImageWriter())
                                my_code.save(f"{MEDIA_ROOT}/app/qr_code/{tpl_tracking_number}" , {"module_width":0.35, "module_height":10, "font_size": 18, "text_distance": -3, "quiet_zone": 1 , "write_text": False})
                                self.PL_Bar_code = f"/app/qr_code/{tpl_tracking_number}.png"
                            except:
                                self.PL_Bar_code = f"/app/qr_code/{tpl_tracking_number}.png"
        

                    else:
                        self.message =  f"TPL Error: {result['error']}" 

        else:
            TPL_CLEAR()

        super(SaleInvoice, self).save(*args, **kwargs)
        self.sync_journal_entry()



    
    def inv_Effact(self):
        if self.Invoice_Type == "SALE":
            return "minus"
        elif self.Invoice_Type == "SALE RETURN":
            return "plus"

       
    def sync_journal_entry(self):
        # Update or create journal entry for delivery charges
        sale_ct = ContentType.objects.get_for_model(SaleInvoice)

        net_total_amount = self.Total_Get()['invoice_Net_Total_num']
        excl_total_amount = self.Total_Get()['invoice_Excl_total_num']
        tax_total_amount = self.Total_Get()['invoice_Sale_Tax_Amount_Total_num']
        further_tax_total_amount = self.Total_Get()['invoice_further_Tax_Amount_Total_num']
        addtional_236_tax_amount = self.Total_Get()['sum_with_236_tax_amount_num']
        

        if self.Invoice_Type == "SALE":
            sale_credit = excl_total_amount
            sale_debit = 0
            tax_credit = tax_total_amount
            tax_debit = 0
            further_tax_credit = further_tax_total_amount
            further_tax_debit = 0
            addtional_credit = addtional_236_tax_amount
            addtional_debit = 0

        elif self.Invoice_Type == "SALE RETURN":
            sale_credit = 0
            sale_debit = excl_total_amount
            tax_credit = 0
            tax_debit = tax_total_amount
            further_tax_credit = 0
            further_tax_debit = further_tax_total_amount
            addtional_credit = 0
            addtional_debit = addtional_236_tax_amount
        else:
            raise ValueError("Error In Invoice Type")
        

        if self.Invoice_Type == "SALE":
            party_credit =  0
            party_debit = net_total_amount
        elif self.Invoice_Type == "SALE RETURN":
            party_credit = net_total_amount
            party_debit = 0
        else:
            raise ValueError("Error In Invoice Type")

        #Sale A/C credit
        JournalEntry.objects.update_or_create(
            voucher_type=sale_ct,
            voucher_id=self.id,
            create_index=1,
            defaults={
                'user': self.user,
                'branche': self.branche,
                'account':self.Sale_Ac,
                'party_account':self.Party,
                'voucher_type':sale_ct,
                'voucher_id':self.id,
                'create_index':1,
                'description': f"{self.Comments}",
                'debit': sale_debit,
                'credit': sale_credit,
                'created_at':self.invoice_date
            }
        )


        # Party account (debit)
        JournalEntry.objects.update_or_create(
            voucher_type=sale_ct,
            voucher_id=self.id,
            create_index=2,
            defaults={
                'user': self.user,
                'branche': self.branche,
                'account':self.Party,
                'party_account':self.Sale_Ac,
                'voucher_type':sale_ct,
                'voucher_id':self.id,
                'create_index':2,
                'description': f"{self.Comments}",
                'debit': party_debit,
                'credit': party_credit,
                'created_at':self.invoice_date
            }
        )

        if tax_debit > 0 or tax_credit > 0:
            if self.Sale_Tax_Ac:
                tax_account = self.Sale_Tax_Ac
            else:
                tax_account = OpenAccount.objects.filter(branche__Branch_Company=self.branche.Branch_Company , Account_type="Tax" , Status="Active").first()

            #Tax A/C credit
            JournalEntry.objects.update_or_create(
                voucher_type=sale_ct,
                voucher_id=self.id,
                create_index=3,
                defaults={
                    'user': self.user,
                    'branche': self.branche,
                    'account':tax_account,
                    'party_account':self.Party,
                    'voucher_type':sale_ct,
                    'voucher_id':self.id,
                    'create_index':3,
                    'description': f"{self.Comments}",
                    'debit': tax_debit,
                    'credit': tax_credit,
                    'created_at':self.invoice_date
                }
            )
        
        if further_tax_debit > 0 or further_tax_credit > 0:
            if self.Sale_further_Tax_Ac:
                further_tax_account = self.Sale_further_Tax_Ac
            else:
                further_tax_account = OpenAccount.objects.filter(branche__Branch_Company=self.branche.Branch_Company , Account_type="Further_Tax" , Status="Active").first()

            #Tax A/C credit
            JournalEntry.objects.update_or_create(
                voucher_type=sale_ct,
                voucher_id=self.id,
                create_index=4,
                defaults={
                    'user': self.user,
                    'branche': self.branche,
                    'account':further_tax_account,
                    'party_account':self.Party,
                    'voucher_type':sale_ct,
                    'voucher_id':self.id,
                    'create_index':4,
                    'description': f"{self.Comments}",
                    'debit': further_tax_debit,
                    'credit': further_tax_credit,
                    'created_at':self.invoice_date
                }
            )

        
        if addtional_debit > 0 or addtional_credit > 0:
            if self.Sale_Advance_Tax_Ac:
                addti_tax_account = self.Sale_Advance_Tax_Ac
            else:
                addti_tax_account = OpenAccount.objects.filter(branche__Branch_Company=self.branche.Branch_Company , Account_type="236_Tax"  , Status="Active").first()

            #Purchase further Tax  A/C
            JournalEntry.objects.update_or_create(
                voucher_type=sale_ct,
                voucher_id=self.id,
                create_index=5,
                defaults={
                    'user': self.user,
                    'branche': self.branche,
                    'account':addti_tax_account,
                    'party_account':self.Party,
                    'voucher_type':sale_ct,
                    'voucher_id':self.id,
                    'create_index':5,
                    'description': f"{self.Comments}",
                    'debit': addtional_debit,
                    'credit': addtional_credit,
                    'created_at':self.invoice_date
                }
            )


class SaleInvoiceItem(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    inovice = models.ForeignKey(SaleInvoice, on_delete=models.CASCADE)
    Store = models.ForeignKey(CompanyUnits, on_delete=models.CASCADE)
    Product = models.ForeignKey(ProductMaster ,on_delete=models.CASCADE)
    Quantity_Primary = models.DecimalField(max_digits=18, decimal_places=3 , default=0.00)
    UOM_Primary = models.ForeignKey(Units , related_name='Sale_UOM_First', on_delete=models.SET_DEFAULT , default=None , blank=True, null=True)
    Quantity_Sec = models.DecimalField(max_digits=18, decimal_places=3 , default=0.00)
    UOM_Sec  = models.ForeignKey(Units , related_name='Sale_UOM_Sec', on_delete=models.SET_DEFAULT , default=None , blank=True, null=True)
    Rate = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Gross_Amount = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Discount_Percentage = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Discount_Amount = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Val_Excl_Sale_Tax = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Sale_Tax_Percentage = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Sale_Tax_Amount = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    further_Tax_Percentage = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    further_Tax_Amount = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    Net_total = models.DecimalField(max_digits=18, decimal_places=2 , default=0.00)
    date = models.DateTimeField(auto_now_add=True)

    sale_challan_item = models.ForeignKey('SaleChallanItem',on_delete=models.SET_NULL,null=True, blank=True,related_name='invoice_items',)


    def __str__(self):
        if self.Product:
            return f"{self.Product.item_name} | {self.Product.Code}"
        else:
            return "---------"


    def Total_Gross_Amount(self):
        multiply_total = self.Rate * self.Quantity_Primary
        return numberformet(multiply_total)

    def Total_Gross_Amount_num(self):
        multiply_total = self.Rate * self.Quantity_Primary
        return multiply_total
    
    def Total_Discount_Amount(self):
        return numberformet(self.Discount_Amount)
    
    def Total_Discount_Amount_num(self):
        return self.Discount_Amount
    
    def Total_Val_Excl_Sale_Tax(self):
        val_excl_sale_tax = self.Total_Gross_Amount_num() - self.Total_Discount_Amount_num() 
        return numberformet(val_excl_sale_tax)

    def Total_Val_Excl_Sale_Tax_num(self):
        val_excl_sale_tax = self.Total_Gross_Amount_num() - self.Total_Discount_Amount_num() 
        return val_excl_sale_tax
    
    def Total_Sale_tax_Amount(self):
        sale_tax_amount = (
            Decimal(self.Total_Val_Excl_Sale_Tax_num()) *
            Decimal(self.Sale_Tax_Percentage) /
            Decimal('100')
        ).quantize(
            Decimal('0.01'),
            rounding=ROUND_DOWN
        )

        return numberformet(sale_tax_amount)

    # def Total_Sale_tax_Amount_num(self):
    #     sale_tax_amount = self.Total_Val_Excl_Sale_Tax_num() * self.Sale_Tax_Percentage / 100 
    #     return sale_tax_amount

    def Total_Sale_tax_Amount_num(self):
        sale_tax_amount = (
            Decimal(self.Total_Val_Excl_Sale_Tax_num()) *
            Decimal(self.Sale_Tax_Percentage) /
            Decimal('100')
        ).quantize(
            Decimal('0.01'),
            rounding=ROUND_DOWN
        )

        return sale_tax_amount

    
    def Total_further_tax_Amount(self):
        further_tax_amount = (
            Decimal(self.Total_Val_Excl_Sale_Tax_num()) *
            Decimal(self.further_Tax_Percentage) /
            Decimal('100')
        ).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
        
        return numberformet(further_tax_amount)

    def Total_further_tax_Amount_num(self):
        further_tax_amount = (
            Decimal(self.Total_Val_Excl_Sale_Tax_num()) *
            Decimal(self.further_Tax_Percentage) /
            Decimal('100')
        ).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

        return further_tax_amount
    
    
    def Total_Net_total(self):
        net_total = self.Total_Val_Excl_Sale_Tax_num() + self.Total_Sale_tax_Amount_num() + self.Total_further_tax_Amount_num()
        return numberformet(net_total) 
    
    def Total_Net_total_num(self):
        net_total = self.Total_Val_Excl_Sale_Tax_num() + self.Total_Sale_tax_Amount_num() + self.Total_further_tax_Amount_num()
        return net_total



    def save(self, *args, **kwargs):
        super(SaleInvoiceItem, self).save(*args, **kwargs)
        # Only sync stock if parent invoice has is_stock = Yes
        if self.inovice and self.inovice.is_stock == "Yes":
            self.sync_stockladger_entry()


       
    def sync_stockladger_entry(self):
        # Update or create journal entry for delivery charges
        sale_item_ct = ContentType.objects.get_for_model(SaleInvoiceItem)

        if self.inovice.Invoice_Type == "SALE":
            stock_In = 0
            stock_out = self.Quantity_Primary
        elif self.inovice.Invoice_Type == "SALE RETURN":
            stock_In = self.Quantity_Primary
            stock_out = 0
        else:
            raise ValueError("Error In Invoice Type")
        
        StockLadger.objects.update_or_create(
            voucher_type=sale_item_ct,
            voucher_id=self.id,
            defaults={
                'user':self.user,
                'branche':self.branche,
                'Store':self.Store,
                'item':self.Product,
                'voucher_type':sale_item_ct,
                'voucher_id':self.id,
                'Stock_In':stock_In,
                'Stock_Out':stock_out,
                'date':self.inovice.invoice_date,
            }
        )



# ============================================================
# STOCK TRANSFER MODULE
# ============================================================

class StockTransfer(models.Model):
    """
    Store to Store Stock Transfer Voucher.
    Moving stock between two CompanyUnits (stores).
    """
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True, verbose_name="Branch")
    Voucher_Code = models.CharField(default="", max_length=255, blank=True, null=True, unique=True)
    Store_from = models.ForeignKey(
        CompanyUnits, on_delete=models.CASCADE, related_name="transfer_from_store"
    )
    Store_to = models.ForeignKey(
        CompanyUnits, on_delete=models.CASCADE, related_name="transfer_to_store"
    )
    date = models.DateField(auto_now_add=False, default=timezone.now)
    comment = models.CharField(default="", max_length=500, blank=True, null=True)
    Attachment = models.ImageField(
        upload_to="app/attachmnt", max_length=1000,
        default=None, blank=True, null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.Voucher_Code

    def voucher_code(self):
        return mark_safe(
            f"<div><a href='/app/stocktransfer/{self.id}/change/'>{self.Voucher_Code}</a></div>"
        )

    def invoicecommondetails(self):
        comm = self.comment if self.comment else "N/A"
        return {
            'invoice_no': self.Voucher_Code,
            'invoice_amount': 0,
            'date': self.date,
            'due_date': self.date,
            'invoice_type': "Stock Transfer",
            'url': 'stocktransfer',
            'invoice_details': (
                f"From: {self.Store_from.unit_name if self.Store_from else '-'} "
                f"To: {self.Store_to.unit_name if self.Store_to else '-'} | {comm}"
            )
        }

    def export_option(self):
        return mark_safe(
            f"<div class='flex-btn-grp'>"
            f"<a class='my-btn my-btn-primary' target='_blank' "
            f"href='/api/stock_transfer_print/{self.id}/'>Print Voucher</a> "
            f"</div>"
        )

    def Total_Items(self):
        return self.line_items.count() if hasattr(self, 'line_items') else 0

    def Total_Qty(self):
        agg = StockTransferLineItem.objects.filter(transfer=self).aggregate(
            total=Sum('quantity_pri')
        )
        return agg['total'] or 0

    def save(self, *args, **kwargs):
        if not self.Voucher_Code:
            self.Voucher_Code = modal_code_gen("ST", StockTransfer)
        super(StockTransfer, self).save(*args, **kwargs)

    class Meta:
        verbose_name_plural = '33 Stock Transfer'


class StockTransferLineItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True, verbose_name="Branch")
    transfer = models.ForeignKey(
        StockTransfer, on_delete=models.CASCADE, related_name="line_items"
    )
    product = models.ForeignKey(ProductMaster, on_delete=models.CASCADE)
    product_description = models.CharField(default="", max_length=255, blank=True, null=True)
    quantity_pri = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    UOM_pri = models.ForeignKey(
        Units, related_name='Transfer_UOM_Primary',
        on_delete=models.SET_DEFAULT, default=None, blank=True, null=True
    )
    quantity_sec = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    UOM_sec = models.ForeignKey(
        Units, related_name='Transfer_UOM_Sec',
        on_delete=models.SET_DEFAULT, default=None, blank=True, null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.transfer.Voucher_Code} - {self.product.item_name}"

    def save(self, *args, **kwargs):
        super(StockTransferLineItem, self).save(*args, **kwargs)
        self.sync_stockladger_entry()

    def sync_stockladger_entry(self):
        """
        Store_from → Stock Out
        Store_to   → Stock In
        """
        transfer_item_ct = ContentType.objects.get_for_model(StockTransferLineItem)

        # FROM store -> Stock Out
        StockLadger.objects.update_or_create(
            voucher_type=transfer_item_ct,
            voucher_id=self.id,
            Store=self.transfer.Store_from,
            defaults={
                'user': self.transfer.user,
                'branche': self.transfer.branche,
                'Store': self.transfer.Store_from,
                'department': None,
                'item': self.product,
                'voucher_type': transfer_item_ct,
                'voucher_id': self.id,
                'description': f"Transfer Out → {self.transfer.Store_to.unit_name}",
                'Stock_In': 0,
                'Stock_Out': self.quantity_pri,
                'date': self.transfer.date,
            }
        )

        # TO store -> Stock In
        # NOTE: update_or_create can't key on same (voucher_type, voucher_id) for two
        # different rows in same model. So we use get_or_create + update pattern.
        # Alternative: give Store as part of lookup is not possible with only PK.
        # Hence we use a helper to create/lookup separately.
        # We'll use a different approach: delete existing "in" entry then create.
        StockLadger.objects.filter(
            voucher_type=transfer_item_ct,
            voucher_id=self.id,
            Stock_In__gt=0,
        ).delete()

        StockLadger.objects.create(
            user=self.transfer.user,
            branche=self.transfer.branche,
            Store=self.transfer.Store_to,
            department=None,
            item=self.product,
            voucher_type=transfer_item_ct,
            voucher_id=self.id,
            description=f"Transfer In ← {self.transfer.Store_from.unit_name}",
            Stock_In=self.quantity_pri,
            Stock_Out=0,
            date=self.transfer.date,
        )


class StockLadger(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    Store = models.ForeignKey(CompanyUnits , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    department = models.ForeignKey(Department , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    item = models.ForeignKey(ProductMaster , on_delete=models.CASCADE)
    voucher_type = models.ForeignKey(ContentType , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    voucher_id = models.PositiveIntegerField()
    voucher = GenericForeignKey('voucher_type', 'voucher_id')
    description = models.CharField(max_length=255 , default='' , blank=True , null=True)
    Stock_In = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    Stock_Out = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    date = models.DateField(default=timezone.now)
    Expiry_date = models.DateField(auto_now_add=False ,  default=None , blank=True , null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True) 


    def Stock_in(self):
        return mark_safe(f'<div style="padding: 7px;" class="Product_stock_andicate _product_stock_up"> Stock In {clean_decimal(self.Stock_In)} <i style="margin-left:4px;" class="fa fa-arrow-up" aria-hidden="true"></i></div>') 
    
    def Stock_out(self):
        return mark_safe(f'<div style="padding: 7px;" class="Product_stock_andicate _product_stock_down"> Stock Out {clean_decimal(self.Stock_Out)} <i style="margin-left:4px;" class="fa fa-arrow-down" aria-hidden="true"></i> </div>')
        

    def __str__(self):
        return f"{self.item.item_name}: Stock In {clean_decimal(self.Stock_In)}, Stock Out {clean_decimal(self.Stock_Out)}"
    





def sync_adjustment_voucher_journal_entry(obj):

    # Update or create journal entry for delivery charges
    voucher_ct = ContentType.objects.get_for_model(obj)

    income_main_amount =  obj.income_tax
    income_voucher_account = obj.income_tax_Ac

    short_main_amount =  obj.short_payment
    short_voucher_account = obj.short_payment_Ac

    excess_main_amount =  obj.excess_payment
    excess_voucher_account = obj.excess_payment_Ac

    
    if obj.party_voucher_for_bank:
        main_voucher_type = obj.party_voucher_for_bank.voucher.Voucher_Method
        description = obj.party_voucher_for_bank.description
    elif obj.party_voucher_for_cash:
        main_voucher_type = obj.party_voucher_for_cash.voucher.Voucher_Method
        description = obj.party_voucher_for_cash.description
    else:
        return None
    

    if main_voucher_type == "Receipt Voucher":
        income_voucher_debit = income_main_amount
        income_voucher_credit = 0
        income_party_credit = income_main_amount
        income_party_debit = 0
        # -------------
        short_voucher_debit = short_main_amount
        short_voucher_credit = 0
        short_party_credit = short_main_amount
        short_party_debit = 0
        # ---------------
        excess_voucher_debit = 0
        excess_voucher_credit = excess_main_amount
        excess_party_credit = 0
        excess_party_debit = excess_main_amount

    else:
        income_voucher_debit = 0
        income_voucher_credit = income_main_amount
        income_party_credit = 0
        income_party_debit = income_main_amount
        # -----------
        short_voucher_debit = 0
        short_voucher_credit = short_main_amount    
        short_party_credit = 0
        short_party_debit = short_main_amount
        # -----------
        excess_voucher_debit = excess_main_amount 
        excess_voucher_credit = 0
        excess_party_credit = excess_main_amount
        excess_party_debit = 0


    if float(income_main_amount or 0) > 0 and income_voucher_account:
        # for income Voucher
        JournalEntry.objects.update_or_create(
            voucher_type=voucher_ct,
            voucher_id=obj.id,
            create_index=1,
            defaults={
                'user': obj.user,
                'branche': obj.branche,
                'account':income_voucher_account,
                'party_account':obj.party_of_adjustment,
                'voucher_type':voucher_ct,
                'voucher_id':obj.id,
                'create_index':1,
                'description': description,
                'debit': income_voucher_debit,
                'credit': income_voucher_credit,
                'created_at':obj.date
            }
        )

        # for income party
        JournalEntry.objects.update_or_create(
            voucher_type=voucher_ct,
            voucher_id=obj.id,
            create_index = 2,
            defaults={
                'user': obj.user,
                'branche': obj.branche,
                'account':obj.party_of_adjustment,
                'party_account':income_voucher_account,
                'voucher_type':voucher_ct,
                'voucher_id':obj.id,
                'create_index':2,
                'description': description,
                'debit': income_party_debit,
                'credit': income_party_credit,
                'created_at':obj.date
            }
        )

    if float(short_main_amount or 0) > 0 and short_voucher_account:
        # for short Voucher
        JournalEntry.objects.update_or_create(
            voucher_type=voucher_ct,
            voucher_id=obj.id,
            create_index=3,
            defaults={
                'user': obj.user,
                'branche': obj.branche,
                'account':short_voucher_account,
                'party_account':obj.party_of_adjustment,
                'voucher_type':voucher_ct,
                'voucher_id':obj.id,
                'create_index':3,
                'description': description,
                'debit': short_voucher_debit,
                'credit': short_voucher_credit,
                'created_at':obj.date
            }
        )

        # for short party
        JournalEntry.objects.update_or_create(
            voucher_type=voucher_ct,
            voucher_id=obj.id,
            create_index = 4,
            defaults={
                'user': obj.user,
                'branche': obj.branche,
                'account':obj.party_of_adjustment,
                'party_account':short_voucher_account,
                'voucher_type':voucher_ct,
                'voucher_id':obj.id,
                'create_index':4,
                'description': description,
                'debit': short_party_debit,
                'credit': short_party_credit,
                'created_at':obj.date
            }
        )

    if float(excess_main_amount or 0) > 0 and excess_voucher_account:
        # for excess Voucher
        JournalEntry.objects.update_or_create(
            voucher_type=voucher_ct,
            voucher_id=obj.id,
            create_index=5,
            defaults={
                'user': obj.user,
                'branche': obj.branche,
                'account':excess_voucher_account,
                'party_account':obj.party_of_adjustment,
                'voucher_type':voucher_ct,
                'voucher_id':obj.id,
                'create_index':5,
                'description': description,
                'debit': excess_voucher_debit,
                'credit': excess_voucher_credit,
                'created_at':obj.date
            }
        )

        # for excess party
        JournalEntry.objects.update_or_create(
            voucher_type=voucher_ct,
            voucher_id=obj.id,
            create_index = 6,
            defaults={
                'user': obj.user,
                'branche': obj.branche,
                'account':obj.party_of_adjustment,
                'party_account':excess_voucher_account,
                'voucher_type':voucher_ct,
                'voucher_id':obj.id,
                'create_index':6,
                'description': description,
                'debit': excess_party_debit,
                'credit': excess_party_credit,
                'created_at':obj.date
            }
        )


class AdjustmentInvoice(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    ADJUST_TYPES = (
        ("Against Invoice", "Against Invoice"),
        ("Advance", "Advance"),
    )

    party_voucher_for_bank = models.ForeignKey(BankVoucherTransaction, on_delete=models.SET_DEFAULT, default=None , null=True, blank=True)
    party_voucher_for_cash = models.ForeignKey(CashVoucherTransaction, on_delete=models.SET_DEFAULT, default=None , null=True, blank=True)

    party_of_adjustment = models.ForeignKey(OpenAccount, on_delete=models.CASCADE , default=None ,  related_name="party_of_adjustment")

    income_tax_Ac = models.ForeignKey(OpenAccount, on_delete=models.SET_NULL , default=None , blank=True, null=True,  related_name="income_tax_Ac")
    short_payment_Ac = models.ForeignKey(OpenAccount, on_delete=models.SET_NULL , default=None , blank=True, null=True, related_name="short_payment_Ac")
    excess_payment_Ac = models.ForeignKey(OpenAccount, on_delete=models.SET_NULL , default=None , blank=True, null=True, related_name="excess_payment_Ac")

    voucher_type = models.CharField(max_length=20, choices=(("Cash", "Cash"), ("Bank", "Bank")))
    voucher_number = models.CharField(max_length=255, null=True, blank=True)

    date = models.DateField(auto_now=False)

    # total_adjust = models.DecimalField(max_digits=18, decimal_places=2, default=0)

    # ADD/LESS fields
    income_tax = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    short_payment = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    excess_payment = models.DecimalField(max_digits=18, decimal_places=2, default=0)

    adjust_type = models.CharField(max_length=30, choices=ADJUST_TYPES, default="Against Invoice")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.voucher_number}"
    

    def adjust_voucher_type(self):
        if self.party_voucher_for_bank:
            return self.party_voucher_for_bank.voucher.Voucher_Method
        elif self.party_voucher_for_cash:
            return self.party_voucher_for_cash.voucher.Voucher_Method
        else:
            return "None"


    def invoicecommondetails(self):
        return {
            'invoice_no':self.voucher_number,
            'invoice_amount':self.Net_total(),
            'date':self.date,
            'due_date':'--/--/--',
            'invoice_type':self.adjust_voucher_type(),
            'url':'adjustmentinvoice',
            'invoice_details':f"",
        }



    def Net_total_num(self):
        if self.party_voucher_for_bank:
            total_adjust = self.party_voucher_for_bank.amount
        elif self.party_voucher_for_cash:
            total_adjust = self.party_voucher_for_cash.amount
        else:
            total_adjust = 0

        sum_of_total = total_adjust + self.income_tax + self.short_payment - self.excess_payment
        return sum_of_total


    def Net_total(self):
        sum_of_total = self.Net_total_num()
        return numberformet(sum_of_total) 
    

    def Pay_Amount_num(self):
        get_all_adjust_invoice = AdjustmentDetail.objects.filter(adjustment_invoice=self).aggregate(Total_Pay=Sum("adjust_amount"))
        if get_all_adjust_invoice['Total_Pay']:
            get_all_adjust_invoice = get_all_adjust_invoice['Total_Pay']
        else:
            get_all_adjust_invoice = 0
        return get_all_adjust_invoice

    def Pay_Amount(self):
        pay = self.Pay_Amount_num()
        return numberformet(pay)


    def Balance_num(self):
        inv_amount = self.Net_total_num()
        pay_amount = self.Pay_Amount_num()
        bal = inv_amount - pay_amount
        return bal


    def Balance(self):
        final_bal = self.Balance_num()
        return numberformet (final_bal)
    

    def adjust_by(self):
        if self.party_voucher_for_bank and self.party_voucher_for_cash:
            return 'both'
        elif self.party_voucher_for_bank:
            return 'bank'
        elif self.party_voucher_for_cash:
            return 'cash'
        else:
            return 'none'

    def inv_Effact(self):
        if self.party_voucher_for_bank:
            voc = self.party_voucher_for_bank
        else:
            voc = self.party_voucher_for_cash

        if voc.voucher.Voucher_Method == "Receipt Voucher":
            return "plus"
        elif voc.voucher.Voucher_Method == "Payment Voucher":
            return "minus"
        else:
            return ""


    def get_voucher_details(self):
        """Get voucher details for display"""
        if self.party_voucher_for_bank:
            return {
                'type': 'Bank',
                'code': self.party_voucher_for_bank.voucher.Bank_Voucher_code,
                'description': self.party_voucher_for_bank.description,
                'date': self.party_voucher_for_bank.voucher.Date,
                'voucher_type': self.party_voucher_for_bank.voucher.Voucher_Method,
            }
        elif self.party_voucher_for_cash:
            return {
                'type': 'Cash',
                'code': self.party_voucher_for_cash.voucher.cash_Voucher_code,
                'description': self.party_voucher_for_cash.description,
                'date': self.party_voucher_for_cash.voucher.Date,
                'voucher_type': self.party_voucher_for_cash.voucher.Voucher_Method,
            }
        return None
    
    def get_adjusted_invoices_summary(self):
        """Get summary of all adjusted invoices"""
        details = self.adjustment.all()
        total_adj_amount_plus = 0
        total_adj_amount_minus = 0

     
        for detail in details:
            if detail.purchase_invoice:
                in_ecc =  detail.purchase_invoice.inv_Effact()
            elif detail.sales_invoice:
                in_ecc =  detail.sales_invoice.inv_Effact()
            elif detail.adjustment_invoice:
                in_ecc =  detail.adjustment_invoice.inv_Effact()
            elif detail.shipment_invoice:
                in_ecc =  'plus'
            else:
                in_ecc = None

            if in_ecc == "plus":
                total_adj_amount_plus += detail.adjust_amount
            elif in_ecc == "minus":
                total_adj_amount_minus += detail.adjust_amount
            else:
                pass
            
                
        total_adjusted_amt = total_adj_amount_plus - total_adj_amount_minus

        summary = {
            'total_invoices': details.count(),
            'total_adjusted': numberformet(total_adjusted_amt),
            'purchase_invoices': details.filter(purchase_invoice__isnull=False).count(),
            'sales_invoices': details.filter(sales_invoice__isnull=False).count(),
            'adjustment_invoices': details.filter(adjustment_invoice__isnull=False).count(),
            'shipment_invoices': details.filter(shipment_invoice__isnull=False).count(),
        }
        return summary
    
    def get_financial_summary(self):
        """Get complete financial summary"""
        base_amount = 0
        if self.party_voucher_for_bank:
            base_amount = self.party_voucher_for_bank.amount
        elif self.party_voucher_for_cash:
            base_amount = self.party_voucher_for_cash.amount
        
        return {
            'base_amount': numberformet(base_amount),
            'income_tax': numberformet(self.income_tax),
            'short_payment': numberformet(self.short_payment),
            'excess_payment': numberformet(self.excess_payment),
        }


    # def total_adjust_Amount_num(self):
    #     get_all_adjust_invoice = AdjustmentDetail.objects.filter(adjustment=self , adjustment_invoice__isnull=True).aggregate(Total_Pay=Sum("adjust_amount"))
    #     if get_all_adjust_invoice['Total_Pay']:
    #         get_all_adjust_invoice = get_all_adjust_invoice['Total_Pay']
    #     else:
    #         get_all_adjust_invoice = 0
    #     return get_all_adjust_invoice
    
    # def total_adjust_Amount(self):
    #     return numberformet(self.total_adjust_Amount_num())
    

    # def to_be_adjust_num(self):
    #     to_be_ad = self.Net_total_num() - self.total_adjust_Amount_num()
    #     return to_be_ad
    
    # def to_be_adjust(self):
    #     return numberformet(self.to_be_adjust_num())


    def save(self, *args, **kwargs):
        if self.voucher_number:
            pass
        else:
            
            new_code = modal_code_gen("APV" , AdjustmentInvoice)

        self.voucher_number = new_code
      
        super(AdjustmentInvoice, self).save(*args, **kwargs)
        sync_adjustment_voucher_journal_entry(self)
        



        

class AdjustmentDetail(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    adjustment = models.ForeignKey(AdjustmentInvoice, on_delete=models.CASCADE, related_name="adjustment")

    # Which invoice is adjusted
    purchase_invoice = models.ForeignKey(PurchaseInvoice, on_delete=models.SET_DEFAULT, default=None , null=True, blank=True)
    sales_invoice = models.ForeignKey(SaleInvoice, on_delete=models.SET_DEFAULT, default=None , null=True, blank=True)
    adjustment_invoice = models.ForeignKey(AdjustmentInvoice, on_delete=models.SET_DEFAULT, default=None , null=True, blank=True , related_name="adjustment_invoice")

    shipment_invoice = models.ForeignKey(Shipment, on_delete=models.SET_DEFAULT, default=None , null=True, blank=True)

    openingbills = models.ForeignKey(OpeningBills, on_delete=models.SET_DEFAULT, default=None , null=True, blank=True)

    adjust_amount = models.DecimalField(max_digits=18, decimal_places=2)
    # effect = models.CharField(max_length=1, choices=(("C", "Credit"), ("D", "Debit")))

    def __str__(self):
        if self.purchase_invoice:
            return f"Adjust {self.adjust_amount} to Purchase {self.purchase_invoice.Voucher_Number}"
        if self.sales_invoice:
            return f"Adjust {self.adjust_amount} to Sales {self.sales_invoice.Voucher_Number}"
        return f"Adjustment Detail {self.adjust_amount}"


    def inv_Effect(self):
        if self.purchase_invoice:
            in_ecc =  self.purchase_invoice.inv_Effact()
            amount = self.purchase_invoice.Total_Get()['invoice_Net_Total']
            bal_amount = self.purchase_invoice.Balance()
        elif self.sales_invoice:
            in_ecc =  self.sales_invoice.inv_Effact()
            amount = self.sales_invoice.Total_Get()['invoice_Net_Total']
            bal_amount = self.sales_invoice.Balance()
        elif self.adjustment_invoice:
            in_ecc =  self.adjustment_invoice.inv_Effact()
            amount = self.adjustment_invoice.Net_total()
            bal_amount = self.adjustment_invoice.Balance()
        elif self.shipment_invoice:
            in_ecc =  'plus'
            amount = self.shipment_invoice.charge()
            bal_amount = self.shipment_invoice.Balance()
        elif self.openingbills:
            in_ecc =  self.openingbills.inv_Effact()
            amount = self.openingbills.bill_amount
            bal_amount = self.openingbills.Balance()
    
        else:
            in_ecc = None
            amount = 0
            bal_amount = 0

        return  {'in_ecc':in_ecc , 'amount' :amount , 'bal_amount':bal_amount}  



# Add these models to your existing models.py


# =============== POS MODEL ============= 

class POSSession(models.Model):
    SESSION_STATUS = (
        ('Open', 'Open'),
        ('Closed', 'Closed'),
    )
    
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True , verbose_name="Branch")
    session_code = models.CharField(max_length=255, default="", unique=True, blank=True, null=True)
    start_date = models.DateTimeField(auto_now_add=False)
    end_date = models.DateTimeField(auto_now_add=False, blank=True, null=True)
    opening_cash = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    closing_cash = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    total_sales = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    total_returns = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    status = models.CharField(max_length=20, choices=SESSION_STATUS, default='Open')
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"POS Session {self.session_code}"
    
    def Total_invoices(self):
        sales_invoice = POSInvoice.objects.filter(session=self).count()
        return sales_invoice

    def TOTAL_SALE(self):
        sales = POSInvoice.objects.filter(session=self, invoice_type='SALE')
        _total_sale = 0
        for i in sales:
            _total_sale += i.Total_Get()['invoice_Net_Total_num']

        return {
            'total_sale':numberformet(_total_sale),
            'total_sale_num':_total_sale
        }

    def print_Report(self):
        if self.id:
            return mark_safe(f'<div> <a class="pos_inv_print_btn" target="_blank" href="/api/pos-sale-expense-popup/?session_code={ self.session_code }">Print Report <i class="fa fa-print" aria-hidden="true"></i></a> </div>')
        else:
            return '-----------'

    def TOTAL_SALE_RETURN(self):
        sales_return = POSInvoice.objects.filter(session=self, invoice_type='SALE RETURN')
        _total_sale_return = 0
        for i in sales_return:
            _total_sale_return += i.Total_Get()['invoice_Net_Total_num']

        return {
            'total_sale_return':numberformet(_total_sale_return) ,
            'total_sale_return_num':_total_sale_return,
        }


    def SUM_TOTAL_SALE(self):
        total_sale = self.TOTAL_SALE()['total_sale_num']
        total_sale_return = self.TOTAL_SALE_RETURN()['total_sale_return_num']
        balance = total_sale - total_sale_return + self.opening_cash
       
        return {
            'total_sale':round(balance , 2),
            'total_sale_num':numberformet(balance)
        }
    
    def TOtal_Sales(self):
        return self.TOTAL_SALE()['total_sale']
    
    def TOtal_Sales_return(self):
        return self.TOTAL_SALE_RETURN()['total_sale_return']

    def Total_Closing(self):
        return self.SUM_TOTAL_SALE()['total_sale_num']

    # def calculate_totals(self):
    #     sales = POSInvoice.objects.filter(session=self, invoice_type='SALE').aggregate(
    #         total=Sum('net_total')
    #     )['total'] or 0
        
    #     returns = POSInvoice.objects.filter(session=self, invoice_type='SALE RETURN').aggregate(
    #         total=Sum('net_total')
    #     )['total'] or 0
        
    #     self.total_sales = sales
    #     self.total_returns = returns
    #     self.save()
    
    def save(self, *args, **kwargs):
        if not self.session_code:
            self.session_code = modal_code_gen("POS", POSSession)
        super(POSSession , self).save(*args, **kwargs)
        


class POSInvoice(models.Model):
    PAYMENT_METHODS = (
        ('Cash', 'Cash'),
        ('Bank', 'Bank'),
        ('Mixed', 'Mixed'),
    )
    
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True , verbose_name="Branch")
    session = models.ForeignKey(POSSession, on_delete=models.CASCADE, related_name='invoices')
    invoice_number = models.CharField(max_length=255, default="", unique=True)
    customer = models.ForeignKey(OpenAccount, on_delete=models.SET_NULL, default=None, blank=True, null=True ,)
    Pos_Sale_Ac = models.ForeignKey(OpenAccount, on_delete=models.SET_NULL, default=None, blank=True, null=True , related_name="Pos_Sale_Ac") 
    Pos_Bank_Ac = models.ForeignKey(OpenAccount, on_delete=models.SET_NULL, default=None, blank=True, null=True , related_name="Pos_Bank_Ac") 
    Pos_Cash_Ac = models.ForeignKey(OpenAccount, on_delete=models.SET_NULL, default=None, blank=True, null=True , related_name="Pos_Cash_Ac") 
    Pos_Tax_Ac = models.ForeignKey(OpenAccount, on_delete=models.SET_NULL, default=None, blank=True, null=True , related_name="Pos_Tax_Ac")
    customer_name = models.CharField(max_length=255, default="", blank=True, null=True)
    customer_phone = models.CharField(max_length=255, default="", blank=True, null=True)
    invoice_type = models.CharField(max_length=20, choices=SALE_INVOICE_TPYE, default='SALE')
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS, default='Cash')
    
    # Amount fields
    gross_amount = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    discount_amount = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    tax_amount = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    net_total = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    amount_paid = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    change_given = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    
    # Payment details
    cash_received = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    bank_received = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    
    invoice_date = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=INVOICE_STATUS, default='Paid')
    
    def __str__(self):
        return f"POS Invoice {self.invoice_number}"
    
    def Total_Get(self):
        get_all_parcel = POSInvoiceItem.objects.filter(invoice=self)

        invoice_Gross_total = 0
        invoice_Discount_Amount_Total = 0
        invoice_Excl_total = 0
        invoice_Sale_Tax_Amount_Total = 0
        invoice_Net_Total = 0

        for i in get_all_parcel:
            invoice_Gross_total += i.Total_Gross_Amount_num()
            invoice_Discount_Amount_Total += i.discount_amount + self.discount_amount
            invoice_Excl_total += i.Total_Val_Excl_Sale_Tax_num()
            invoice_Sale_Tax_Amount_Total += i.Total_Sale_tax_Amount_num()
            invoice_Net_Total += i.Total_Net_total_num()
            
        return {
            'invoice_Gross_total':numberformet(invoice_Gross_total),
            "invoice_Gross_total_num":invoice_Gross_total,
            'invoice_Discount_Amount_Total':numberformet(invoice_Discount_Amount_Total),
            "invoice_Discount_Amount_Total_num":invoice_Discount_Amount_Total,
            "invoice_Excl_total":numberformet(invoice_Excl_total),
            "invoice_Excl_total_num":invoice_Excl_total,
            'invoice_Sale_Tax_Amount_Total':numberformet(invoice_Sale_Tax_Amount_Total),
            "invoice_Sale_Tax_Amount_Total_num":invoice_Sale_Tax_Amount_Total,
            'invoice_Net_Total':numberformet(invoice_Net_Total),
            "invoice_Net_Total_num":invoice_Net_Total,
            } 
    

    def sum_of_gross(self):
        return  self.Total_Get()['invoice_Gross_total']
    
    def sum_of_total_discount(self):
        sum_dis = self.Total_Get()['invoice_Discount_Amount_Total_num'] + self.discount_amount
        return numberformet(sum_dis)

    def sum_of_tax(self):
        return  self.Total_Get()['invoice_Sale_Tax_Amount_Total']

    def sum_of_net_total(self):
        return  self.Total_Get()['invoice_Net_Total']

    def sum_of_net_total_num(self):
        return  self.Total_Get()['invoice_Net_Total_num']
    
    def print_receipt(self):
        if self.id:
            return mark_safe(f'<div> <a class="pos_inv_print_btn" target="_blank" href="/api/pos/recipt-print/{self.id}/">Print <i class="fa fa-print" aria-hidden="true"></i></a> </div>')
        else:
            return '-----------'

    def save(self, *args, **kwargs):
        if not self.invoice_number:
            self.invoice_number = modal_code_gen("POSINV", POSInvoice)
        super(POSInvoice , self).save(*args, **kwargs)
        self.sync_journal_entry()


    
    def calculate_totals(self):
        items = self.items.all()
        self.gross_amount = sum(item.total_gross_amount for item in items)
        self.discount_amount = sum(item.discount_amount for item in items)
        self.tax_amount = sum(item.tax_amount for item in items)
        self.net_total = self.gross_amount - self.discount_amount + self.tax_amount
        self.save()

    
    def sync_journal_entry(self):
        # Update or create journal entry for delivery charges
        pos_ct = ContentType.objects.get_for_model(POSInvoice)

        net_total_amount = self.Total_Get()['invoice_Net_Total_num']
        excl_total_amount = self.Total_Get()['invoice_Excl_total_num']
        tax_total_amount = self.Total_Get()['invoice_Sale_Tax_Amount_Total_num']

        if self.invoice_type == "SALE":
            sale_credit = excl_total_amount
            sale_debit =  0
            tax_credit = tax_total_amount
            tax_debit = 0
        elif self.invoice_type == "SALE RETURN":
            sale_credit = 0
            sale_debit = excl_total_amount
            tax_credit = 0
            tax_debit = tax_total_amount
        else:
            raise ValueError("Error In Invoice Type")
        

        if self.invoice_type == "SALE":
            party_credit =  0
            party_debit = net_total_amount
        elif self.invoice_type == "SALE RETURN":
            party_credit = net_total_amount
            party_debit = 0
        else:
            raise ValueError("Error In Invoice Type")
        

        total_cash_recevied = self.cash_received - self.change_given
        if self.invoice_type == "SALE":
            cash_credit =  0
            cash_debit = total_cash_recevied
            bank_credit =  0
            bank_debit = self.bank_received
        elif self.invoice_type == "SALE RETURN":
            cash_credit = total_cash_recevied
            cash_debit = 0
            bank_credit = self.bank_received
            bank_debit = 0
        else:
            raise ValueError("Error In Invoice Type")
        

        if self.invoice_type == "SALE":
            party_cash_credit =  total_cash_recevied
            party_cash_debit = 0
            party_bank_credit =  self.bank_received
            party_bank_debit = 0
        elif self.invoice_type == "SALE RETURN":
            party_cash_credit = 0
            party_cash_debit = total_cash_recevied
            party_bank_credit = 0
            party_bank_debit = self.bank_received 
        else:
            raise ValueError("Error In Invoice Type")
        

        # next cash amount issue 
        

        #Sale A/C credit
        JournalEntry.objects.update_or_create(
            voucher_type=pos_ct,
            voucher_id=self.id,
            create_index=1,
            defaults={
                'user': self.user,
                'branche': self.branche,
                'account':self.Pos_Sale_Ac,
                'party_account':self.customer,
                'voucher_type':pos_ct,
                'voucher_id':self.id,
                'create_index':1,
                'description': f"POS Sale - {self.invoice_number}",
                'debit': sale_debit,
                'credit': sale_credit,
                'created_at':self.invoice_date
            }
        )


        # Party account (debit)
        JournalEntry.objects.update_or_create(
            voucher_type=pos_ct,
            voucher_id=self.id,
            create_index=2,
            defaults={
                'user': self.user,
                'branche': self.branche,
                'account':self.customer,
                'party_account':self.Pos_Sale_Ac,
                'voucher_type':pos_ct,
                'voucher_id':self.id,
                'create_index':2,
                'description': f"POS Sale - {self.invoice_number}",
                'debit': party_debit,
                'credit': party_credit,
                'created_at':self.invoice_date
            }
        )

        if total_cash_recevied > 0 and self.Pos_Cash_Ac:
            # Cash account
            JournalEntry.objects.update_or_create(
                voucher_type=pos_ct,
                voucher_id=self.id,
                create_index=3,
                defaults={
                    'user': self.user,
                    'branche': self.branche,
                    'account':self.Pos_Cash_Ac,
                    'party_account':self.customer,
                    'voucher_type':pos_ct,
                    'voucher_id':self.id,
                    'create_index':3,
                    'description': f"POS Sale Cash  - {self.invoice_number}",
                    'debit': cash_debit,
                    'credit': cash_credit,
                    'created_at':self.invoice_date
                }
            )

            # party of Cash account
            JournalEntry.objects.update_or_create(
                voucher_type=pos_ct,
                voucher_id=self.id,
                create_index=4,
                defaults={
                    'user': self.user,
                    'branche': self.branche,
                    'account':self.customer,
                    'party_account':self.Pos_Cash_Ac,
                    'voucher_type':pos_ct,
                    'voucher_id':self.id,
                    'create_index':4,
                    'description': f"POS Sale Cash  - {self.invoice_number}",
                    'debit': party_cash_debit,
                    'credit': party_cash_credit,
                    'created_at':self.invoice_date
                }
            )
        
        if self.bank_received > 0 and self.Pos_Bank_Ac:
            # Cash account
            JournalEntry.objects.update_or_create(
                voucher_type=pos_ct,
                voucher_id=self.id,
                create_index=5,
                defaults={
                    'user': self.user,
                    'branche': self.branche,
                    'account':self.Pos_Bank_Ac,
                    'party_account':self.customer,
                    'voucher_type':pos_ct,
                    'voucher_id':self.id,
                    'create_index':5,
                    'description': f"POS Sale Bank  - {self.invoice_number}",
                    'debit': bank_debit,
                    'credit': bank_credit,
                    'created_at':self.invoice_date
                }
            )


            # party of Bank account
            JournalEntry.objects.update_or_create(
                voucher_type=pos_ct,
                voucher_id=self.id,
                create_index=6,
                defaults={
                    'user': self.user,
                    'branche': self.branche,
                    'account':self.customer,
                    'party_account':self.Pos_Bank_Ac,
                    'voucher_type':pos_ct,
                    'voucher_id':self.id,
                    'create_index':6,
                    'description': f"POS Sale Bank  - {self.invoice_number}",
                    'debit': party_bank_debit,
                    'credit': party_bank_credit,
                    'created_at':self.invoice_date
                }
            )


        if tax_total_amount > 0 and self.Pos_Tax_Ac:

            # Tax account
            JournalEntry.objects.update_or_create(
                voucher_type=pos_ct,
                voucher_id=self.id,
                create_index=6,
                defaults={
                    'user': self.user,
                    'branche': self.branche,
                    'account':self.Pos_Tax_Ac,
                    'party_account':self.customer,
                    'voucher_type':pos_ct,
                    'voucher_id':self.id,
                    'create_index':7,
                    'description': f"POS Sale Tax  - {self.invoice_number}",
                    'debit': tax_debit,
                    'credit': tax_credit,
                    'created_at':self.invoice_date
                }
            )


class POSInvoiceItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True , verbose_name="Branch")
    invoice = models.ForeignKey(POSInvoice, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(ProductMaster, on_delete=models.CASCADE)
    store = models.ForeignKey(CompanyUnits, on_delete=models.CASCADE)
    quantity = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    unit_price = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    discount_percentage = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    discount_amount = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    tax_percentage = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    tax_amount = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    total_gross_amount = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    net_amount = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    create_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        if  self.product:
            return self.product.item_name + " | " + self.invoice.invoice_number
        else:
            return '-------'

            
    
    def Total_Gross_Amount(self):
        multiply_total = self.unit_price * self.quantity
        return numberformet(multiply_total)


    def Total_Gross_Amount_num(self):
        multiply_total = self.unit_price * self.quantity
        return multiply_total
    
  
    def Total_Val_Excl_Sale_Tax(self):
        val_excl_sale_tax = self.Total_Gross_Amount_num() - self.discount_amount
        return numberformet(val_excl_sale_tax)

    def Total_Val_Excl_Sale_Tax_num(self):
        val_excl_sale_tax = self.Total_Gross_Amount_num() - self.discount_amount
        return val_excl_sale_tax
    
    def Total_Sale_tax_Amount(self):
        sale_tax_amount = self.Total_Val_Excl_Sale_Tax_num() * self.tax_percentage / 100 
        return numberformet(sale_tax_amount)

    def Total_Sale_tax_Amount_num(self):
        sale_tax_amount = self.Total_Val_Excl_Sale_Tax_num() * self.tax_percentage / 100 
        return sale_tax_amount
    
    def Total_Net_total(self):
        net_total = self.Total_Val_Excl_Sale_Tax_num() + self.Total_Sale_tax_Amount_num()
        return numberformet(net_total) 
    
    def Total_Net_total_num(self):
        net_total = self.Total_Val_Excl_Sale_Tax_num() + self.Total_Sale_tax_Amount_num()
        return net_total
    

    
    def save(self, *args, **kwargs):
        # Calculate amounts
        # self.total_gross_amount = self.quantity * self.unit_price
        # self.discount_amount = self.total_gross_amount * (self.discount_percentage / 100)
        # taxable_amount = self.total_gross_amount - self.discount_amount
        # self.tax_amount = taxable_amount * (self.tax_percentage / 100)
        # self.net_amount = taxable_amount + self.tax_amount
        super(POSInvoiceItem , self).save(*args, **kwargs)
        self.sync_stockladger_entry()

    


       
    def sync_stockladger_entry(self):
        # Update or create journal entry for delivery charges
        sale_item_ct = ContentType.objects.get_for_model(POSInvoiceItem)

        if self.invoice.invoice_type == "SALE":
            stock_In = 0
            stock_out = self.quantity
        elif self.invoice.invoice_type == "SALE RETURN":
            stock_In = self.quantity 
            stock_out = 0
        else:
            raise ValueError("Error In Invoice Type")
        
        StockLadger.objects.update_or_create(
            voucher_type=sale_item_ct,
            voucher_id=self.id,
            defaults={
                'user':self.user,
                'branche':self.branche,
                'Store':self.store,
                'item':self.product,
                'voucher_type':sale_item_ct,
                'voucher_id':self.id,
                'Stock_In':stock_In,
                'Stock_Out':stock_out,
                'date':self.invoice.invoice_date,
            }
        )



# =============== END POS MODEL ============= 




class ThirdPartyTracking(models.Model):
    parcel = models.ForeignKey(SaleInvoice, on_delete=models.SET_NULL , default=None , blank=True , null=True)
    status = models.CharField(max_length=255 , default='' , blank=True , null=True)
    status_date = models.CharField(max_length=255 , default="" , blank=True , null=True)
    date = models.DateTimeField(auto_now_add=True)


    def __str__(self):
        if  self.parcel:
            return self.parcel.customer_parcel_CN_NUMBER
        else:
            return '-------'
    
    class Meta:
        verbose_name_plural = '11 Third Party Tracking'





class CornJobs(models.Model):
    job_Title = models.CharField(max_length=255)
    Total_CN = models.IntegerField(default=0)
    Success_Total  = models.IntegerField(default=0)
    Error_Total  = models.IntegerField(default=0)
    Done_Total  = models.IntegerField(default=0)
    Success_List = models.TextField(default="" , blank=True , null=True)
    Error_List = models.TextField(default="" , blank=True , null=True)
    job_date = models.DateTimeField(auto_now_add=True)


    def success_total(self):
        return mark_safe(f"<div class='api_count info_count'>Total Success CN: {self.Success_Total} <img src='/static/admin/img/icon-yes.svg'> </div>")
    
    def error_total(self):
        return mark_safe(f"<div class='api_count error_count'>Total Error CN: {self.Error_Total} <img src='/static/admin/img/icon-no.svg'> </div>")

    def Total_Done(self):
        return mark_safe(f"<div class='api_count success_count'>Total Done CN: {self.Done_Total} <img src='/static/admin/img/icon-yes.svg'> </div>")

    def __str__(self):
        return self.job_Title
    
    class Meta:
        verbose_name_plural = '28 Corn Jobs Log'
    


class JournalVoucher(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True , verbose_name="Branch")
    Code = models.CharField(default="" , max_length=255 , blank=True , null=True)
    date = models.DateField(auto_now_add=False , default=timezone.now)
    comment = models.CharField(default="" , max_length=255 , blank=True , null=True)

    def __str__(self):
        return self.Code

    def save(self, *args, **kwargs):
        if not self.Code:
            self.Code = modal_code_gen("JV", JournalVoucher)
        super(JournalVoucher , self).save(*args, **kwargs)
        # self.sync_journal_entry()

    class Meta:
        verbose_name_plural = '29 Journal Voucher'


class JournalVoucherEntry(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True , verbose_name="Branch")
    voucher = models.ForeignKey(JournalVoucher, on_delete=models.CASCADE)
    party =  models.ForeignKey(OpenAccount , on_delete=models.CASCADE)
    comment = models.CharField(default="" , max_length=255 , blank=True , null=True)
    debit = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    credit = models.DecimalField(max_digits=18, decimal_places=2, default=0.00)
    chq_No_or_inv_No = models.CharField(default="" , max_length=255 , blank=True , null=True)
    chq_date_or_inv_date = models.DateField(auto_now_add=False , default=None ,  blank=True , null=True)
    date = models.DateField(auto_now_add=True)

    def __str__(self):
        if self.voucher:
            return self.voucher.Code
        
    def voucher_code(self):
        return mark_safe(f"<div><a href='/app/journalvoucher/{self.voucher.id}/change/'>{self.voucher.Code}</a></div>")


    def save(self, *args, **kwargs):
        self.user = self.voucher.user
        self.branche = self.voucher.branche
        super(JournalVoucherEntry , self).save(*args, **kwargs)
        jv_ct = ContentType.objects.get_for_model(JournalVoucherEntry)
        #Sale A/C credit
        JournalEntry.objects.update_or_create(
            voucher_type=jv_ct,
            voucher_id=self.id,
            create_index=1,
            defaults={
                'user': self.voucher.user,
                'branche': self.voucher.branche,
                'account':self.party,
                'party_account':self.party,
                'voucher_type':jv_ct,
                'voucher_id':self.id,
                'create_index':1,
                'description': f"{self.comment}",
                'debit': self.debit,
                'credit': self.credit,
                'created_at':self.voucher.date
            }
        )


    class Meta:
        verbose_name_plural = '30 Journal Voucher Entry'


class MachineMaster(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True , verbose_name="Branch")
    Code = models.CharField(default="" , max_length=255 , blank=True , null=True)
    name = models.CharField(max_length=255)
    description = models.TextField(default="" , max_length=5000 , blank=True , null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.Code:
            self.Code = modal_code_gen("MCH", MachineMaster)
        super(MachineMaster , self).save(*args, **kwargs)

    class Meta:
        verbose_name_plural = '32 Machine Master'


INTERNAL_CHALLAN_TYPE = (
    ('Delivery', 'Delivery'),
    ('Receive', 'Receive'),
)

TRANS_TYPE = (
    ('Finish Goods', 'Finish Goods'),
    ('Raw Materials', 'Raw Materials'),
)

class InternalChallan(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True , verbose_name="Branch")
    Code = models.CharField(default="" , max_length=255 , blank=True , null=True)
    Voucher = models.CharField(choices=INTERNAL_CHALLAN_TYPE, default="Delivery" , max_length=255)
    transfer_type = models.CharField(choices=TRANS_TYPE, default="Raw Materials" , max_length=255)
    department = models.ForeignKey(Department, on_delete=models.CASCADE)    
    Refrance_No = models.CharField(default="" , max_length=255 , blank=True , null=True)
    Store = models.ForeignKey(CompanyUnits, on_delete=models.CASCADE)
    date = models.DateField(auto_now_add=False , default=timezone.now)
    comment = models.CharField(default="" , max_length=255 , blank=True , null=True)
    Attachment = models.ImageField(upload_to="app/attachmnt", max_length=1000 , default=None , blank=True , null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.Code


    def invoicecommondetails(self):
        if self.Comments:
            comm = self.comment
        else:
            comm = "N/A"
        return {
            'invoice_no':self.Code,
            'invoice_amount':0,
            'date':self.date,
            'due_date':self.date,
            'invoice_type':self.Voucher,
            'url':'internalchallan',
            'invoice_details':f"Descriptions: {comm}"

            
        }

    def voucher_type(self):
        if self.Voucher == "Delivery":
            return mark_safe(f"<div class='delivery_voucher'>{self.Voucher}</div>")
        elif self.Voucher == "Receive":
            return mark_safe(f"<div class='receive_voucher'>{self.Voucher}</div>")
        else:
            return self.Voucher

    def export_option(self):
        return mark_safe(f"<div class='flex-btn-grp'><a class='my-btn my-btn-success' href='/api/internal_challan_export_excel/{self.id}/'>Export Excel</a> <a class='my-btn my-btn-primary' href='/api/internal_challan_print/{self.id}/'>Export PDF</a> </div>")

    def save(self, *args, **kwargs):
        if not self.Code:
            if self.Voucher == "Delivery":
                self.Code = modal_code_gen("IDC", InternalChallan)
            elif self.Voucher == "Receive":
                self.Code = modal_code_gen("IRC", InternalChallan)

        super(InternalChallan , self).save(*args, **kwargs)

    class Meta:
        verbose_name_plural = '31 Internal Voucher'


class InternalChallanLineItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    branche = models.ForeignKey(Branche, on_delete=models.SET_DEFAULT, default=None, blank=True, null=True , verbose_name="Branch")
    challan = models.ForeignKey(InternalChallan, on_delete=models.CASCADE)
    product = models.ForeignKey(ProductMaster, on_delete=models.CASCADE)
    product_description = models.CharField(default="" , max_length=255 , blank=True , null=True)
    machine_no = models.ForeignKey(MachineMaster, on_delete=models.SET_NULL, default=None, blank=True, null=True)
    lot_no = models.CharField(default="" , max_length=255 , blank=True , null=True)
    quantity_1 = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    UOM_1 = models.ForeignKey(Units , related_name='Challan_UOM_Primary', on_delete=models.SET_DEFAULT , default=None , blank=True, null=True)
    quantity_2 = models.DecimalField(max_digits=18, decimal_places=3 , default=0.00)
    UOM_2  = models.ForeignKey(Units , related_name='Challan_UOM_Sec', on_delete=models.SET_DEFAULT , default=None , blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.challan.Code} - {self.product.item_name}"

    def save(self, *args, **kwargs):
        super(InternalChallanLineItem , self).save(*args, **kwargs)
        self.sync_stockladger_entry()
    
    def sync_stockladger_entry(self):
        # Update or create journal entry for delivery charges
        challan_item_ct = ContentType.objects.get_for_model(InternalChallanLineItem)

        if self.challan.Voucher == "Delivery":
            stock_In = 0
            stock_out = self.quantity_1
            depart_stock_in = self.quantity_1
            depart_stock_out = 0

        elif self.challan.Voucher == "Receive":
            stock_In = self.quantity_1 
            stock_out = 0
            depart_stock_in = 0
            depart_stock_out = self.quantity_1
        else:
            raise ValueError("Error In Challan Type")
        
       
        StockLadger.objects.update_or_create(
            voucher_type=challan_item_ct,
            voucher_id=self.id,
            defaults={
                'user':self.challan.user,
                'branche':self.challan.branche,
                'Store':self.challan.Store,
                'department':self.challan.department,
                'item':self.product,
                'voucher_type':challan_item_ct,
                'voucher_id':self.id,
                'Stock_In':stock_In,
                'Stock_Out':stock_out,
                'date':self.challan.date,
            }
        )


        DepartmentStockLadger.objects.update_or_create(
            voucher_type=challan_item_ct,
            voucher_id=self.id,
            defaults={
                'user':self.challan.user,
                'branche':self.challan.branche,
                'department':self.challan.department,
                'Store':self.challan.Store,
                'item':self.product,
                'voucher_type':challan_item_ct,
                'voucher_id':self.id,
                'Stock_In':depart_stock_in,
                'Stock_Out':depart_stock_out,
                'date':self.challan.date,
            }
        )

    

class DepartmentStockLadger(models.Model):
    user = models.ForeignKey(User , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    branche = models.ForeignKey(Branche , on_delete=models.SET_DEFAULT , default=None , blank=True , null=True , verbose_name="Branch")
    department = models.ForeignKey(Department , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    Store = models.ForeignKey(CompanyUnits , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    item = models.ForeignKey(ProductMaster , on_delete=models.CASCADE)
    voucher_type = models.ForeignKey(ContentType , on_delete=models.SET_NULL , default=None , blank=True , null=True)
    voucher_id = models.PositiveIntegerField()
    voucher = GenericForeignKey('voucher_type', 'voucher_id')
    description = models.CharField(max_length=255 , default='' , blank=True , null=True)
    Stock_In = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    Stock_Out = models.DecimalField(max_digits=18, decimal_places=3, default=0.00)
    date = models.DateField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True) 


    def Stock_in(self):
        return mark_safe(f'<div style="padding: 7px;" class="Product_stock_andicate _product_stock_up"> Stock In {self.Stock_In} <i style="margin-left:4px;" class="fa fa-arrow-up" aria-hidden="true"></i></div>') 
    
    def Stock_out(self):
        return mark_safe(f'<div style="padding: 7px;" class="Product_stock_andicate _product_stock_down"> Stock Out {self.Stock_Out} <i style="margin-left:4px;" class="fa fa-arrow-down" aria-hidden="true"></i> </div>')
        

    def __str__(self):
        return f"{self.item.item_name}: Stock In {self.Stock_In}, Stock Out {self.Stock_Out}"







