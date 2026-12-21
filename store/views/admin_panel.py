import csv
from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Avg, Count, Max, Q, Sum
from django.db.models.functions import Coalesce, ExtractMonth, ExtractYear, TruncDate
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from store.evaluation import evaluate_all_algorithms
from store.forms import (
    AppReleaseForm,
    CategoryForm,
    CouponForm,
    OrderStatusForm,
    ProductForm,
    ProductVariantForm,
    validate_uploaded_image,
)
from store.models import (
    AdminNotification,
    AppRelease,
    CartItem,
    Category,
    Coupon,
    CustomerProfile,
    Order,
    OrderItem,
    Product,
    ProductImage,
    ProductVariant,
    Review,
    WishlistItem,
)
from store.services.admin_notifications import (
    LOW_STOCK_THRESHOLD,
    get_actionable_tasks,
    get_admin_notifications_payload,
)
from store.services.order_service import OrderServiceError, update_order_status as apply_status_update
from store.services.recommendations import (
    get_budget_based_recommendations,
    get_collaborative_recommendations,
    get_hybrid_recommendations,
    get_user_budget_profile,
    invalidate_recommendation_cache,
)


def _admin_nav_counts():
    notif_payload = get_admin_notifications_payload(limit=20, sync=True)
    return {
        'nav_pending_orders': Order.objects.filter(status=Order.STATUS_PENDING).count(),
        'nav_low_stock': Product.objects.filter(stock__lte=LOW_STOCK_THRESHOLD).count(),
        'nav_customers_count': User.objects.filter(is_staff=False).count(),
        'nav_reviews_count': Review.objects.count(),
        'nav_coupons_count': Coupon.objects.filter(is_active=True).count(),
        'nav_app_releases_count': AppRelease.objects.filter(is_active=True).count(),
        'nav_notifications': notif_payload,
        'nav_unread_notifications': notif_payload['unread_count'],
    }


