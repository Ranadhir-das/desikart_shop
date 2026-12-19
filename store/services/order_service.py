from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404

from store.models import Cart, Coupon, Order, OrderItem, Product, ProductVariant
from store.services.coupon_service import CouponServiceError, validate_coupon_for_subtotal
from store.services.notification_service import send_order_status_email


class OrderServiceError(Exception):
    """Domain error raised during order creation or fulfillment status updates."""


def _lock_and_apply_coupon(coupon_code, subtotal):
    if not coupon_code:
        return None, Decimal('0.00')
    try:
        coupon, discount = validate_coupon_for_subtotal(coupon_code, subtotal, for_update=True)
    except CouponServiceError as exc:
        raise OrderServiceError(str(exc)) from exc
    coupon.used_count += 1
    coupon.save(update_fields=['used_count'])
    return coupon, discount


def create_order_from_buy_now(
    user,
    product_id,
    shipping_data,
    quantity=1,
    coupon_code=None,
    variant_id=None,
):
    quantity = max(1, int(quantity))
    with transaction.atomic():
        product = get_object_or_404(Product.objects.select_for_update(), id=product_id)

        if not product.is_available:
            raise OrderServiceError(f'{product.name} is currently unavailable.')

        variant = None
        if variant_id is not None:
            variant = (
                ProductVariant.objects.select_for_update()
                .filter(id=variant_id, product=product, is_active=True)
                .first()
            )
            if variant is None:
                raise OrderServiceError(f'Selected option for {product.name} is no longer available.')
        else:
            active_vars = list(
                ProductVariant.objects.select_for_update()
                .filter(product=product, is_active=True)
                .order_by('id')
            )
            if active_vars:
                variant = next((v for v in active_vars if v.stock >= quantity), active_vars[0])

        available_stock = variant.stock if variant is not None else product.stock
        label = f'{product.name} ({variant.label})' if variant else product.name
        if available_stock < quantity:
            raise OrderServiceError(
                f'{label} does not have enough stock available ({available_stock} left).'
            )

        unit_price = variant.effective_price if variant is not None else product.effective_price
        subtotal = unit_price * quantity
        coupon, discount_amount = _lock_and_apply_coupon(coupon_code, subtotal)
        total_amount = max(Decimal('0.00'), subtotal - discount_amount)

        order = Order.objects.create(
            user=user,
            full_name=shipping_data['full_name'],
            phone_number=shipping_data['phone_number'],
            shipping_address=shipping_data['shipping_address'],
            city=shipping_data['city'],
            pincode=shipping_data['pincode'],
            coupon=coupon,
            coupon_code=coupon.code if coupon else '',
            discount_amount=discount_amount,
            total_amount=total_amount,
        )

        OrderItem.objects.create(
            order=order,
            product=product,
            variant=variant,
            product_name=product.name,
            variant_label=variant.label if variant else '',
            quantity=quantity,
            price=unit_price,
        )

        if variant is not None:
            variant.stock -= quantity
            variant.save(update_fields=['stock'])
            product.sync_stock_from_variants()
        else:
            product.stock -= quantity
            product.save(update_fields=['stock', 'updated_at'])

        order_id = order.id
        transaction.on_commit(lambda oid=order_id: send_order_status_email(oid))

    return order


def create_order_from_cart(user, shipping_data, coupon_code=None):
    with transaction.atomic():
        cart, _ = Cart.objects.get_or_create(user=user)
        cart_items = list(
            cart.items.select_related('product', 'variant').order_by('product_id', 'variant_id')
        )

        if not cart_items:
            raise OrderServiceError('Your cart is empty. Add items before checking out.')

        product_ids = sorted({item.product_id for item in cart_items})
        variant_ids = sorted({item.variant_id for item in cart_items if item.variant_id is not None})

        locked_products = {
            p.id: p
            for p in Product.objects.select_for_update().filter(id__in=product_ids).order_by('id')
        }
        locked_variants = (
            {
                v.id: v
                for v in ProductVariant.objects.select_for_update()
                .filter(id__in=variant_ids)
                .order_by('id')
            }
            if variant_ids
            else {}
        )

        subtotal = Decimal('0.00')
        validated_lines = []
        for item in cart_items:
            product = locked_products.get(item.product_id)
            if product is None or not product.is_available:
                name = product.name if product else 'Selected item'
                raise OrderServiceError(f'{name} is no longer available.')

            variant = locked_variants.get(item.variant_id) if item.variant_id else None
            if item.variant_id and (variant is None or not variant.is_active):
                raise OrderServiceError(
                    f'Selected option for {product.name} is no longer available.'
                )

            avail_stock = variant.stock if variant is not None else product.stock
            label = f'{product.name} ({variant.label})' if variant else product.name
            if avail_stock < item.quantity:
                raise OrderServiceError(
                    f'Insufficient stock for {label} (requested {item.quantity}, only {avail_stock} left).'
                )

            unit_price = variant.effective_price if variant is not None else product.effective_price
            subtotal += unit_price * item.quantity
            validated_lines.append((product, variant, item.quantity, unit_price))

        coupon, discount_amount = _lock_and_apply_coupon(coupon_code, subtotal)
        total_amount = max(Decimal('0.00'), subtotal - discount_amount)

        order = Order.objects.create(
            user=user,
            full_name=shipping_data['full_name'],
            phone_number=shipping_data['phone_number'],
            shipping_address=shipping_data['shipping_address'],
            city=shipping_data['city'],
            pincode=shipping_data['pincode'],
            coupon=coupon,
            coupon_code=coupon.code if coupon else '',
            discount_amount=discount_amount,
            total_amount=total_amount,
        )

        products_to_sync = set()
        for product, variant, qty, unit_price in validated_lines:
            OrderItem.objects.create(
                order=order,
                product=product,
                variant=variant,
                product_name=product.name,
                variant_label=variant.label if variant else '',
                quantity=qty,
                price=unit_price,
            )
            if variant is not None:
                variant.stock -= qty
                variant.save(update_fields=['stock'])
                products_to_sync.add(product)
            else:
                product.stock -= qty
                product.save(update_fields=['stock', 'updated_at'])

        for product in products_to_sync:
            product.sync_stock_from_variants()

        cart.items.all().delete()

        order_id = order.id
        transaction.on_commit(lambda oid=order_id: send_order_status_email(oid))

    return order


