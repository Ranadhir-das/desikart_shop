from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404

from store.models import Cart, Order, OrderItem, Product
from store.services.notification_service import send_order_status_email


class OrderServiceError(Exception):
    """Domain error raised during order creation or fulfillment status updates."""


def create_order_from_buy_now(user, product_id, shipping_data, quantity=1):
    quantity = max(1, int(quantity))
    with transaction.atomic():
        product = get_object_or_404(Product.objects.select_for_update(), id=product_id)

        if not product.is_available or product.stock < quantity:
            raise OrderServiceError(
                f'{product.name} does not have enough stock available ({product.stock} left).'
            )

        unit_price = product.effective_price
        total_amount = unit_price * quantity

        order = Order.objects.create(
            user=user,
            full_name=shipping_data['full_name'],
            phone_number=shipping_data['phone_number'],
            shipping_address=shipping_data['shipping_address'],
            city=shipping_data['city'],
            pincode=shipping_data['pincode'],
            total_amount=total_amount,
        )

        OrderItem.objects.create(
            order=order,
            product=product,
            product_name=product.name,
            quantity=quantity,
            price=unit_price,
        )

        product.stock -= quantity
        product.save(update_fields=['stock', 'updated_at'])

        order_id = order.id
        transaction.on_commit(lambda oid=order_id: send_order_status_email(oid))

    return order


def create_order_from_cart(user, shipping_data):
    with transaction.atomic():
        cart, _ = Cart.objects.get_or_create(user=user)
        cart_items = list(cart.items.select_related('product').order_by('product_id'))

        if not cart_items:
            raise OrderServiceError('Your cart is empty. Add items before checking out.')

        product_ids = [item.product_id for item in cart_items]
        locked_products = {
            p.id: p
            for p in Product.objects.select_for_update().filter(id__in=product_ids).order_by('id')
        }

        total_amount = Decimal('0.00')
        validated_lines = []
        for item in cart_items:
            product = locked_products.get(item.product_id)
            if product is None or not product.is_available:
                name = product.name if product else 'Selected item'
                raise OrderServiceError(f'{name} is no longer available.')
            if product.stock < item.quantity:
                raise OrderServiceError(
                    f'Insufficient stock for {product.name} (requested {item.quantity}, only {product.stock} left).'
                )
            unit_price = product.effective_price
            total_amount += unit_price * item.quantity
            validated_lines.append((product, item.quantity, unit_price))

        order = Order.objects.create(
            user=user,
            full_name=shipping_data['full_name'],
            phone_number=shipping_data['phone_number'],
            shipping_address=shipping_data['shipping_address'],
            city=shipping_data['city'],
            pincode=shipping_data['pincode'],
            total_amount=total_amount,
        )

        for product, qty, unit_price in validated_lines:
            OrderItem.objects.create(
                order=order,
                product=product,
                product_name=product.name,
                quantity=qty,
                price=unit_price,
            )
            product.stock -= qty
            product.save(update_fields=['stock', 'updated_at'])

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

        items = list(order.items.select_related('product').order_by('product_id'))
        product_ids = [item.product_id for item in items if item.product_id is not None]
        locked_products = {
            p.id: p
            for p in Product.objects.select_for_update().filter(id__in=product_ids).order_by('id')
        }

        # Restore stock when cancelling a previously active order
        if old_status != Order.STATUS_CANCELLED and new_status == Order.STATUS_CANCELLED:
            for item in items:
                product = locked_products.get(item.product_id)
                if product is not None:
                    product.stock += item.quantity
                    product.save(update_fields=['stock', 'updated_at'])

        # Re-deduct stock when reactivating a previously cancelled order
        elif old_status == Order.STATUS_CANCELLED and new_status != Order.STATUS_CANCELLED:
            for item in items:
                product = locked_products.get(item.product_id)
                if product is not None and product.stock < item.quantity:
                    raise OrderServiceError(
                        f'Cannot reactivate Order #{order.id}: only {product.stock} left for {product.name}.'
                    )
            for item in items:
                product = locked_products.get(item.product_id)
                if product is not None:
                    product.stock -= item.quantity
                    product.save(update_fields=['stock', 'updated_at'])

        order.status = new_status
        order.save(update_fields=['status', 'updated_at'])

        oid_to_notify = order.id
        transaction.on_commit(lambda oid=oid_to_notify: send_order_status_email(oid))

    return order