def _build_store_analytics(selected_year):
    """Build complete structured chart datasets & executive KPIs for Dashboard and Reports."""
    current_year = timezone.localdate().year
    today = timezone.localdate()

    active_orders_qs = Order.objects.exclude(status=Order.STATUS_CANCELLED)
    active_orders_agg = active_orders_qs.aggregate(
        total=Sum('total_amount'),
        discounts=Sum('discount_amount'),
        active_count=Count('id'),
    )
    total_revenue = active_orders_agg['total'] or Decimal('0.00')
    total_discount_given = active_orders_agg['discounts'] or Decimal('0.00')
    active_orders_count = active_orders_agg['active_count'] or 0
    avg_order_value = (
        (total_revenue / active_orders_count).quantize(Decimal('0.01'))
        if active_orders_count > 0
        else Decimal('0.00')
    )

    total_orders_count = Order.objects.count()
    status_counts_map = dict(
        Order.objects.values('status').annotate(c=Count('id')).values_list('status', 'c')
    )
    pending_orders = status_counts_map.get(Order.STATUS_PENDING, 0)
    delivered_orders = status_counts_map.get(Order.STATUS_DELIVERED, 0)
    cancelled_orders = status_counts_map.get(Order.STATUS_CANCELLED, 0)
    fulfillment_rate_pct = (
        int(round((delivered_orders / active_orders_count) * 100))
        if active_orders_count > 0
        else 0
    )
    cancel_rate_pct = (
        int(round((cancelled_orders / total_orders_count) * 100))
        if total_orders_count > 0
        else 0
    )
    status_tabs = [
        {'name': choice[0], 'count': status_counts_map.get(choice[0], 0)}
        for choice in Order.STATUS_CHOICES
    ]
    order_status_labels = [choice[0] for choice in Order.STATUS_CHOICES]
    order_status_data = [status_counts_map.get(choice[0], 0) for choice in Order.STATUS_CHOICES]

    # Years available
    db_years = list(
        Order.objects.annotate(year=ExtractYear('created_at'))
        .values_list('year', flat=True)
        .distinct()
    )
    available_years = sorted({y for y in db_years if y} | {current_year, selected_year}, reverse=True)

    # Monthly Revenue, Orders & Discounts for selected year
    monthly_rows = (
        active_orders_qs.filter(created_at__year=selected_year)
        .annotate(month=ExtractMonth('created_at'))
        .values('month')
        .annotate(
            total=Sum('total_amount'),
            orders=Count('id'),
            discounts=Sum('discount_amount'),
        )
        .order_by('month')
    )
    revenue_dataset = [0.0] * 12
    orders_monthly_dataset = [0] * 12
    discounts_monthly_dataset = [0.0] * 12
    for entry in monthly_rows:
        m = entry['month']
        if m and 1 <= m <= 12:
            revenue_dataset[m - 1] = float(entry['total'] or 0.0)
            orders_monthly_dataset[m - 1] = int(entry['orders'] or 0)
            discounts_monthly_dataset[m - 1] = float(entry['discounts'] or 0.0)

    # Last 30 days & Last 7 days daily trend
    start_30d = today - timedelta(days=29)
    daily_rows = (
        active_orders_qs.filter(created_at__date__gte=start_30d)
        .annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(total=Sum('total_amount'), orders=Count('id'))
        .order_by('day')
    )
    daily_map = {
        row['day']: (float(row['total'] or 0.0), int(row['orders'] or 0))
        for row in daily_rows
        if row['day']
    }
    daily_30d_labels = []
    daily_30d_revenue = []
    daily_30d_orders = []
    for offset in range(30):
        d = start_30d + timedelta(days=offset)
        rev, cnt = daily_map.get(d, (0.0, 0))
        daily_30d_labels.append(d.strftime('%d %b'))
        daily_30d_revenue.append(round(rev, 2))
        daily_30d_orders.append(cnt)

    # Category revenue + units & Top Selling Products
    category_sales = defaultdict(float)
    category_units = Counter()
    product_sales = defaultdict(float)
    product_units = Counter()
    product_names = {}
    product_stocks = {}
    total_units_sold = 0

    active_items = (
        OrderItem.objects.exclude(order__status=Order.STATUS_CANCELLED)
        .select_related('product__category')
    )
    for item in active_items:
        subtotal_f = float(item.subtotal)
        qty = int(item.quantity or 0)
        total_units_sold += qty
        if item.product and item.product.category:
            cat_name = item.product.category.name
        else:
            cat_name = 'Removed Products'
        category_sales[cat_name] += subtotal_f
        category_units[cat_name] += qty

        pid_key = item.product_id or f'deleted:{item.product_name}'
        product_sales[pid_key] += subtotal_f
        product_units[pid_key] += qty
        product_names[pid_key] = item.product.name if item.product else (item.product_name or 'Deleted Product')
        product_stocks[pid_key] = item.product.stock if item.product else 0

    total_cat_sales = sum(category_sales.values()) or 1.0
    category_breakdown = sorted(
        [
            {
                'name': name,
                'revenue': round(amount, 2),
                'units': int(category_units[name]),
                'share_pct': int(round((amount / total_cat_sales) * 100)),
            }
            for name, amount in category_sales.items()
        ],
        key=lambda row: row['revenue'],
        reverse=True,
    )

    top_products_rows = sorted(
        [
            {
                'id': pid if isinstance(pid, int) else None,
                'name': product_names[pid],
                'short_name': (
                    product_names[pid][:18].rstrip() + '…'
                    if len(product_names[pid]) > 19
                    else product_names[pid]
                ),
                'revenue': round(rev, 2),
                'units': int(product_units[pid]),
                'stock': int(product_stocks[pid]),
            }
            for pid, rev in product_sales.items()
        ],
        key=lambda r: (-r['revenue'], -r['units']),
    )[:6]

    # Inventory health distribution
    total_products_count = Product.objects.count()
    healthy_stock_count = Product.objects.filter(is_available=True, stock__gt=LOW_STOCK_THRESHOLD).count()
    low_stock_only_count = Product.objects.filter(
        is_available=True, stock__gt=0, stock__lte=LOW_STOCK_THRESHOLD
    ).count()
    oos_stock_count = Product.objects.filter(is_available=True, stock=0).count()
    hidden_products_count = Product.objects.filter(is_available=False).count()
    low_stock_products = list(
        Product.objects.select_related('category')
        .filter(is_available=True, stock__lte=LOW_STOCK_THRESHOLD)
        .order_by('stock', 'name')[:6]
    )

    # Ratings histogram (5★ -> 1★)
    review_counts_map = dict(
        Review.objects.values('stars').annotate(c=Count('id')).values_list('stars', 'c')
    )
    avg_store_rating = round(float(Review.objects.aggregate(avg=Avg('stars'))['avg'] or 0.0), 2)
    rating_dist_labels = ['5★', '4★', '3★', '2★', '1★']
    rating_dist_data = [int(review_counts_map.get(s, 0)) for s in (5, 4, 3, 2, 1)]

    # Top Cities by revenue
    city_rows = list(
        active_orders_qs.exclude(city='')
        .values('city')
        .annotate(revenue=Sum('total_amount'), orders=Count('id'))
        .order_by('-revenue')[:6]
    )
    top_cities_labels = [r['city'] for r in city_rows]
    top_cities_revenue = [round(float(r['revenue'] or 0.0), 2) for r in city_rows]
    top_cities_orders = [int(r['orders'] or 0) for r in city_rows]

    # Coupon performance
    coupon_orders = (
        active_orders_qs.exclude(coupon_code='')
        .values('coupon_code')
        .annotate(uses=Count('id'), savings=Sum('discount_amount'))
        .order_by('-uses')[:6]
    )
    coupon_perf_rows = [
        {
            'code': r['coupon_code'],
            'uses': int(r['uses'] or 0),
            'savings': round(float(r['savings'] or 0.0), 2),
        }
        for r in coupon_orders
    ]

    # Top Customers by LTV
    top_customers = list(
        User.objects.annotate(
            order_count=Count('orders', filter=~Q(orders__status=Order.STATUS_CANCELLED), distinct=True),
            total_spent=Coalesce(
                Sum('orders__total_amount', filter=~Q(orders__status=Order.STATUS_CANCELLED)),
                Decimal('0.00'),
            ),
        )
        .filter(order_count__gt=0)
        .order_by('-total_spent')[:6]
    )

    return {
        'selected_year': selected_year,
        'available_years': available_years,
        'total_revenue': total_revenue,
        'total_discount_given': total_discount_given,
        'avg_order_value': avg_order_value,
        'active_orders_count': active_orders_count,
        'total_orders_count': total_orders_count,
        'pending_orders': pending_orders,
        'delivered_orders': delivered_orders,
        'cancelled_orders': cancelled_orders,
        'fulfillment_rate_pct': fulfillment_rate_pct,
        'cancel_rate_pct': cancel_rate_pct,
        'total_units_sold': total_units_sold,
        'avg_store_rating': avg_store_rating,
        'status_tabs': status_tabs,
        'total_products_count': total_products_count,
        'healthy_stock_count': healthy_stock_count,
        'low_stock_only_count': low_stock_only_count,
        'oos_stock_count': oos_stock_count,
        'hidden_products_count': hidden_products_count,
        'low_stock_products': low_stock_products,
        'category_breakdown': category_breakdown,
        'top_products_rows': top_products_rows,
        'coupon_perf_rows': coupon_perf_rows,
        'top_customers': top_customers,
        'actionable_tasks': get_actionable_tasks(),
        # Chart JSON payloads
        'revenue_dataset': revenue_dataset,
        'category_labels': [row['name'] for row in category_breakdown],
        'category_data': [row['revenue'] for row in category_breakdown],
        'charts_payload': {
            'monthly': {
                'labels': ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
                'revenue': revenue_dataset,
                'orders': orders_monthly_dataset,
                'discounts': discounts_monthly_dataset,
            },
            'daily30': {
                'labels': daily_30d_labels,
                'revenue': daily_30d_revenue,
                'orders': daily_30d_orders,
            },
            'daily7': {
                'labels': daily_30d_labels[-7:],
                'revenue': daily_30d_revenue[-7:],
                'orders': daily_30d_orders[-7:],
            },
            'orderStatus': {
                'labels': order_status_labels,
                'data': order_status_data,
            },
            'categories': {
                'labels': [row['name'] for row in category_breakdown],
                'revenue': [row['revenue'] for row in category_breakdown],
                'units': [row['units'] for row in category_breakdown],
            },
            'topProducts': {
                'labels': [row['short_name'] for row in top_products_rows],
                'fullNames': [row['name'] for row in top_products_rows],
                'revenue': [row['revenue'] for row in top_products_rows],
                'units': [row['units'] for row in top_products_rows],
            },
            'inventoryHealth': {
                'labels': ['Healthy (>5)', 'Low Stock (1–5)', 'Out of Stock'],
                'data': [healthy_stock_count, low_stock_only_count, oos_stock_count],
            },
            'ratings': {
                'labels': rating_dist_labels,
                'data': rating_dist_data,
            },
            'topCities': {
                'labels': top_cities_labels,
                'revenue': top_cities_revenue,
                'orders': top_cities_orders,
            },
        },
    }


def _csv_safe(value):
    text = str(value if value is not None else '')
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + text
    return text