def update_order_status(order_id, new_status):
    valid_statuses = dict(Order.STATUS_CHOICES)
    if new_status not in valid_statuses:
        raise OrderServiceError('Invalid order status selected.')

    with transaction.atomic():
        order = get_object_or_404(Order.objects.select_for_update(), id=order_id)
        old_status = order.status

        if old_status == new_status:
            return order

        items = list(order.items.select_related('product', 'variant').order_by('product_id'))
        product_ids = sorted({item.product_id for item in items if item.product_id is not None})
        variant_ids = sorted({item.variant_id for item in items if item.variant_id is not None})

        locked_products = {
            p.id: p
            for p in Product.objects.select_for_update().filter(id__in=product_ids).order_by('id')
        }
        locked_variants = (
            {
                v.id: v
                for v in ProductVariant.objects.select_for_update()
                .filter(id__in=variant_ids)
                .order_by('id')
            }
            if variant_ids
            else {}
        )

        products_to_sync = set()

        # Restore stock & coupon redemption count when cancelling an active order
        if old_status != Order.STATUS_CANCELLED and new_status == Order.STATUS_CANCELLED:
            for item in items:
                variant = locked_variants.get(item.variant_id) if item.variant_id else None
                product = locked_products.get(item.product_id) if item.product_id else None
                if variant is not None:
                    variant.stock += item.quantity
                    variant.save(update_fields=['stock'])
                    if product is not None:
                        products_to_sync.add(product)
                elif product is not None:
                    product.stock += item.quantity
                    product.save(update_fields=['stock', 'updated_at'])

            if order.coupon_id:
                coupon = Coupon.objects.select_for_update().filter(id=order.coupon_id).first()
                if coupon and coupon.used_count > 0:
                    coupon.used_count -= 1
                    coupon.save(update_fields=['used_count'])

        # Re-deduct stock & coupon count when reactivating a previously cancelled order
        elif old_status == Order.STATUS_CANCELLED and new_status != Order.STATUS_CANCELLED:
            for item in items:
                variant = locked_variants.get(item.variant_id) if item.variant_id else None
                product = locked_products.get(item.product_id) if item.product_id else None
                if variant is not None and variant.stock < item.quantity:
                    raise OrderServiceError(
                        f'Cannot reactivate Order #{order.id}: only {variant.stock} left for {item.display_name}.'
                    )
                if variant is None and product is not None and product.stock < item.quantity:
                    raise OrderServiceError(
                        f'Cannot reactivate Order #{order.id}: only {product.stock} left for {product.name}.'
                    )
            for item in items:
                variant = locked_variants.get(item.variant_id) if item.variant_id else None
                product = locked_products.get(item.product_id) if item.product_id else None
                if variant is not None:
                    variant.stock -= item.quantity
                    variant.save(update_fields=['stock'])
                    if product is not None:
                        products_to_sync.add(product)
                elif product is not None:
                    product.stock -= item.quantity
                    product.save(update_fields=['stock', 'updated_at'])

            if order.coupon_id:
                coupon = Coupon.objects.select_for_update().filter(id=order.coupon_id).first()
                if coupon:
                    coupon.used_count += 1
                    coupon.save(update_fields=['used_count'])

        for product in products_to_sync:
            product.sync_stock_from_variants()

        order.status = new_status
        order.save(update_fields=['status', 'updated_at'])

        oid_to_notify = order.id
        transaction.on_commit(lambda oid=oid_to_notify: send_order_status_email(oid))

    return order
