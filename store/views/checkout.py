from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from store.forms import CheckoutForm
from store.models import CustomerProfile, Order, Product, SavedAddress
from store.services.cart_service import (
    CartServiceError,
    get_or_create_cart,
    resolve_variant_for_product,
)
from store.services.coupon_service import (
    clear_applied_coupon_code,
    evaluate_session_coupon,
)
from store.services.order_service import (
    OrderServiceError,
    create_order_from_buy_now,
    create_order_from_cart,
    update_order_status,
)


@login_required(login_url='user_login')
def buy_now_view(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    if not product.is_available:
        messages.error(request, f'{product.name} is currently unavailable.')
        return redirect('product_detail', product_id=product.id)

    raw_variant = request.GET.get('variant') or request.POST.get('variant_id') or None
    try:
        variant = resolve_variant_for_product(product, variant_id=raw_variant)
    except CartServiceError as exc:
        messages.error(request, str(exc))
        return redirect('product_detail', product_id=product.id)

    max_stock = variant.stock if variant is not None else product.stock
    if max_stock <= 0:
        messages.error(request, f'{product.name} is currently out of stock.')
        return redirect('product_detail', product_id=product.id)

    raw_qty = request.GET.get('qty') or request.POST.get('quantity') or '1'
    try:
        qty = max(1, min(int(raw_qty), max_stock))
    except (TypeError, ValueError):
        qty = 1

    url = f"{reverse('checkout')}?buy_now={product.id}&qty={qty}"
    if variant is not None:
        url += f'&variant={variant.id}'
    return redirect(url)


@login_required(login_url='user_login')
def checkout_view(request):
    raw_buy_now = request.GET.get('buy_now') or request.POST.get('buy_now')
    raw_qty = request.GET.get('qty') or request.POST.get('qty') or '1'
    raw_variant = request.GET.get('variant') or request.POST.get('variant') or None
    buy_now_id = None
    buy_now_qty = 1
    buy_now_variant = None

    if raw_buy_now:
        try:
            buy_now_id = int(raw_buy_now)
        except (TypeError, ValueError):
            messages.error(request, 'Invalid product selected for checkout.')
            return redirect('home')
        try:
            buy_now_qty = max(1, int(raw_qty))
        except (TypeError, ValueError):
            buy_now_qty = 1

    if buy_now_id is not None:
        product = get_object_or_404(Product, id=buy_now_id)
        if not product.is_available:
            messages.error(request, f'{product.name} is currently unavailable.')
            return redirect('product_detail', product_id=product.id)

        try:
            buy_now_variant = resolve_variant_for_product(product, variant_id=raw_variant)
        except CartServiceError as exc:
            messages.error(request, str(exc))
            return redirect('product_detail', product_id=product.id)

        max_stock = buy_now_variant.stock if buy_now_variant is not None else product.stock
        if max_stock <= 0:
            messages.error(request, f'{product.name} is currently out of stock.')
            return redirect('product_detail', product_id=product.id)
        if buy_now_qty > max_stock:
            buy_now_qty = max_stock
            messages.warning(
                request,
                f'Adjusted quantity to available stock ({max_stock}) for {product.name}.',
            )

        unit_price = buy_now_variant.effective_price if buy_now_variant is not None else product.effective_price
        subtotal = unit_price * buy_now_qty
        mrp_total = max(product.price, unit_price) * buy_now_qty
        checkout_items = [
            {
                'product': product,
                'variant': buy_now_variant,
                'variant_label': buy_now_variant.label if buy_now_variant else '',
                'unit_price': unit_price,
                'quantity': buy_now_qty,
                'subtotal': subtotal,
            }
        ]
        subtotal_amount = subtotal
    else:
        cart = get_or_create_cart(request.user)
        cart_items = list(cart.items.select_related('product', 'variant').order_by('id'))
        if not cart_items:
            messages.warning(request, 'Your cart is empty. Add items first.')
            return redirect('home')

        for item in cart_items:
            avail = item.available_stock
            if not item.product.is_available or item.quantity > avail:
                label = f'{item.product.name} ({item.variant_label})' if item.variant_label else item.product.name
                messages.warning(
                    request,
                    f'Please adjust your cart: {label} has only {avail} left in stock.',
                )
                return redirect('cart_detail')

        checkout_items = cart_items
        subtotal_amount = sum((item.subtotal for item in cart_items), Decimal('0.00'))
        mrp_total = sum(
            (max(item.product.price, item.unit_price) * item.quantity for item in cart_items),
            Decimal('0.00'),
        )

    applied_coupon, coupon_discount, coupon_warning = evaluate_session_coupon(
        request.session, subtotal_amount
    )
    total_price = max(Decimal('0.00'), subtotal_amount - coupon_discount)
    product_savings = max(Decimal('0.00'), mrp_total - subtotal_amount)
    total_savings = product_savings + coupon_discount

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            try:
                coupon_code = applied_coupon.code if applied_coupon else None
                if buy_now_id is not None:
                    order = create_order_from_buy_now(
                        user=request.user,
                        product_id=buy_now_id,
                        shipping_data=form.cleaned_data,
                        quantity=buy_now_qty,
                        coupon_code=coupon_code,
                        variant_id=buy_now_variant.id if buy_now_variant else None,
                    )
                else:
                    order = create_order_from_cart(
                        user=request.user,
                        shipping_data=form.cleaned_data,
                        coupon_code=coupon_code,
                    )

                clear_applied_coupon_code(request.session)
                if form.cleaned_data.get('save_to_profile'):
                    profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
                    profile.phone_number = form.cleaned_data['phone_number']
                    profile.shipping_address = form.cleaned_data['shipping_address']
                    profile.city = form.cleaned_data['city']
                    profile.zip_code = form.cleaned_data['pincode']
                    profile.save()
                    if not SavedAddress.objects.filter(
                        user=request.user,
                        shipping_address=form.cleaned_data['shipping_address'],
                        zip_code=form.cleaned_data['pincode'],
                    ).exists():
                        has_default = SavedAddress.objects.filter(user=request.user, is_default=True).exists()
                        SavedAddress.objects.create(
                            user=request.user,
                            label=SavedAddress.LABEL_HOME,
                            full_name=form.cleaned_data['full_name'],
                            phone_number=form.cleaned_data['phone_number'],
                            shipping_address=form.cleaned_data['shipping_address'],
                            city=form.cleaned_data['city'],
                            state=profile.state,
                            zip_code=form.cleaned_data['pincode'],
                            is_default=not has_default,
                        )
                    if not request.user.get_full_name().strip():
                        name_parts = form.cleaned_data['full_name'].split(None, 1)
                        request.user.first_name = name_parts[0][:150]
                        request.user.last_name = (
                            name_parts[1][:150] if len(name_parts) > 1 else ''
                        )
                        request.user.save(update_fields=['first_name', 'last_name'])

                messages.success(
                    request,
                    f'Order #{order.id} placed. Confirmation email is on its way!',
                )
                return redirect('profile')
            except OrderServiceError as exc:
                messages.error(request, str(exc))
    else:
        profile = CustomerProfile.objects.filter(user=request.user).first()
        latest_order = Order.objects.filter(user=request.user).order_by('-created_at').first()
        initial = {'save_to_profile': True}

        full_name = (
            request.user.get_full_name().strip()
            or (latest_order.full_name if latest_order else '')
        )
        if full_name:
            initial['full_name'] = full_name

        phone_number = (
            (profile.phone_number if profile else '')
            or (latest_order.phone_number if latest_order else '')
        )
        if phone_number:
            initial['phone_number'] = phone_number

        shipping_address = (
            (profile.shipping_address if profile else '')
            or (latest_order.shipping_address if latest_order else '')
        )
        if shipping_address:
            initial['shipping_address'] = shipping_address

        city = (
            (profile.city if profile else '')
            or (latest_order.city if latest_order else '')
        )
        if city:
            initial['city'] = city

        pincode = (
            (profile.zip_code if profile else '')
            or (latest_order.pincode if latest_order else '')
        )
        if pincode:
            initial['pincode'] = pincode

        form = CheckoutForm(initial=initial)

    saved_addresses = list(SavedAddress.objects.filter(user=request.user))

    context = {
        'form': form,
        'saved_addresses': saved_addresses,
        'checkout_items': checkout_items,
        'subtotal_amount': subtotal_amount,
        'total_price': total_price,
        'mrp_total': mrp_total,
        'product_savings': product_savings,
        'applied_coupon': applied_coupon,
        'coupon_discount': coupon_discount,
        'coupon_warning': coupon_warning,
        'total_savings': total_savings,
        'buy_now_id': buy_now_id,
        'buy_now_qty': buy_now_qty,
        'buy_now_variant_id': buy_now_variant.id if buy_now_variant else None,
    }
    return render(request, 'store/checkout.html', context)


@login_required(login_url='user_login')
@require_POST
def cancel_my_order(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    if order.status != Order.STATUS_PENDING:
        messages.warning(request, f'Order #{order.id} cannot be cancelled once it is {order.status}.')
        return redirect('profile')

    try:
        update_order_status(order.id, Order.STATUS_CANCELLED)
        messages.info(request, f'Order #{order.id} has been cancelled.')
    except OrderServiceError as exc:
        messages.error(request, str(exc))

    return redirect('profile')