def _filter_orders_queryset(request):
    status_filter = (request.GET.get('status') or '').strip()
    search_query = (request.GET.get('q') or '').strip()

    orders_qs = (
        Order.objects.select_related('user')
        .prefetch_related('items__product')
        .order_by('-created_at')
    )

    valid_statuses = dict(Order.STATUS_CHOICES)
    if status_filter in valid_statuses:
        orders_qs = orders_qs.filter(status=status_filter)
    else:
        status_filter = ''

    if search_query:
        q_filter = (
            Q(full_name__icontains=search_query)
            | Q(phone_number__icontains=search_query)
            | Q(city__icontains=search_query)
            | Q(pincode__icontains=search_query)
            | Q(user__username__icontains=search_query)
            | Q(user__email__icontains=search_query)
        )
        if search_query.lstrip('#').isdigit():
            q_filter |= Q(id=int(search_query.lstrip('#')))
        orders_qs = orders_qs.filter(q_filter)

    return orders_qs, status_filter, search_query


@staff_member_required(login_url='user_login')
def admin_orders_dashboard(request):
    current_year = timezone.localdate().year
    raw_year = request.GET.get('year')
    try:
        selected_year = int(raw_year) if raw_year else current_year
    except (TypeError, ValueError):
        selected_year = current_year

    orders_qs, status_filter, search_query = _filter_orders_queryset(request)
    analytics = _build_store_analytics(selected_year)

    context = {
        **_admin_nav_counts(),
        **analytics,
        'active_section': 'orders',
        'orders': orders_qs,
        'status_filter': status_filter,
        'status_choices': [choice[0] for choice in Order.STATUS_CHOICES],
        'search_query': search_query,
    }
    return render(request, 'store/admin_dashboard.html', context)


@staff_member_required(login_url='user_login')
def admin_analytics_reports(request):
    """Dedicated Executive Reports & Deep Analytics studio with full visual charts and exports."""
    current_year = timezone.localdate().year
    raw_year = request.GET.get('year')
    try:
        selected_year = int(raw_year) if raw_year else current_year
    except (TypeError, ValueError):
        selected_year = current_year

    analytics = _build_store_analytics(selected_year)
    return render(
        request,
        'store/admin_analytics.html',
        {
            **_admin_nav_counts(),
            **analytics,
            'active_section': 'analytics',
        },
    )


@staff_member_required(login_url='user_login')
def admin_analytics_export_csv(request):
    """Export a clean multi-section Store Analytics & Revenue Summary CSV report."""
    current_year = timezone.localdate().year
    raw_year = request.GET.get('year')
    try:
        selected_year = int(raw_year) if raw_year else current_year
    except (TypeError, ValueError):
        selected_year = current_year

    analytics = _build_store_analytics(selected_year)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = (
        f'attachment; filename="desikart_analytics_{selected_year}_{timezone.localdate()}.csv"'
    )
    writer = csv.writer(response)
    writer.writerow(['DesiKart Analytics Report', f'Year {selected_year}', str(timezone.localdate())])
    writer.writerow([])
    writer.writerow(['Metric', 'Value'])
    writer.writerow(['Gross Revenue (INR)', f'{analytics["total_revenue"]:.2f}'])
    writer.writerow(['Average Order Value (INR)', f'{analytics["avg_order_value"]:.2f}'])
    writer.writerow(['Promo Discounts Given (INR)', f'{analytics["total_discount_given"]:.2f}'])
    writer.writerow(['Total Orders', analytics['total_orders_count']])
    writer.writerow(['Active (Non-Cancelled) Orders', analytics['active_orders_count']])
    writer.writerow(['Fulfillment Rate (%)', f'{analytics["fulfillment_rate_pct"]}%'])
    writer.writerow(['Total Units Sold', analytics['total_units_sold']])
    writer.writerow(['Average Store Rating', analytics['avg_store_rating']])
    writer.writerow([])
    writer.writerow(['Monthly Breakdown', 'Revenue (INR)', 'Orders', 'Discounts (INR)'])
    monthly = analytics['charts_payload']['monthly']
    for idx, label in enumerate(monthly['labels']):
        writer.writerow([
            label,
            f"{monthly['revenue'][idx]:.2f}",
            monthly['orders'][idx],
            f"{monthly['discounts'][idx]:.2f}",
        ])
    writer.writerow([])
    writer.writerow(['Department', 'Revenue (INR)', 'Units Sold', 'Share (%)'])
    for row in analytics['category_breakdown']:
        writer.writerow([_csv_safe(row['name']), f"{row['revenue']:.2f}", row['units'], f"{row['share_pct']}%"])
    writer.writerow([])
    writer.writerow(['Top Selling Products', 'Units Sold', 'Revenue (INR)', 'Remaining Stock'])
    for row in analytics['top_products_rows']:
        writer.writerow([_csv_safe(row['name']), row['units'], f"{row['revenue']:.2f}", row['stock']])
    return response


@staff_member_required(login_url='user_login')
@require_POST
def admin_orders_bulk_status(request):
    """Update fulfillment status for multiple selected orders atomically."""
    raw_ids = request.POST.getlist('order_ids')
    new_status = (request.POST.get('bulk_status') or '').strip()
    valid_statuses = dict(Order.STATUS_CHOICES)

    if new_status not in valid_statuses:
        messages.error(request, 'Choose a valid fulfillment status for bulk update.')
        return redirect('admin_orders_dashboard')

    order_ids = [int(oid) for oid in raw_ids if str(oid).isdigit()]
    if not order_ids:
        messages.warning(request, 'Select at least one order first.')
        return redirect('admin_orders_dashboard')

    updated = 0
    errors = 0
    for oid in order_ids:
        try:
            apply_status_update(oid, new_status)
            updated += 1
        except OrderServiceError:
            errors += 1

    if updated:
        messages.success(
            request,
            f'Updated {updated} order{"s" if updated != 1 else ""} to "{new_status}".',
        )
    if errors:
        messages.warning(request, f'{errors} order{"s" if errors != 1 else ""} could not be updated.')
    return redirect('admin_orders_dashboard')


@staff_member_required(login_url='user_login')
def admin_orders_export_csv(request):
    orders_qs, status_filter, _ = _filter_orders_queryset(request)
    filename_suffix = f'_{status_filter.lower()}' if status_filter else ''
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = (
        f'attachment; filename="desikart_orders{filename_suffix}_{timezone.localdate()}.csv"'
    )

    writer = csv.writer(response)
    writer.writerow([
        'Order ID',
        'Status',
        'Placed At',
        'Customer Name',
        'Username',
        'Email',
        'Phone',
        'Address',
        'City',
        'Pincode',
        'Items',
        'Total (INR)',
    ])

    for order in orders_qs:
        items_summary = '; '.join(
            f'{item.display_name} x{item.quantity} (Rs.{item.price})'
            for item in order.items.all()
        )
        writer.writerow([
            order.id,
            _csv_safe(order.status),
            timezone.localtime(order.created_at).strftime('%Y-%m-%d %H:%M'),
            _csv_safe(order.full_name),
            _csv_safe(order.user.username),
            _csv_safe(order.user.email),
            _csv_safe(order.phone_number),
            _csv_safe(order.shipping_address),
            _csv_safe(order.city),
            _csv_safe(order.pincode),
            _csv_safe(items_summary),
            f'{order.total_amount:.2f}',
        ])
    return response


