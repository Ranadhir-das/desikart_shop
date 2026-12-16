import csv
from decimal import Decimal

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Avg, Count, Max, Q, Sum
from django.db.models.functions import Coalesce, ExtractMonth, ExtractYear
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from store.evaluation import evaluate_all_algorithms
from store.forms import CategoryForm, OrderStatusForm, ProductForm, validate_uploaded_image
from store.models import (
    CartItem,
    Category,
    CustomerProfile,
    Order,
    OrderItem,
    Product,
    ProductImage,
    Review,
)
from store.services.order_service import OrderServiceError, update_order_status as apply_status_update
from store.services.recommendations import invalidate_recommendation_cache


def _admin_nav_counts():
    return {
        'nav_pending_orders': Order.objects.filter(status=Order.STATUS_PENDING).count(),
        'nav_low_stock': Product.objects.filter(stock__lte=5).count(),
        'nav_customers_count': User.objects.filter(is_staff=False).count(),
        'nav_reviews_count': Review.objects.count(),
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

    active_orders_agg = Order.objects.exclude(status=Order.STATUS_CANCELLED).aggregate(
        total=Sum('total_amount'),
        active_count=Count('id'),
    )
    total_revenue = active_orders_agg['total'] or Decimal('0.00')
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
    status_tabs = [
        {'name': choice[0], 'count': status_counts_map.get(choice[0], 0)}
        for choice in Order.STATUS_CHOICES
    ]

    low_stock_products = list(
        Product.objects.select_related('category').filter(stock__lte=5).order_by('stock', 'name')[:6]
    )
    total_products_count = Product.objects.count()

    db_years = list(
        Order.objects.annotate(year=ExtractYear('created_at'))
        .values_list('year', flat=True)
        .distinct()
    )
    available_years = sorted({y for y in db_years if y} | {current_year, selected_year}, reverse=True)

    monthly_sales_data = (
        Order.objects.filter(created_at__year=selected_year)
        .exclude(status=Order.STATUS_CANCELLED)
        .annotate(month=ExtractMonth('created_at'))
        .values('month')
        .annotate(total=Sum('total_amount'))
        .order_by('month')
    )
    revenue_dataset = [0.0] * 12
    for entry in monthly_sales_data:
        month_num = entry['month']
        if month_num and 1 <= month_num <= 12:
            revenue_dataset[month_num - 1] = float(entry['total'] or 0.0)

    # Null-safe category revenue share
    category_sales = {}
    active_items = (
        OrderItem.objects.exclude(order__status=Order.STATUS_CANCELLED)
        .select_related('product__category')
    )
    for item in active_items:
        if item.product and item.product.category:
            cat_name = item.product.category.name
        else:
            cat_name = 'Removed Products'
        category_sales[cat_name] = category_sales.get(cat_name, 0.0) + float(item.subtotal)

    total_cat_sales = sum(category_sales.values()) or 1.0
    category_breakdown = sorted(
        [
            {
                'name': name,
                'revenue': round(amount, 2),
                'share_pct': int(round((amount / total_cat_sales) * 100)),
            }
            for name, amount in category_sales.items()
        ],
        key=lambda row: row['revenue'],
        reverse=True,
    )

    context = {
        **_admin_nav_counts(),
        'active_section': 'orders',
        'orders': orders_qs,
        'status_filter': status_filter,
        'status_choices': [choice[0] for choice in Order.STATUS_CHOICES],
        'status_tabs': status_tabs,
        'search_query': search_query,
        'total_revenue': total_revenue,
        'avg_order_value': avg_order_value,
        'total_orders_count': total_orders_count,
        'pending_orders': pending_orders,
        'delivered_orders': delivered_orders,
        'total_products_count': total_products_count,
        'low_stock_products': low_stock_products,
        'selected_year': selected_year,
        'available_years': available_years,
        'revenue_dataset': revenue_dataset,
        'category_labels': [row['name'] for row in category_breakdown],
        'category_data': [row['revenue'] for row in category_breakdown],
        'category_breakdown': category_breakdown,
    }
    return render(request, 'store/admin_dashboard.html', context)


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
        .prefetch_related('gallery_images')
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
            new_stock = max(0, product.stock + int(raw_delta))
        elif raw_stock is not None:
            new_stock = max(0, int(raw_stock))
        else:
            new_stock = product.stock + 5
    except (TypeError, ValueError):
        messages.error(request, 'Please provide a valid stock number.')
        return redirect('admin_products_list')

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
            validate_uploaded_image(img_file)
            ProductImage.objects.create(
                product=product,
                image=img_file,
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
            'cart_watchers_count': 0,
            'is_edit': False,
        },
    )


@staff_member_required(login_url='user_login')
def admin_product_edit(request, product_id):
    product = get_object_or_404(
        Product.objects.select_related('category').prefetch_related('gallery_images'),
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

    return render(
        request,
        'store/admin_product_form.html',
        {
            **_admin_nav_counts(),
            'active_section': 'products',
            'form': form,
            'product': product,
            'gallery_images': product.gallery_images.all(),
            'cart_watchers_count': cart_watchers_count,
            'is_edit': True,
        },
    )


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
    return render(
        request,
        'store/admin_recommendations.html',
        {
            **_admin_nav_counts(),
            'active_section': 'recommendations',
            'report': report,
        },
    )
