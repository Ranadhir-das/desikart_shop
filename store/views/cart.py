from decimal import Decimal

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from store.models import Coupon, Product, ProductVariant
from store.services.cart_service import (
    CartServiceError,
    add_product_to_cart,
    add_product_to_guest_cart,
    get_guest_cart_lines,
    get_or_create_cart,
    update_cart_item,
    update_guest_cart_item,
)
from store.services.coupon_service import (
    CouponServiceError,
    clear_applied_coupon_code,
    evaluate_session_coupon,
    set_applied_coupon_code,
    validate_coupon_for_subtotal,
)
from store.services.recommendations import (
    get_cart_recommendations,
    get_session_recent_product_ids,
)


def _is_ajax(request):
    return (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in request.headers.get('Accept', '')
    )


def _get_safe_redirect(request, fallback='cart_detail'):
    next_url = request.POST.get('next') or request.GET.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return fallback


def _get_cart_lines(request):
    if request.user.is_authenticated:
        cart = get_or_create_cart(request.user)
        return list(
            cart.items.select_related('product', 'product__category', 'variant').order_by('id')
        )
    return get_guest_cart_lines(request.session)


def _serialize_cart(request):
    cart_items = _get_cart_lines(request)
    subtotal = sum((item.subtotal for item in cart_items), Decimal('0.00'))
    total_items = sum(item.quantity for item in cart_items)
    has_stock_issues = any(
        (not item.product.is_available) or (item.quantity > item.available_stock)
        for item in cart_items
    )

    coupon, coupon_discount, _ = evaluate_session_coupon(request.session, subtotal)
    final_total = max(Decimal('0.00'), subtotal - coupon_discount)

    items_payload = []
    for item in cart_items:
        p = item.product
        avail_stock = item.available_stock
        items_payload.append({
            'id': item.id,
            'product_id': p.id,
            'variant_id': item.variant.id if item.variant else None,
            'variant_label': item.variant_label,
            'name': p.name,
            'category': p.category.name if p.category_id else '',
            'image_url': p.image.url if p.image else '',
            'detail_url': reverse('product_detail', args=[p.id]),
            'unit_price': f'{item.unit_price:.2f}',
            'quantity': item.quantity,
            'stock': avail_stock,
            'subtotal': f'{item.subtotal:.2f}',
            'stock_issue': (not p.is_available) or (item.quantity > avail_stock),
            'increment_url': reverse('update_cart_quantity', args=[item.id, 'increment']),
            'decrement_url': reverse('update_cart_quantity', args=[item.id, 'decrement']),
            'remove_url': reverse('update_cart_quantity', args=[item.id, 'remove']),
        })

    checkout_url = (
        reverse('checkout')
        if request.user.is_authenticated
        else f"{reverse('user_login')}?next={reverse('checkout')}"
    )

    return {
        'authenticated': request.user.is_authenticated,
        'cart_count': total_items,
        'subtotal': f'{subtotal:.2f}',
        'coupon_code': coupon.code if coupon else '',
        'coupon_discount': f'{coupon_discount:.2f}',
        'total_price': f'{final_total:.2f}',
        'has_stock_issues': has_stock_issues,
        'cart_url': reverse('cart_detail'),
        'checkout_url': checkout_url,
        'login_url': reverse('user_login'),
        'items': items_payload,
    }


@require_GET
def cart_summary_json(request):
    return JsonResponse(_serialize_cart(request))


def cart_detail(request):
    cart_items = _get_cart_lines(request)
    subtotal = sum((item.subtotal for item in cart_items), Decimal('0.00'))
    mrp_total = sum(
        (max(item.product.price, item.unit_price) * item.quantity for item in cart_items),
        Decimal('0.00'),
    )
    product_savings = max(Decimal('0.00'), mrp_total - subtotal)
    total_items = sum(item.quantity for item in cart_items)
    has_stock_issues = any(
        (not item.product.is_available) or (item.quantity > item.available_stock)
        for item in cart_items
    )

    applied_coupon, coupon_discount, coupon_warning = evaluate_session_coupon(
        request.session, subtotal
    )
    total_price = max(Decimal('0.00'), subtotal - coupon_discount)
    total_savings = product_savings + coupon_discount
    available_coupons = [
        c for c in Coupon.objects.filter(is_active=True).order_by('min_order_amount')[:4]
        if c.is_currently_valid
    ]

    next_coupon = None
    coupon_unlock_gap = None
    if cart_items and not applied_coupon:
        for c in available_coupons:
            if c.min_order_amount > subtotal:
                next_coupon = c
                coupon_unlock_gap = (c.min_order_amount - subtotal).quantize(Decimal('0.01'))
                break

    cart_recommendations = get_cart_recommendations(
        [item.product for item in cart_items],
        user=request.user,
        num_recommendations=4,
        cart_subtotal=subtotal,
        next_coupon=next_coupon,
        recent_product_ids=get_session_recent_product_ids(request),
    )

    return render(
        request,
        'store/cart.html',
        {
            'cart_items': cart_items,
            'subtotal': subtotal,
            'total_price': total_price,
            'mrp_total': mrp_total,
            'product_savings': product_savings,
            'coupon_discount': coupon_discount,
            'applied_coupon': applied_coupon,
            'coupon_warning': coupon_warning,
            'available_coupons': available_coupons,
            'next_coupon': next_coupon,
            'coupon_unlock_gap': coupon_unlock_gap,
            'cart_recommendations': cart_recommendations,
            'total_savings': total_savings,
            'total_items': total_items,
            'has_stock_issues': has_stock_issues,
            'is_guest_cart': not request.user.is_authenticated,
        },
    )