@staff_member_required(login_url='user_login')
def admin_order_invoice(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related('user').prefetch_related('items__product'),
        id=order_id,
    )
    return render(
        request,
        'store/admin_order_invoice.html',
        {
            'order': order,
            'items': order.items.all(),
        },
    )


@staff_member_required(login_url='user_login')
@require_POST
def update_order_status(request, order_id):
    form = OrderStatusForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Invalid order status selected.')
        return redirect('admin_orders_dashboard')

    new_status = form.cleaned_data['status']
    try:
        order = apply_status_update(order_id, new_status)
        messages.success(
            request,
            f'Order #{order.id} updated to {order.status} and customer email queued.',
        )
    except OrderServiceError as exc:
        messages.error(request, str(exc))

    return redirect('admin_orders_dashboard')


@staff_member_required(login_url='user_login')
def admin_products_list(request):
    search_query = (request.GET.get('q') or '').strip()
    category_slug = (request.GET.get('category') or '').strip()
    stock_filter = (request.GET.get('stock_filter') or '').strip()

    products = (
        Product.objects.select_related('category')
        .prefetch_related('gallery_images', 'variants')
        .with_rating_stats()
        .order_by('-created_at')
    )
    if search_query:
        products = products.filter(
            Q(name__icontains=search_query) | Q(description__icontains=search_query)
        )
    if category_slug:
        products = products.filter(category__slug=category_slug)

    if stock_filter == 'low':
        products = products.filter(stock__gt=0, stock__lte=5)
    elif stock_filter == 'oos':
        products = products.filter(stock=0)
    elif stock_filter == 'discount':
        products = products.filter(discount_price__isnull=False)
    elif stock_filter == 'hidden':
        products = products.filter(is_available=False)
    else:
        stock_filter = ''

    context = {
        **_admin_nav_counts(),
        'active_section': 'products',
        'products': products,
        'search_query': search_query,
        'selected_category': category_slug,
        'stock_filter': stock_filter,
        'all_categories': Category.objects.all(),
        'total_catalog_count': Product.objects.count(),
        'low_stock_count': Product.objects.filter(stock__gt=0, stock__lte=5).count(),
        'out_of_stock_count': Product.objects.filter(stock=0).count(),
        'on_discount_count': Product.objects.filter(discount_price__isnull=False).count(),
        'hidden_count': Product.objects.filter(is_available=False).count(),
        'total_gallery_photos': ProductImage.objects.count(),
    }
    return render(request, 'store/admin_products.html', context)


