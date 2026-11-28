"""
Purchase & Sale Ledger Report
=============================
Independent reporting module. Does NOT modify any existing model,
workflow, admin add_view/change_view, or migration.

Security:
    Every queryset routes through `data_filter_user_wise` / `data_filter_branch_data`
    (imported from app.models). No user-facing query uses `.objects.all()`.

Balance semantics (confirmed against source):
    PR Balance = PR qty      - SUM(PO qty linked via PurchaseOrder.purchase_request)
    PO Balance = PO qty      - SUM(ExternalChallan qty linked via ExternalChallanItem.purchase_order)
    SO Balance = SO qty      - SUM(SaleChallan qty linked via SaleChallanItem.sale_order_item)

    Balances are TOTAL outstanding (not date-restricted). The date filter
    only narrows WHICH rows are displayed.

    Primary (qty) and secondary (qty2) quantities are aggregated SEPARATELY
    and never mixed across different Products or UOMs. All arithmetic uses
    Decimal.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from django.contrib import messages
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_GET

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from xhtml2pdf import pisa
import traceback

from app.models import (
    Company,
    Employee,
    ExternalChallan,
    ExternalChallanItem,
    OpenAccount,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseRequest,
    PurchaseRequestItem,
    SaleChallan,
    SaleChallanItem,
    SaleOrder,
    SaleOrderItem,
    data_filter_branch_data,
    data_filter_user_wise,
)



# Group definitions
GROUP_PURCHASE = "Purchase"
GROUP_SALE = "Sale"

GROUP_TYPES = {
    GROUP_PURCHASE: ["PR", "PO", "PC"],
    GROUP_SALE:     ["SO", "SC"],
}

# Ab filter me sirf ye 2 options
TX_TYPES = [
    (GROUP_PURCHASE, "Purchase"),
    (GROUP_SALE,     "Sale"),
]
TX_LABEL = dict(TX_TYPES)  # ab 'Purchase' aur 'Sale'

# Internal short-code labels (table ke "Type" column me dikhane ke liye)
DOC_TYPE_LABEL = {
    "PR": "Purchase Request",
    "PO": "Purchase Order",
    "PC": "Purchase Challan",
    "SO": "Sale Order",
    "SC": "Sale Challan",
}


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TX_TYPES = [
    ("PR", "Purchase Request"),
    ("PO", "Purchase Order"),
    ("PC", "Purchase Challan"),
    ("SO", "Sale Order"),
    ("SC", "Sale Challan"),
]
TX_LABEL = dict(TX_TYPES)

# tx_type -> (model, doc_number_field, account_field, item_reverse, item_model)
TX_CONFIG = {
    "PR": (PurchaseRequest, "request_id", "requested_supplier", "items", PurchaseRequestItem),
    "PO": (PurchaseOrder, "po_no", "party_account", "items", PurchaseOrderItem),
    "PC": (ExternalChallan, "challan_id", "party_account", "items", ExternalChallanItem),
    "SO": (SaleOrder, "so_no", "customer", "items", SaleOrderItem),
    "SC": (SaleChallan, "challan_id", "customer", "items", SaleChallanItem),
}

ZERO = Decimal("0.000")


def _doc_label(tx_type, obj):
    """Return the human-readable document number for a header object."""
    _model, doc_field, _acct, _rev, _item = TX_CONFIG[tx_type]
    return getattr(obj, doc_field, "") or str(obj)


# ---------------------------------------------------------------------------
# Helpers — auth / user context
# ---------------------------------------------------------------------------

def _get_employee(request):
    if not request.user.is_authenticated or not request.user.is_staff:
        return None
    try:
        return Employee.objects.select_related("branche__Branch_Company").get(
            user=request.user, status="Active"
        )
    except Employee.DoesNotExist:
        return None


def _report_allowed(request):
    emp = _get_employee(request)
    if emp is None:
        return False, emp
    if request.user.is_superuser:
        return True, emp
    return (emp.Report_lock == "NO"), emp


def _get_company(request, emp):
    if request.user.is_superuser:
        return Company.objects.first()
    if emp and emp.branche:
        return emp.branche.Branch_Company
    return None


# ---------------------------------------------------------------------------
# Filter parsing
# ---------------------------------------------------------------------------

def _parse_filters(request):
    errors = []
    account_raw = (request.GET.get("account") or "").strip()
    tx_type = (request.GET.get("tx_type") or "").strip()
    doc_raw = (request.GET.get("doc") or "").strip()

    account_id = None
    if account_raw:
        try:
            account_id = int(account_raw)
        except (ValueError, TypeError):
            errors.append("Invalid account selection.")

    if tx_type and tx_type not in TX_LABEL:
        errors.append(f"Invalid transaction type '{tx_type}'.")
        tx_type = ""

    doc_id = None
    if doc_raw:
        if not tx_type:
            errors.append("Please choose a Transaction Type before selecting a Document.")
        else:
            try:
                doc_id = int(doc_raw)
            except (ValueError, TypeError):
                errors.append("Invalid document selection.")

    date_from = date_to = None
    df_raw = (request.GET.get("date_from") or "").strip()
    dt_raw = (request.GET.get("date_to") or "").strip()
    try:
        if df_raw:
            date_from = datetime.strptime(df_raw, "%Y-%m-%d").date()
    except ValueError:
        errors.append("Invalid From Date format (YYYY-MM-DD).")
    try:
        if dt_raw:
            date_to = datetime.strptime(dt_raw, "%Y-%m-%d").date()
    except ValueError:
        errors.append("Invalid To Date format (YYYY-MM-DD).")

    if date_from and date_to and date_from > date_to:
        errors.append("From Date cannot be later than To Date.")

    return {
        "account_id": account_id,
        "tx_type": tx_type,
        "doc_id": doc_id,
        "date_from": date_from,
        "date_to": date_to,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Queryset builders (ALL through data_filter_user_wise)
# ---------------------------------------------------------------------------

def _account_qs(request):
    return data_filter_user_wise(request, OpenAccount, Status="Active").order_by("Account_Name")


def _documents_qs(request, tx_type, account_id=None):
    if tx_type not in TX_CONFIG:
        return None
    model, _doc_field, account_field, _rev, _item_model = TX_CONFIG[tx_type]
    filters = {}
    if account_id:
        filters[f"{account_field}_id"] = account_id
    return data_filter_user_wise(request, model, **filters).order_by("-date", "-id")


def _item_qs(request, tx_type, header_ids=None):
    if tx_type not in TX_CONFIG:
        return None
    _model, _doc, _acct, _rev, item_model = TX_CONFIG[tx_type]
    filters = {}
    if header_ids is not None:
        hdr_key = "request" if tx_type == "PR" else (
            "order" if tx_type in ("PO", "SO") else "challan"
        )
        filters[f"{hdr_key}_id__in"] = header_ids
    return data_filter_user_wise(request, item_model, **filters)


# ---------------------------------------------------------------------------
# Balance calculators
# ---------------------------------------------------------------------------

def _pr_balance_map(request, pr_ids):
    if not pr_ids:
        return {}
    pr_items = _item_qs(request, "PR", header_ids=pr_ids).values(
        "request_id", "product_id", "uom_id"
    ).annotate(
        requested=Coalesce(Sum("qty"), ZERO),
        requested2=Coalesce(Sum("qty2"), ZERO),
    )
    result = {}
    for row in pr_items:
        result[(row["request_id"], row["product_id"], row["uom_id"])] = {
            "requested": row["requested"] or ZERO,
            "requested2": row["requested2"] or ZERO,
            "ordered": ZERO,
            "ordered2": ZERO,
        }
    po_items = data_filter_user_wise(
        request, PurchaseOrderItem,
        order__purchase_request_id__in=pr_ids,
    ).values("order__purchase_request_id", "product_id", "uom_id").annotate(
        ordered=Coalesce(Sum("qty"), ZERO),
        ordered2=Coalesce(Sum("qty2"), ZERO),
    )
    for row in po_items:
        key = (row["order__purchase_request_id"], row["product_id"], row["uom_id"])
        if key in result:
            result[key]["ordered"] += row["ordered"] or ZERO
            result[key]["ordered2"] += row["ordered2"] or ZERO
    for k, v in result.items():
        v["balance"] = v["requested"] - v["ordered"]
        v["balance2"] = v["requested2"] - v["ordered2"]
    return result


def _po_balance_map(request, po_ids):
    if not po_ids:
        return {}
    po_items = _item_qs(request, "PO", header_ids=po_ids).values(
        "order_id", "product_id", "uom_id"
    ).annotate(
        ordered=Coalesce(Sum("qty"), ZERO),
        ordered2=Coalesce(Sum("qty2"), ZERO),
    )
    result = {}
    for row in po_items:
        result[(row["order_id"], row["product_id"], row["uom_id"])] = {
            "ordered": row["ordered"] or ZERO,
            "ordered2": row["ordered2"] or ZERO,
            "received": ZERO,
            "received2": ZERO,
        }
    challan_items = data_filter_user_wise(
        request, ExternalChallanItem,
        purchase_order_id__in=po_ids,
    ).values("purchase_order_id", "product_id", "uom_id").annotate(
        received=Coalesce(Sum("qty"), ZERO),
        received2=Coalesce(Sum("qty2"), ZERO),
    )
    for row in challan_items:
        key = (row["purchase_order_id"], row["product_id"], row["uom_id"])
        if key in result:
            result[key]["received"] += row["received"] or ZERO
            result[key]["received2"] += row["received2"] or ZERO
    for k, v in result.items():
        v["balance"] = v["ordered"] - v["received"]
        v["balance2"] = v["ordered2"] - v["received2"]
    return result


def _so_balance_map(request, so_ids):
    if not so_ids:
        return {}
    so_items = _item_qs(request, "SO", header_ids=so_ids).values(
        "order_id", "product_id", "uom_id"
    ).annotate(
        ordered=Coalesce(Sum("qty"), ZERO),
        ordered2=Coalesce(Sum("qty2"), ZERO),
    )
    result = {}
    for row in so_items:
        result[(row["order_id"], row["product_id"], row["uom_id"])] = {
            "ordered": row["ordered"] or ZERO,
            "ordered2": row["ordered2"] or ZERO,
            "dispatched": ZERO,
            "dispatched2": ZERO,
        }
    challan_items = data_filter_user_wise(
        request, SaleChallanItem,
        sale_order_item__order_id__in=so_ids,
    ).values(
        "sale_order_item__order_id", "product_id", "uom_id"
    ).annotate(
        dispatched=Coalesce(Sum("qty"), ZERO),
        dispatched2=Coalesce(Sum("qty2"), ZERO),
    )
    for row in challan_items:
        key = (row["sale_order_item__order_id"], row["product_id"], row["uom_id"])
        if key in result:
            result[key]["dispatched"] += row["dispatched"] or ZERO
            result[key]["dispatched2"] += row["dispatched2"] or ZERO
    for k, v in result.items():
        v["balance"] = v["ordered"] - v["dispatched"]
        v["balance2"] = v["ordered2"] - v["dispatched2"]
    return result


# ---------------------------------------------------------------------------
# Row builder
# ---------------------------------------------------------------------------

def _fmt(d):
    return "" if d is None else d.strftime("%Y-%m-%d")


def _documents_qs_for_code(request, code, account_id=None):
    if code not in TX_CONFIG:
        return None
    model, _doc_field, account_field, _rev, _item_model = TX_CONFIG[code]
    filters = {}
    if account_id:
        filters[f"{account_field}_id"] = account_id
    return data_filter_user_wise(request, model, **filters).order_by("-date", "-id")


def _collect_group_headers(request, group, account_id, date_from, date_to):
    """
    Returns list of (short_code, header_obj) across the group's types,
    with date filtering applied.
    """
    items = []
    for code in GROUP_TYPES.get(group, []):
        qs = _documents_qs_for_code(request, code, account_id=account_id)
        if qs is None:
            continue
        if date_from:
            qs = qs.filter(date__gte=date_from)
        if date_to:
            qs = qs.filter(date__lte=date_to)
        for obj in qs:
            items.append((code, obj))
    return items

def _build_rows_for_tx(request, tx_type, header_qs):
    headers = list(header_qs)
    if not headers:
        return [], {}

    header_ids = [h.id for h in headers]
    _model, doc_field, account_field, items_rev, _item = TX_CONFIG[tx_type]

    items = _item_qs(request, tx_type, header_ids=header_ids).select_related(
        "product", "uom", "uom2"
    ).order_by("id")
    items_by_header = {}
    for it in items:
        hdr_id = getattr(it, "request_id") if tx_type == "PR" else (
            it.order_id if tx_type in ("PO", "SO") else it.challan_id
        )
        items_by_header.setdefault(hdr_id, []).append(it)

    if tx_type == "PR":
        bal_map = _pr_balance_map(request, header_ids)
        bal_key_prefix = "PR"
    elif tx_type == "PO":
        bal_map = _po_balance_map(request, header_ids)
        bal_key_prefix = "PO"
    elif tx_type == "SO":
        bal_map = _so_balance_map(request, header_ids)
        bal_key_prefix = "SO"
    else:
        bal_map = {}
        bal_key_prefix = ""

    rows = []
    for h in headers:
        doc_no = getattr(h, doc_field, "") or ""
        acct = getattr(h, account_field, None)
        acct_name = acct.Account_Name if acct else ""
        header_date = _fmt(getattr(h, "date", None))
        for it in items_by_header.get(h.id, []):
            product = it.product
            key = (h.id, it.product_id, it.uom_id)
            b = bal_map.get(key, {})

            # ✅ Rate: order items (PO/SO) ka apna rate, baaki ke liye blank
            rate = ""
            if tx_type in ("PO", "SO"):
                rate = getattr(it, "rate", None)
                if rate is None:
                    rate = ZERO

            row = {
                "date": header_date,
                "tx_type": tx_type,
                "tx_label": TX_LABEL[tx_type],
                "doc_no": doc_no,
                "account": acct_name,
                "product_code": (product.Code if product else "") or (it.product_code or ""),
                "product_name": (product.item_name if product else "") or (it.product_name or ""),
                "product_description": it.product_description or "",
                "uom": it.uom.unit_value if it.uom else "",
                "uom2": it.uom2.unit_value if it.uom2 else "",
                "qty": it.qty or ZERO,
                "qty2": it.qty2 or ZERO,
                "rate": rate,                       # ✅ sirf ek baar
                "requested": "",
                "ordered": "",
                "received_or_dispatched": "",
                "balance": "",
                "balance2": "",
            }
            if tx_type == "PR":
                row["requested"] = b.get("requested", ZERO)
                row["ordered"] = b.get("ordered", ZERO)
                row["balance"] = b.get("balance", ZERO)
                row["balance2"] = b.get("balance2", ZERO)
            elif tx_type == "PO":
                row["ordered"] = b.get("ordered", ZERO)
                row["received_or_dispatched"] = b.get("received", ZERO)
                row["balance"] = b.get("balance", ZERO)
                row["balance2"] = b.get("balance2", ZERO)
            elif tx_type == "SO":
                row["ordered"] = b.get("ordered", ZERO)
                row["received_or_dispatched"] = b.get("dispatched", ZERO)
                row["balance"] = b.get("balance", ZERO)
                row["balance2"] = b.get("balance2", ZERO)
            elif tx_type in ("PC", "SC"):
                row["received_or_dispatched"] = it.qty or ZERO
            rows.append(row)

    totals = {
        "qty": sum((r["qty"] for r in rows), ZERO),
        "qty2": sum((r["qty2"] for r in rows), ZERO),
    }
    if bal_key_prefix:
        totals["balance"] = sum(
            (r["balance"] for r in rows if isinstance(r["balance"], Decimal)), ZERO
        )
        totals["balance2"] = sum(
            (r["balance2"] for r in rows if isinstance(r["balance2"], Decimal)), ZERO
        )
    return rows, totals

# ---------------------------------------------------------------------------
# Public builder
# ---------------------------------------------------------------------------

def build_report(request, f):
    account_id = f["account_id"]
    tx_type = f["tx_type"]          # ab "Purchase" ya "Sale" ya ""
    doc_id = f["doc_id"]
    date_from = f["date_from"]
    date_to = f["date_to"]

    account_label = "All Accounts"
    if account_id:
        acct = data_filter_user_wise(request, OpenAccount, id=account_id).first()
        if not acct:
            raise Http404("Account not found or not authorised.")
        account_label = f"{acct.Account_Name} [{acct.Code}]"

    # ---- Single-document mode (doc_id diya gaya) ----
    if tx_type and doc_id:
        # doc_id kis short_code ka hai? Group ke andar dhoondo
        found = None
        for code in GROUP_TYPES.get(tx_type, []):
            model = TX_CONFIG[code][0]
            doc = data_filter_user_wise(request, model, id=doc_id).first()
            if doc:
                found = (code, doc)
                break
        if not found:
            raise Http404("Document not found or not authorised.")
        code, doc = found
        doc_label = _doc_label(code, doc)
        rows, totals = _build_rows_for_tx(request, code, [doc])
        return {
            "mode": "doc",
            "rows": rows,
            "totals": totals,
            "title": f"{TX_LABEL[tx_type]} Ledger — {doc_label}",
            "filter_summary": (
                f"Account: {account_label} | Type: {TX_LABEL[tx_type]} | "
                f"Document: {doc_label} | Period: "
                f"{_fmt(date_from) or '—'} to {_fmt(date_to) or '—'}"
            ),
            "group": tx_type,
        }

    # ---- Bulk mode ----
    if not account_id and not (date_from or date_to) and not tx_type:
        return {
            "mode": "empty", "rows": [], "totals": {},
            "title": "Purchase / Sale Ledger",
            "filter_summary": "Choose at least one filter to run the report.",
            "group": "",
        }

    groups = [tx_type] if tx_type else [GROUP_PURCHASE, GROUP_SALE]

    all_rows = []
    all_totals = {"qty": ZERO, "qty2": ZERO, "balance": ZERO, "balance2": ZERO}

    for group in groups:
        for code, header in _collect_group_headers(
            request, group, account_id, date_from, date_to
        ):
            rows, totals = _build_rows_for_tx(request, code, [header])
            all_rows.extend(rows)
            for k in all_totals:
                all_totals[k] += totals.get(k, ZERO)

    all_rows.sort(key=lambda r: (r["date"] or "", r["doc_no"]))

    if tx_type:
        title = f"{TX_LABEL[tx_type]} Ledger"
    else:
        title = "Purchase & Sale Ledger (All Transactions)"

    return {
        "mode": "type" if tx_type else "ledger",
        "rows": all_rows,
        "totals": all_totals,
        "title": title,
        "filter_summary": (
            f"Account: {account_label} | Type: {TX_LABEL.get(tx_type, 'All')} | "
            f"Period: {_fmt(date_from) or '—'} to {_fmt(date_to) or '—'}"
        ),
        "group": tx_type,
    }


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

def ledger_report_view(request):
    allowed, emp = _report_allowed(request)
    if not allowed:
        return HttpResponse("Report access denied.", status=403)

    f = _parse_filters(request)
    for err in f["errors"]:
        messages.error(request, err)

    accounts = _account_qs(request)
    branches = data_filter_branch_data(request)

    report = None
    if request.GET and not f["errors"]:
        report = build_report(request, f)

    # Group ke saare short-codes ke documents (label me type prefix)
    doc_options = []
    if f["tx_type"]:
        for code in GROUP_TYPES.get(f["tx_type"], []):
            qs = _documents_qs_for_code(request, code, account_id=f["account_id"])[:200]
            for obj in qs:
                doc_options.append({
                    "id": obj.id,
                    "label": f"[{DOC_TYPE_LABEL[code]}] {_doc_label(code, obj)}",
                })

    account_options = [
        {"id": a.id, "label": f"{a.Account_Name} — {a.Account_type}"}
        for a in accounts
    ]

    ctx = {
        "title": "Purchase / Sale Ledger Report",
        "account_options": account_options,
        "branches": branches,
        "tx_types": TX_TYPES,          # ab sirf 2 options
        "selected_account": f["account_id"] or "",
        "selected_tx_type": f["tx_type"] or "",
        "selected_doc": f["doc_id"] or "",
        "date_from": _fmt(f["date_from"]),
        "date_to": _fmt(f["date_to"]),
        "doc_options": doc_options,
        "report": report,
        "emp": emp,
    }
    return render(request, "admin/purchase_sale_ledger.html", ctx)


@require_GET
def ajax_document_options(request):
    allowed, _emp = _report_allowed(request)
    if not allowed:
        return JsonResponse({"error": "forbidden"}, status=403)

    group = (request.GET.get("tx_type") or "").strip()
    if group not in GROUP_TYPES:
        return JsonResponse({"error": "invalid tx_type"}, status=400)

    account_raw = (request.GET.get("account") or "").strip()
    account_id = None
    if account_raw:
        try:
            account_id = int(account_raw)
        except (ValueError, TypeError):
            return JsonResponse({"error": "invalid account"}, status=400)

    data = []
    for code in GROUP_TYPES[group]:
        qs = _documents_qs_for_code(request, code, account_id=account_id)[:200]
        for obj in qs:
            data.append({
                "id": obj.id,
                "label": f"[{DOC_TYPE_LABEL[code]}] {_doc_label(code, obj)}",
            })
    return JsonResponse(data, safe=False)


# ---------------------------------------------------------------------------
# Excel export
# ---------------------------------------------------------------------------

def ledger_export_excel(request):
    allowed, _emp = _report_allowed(request)
    if not allowed:
        return HttpResponse("Report access denied.", status=403)

    f = _parse_filters(request)
    if f["errors"]:
        return HttpResponse("; ".join(f["errors"]), status=400)
    if not request.GET:
        return HttpResponse("No filters supplied.", status=400)

    report = build_report(request, f)
    rows = report["rows"]
    totals = report["totals"]

    wb = Workbook()
    ws = wb.active
    ws.title = "Ledger"

    ws.append([report["title"]])
    ws.append([report["filter_summary"]])
    ws.append([f"Generated: {timezone.now():%Y-%m-%d %H:%M}"])
    ws.append([])

    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"].font = Font(italic=True)
    ws["A3"].font = Font(italic=True)

    include_rate = f["tx_type"] in ("PO", "SO")

    headers = [
        "Date", "Type", "Document #", "Account",
        "Product Code", "Product Name", "Description",
        "UOM", "Qty", "UOM2", "Qty2",
    ]
    if include_rate:
        headers.append("Rate")
    headers += ["Requested", "Ordered", "Received/Disp.", "Balance", "Balance (Sec)"]
    ws.append(headers)
    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(bold=True, color="FFFFFF")
    for cell in ws[5]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for r in rows:
        row_vals = [
            r["date"], r["tx_label"], r["doc_no"], r["account"],
            r["product_code"], r["product_name"], r["product_description"],
            r["uom"], float(r["qty"] or 0), r["uom2"], float(r["qty2"] or 0),
        ]
        if include_rate:
            row_vals.append(
                float(r["rate"]) if isinstance(r["rate"], (Decimal, int, float)) else ""
            )
        row_vals += [
            float(r["requested"]) if isinstance(r["requested"], Decimal) else "",
            float(r["ordered"]) if isinstance(r["ordered"], Decimal) else "",
            float(r["received_or_dispatched"]) if isinstance(r["received_or_dispatched"], Decimal) else "",
            float(r["balance"]) if isinstance(r["balance"], Decimal) else "",
            float(r["balance2"]) if isinstance(r["balance2"], Decimal) else "",
        ]
        ws.append(row_vals)
    ws.append(["", "", "", "", "", "", "", "TOTAL",
            float(totals.get("qty", 0)), "", float(totals.get("qty2", 0)),
            "",   # Rate total blank
            "", "", "",
            float(totals.get("balance", 0)),
            float(totals.get("balance2", 0))])
    
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True)

    widths = [12, 16, 18, 25, 14, 30, 30, 8, 12, 8, 12, 12, 12, 12, 14, 12, 14]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + i)].width = w

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    stamp = timezone.now().strftime("%Y%m%d_%H%M")
    response["Content-Disposition"] = (
        f'attachment; filename="Purchase_Sale_Ledger_{stamp}.xlsx"'
    )
    wb.save(response)
    return response


# ---------------------------------------------------------------------------
# PDF export
# ---------------------------------------------------------------------------


import re
import traceback
from xhtml2pdf import pisa
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.utils import timezone


def ledger_export_pdf(request):
    allowed, _emp = _report_allowed(request)
    if not allowed:
        return HttpResponse("Report access denied.", status=403)

    f = _parse_filters(request)

    if f["errors"]:
        return HttpResponse("; ".join(f["errors"]), status=400)

    if not request.GET:
        return HttpResponse("No filters supplied.", status=400)

    report = build_report(request, f)

    html = render_to_string(
        "admin/purchase_sale_ledger_pdf.html",
        {
            "report": report,
            "generated": timezone.now().strftime("%Y-%m-%d %H:%M"),
        },
    )

    # PDF response must be created BEFORE CreatePDF()
    response = HttpResponse(content_type="application/pdf")

    stamp = timezone.now().strftime("%Y%m%d_%H%M")
    response["Content-Disposition"] = (
        f'attachment; filename="Purchase_Sale_Ledger_{stamp}.pdf"'
    )

    try:
        # Temporary test: remove stylesheet
        test_html = re.sub(
            r"<style[^>]*>.*?</style>",
            "",
            html,
            flags=re.IGNORECASE | re.DOTALL,
        )

        result = pisa.CreatePDF(
            html,
            dest=response,
            encoding="utf-8"
        )

    except Exception as e:
        traceback.print_exc()

        return HttpResponse(
            f"PDF generation error: {str(e)}",
            status=500,
        )

    if result.err:
        return HttpResponse(
            f"PDF generation error: {result.err}",
            status=500,
        )

    return response