@require_POST
def add_to_cart(request, product_id):
    try:
        quantity = max(1, int(request.POST.get('quantity', 1)))
    except (TypeError, ValueError):
        quantity = 1
    variant_id = (request.POST.get('variant_id') or '').strip() or None

    try:
        if request.user.is_authenticated:
            cart_item = add_product_to_cart(
                request.user, product_id, quantity=quantity, variant_id=variant_id
            )
        else:
            cart_item = add_product_to_guest_cart(
                request.session, product_id, quantity=quantity, variant_id=variant_id
            )
        variant_suffix = f' ({cart_item.variant_label})' if cart_item.variant_label else ''
        notice = f'{cart_item.product.name}{variant_suffix} added to your cart.'
        if _is_ajax(request):
            payload = _serialize_cart(request)
            payload.update({'status': 'success', 'message': notice})
            return JsonResponse(payload)
        messages.success(request, notice)
    except CartServiceError as exc:
        if _is_ajax(request):
            payload = _serialize_cart(request)
            payload.update({'status': 'error', 'message': str(exc)})
            return JsonResponse(payload, status=400)
        messages.warning(request, str(exc))

    return redirect(_get_safe_redirect(request, fallback='cart_detail'))


@require_POST
def update_cart_quantity(request, item_id, action):
    try:
        if request.user.is_authenticated:
            notice = update_cart_item(request.user, item_id, action)
        else:
            notice = update_guest_cart_item(request.session, item_id, action)
        if _is_ajax(request):
            payload = _serialize_cart(request)
            payload.update({'status': 'success', 'message': notice})
            return JsonResponse(payload)
        messages.success(request, notice)
    except CartServiceError as exc:
        if _is_ajax(request):
            payload = _serialize_cart(request)
            payload.update({'status': 'error', 'message': str(exc)})
            return JsonResponse(payload, status=400)
        messages.warning(request, str(exc))

    return redirect('cart_detail')


@require_POST
def apply_coupon_view(request):
    raw_code = (request.POST.get('code') or '').strip()
    buy_now_id = request.POST.get('buy_now')
    buy_now_qty = request.POST.get('qty') or '1'
    buy_now_variant_id = request.POST.get('variant') or request.POST.get('variant_id')

    if buy_now_id and str(buy_now_id).isdigit():
        product = Product.objects.filter(id=int(buy_now_id)).first()
        try:
            qty = max(1, int(buy_now_qty))
        except (TypeError, ValueError):
            qty = 1
        unit_price = Decimal('0.00')
        if product:
            variant = None
            if buy_now_variant_id and str(buy_now_variant_id).isdigit():
                variant = ProductVariant.objects.filter(
                    id=int(buy_now_variant_id), product=product, is_active=True
                ).first()
            unit_price = variant.effective_price if variant else product.effective_price
        subtotal = unit_price * qty
    else:
        cart_items = _get_cart_lines(request)
        subtotal = sum((item.subtotal for item in cart_items), Decimal('0.00'))

    try:
        coupon, discount = validate_coupon_for_subtotal(raw_code, subtotal)
        set_applied_coupon_code(request.session, coupon.code)
        messages.success(
            request,
            f'Promo code "{coupon.code}" applied — you save ₹{discount}!',
        )
    except CouponServiceError as exc:
        messages.warning(request, str(exc))

    return redirect(_get_safe_redirect(request, fallback='cart_detail'))


@require_POST
def remove_coupon_view(request):
    clear_applied_coupon_code(request.session)
    messages.info(request, 'Promo code removed.')
    return redirect(_get_safe_redirect(request, fallback='cart_detail'))
