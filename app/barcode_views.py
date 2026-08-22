# barcode_views.py
import json
from django.shortcuts import render
from django.http import JsonResponse
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Q
from django.views.decorators.csrf import csrf_exempt

from .models import ProductMaster, Company, data_filter_user_wise


@staff_member_required
def barcode_selector(request):
    """Main barcode selection page"""
    company = data_filter_user_wise(request , Company).last()
    
    # Get all products for initial data
    products = data_filter_user_wise(request, ProductMaster).all()[:100]
    
    product_list = []
    for p in products:
        product_list.append({
            'id': p.id,
            'code': p.Code or '',
            'name': p.item_name,
            'price': str(float(p.sales_Price)),
            'image': p.Item_Image.url if p.Item_Image and hasattr(p.Item_Image, 'url') else '',
        })
    
    context = {
        'company': company,
        'products': json.dumps(product_list),
        'title': 'Barcode Generator',
    }
    return render(request, 'admin/barcode_selector.html', context)


@staff_member_required
def search_products_api(request):
    """Auto-suggest search for products"""
    search_term = request.GET.get('q', '').strip()
    
    if not search_term:
        return JsonResponse({'results': []})
    
    products = data_filter_user_wise(request, ProductMaster).filter(
        Q(item_name__icontains=search_term) |
        Q(Code__icontains=search_term)
    )[:20]
    
    results = []
    for p in products:
        results.append({
            'id': p.id,
            'code': p.Code or '',
            'name': p.item_name,
            'price': str(float(p.sales_Price)),
            'image': p.Item_Image.url if p.Item_Image and hasattr(p.Item_Image, 'url') else '',
        })
    
    return JsonResponse({'results': results})


@staff_member_required
def get_product_details(request):
    """Get product details for selected products"""
    product_ids = request.GET.get('ids', '')
    if not product_ids:
        return JsonResponse({'products': []})
    
    ids = [int(x) for x in product_ids.split(',') if x.isdigit()]
    products = data_filter_user_wise(request, ProductMaster).filter(id__in=ids)
    
    results = []
    for p in products:
        results.append({
            'id': p.id,
            'code': p.Code or '',
            'name': p.item_name,
            'price': str(float(p.sales_Price)),
        })
    
    return JsonResponse({'products': results})