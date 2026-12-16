from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from store.services.cart_service import (
    CartServiceError,
    add_product_to_cart,
    get_or_create_cart,
    update_cart_item,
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


def _serialize_cart(user):
    cart = get_or_create_cart(user)
    cart_items = list(cart.items.select_related('product', 'product__category').order_by('id'))
    total_price = sum((item.subtotal for item in cart_items), Decimal('0.00'))
    total_items = sum(item.quantity for item in cart_items)
    has_stock_issues = any(
        (not item.product.is_available) or (item.quantity > item.product.stock)
        for item in cart_items
    )

    items_payload = []
    for item in cart_items:
        p = item.product
        items_payload.append({
            'id': item.id,
            'product_id': p.id,
            'name': p.name,
            'category': p.category.name if p.category_id else '',
            'image_url': p.image.url if p.image else '',
            'detail_url': reverse('product_detail', args=[p.id]),
            'unit_price': f'{p.effective_price:.2f}',
            'quantity': item.quantity,
            'stock': p.stock,
            'subtotal': f'{item.subtotal:.2f}',
            'stock_issue': (not p.is_available) or (item.quantity > p.stock),
            'increment_url': reverse('update_cart_quantity', args=[item.id, 'increment']),
            'decrement_url': reverse('update_cart_quantity', args=[item.id, 'decrement']),
            'remove_url': reverse('update_cart_quantity', args=[item.id, 'remove']),
        })

    return {
        'authenticated': True,
        'cart_count': total_items,
        'total_price': f'{total_price:.2f}',
        'has_stock_issues': has_stock_issues,
        'cart_url': reverse('cart_detail'),
        'checkout_url': reverse('checkout'),
        'items': items_payload,
    }


@require_GET
def cart_summary_json(request):
    if not request.user.is_authenticated:
        return JsonResponse({
            'authenticated': False,
            'cart_count': 0,
            'total_price': '0.00',
            'items': [],
            'login_url': reverse('user_login'),
            'signup_url': reverse('send_signup_otp'),
        })
    return JsonResponse(_serialize_cart(request.user))


@login_required(login_url='user_login')
def cart_detail(request):
    cart = get_or_create_cart(request.user)
    cart_items = list(
        cart.items.select_related('product', 'product__category').order_by('id')
    )
    total_price = sum((item.subtotal for item in cart_items), Decimal('0.00'))
    mrp_total = sum((item.product.price * item.quantity for item in cart_items), Decimal('0.00'))
    total_savings = max(Decimal('0.00'), mrp_total - total_price)
    total_items = sum(item.quantity for item in cart_items)
    has_stock_issues = any(
        (not item.product.is_available) or (item.quantity > item.product.stock)
        for item in cart_items
    )

    return render(
        request,
        'store/cart.html',
        {
            'cart': cart,
            'cart_items': cart_items,
            'total_price': total_price,
            'mrp_total': mrp_total,
            'total_savings': total_savings,
            'total_items': total_items,
            'has_stock_issues': has_stock_issues,
        },
    )


@require_POST
def add_to_cart(request, product_id):
    if not request.user.is_authenticated:
        login_url = f"{reverse('user_login')}?next={reverse('product_detail', args=[product_id])}"
        if _is_ajax(request):
            return JsonResponse(
                {
                    'status': 'auth_required',
                    'message': 'Sign in to add items to your cart.',
                    'login_url': login_url,
                },
                status=401,
            )
        return redirect(login_url)

    try:
        quantity = max(1, int(request.POST.get('quantity', 1)))
    except (TypeError, ValueError):
        quantity = 1

    try:
        cart_item = add_product_to_cart(request.user, product_id, quantity=quantity)
        notice = f'{cart_item.product.name} added to your cart.'
        if _is_ajax(request):
            payload = _serialize_cart(request.user)
            payload.update({'status': 'success', 'message': notice})
            return JsonResponse(payload)
        messages.success(request, notice)
    except CartServiceError as exc:
        if _is_ajax(request):
            payload = _serialize_cart(request.user)
            payload.update({'status': 'error', 'message': str(exc)})
            return JsonResponse(payload, status=400)
        messages.warning(request, str(exc))

    return redirect(_get_safe_redirect(request, fallback='cart_detail'))


@login_required(login_url='user_login')
@require_POST
def update_cart_quantity(request, item_id, action):
    try:
        notice = update_cart_item(request.user, item_id, action)
        if _is_ajax(request):
            payload = _serialize_cart(request.user)
            payload.update({'status': 'success', 'message': notice})
            return JsonResponse(payload)
        messages.success(request, notice)
    except CartServiceError as exc:
        if _is_ajax(request):
            payload = _serialize_cart(request.user)
            payload.update({'status': 'error', 'message': str(exc)})
            return JsonResponse(payload, status=400)
        messages.warning(request, str(exc))

    return redirect('cart_detail')
