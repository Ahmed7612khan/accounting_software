from collections import OrderedDict
from django.db.models import Sum, Q
from django.db.models.functions import Coalesce

from app.models import ProductMaster, StockLadger, CompanyUnits , Branche , data_filter_user_wise , data_filter_branch_data , UnitListProductMaster


def store_stock_report(request ,as_of_date=None, branch=None, category=None , search=None):

    products = data_filter_user_wise(request, ProductMaster).select_related(
        "category", "pri_uom"
    )

    # if branch:
    #     products = products.filter(unitlistproductmaster__unit__branche__id=branch).distinct()


    if category:
        products = products.filter(category_id=category)

    if search:
        products = products.filter(Q(item_name__icontains=search) | Q(Code__icontains=search) | Q(status=search))

    stores = data_filter_user_wise(request, CompanyUnits)

    if branch:
        stores = stores.filter(branche_id=branch)

    stock_filter = Q()

    if as_of_date:
        stock_filter &= Q(date__lte=as_of_date)

    if branch:
        stock_filter &= Q(branche_id=branch)

    stock_qs = (
        data_filter_user_wise(request, StockLadger)
        .filter(stock_filter)
        .values("item_id", "Store_id")
        .annotate(
            stock=Coalesce(Sum("Stock_In"),0) - Coalesce(Sum("Stock_Out"),0)
        )
    )

    stock_map = {
        (row["item_id"], row["Store_id"]): round(row["stock"] , 2) 
        for row in stock_qs
    }

    report = OrderedDict()

    overall_total = {'opening':0 , 'store_total':[0]*stores.count() , 'qty_in_hand':0 } 


    for product in products:

        category_name = product.category.Account_Title

        if category_name not in report:
            report[category_name] = {
                "products": [],
                "totals": {'cate_opening':0 , 'cate_store_total':[0]*stores.count() , 'cate_qty_in_hand':0 }
            }

        store_values = []
        row_total = 0

        for i, store in enumerate(stores):

            qty = stock_map.get((product.id, store.id), 0)
            item_store_opening =  UnitListProductMaster.objects.filter(unit__id=store.id , product_master=product).aggregate(total_opening=Sum('Opening_Balance_1'))['total_opening'] or 0
            
            store_qty = qty + item_store_opening
            store_values.append(store_qty)
            row_total += store_qty

            report[category_name]["totals"]['cate_store_total'][i] += store_qty
           
            overall_total['store_total'][i] += store_qty

        product_opening  = UnitListProductMaster.objects.filter(product_master=product).aggregate(total_opening=Sum('Opening_Balance_1'))['total_opening'] or 0
        overall_total['opening'] += product_opening
        overall_total['qty_in_hand'] += round(row_total + product_opening , 2)
        report[category_name]["totals"]['cate_opening'] += product_opening
        report[category_name]["totals"]['cate_qty_in_hand'] += round(row_total + product_opening , 2) 
        
        report[category_name]["products"].append({
            "code": product.Code,
            "name": product.item_name,
            "uom": product.pri_uom.unit_value,
            'opening': product_opening,
            "stores": store_values,
            "total": round(row_total + product_opening, 2),
            'item_restock': product.re_order_level,
     
            
        })

    return report, stores, overall_total