@staff_member_required(login_url='user_login')
@require_POST
def admin_product_quick_restock(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    raw_delta = request.POST.get('delta')
    raw_stock = request.POST.get('stock')

    try:
        if raw_delta is not None:
            delta = int(raw_delta)
            new_stock = max(0, product.stock + delta)
        elif raw_stock is not None:
            new_stock = max(0, int(raw_stock))
            delta = new_stock - product.stock
        else:
            delta = 5
            new_stock = product.stock + 5
    except (TypeError, ValueError):
        messages.error(request, 'Please provide a valid stock number.')
        return redirect('admin_products_list')

    lowest_variant = product.variants.filter(is_active=True).order_by('stock', 'id').first()
    if lowest_variant is not None:
        lowest_variant.stock = max(0, lowest_variant.stock + delta)
        lowest_variant.save(update_fields=['stock'])
        product.sync_stock_from_variants()
        messages.success(
            request,
            f'Restocked "{product.name}" ({lowest_variant.label}) — total stock is now {product.stock}.',
        )
    else:
        product.stock = new_stock
        product.save(update_fields=['stock', 'updated_at'])
        messages.success(request, f'Stock for "{product.name}" updated to {product.stock}.')
    return redirect(request.POST.get('next') or 'admin_products_list')


@staff_member_required(login_url='user_login')
@require_POST
def admin_product_toggle_visibility(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    product.is_available = not product.is_available
    product.save(update_fields=['is_available', 'updated_at'])
    state_label = 'published live' if product.is_available else 'hidden from storefront'
    messages.info(request, f'"{product.name}" is now {state_label}.')
    return redirect(request.POST.get('next') or 'admin_products_list')


def _save_gallery_uploads(product, files_list):
    """Validate and attach multiple uploaded gallery images to a product."""
    saved = 0
    errors = []
    next_order = (
        product.gallery_images.order_by('-sort_order').values_list('sort_order', flat=True).first()
        or 0
    ) + 1

    for idx, img_file in enumerate(files_list):
        try:
            sanitized_image = validate_uploaded_image(img_file)
            ProductImage.objects.create(
                product=product,
                image=sanitized_image,
                alt_text=f'{product.name} view {next_order + idx}',
                sort_order=next_order + idx,
            )
            saved += 1
        except ValidationError as exc:
            errors.append(f'{img_file.name}: {exc.messages[0]}')
    return saved, errors


@staff_member_required(login_url='user_login')
def admin_product_create(request):
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                product = form.save()
                extra_files = request.FILES.getlist('gallery_images')
                saved_count, img_errors = _save_gallery_uploads(product, extra_files)

            for err in img_errors:
                messages.warning(request, f'Skipped gallery image — {err}')
            suffix = f' with {saved_count} gallery image(s)' if saved_count else ''
            messages.success(request, f'Product "{product.name}" created{suffix}.')
            return redirect('admin_product_edit', product_id=product.id)
    else:
        form = ProductForm()

    return render(
        request,
        'store/admin_product_form.html',
        {
            **_admin_nav_counts(),
            'active_section': 'products',
            'form': form,
            'product': None,
            'gallery_images': [],
            'variants': [],
            'variant_form': None,
            'cart_watchers_count': 0,
            'is_edit': False,
        },
    )


@staff_member_required(login_url='user_login')
def admin_product_edit(request, product_id):
    product = get_object_or_404(
        Product.objects.select_related('category').prefetch_related('gallery_images', 'variants'),
        id=product_id,
    )

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            with transaction.atomic():
                product = form.save()
                extra_files = request.FILES.getlist('gallery_images')
                saved_count, img_errors = _save_gallery_uploads(product, extra_files)

            for err in img_errors:
                messages.warning(request, f'Skipped gallery image — {err}')
            suffix = f' and added {saved_count} gallery image(s)' if saved_count else ''
            messages.success(request, f'Updated "{product.name}"{suffix}.')
            return redirect('admin_product_edit', product_id=product.id)
    else:
        form = ProductForm(instance=product)

    cart_watchers_count = (
        CartItem.objects.filter(product_id=product.id)
        .values('cart__user_id')
        .distinct()
        .count()
    )
    wishlist_watchers_count = WishlistItem.objects.filter(product_id=product.id).count()

    return render(
        request,
        'store/admin_product_form.html',
        {
            **_admin_nav_counts(),
            'active_section': 'products',
            'form': form,
            'product': product,
            'gallery_images': product.gallery_images.all(),
            'variants': product.variants.all(),
            'variant_form': ProductVariantForm(initial={'stock': 10, 'is_active': True}),
            'cart_watchers_count': cart_watchers_count,
            'wishlist_watchers_count': wishlist_watchers_count,
            'is_edit': True,
        },
    )


@staff_member_required(login_url='user_login')
@require_POST
def admin_product_variant_add(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    form = ProductVariantForm(request.POST)
    if form.is_valid():
        size = form.cleaned_data['size']
        color = form.cleaned_data['color']
        sku = form.cleaned_data['sku']
        if ProductVariant.objects.filter(product=product, size=size, color=color).exists():
            dup_label = ' · '.join(p for p in (size, color) if p)
            messages.warning(
                request,
                f'Variant "{dup_label}" already exists for {product.name}.',
            )
            return redirect('admin_product_edit', product_id=product.id)
        if sku and ProductVariant.objects.filter(sku=sku).exists():
            messages.error(request, f'SKU "{sku}" is already assigned to another variant.')
            return redirect('admin_product_edit', product_id=product.id)

        variant = form.save(commit=False)
        variant.product = product
        variant.save()
        product.sync_stock_from_variants()
        messages.success(
            request,
            f'Added variant "{variant.label}" (SKU: {variant.sku}) with {variant.stock} in stock.',
        )
    else:
        for field_errors in form.errors.values():
            for err in field_errors:
                messages.error(request, err)
    return redirect('admin_product_edit', product_id=product.id)


@staff_member_required(login_url='user_login')
@require_POST
def admin_product_variant_restock(request, product_id, variant_id):
    product = get_object_or_404(Product, id=product_id)
    variant = get_object_or_404(ProductVariant, id=variant_id, product=product)
    raw_delta = request.POST.get('delta')
    try:
        delta = int(raw_delta) if raw_delta is not None else 5
    except (TypeError, ValueError):
        delta = 5
    variant.stock = max(0, variant.stock + delta)
    variant.save(update_fields=['stock'])
    product.sync_stock_from_variants()
    messages.success(
        request,
        f'Restocked "{variant.label}" to {variant.stock} units (total product stock: {product.stock}).',
    )
    return redirect('admin_product_edit', product_id=product.id)


@staff_member_required(login_url='user_login')
@require_POST
def admin_product_variant_toggle(request, product_id, variant_id):
    product = get_object_or_404(Product, id=product_id)
    variant = get_object_or_404(ProductVariant, id=variant_id, product=product)
    variant.is_active = not variant.is_active
    variant.save(update_fields=['is_active'])
    product.sync_stock_from_variants()
    state = 'enabled' if variant.is_active else 'paused'
    messages.info(request, f'Variant "{variant.label}" {state}.')
    return redirect('admin_product_edit', product_id=product.id)


@staff_member_required(login_url='user_login')
@require_POST
def admin_product_variant_delete(request, product_id, variant_id):
    product = get_object_or_404(Product, id=product_id)
    variant = get_object_or_404(ProductVariant, id=variant_id, product=product)
    label = variant.label
    variant.delete()
    if product.variants.exists():
        product.sync_stock_from_variants()
    messages.info(request, f'Deleted variant "{label}".')
    return redirect('admin_product_edit', product_id=product.id)


@staff_member_required(login_url='user_login')
@require_POST
def admin_product_image_delete(request, product_id, image_id):
    product = get_object_or_404(Product, id=product_id)
    img = get_object_or_404(ProductImage, id=image_id, product=product)
    img.delete()
    messages.info(request, 'Gallery image removed.')
    return redirect('admin_product_edit', product_id=product.id)


@staff_member_required(login_url='user_login')
@require_POST
def admin_product_delete(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    name = product.name
    product.delete()
    messages.info(request, f'Product "{name}" deleted. Historical order records were preserved.')
    return redirect('admin_products_list')


@staff_member_required(login_url='user_login')
def admin_categories_manage(request):
    if request.method == 'POST':
        form = CategoryForm(request.POST, request.FILES)
        if form.is_valid():
            cat = form.save()
            messages.success(request, f'Category "{cat.name}" created.')
            return redirect('admin_categories_manage')
    else:
        form = CategoryForm()

    categories = Category.objects.annotate(product_count=Count('products')).order_by('name')
    return render(
        request,
        'store/admin_categories.html',
        {
            **_admin_nav_counts(),
            'active_section': 'categories',
            'form': form,
            'categories_list': categories,
        },
    )


@staff_member_required(login_url='user_login')
@require_POST
def admin_category_edit(request, category_id):
    cat = get_object_or_404(Category, id=category_id)
    form = CategoryForm(request.POST, request.FILES, instance=cat)
    if form.is_valid():
        updated = form.save()
        messages.success(request, f'Updated category "{updated.name}".')
    else:
        err = next(iter(form.errors.values()))[0] if form.errors else 'Invalid category details.'
        messages.error(request, err)
    return redirect('admin_categories_manage')


@staff_member_required(login_url='user_login')
@require_POST
def admin_category_delete(request, category_id):
    cat = get_object_or_404(Category, id=category_id)
    product_count = cat.products.count()
    if product_count > 0:
        messages.warning(
            request,
            f'Cannot delete "{cat.name}" while {product_count} product(s) belong to it. Reassign them first.',
        )
        return redirect('admin_categories_manage')

    name = cat.name
    cat.delete()
    messages.info(request, f'Category "{name}" deleted.')
    return redirect('admin_categories_manage')


@staff_member_required(login_url='user_login')
def admin_customers_list(request):
    search_query = (request.GET.get('q') or '').strip()

    customers_qs = (
        User.objects.select_related('profile')
        .annotate(
            order_count=Count(
                'orders',
                filter=~Q(orders__status=Order.STATUS_CANCELLED),
                distinct=True,
            ),
            total_spent=Coalesce(
                Sum('orders__total_amount', filter=~Q(orders__status=Order.STATUS_CANCELLED)),
                Decimal('0.00'),
            ),
            review_count=Count('reviews', distinct=True),
            last_order_at=Max('orders__created_at'),
        )
        .order_by('-total_spent', '-date_joined')
    )

    if search_query:
        customers_qs = customers_qs.filter(
            Q(username__icontains=search_query)
            | Q(first_name__icontains=search_query)
            | Q(last_name__icontains=search_query)
            | Q(email__icontains=search_query)
            | Q(profile__phone_number__icontains=search_query)
            | Q(profile__city__icontains=search_query)
            | Q(profile__zip_code__icontains=search_query)
        )

    customers = list(customers_qs)
    total_customers = User.objects.count()
    active_buyers = sum(1 for c in customers if c.order_count > 0)
    saved_addresses = CustomerProfile.objects.exclude(shipping_address='').count()
    total_ltv = sum((c.total_spent for c in customers), Decimal('0.00'))
    avg_ltv = (total_ltv / active_buyers).quantize(Decimal('0.01')) if active_buyers else Decimal('0.00')

    return render(
        request,
        'store/admin_customers.html',
        {
            **_admin_nav_counts(),
            'active_section': 'customers',
            'customers': customers,
            'search_query': search_query,
            'total_customers': total_customers,
            'active_buyers': active_buyers,
            'saved_addresses': saved_addresses,
            'avg_ltv': avg_ltv,
        },
    )


@staff_member_required(login_url='user_login')
def admin_reviews_list(request):
    search_query = (request.GET.get('q') or '').strip()
    star_filter = (request.GET.get('stars') or '').strip()

    reviews_qs = Review.objects.select_related('product', 'user').order_by('-created_at')
    if star_filter.isdigit() and 1 <= int(star_filter) <= 5:
        reviews_qs = reviews_qs.filter(stars=int(star_filter))
    else:
        star_filter = ''

    if search_query:
        reviews_qs = reviews_qs.filter(
            Q(product__name__icontains=search_query)
            | Q(user__username__icontains=search_query)
            | Q(review_text__icontains=search_query)
        )

    all_agg = Review.objects.aggregate(avg_stars=Avg('stars'), total=Count('id'))
    total_reviews = all_agg['total'] or 0
    avg_store_rating = round(float(all_agg['avg_stars'] or 0.0), 2)
    five_star_count = Review.objects.filter(stars=5).count()
    five_star_pct = int(round((five_star_count / total_reviews) * 100)) if total_reviews else 0
    with_photos_count = Review.objects.exclude(review_image='').exclude(review_image__isnull=True).count()

    return render(
        request,
        'store/admin_reviews.html',
        {
            **_admin_nav_counts(),
            'active_section': 'reviews',
            'reviews': reviews_qs,
            'search_query': search_query,
            'star_filter': star_filter,
            'star_choices': ['5', '4', '3', '2', '1'],
            'total_reviews': total_reviews,
            'avg_store_rating': avg_store_rating,
            'five_star_pct': five_star_pct,
            'with_photos_count': with_photos_count,
        },
    )


@staff_member_required(login_url='user_login')
@require_POST
def admin_review_delete(request, review_id):
    review = get_object_or_404(Review, id=review_id)
    product_name = review.product.name
    review.delete()
    messages.info(request, f'Removed review on "{product_name}".')
    return redirect('admin_reviews_list')


@staff_member_required(login_url='user_login')
def admin_recommendations_analytics(request):
    if request.method == 'POST' and request.POST.get('action') == 'refresh_cache':
        invalidate_recommendation_cache()
        messages.success(request, 'Recommendation cache cleared and benchmarks recalculated.')
        return redirect('admin_recommendations_analytics')

    report = evaluate_all_algorithms(num_recommendations=4)

    all_users = list(User.objects.filter(is_active=True).order_by('username')[:50])
    all_categories = list(Category.objects.order_by('name'))

    preview_user_id = (request.GET.get('preview_user') or '').strip()
    preview_budget_raw = (request.GET.get('preview_budget') or '').strip()
    preview_cat = (request.GET.get('preview_cat') or '').strip()

    preview_user = None
    if preview_user_id.isdigit():
        preview_user = next((u for u in all_users if u.id == int(preview_user_id)), None)
    if preview_user is None and all_users:
        preview_user = next((u for u in all_users if u.id == request.user.id), all_users[0])

    preview_budget_val = None
    if preview_budget_raw:
        try:
            parsed = Decimal(preview_budget_raw)
            if parsed > 0:
                preview_budget_val = parsed
        except (InvalidOperation, ValueError):
            preview_budget_raw = ''

    preview_profile = None
    preview_hybrid = []
    preview_collab = []
    preview_budget = []
    if preview_user is not None:
        preview_profile = get_user_budget_profile(user=preview_user)
        preview_hybrid = get_hybrid_recommendations(preview_user, num_recommendations=4)
        preview_collab = get_collaborative_recommendations(preview_user, num_recommendations=4)
        preview_budget = get_budget_based_recommendations(
            preview_user,
            num_recommendations=4,
            max_budget=preview_budget_val,
            category_slug=preview_cat or None,
            allow_cold_start=True,
        )

    return render(
        request,
        'store/admin_recommendations.html',
        {
            **_admin_nav_counts(),
            'active_section': 'recommendations',
            'report': report,
            'all_users': all_users,
            'all_categories': all_categories,
            'preview_user': preview_user,
            'preview_budget_raw': preview_budget_raw,
            'preview_cat': preview_cat,
            'preview_profile': preview_profile,
            'preview_hybrid': preview_hybrid,
            'preview_collab': preview_collab,
            'preview_budget': preview_budget,
        },
    )


@staff_member_required(login_url='user_login')
def admin_coupons_manage(request):
    if request.method == 'POST':
        form = CouponForm(request.POST)
        if form.is_valid():
            coupon = form.save()
            messages.success(request, f'Promo code "{coupon.code}" created.')
            return redirect('admin_coupons_manage')
    else:
        form = CouponForm()

    coupons = list(Coupon.objects.all())
    active_count = sum(1 for c in coupons if c.is_currently_valid)
    total_redemptions = sum(c.used_count for c in coupons)

    return render(
        request,
        'store/admin_coupons.html',
        {
            **_admin_nav_counts(),
            'active_section': 'coupons',
            'form': form,
            'coupons': coupons,
            'active_coupons_count': active_count,
            'total_redemptions': total_redemptions,
        },
    )


@staff_member_required(login_url='user_login')
@require_POST
def admin_coupon_toggle(request, coupon_id):
    coupon = get_object_or_404(Coupon, id=coupon_id)
    coupon.is_active = not coupon.is_active
    coupon.save(update_fields=['is_active'])
    state = 'activated' if coupon.is_active else 'paused'
    messages.info(request, f'Promo code "{coupon.code}" {state}.')
    return redirect('admin_coupons_manage')


@staff_member_required(login_url='user_login')
@require_POST
def admin_coupon_delete(request, coupon_id):
    coupon = get_object_or_404(Coupon, id=coupon_id)
    code = coupon.code
    coupon.delete()
    messages.info(request, f'Promo code "{code}" deleted. Historical order discounts were preserved.')
    return redirect('admin_coupons_manage')


@staff_member_required(login_url='user_login')
def admin_app_releases_manage(request):
    releases = list(AppRelease.objects.all())
    latest_build = max((r.build_number for r in releases), default=1)
    next_build = max(latest_build + 1, 2)

    if request.method == 'POST':
        form = AppReleaseForm(request.POST)
        if form.is_valid():
            rel = form.save()
            messages.success(
                request,
                f'Mobile release v{rel.version} (Build {rel.build_number}) published! '
                f'Installed older apps will now detect this update in Settings.',
            )
            return redirect('admin_app_releases_manage')
    else:
        form = AppReleaseForm(initial={'build_number': next_build, 'is_active': True})

    active_releases = [r for r in releases if r.is_active]
    latest_active = active_releases[0] if active_releases else None

    return render(
        request,
        'store/admin_app_releases.html',
        {
            **_admin_nav_counts(),
            'active_section': 'app_releases',
            'form': form,
            'releases': releases,
            'latest_active': latest_active,
            'active_releases_count': len(active_releases),
            'next_build': next_build,
        },
    )


@staff_member_required(login_url='user_login')
@require_POST
def admin_app_release_toggle(request, release_id):
    rel = get_object_or_404(AppRelease, id=release_id)
    rel.is_active = not rel.is_active
    rel.save(update_fields=['is_active'])
    state = 'activated' if rel.is_active else 'paused'
    messages.info(request, f'Mobile release v{rel.version} (Build {rel.build_number}) {state}.')
    return redirect('admin_app_releases_manage')


@staff_member_required(login_url='user_login')
@require_POST
def admin_app_release_delete(request, release_id):
    rel = get_object_or_404(AppRelease, id=release_id)
    label = f'v{rel.version} (Build {rel.build_number})'
    rel.delete()
    messages.info(request, f'Mobile release {label} deleted.')
    return redirect('admin_app_releases_manage')


# ---------- Admin Studio Bell Notification APIs ----------

@staff_member_required(login_url='user_login')
@require_GET
def admin_notifications_api(request):
    payload = get_admin_notifications_payload(limit=25, sync=True)
    return JsonResponse({'status': 'ok', **payload})


@staff_member_required(login_url='user_login')
@require_POST
def admin_notification_mark_read(request, notification_id):
    notif = get_object_or_404(AdminNotification, id=notification_id)
    if not notif.is_read:
        notif.is_read = True
        notif.save(update_fields=['is_read'])
    if (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in request.headers.get('Accept', '')
    ):
        payload = get_admin_notifications_payload(limit=25, sync=False)
        return JsonResponse({'status': 'ok', **payload})
    return redirect(notif.action_url or 'admin_orders_dashboard')


@staff_member_required(login_url='user_login')
@require_POST
def admin_notifications_mark_all_read(request):
    AdminNotification.objects.filter(is_read=False).update(is_read=True)
    if (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in request.headers.get('Accept', '')
    ):
        payload = get_admin_notifications_payload(limit=25, sync=False)
        return JsonResponse({'status': 'ok', **payload})
    messages.success(request, 'All notifications marked as read.')
    return redirect('admin_orders_dashboard')


@staff_member_required(login_url='user_login')
@require_POST
def admin_notifications_clear_read(request):
    deleted, _ = AdminNotification.objects.filter(is_read=True).delete()
    if (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in request.headers.get('Accept', '')
    ):
        payload = get_admin_notifications_payload(limit=25, sync=False)
        return JsonResponse({'status': 'ok', 'deleted': deleted, **payload})
    messages.info(request, f'Cleared {deleted} read notification{"s" if deleted != 1 else ""}.')
    return redirect('admin_orders_dashboard')


# ---------- Admin Power Controls: Bulk Restock, Exports, Customer Roles, Quick Search ----------

@staff_member_required(login_url='user_login')
@require_POST
def admin_products_bulk_restock(request):
    """Restock all low-stock/out-of-stock products in 1 click (or selected product IDs)."""
    try:
        delta = max(1, min(int(request.POST.get('delta', 10)), 500))
    except (TypeError, ValueError):
        delta = 10

    raw_ids = [int(pid) for pid in request.POST.getlist('product_ids') if str(pid).isdigit()]
    if raw_ids:
        qs = Product.objects.filter(id__in=raw_ids)
    else:
        qs = Product.objects.filter(is_available=True, stock__lte=LOW_STOCK_THRESHOLD)

    restocked = 0
    with transaction.atomic():
        for product in qs.prefetch_related('variants'):
            active_variants = [v for v in product.variants.all() if v.is_active]
            if active_variants:
                for v in active_variants:
                    if v.stock <= LOW_STOCK_THRESHOLD:
                        v.stock += delta
                        v.save(update_fields=['stock'])
                product.sync_stock_from_variants()
            else:
                product.stock += delta
                product.save(update_fields=['stock', 'updated_at'])
            restocked += 1

    if restocked:
        messages.success(
            request,
            f'Restocked {restocked} product{"s" if restocked != 1 else ""} (+{delta} units each).',
        )
    else:
        messages.info(request, 'No low-stock products needed restocking.')

    next_url = (request.POST.get('next') or '').strip()
    if next_url.startswith('/admin-panel/'):
        return redirect(next_url)
    return redirect('admin_products_list')


@staff_member_required(login_url='user_login')
def admin_products_export_csv(request):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = (
        f'attachment; filename="desikart_inventory_{timezone.localdate()}.csv"'
    )
    writer = csv.writer(response)
    writer.writerow([
        'ID', 'Product Name', 'Department', 'MRP (INR)', 'Discount Price (INR)',
        'Effective Price (INR)', 'Stock', 'Variants', 'Visible', 'Avg Rating', 'Reviews',
    ])
    products = (
        Product.objects.select_related('category')
        .prefetch_related('variants')
        .with_rating_stats()
        .order_by('stock', 'name')
    )
    for p in products:
        writer.writerow([
            p.id,
            _csv_safe(p.name),
            _csv_safe(p.category.name if p.category_id else ''),
            f'{p.price:.2f}',
            f'{p.discount_price:.2f}' if p.discount_price else '',
            f'{p.effective_price:.2f}',
            p.stock,
            len(p.active_variants),
            'Yes' if p.is_available else 'Hidden',
            p.average_rating,
            p.total_reviews,
        ])
    return response


@staff_member_required(login_url='user_login')
def admin_customers_export_csv(request):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = (
        f'attachment; filename="desikart_customers_{timezone.localdate()}.csv"'
    )
    writer = csv.writer(response)
    writer.writerow([
        'ID', 'Username', 'Full Name', 'Email', 'Phone', 'City', 'Pincode',
        'Role', 'Active', 'Orders', 'Lifetime Spend (INR)', 'Reviews', 'Joined',
    ])
    customers = (
        User.objects.select_related('profile')
        .annotate(
            order_count=Count('orders', filter=~Q(orders__status=Order.STATUS_CANCELLED), distinct=True),
            total_spent=Coalesce(
                Sum('orders__total_amount', filter=~Q(orders__status=Order.STATUS_CANCELLED)),
                Decimal('0.00'),
            ),
            review_count=Count('reviews', distinct=True),
        )
        .order_by('-total_spent', '-date_joined')
    )
    for c in customers:
        prof = getattr(c, 'profile', None)
        writer.writerow([
            c.id,
            _csv_safe(c.username),
            _csv_safe(c.get_full_name()),
            _csv_safe(c.email),
            _csv_safe(prof.phone_number if prof else ''),
            _csv_safe(prof.city if prof else ''),
            _csv_safe(prof.zip_code if prof else ''),
            'Staff' if c.is_staff else 'Customer',
            'Active' if c.is_active else 'Suspended',
            c.order_count,
            f'{c.total_spent:.2f}',
            c.review_count,
            timezone.localtime(c.date_joined).strftime('%Y-%m-%d'),
        ])
    return response


@staff_member_required(login_url='user_login')
@require_POST
def admin_customer_toggle_active(request, user_id):
    target = get_object_or_404(User, id=user_id)
    if target.id == request.user.id:
        messages.error(request, 'You cannot suspend your own signed-in admin account.')
        return redirect('admin_customers_list')
    if target.is_superuser and not request.user.is_superuser:
        messages.error(request, 'Only a superuser can modify a superuser account.')
        return redirect('admin_customers_list')
    target.is_active = not target.is_active
    target.save(update_fields=['is_active'])
    state = 'reactivated' if target.is_active else 'suspended'
    messages.info(request, f'Account @{target.username} has been {state}.')
    return redirect('admin_customers_list')


@staff_member_required(login_url='user_login')
@require_POST
def admin_customer_toggle_staff(request, user_id):
    target = get_object_or_404(User, id=user_id)
    if target.id == request.user.id:
        messages.error(request, 'You cannot revoke your own Admin Studio access.')
        return redirect('admin_customers_list')
    if target.is_superuser and not request.user.is_superuser:
        messages.error(request, 'Only a superuser can change superuser permissions.')
        return redirect('admin_customers_list')
    target.is_staff = not target.is_staff
    target.save(update_fields=['is_staff'])
    role = 'granted Admin Studio staff access' if target.is_staff else 'moved to standard customer role'
    messages.success(request, f'@{target.username} {role}.')
    return redirect('admin_customers_list')


@staff_member_required(login_url='user_login')
@require_GET
def admin_global_search_api(request):
    """Fast unified Admin Studio Quick Search across Orders, Products, Customers, Coupons, & Actions."""
    q = (request.GET.get('q') or '').strip()
    results = []

    quick_actions = [
        {'group': 'Quick Actions', 'title': 'Add New Product', 'meta': 'Create product + gallery + variants', 'url': reverse('admin_product_create')},
        {'group': 'Quick Actions', 'title': 'Executive Reports & Charts', 'meta': 'Revenue, Donut, Bars & CSV Exports', 'url': reverse('admin_analytics_reports')},
        {'group': 'Quick Actions', 'title': 'Low Stock Products', 'meta': 'Inspect & restock items ≤ 5 units', 'url': f"{reverse('admin_products_list')}?stock_filter=low"},
        {'group': 'Quick Actions', 'title': 'Pending Orders Desk', 'meta': 'Filter orders awaiting packing', 'url': f"{reverse('admin_orders_dashboard')}?status=Pending"},
        {'group': 'Quick Actions', 'title': 'Promo Codes & Coupons', 'meta': 'Create or pause discount codes', 'url': reverse('admin_coupons_manage')},
        {'group': 'Quick Actions', 'title': 'Recommender AI Benchmark', 'meta': 'Hit@4, NDCG & Shopper Inspector', 'url': reverse('admin_recommendations_analytics')},
    ]

    if not q:
        return JsonResponse({'status': 'ok', 'results': quick_actions})

    q_lower = q.lower()
    for act in quick_actions:
        if q_lower in act['title'].lower() or q_lower in act['meta'].lower():
            results.append(act)

    # Matching Orders
    order_q = (
        Q(full_name__icontains=q)
        | Q(city__icontains=q)
        | Q(phone_number__icontains=q)
        | Q(coupon_code__icontains=q)
    )
    if q.lstrip('#').isdigit():
        order_q |= Q(id=int(q.lstrip('#')))
    for o in Order.objects.filter(order_q).order_by('-created_at')[:4]:
        results.append({
            'group': 'Orders',
            'title': f'Order #{o.id} — {o.full_name}',
            'meta': f'₹{o.total_amount} · {o.status} · {o.city}',
            'url': f"{reverse('admin_orders_dashboard')}?q=%23{o.id}",
        })

    # Matching Products
    for p in Product.objects.select_related('category').filter(
        Q(name__icontains=q) | Q(category__name__icontains=q)
    )[:5]:
        results.append({
            'group': 'Products',
            'title': p.name,
            'meta': f'₹{p.effective_price} · Stock: {p.stock} · {p.category.name}',
            'url': reverse('admin_product_edit', args=[p.id]),
        })

    # Matching Customers
    for u in User.objects.filter(
        Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
    )[:4]:
        results.append({
            'group': 'Customers',
            'title': u.get_full_name() or u.username,
            'meta': f'@{u.username} · {u.email or "No email"}',
            'url': f"{reverse('admin_customers_list')}?q={u.username}",
        })

    # Matching Coupons
    for c in Coupon.objects.filter(Q(code__icontains=q) | Q(description__icontains=q))[:3]:
        results.append({
            'group': 'Promo Codes',
            'title': c.code,
            'meta': f'{c} · Used {c.used_count}x',
            'url': reverse('admin_coupons_manage'),
        })

    return JsonResponse({'status': 'ok', 'results': results[:12]})
