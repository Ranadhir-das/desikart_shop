from decimal import Decimal
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse

from store.models import CartItem, Order, Product, WishlistItem

logger = logging.getLogger(__name__)

_ORDER_STATUS_CONFIG = {
    Order.STATUS_PENDING: {
        'subject_prefix': 'Order Confirmed',
        'header_bg': '#2874f0',
        'badge': 'Order Confirmed',
        'headline': 'Your order has been placed!',
        'intro': 'thank you for shopping with DesiKart. We have received your order and our fulfillment team is preparing it.',
        'step_index': 0,
    },
    Order.STATUS_PACKED: {
        'subject_prefix': 'Order Packed',
        'header_bg': '#1d5fd1',
        'badge': 'Packed & Ready',
        'headline': 'Your order is packed and ready!',
        'intro': 'great news — your items have passed quality checks, been securely packed, and are awaiting courier pickup.',
        'step_index': 1,
    },
    Order.STATUS_SHIPPED: {
        'subject_prefix': 'Order Shipped',
        'header_bg': '#6d28d9',
        'badge': 'On the Way',
        'headline': 'Your order has been shipped!',
        'intro': 'your package is now in transit with our delivery partner and on its way to your doorstep.',
        'step_index': 2,
    },
    Order.STATUS_DELIVERED: {
        'subject_prefix': 'Order Delivered',
        'header_bg': '#388e3c',
        'badge': 'Delivered',
        'headline': 'Your order was delivered!',
        'intro': 'your DesiKart order has been delivered. We hope you love your purchase — feel free to leave a review anytime!',
        'step_index': 3,
    },
    Order.STATUS_CANCELLED: {
        'subject_prefix': 'Order Cancelled',
        'header_bg': '#c62828',
        'badge': 'Cancelled',
        'headline': 'Your order has been cancelled',
        'intro': 'this order has been cancelled and reserved inventory has been released. If you did not request this, please contact support.',
        'step_index': -1,
    },
}

_TIMELINE_LABELS = ['Confirmed', 'Packed', 'Shipped', 'Delivered']


def _site_url():
    return getattr(settings, 'SITE_URL', 'http://127.0.0.1:8000').rstrip('/')


def _support_email():
    return getattr(settings, 'SUPPORT_EMAIL', 'support@desikart.com')


def _support_phone():
    return getattr(settings, 'SUPPORT_PHONE', '+91 89271 21713')


def _resolve_product(product_or_id):
    if isinstance(product_or_id, Product):
        return product_or_id
    return Product.objects.select_related('category').filter(pk=product_or_id).first()


def _resolve_order(order_or_id):
    if isinstance(order_or_id, Order):
        return order_or_id
    return (
        Order.objects.select_related('user')
        .prefetch_related('items__product')
        .filter(pk=order_or_id)
        .first()
    )


def send_price_drop_email(product_or_id, old_price=None):
    """
    Send HTML price-drop alerts to shoppers who currently have `product` in their cart.
    Returns the count of emails successfully sent; never raises on SMTP errors.
    """
    product = _resolve_product(product_or_id)
    if product is None or not product.is_available:
        return 0

    new_price = product.effective_price
    baseline_price = Decimal(old_price) if old_price is not None else product.price
    if baseline_price <= new_price:
        baseline_price = product.price
    if baseline_price <= new_price or baseline_price <= 0:
        return 0

    savings = baseline_price - new_price
    discount_percent = int(round((savings / baseline_price) * 100))

    cart_items = (
        CartItem.objects.filter(product_id=product.id)
        .select_related('cart__user')
        .only('id', 'cart__user__email', 'cart__user__first_name', 'cart__user__username')
    )
    wishlist_items = (
        WishlistItem.objects.filter(product_id=product.id)
        .select_related('user')
        .only('id', 'user__email', 'user__first_name', 'user__username')
    )

    recipients = {}
    for item in cart_items:
        user = item.cart.user
        email = (user.email or '').strip()
        if not email:
            continue
        key = email.lower()
        if key not in recipients:
            recipients[key] = (
                email,
                user.get_full_name().strip() or user.first_name or user.username,
            )

    for w_item in wishlist_items:
        user = w_item.user
        email = (user.email or '').strip()
        if not email:
            continue
        key = email.lower()
        if key not in recipients:
            recipients[key] = (
                email,
                user.get_full_name().strip() or user.first_name or user.username,
            )

    if not recipients:
        return 0

    site = _site_url()
    product_url = f'{site}{reverse("product_detail", kwargs={"product_id": product.id})}'
    cart_url = f'{site}{reverse("cart_detail")}'
    image_url = f'{site}{product.image.url}' if product.image else ''

    subject = f'Price Drop Alert: {product.name} is now {discount_percent}% OFF on DesiKart'
    sent_count = 0

    for email, recipient_name in recipients.values():
        context = {
            'product': product,
            'recipient_name': recipient_name,
            'old_price': baseline_price,
            'new_price': new_price,
            'savings': savings,
            'discount_percent': discount_percent,
            'product_url': product_url,
            'cart_url': cart_url,
            'image_url': image_url,
            'support_email': _support_email(),
            'support_phone': _support_phone(),
        }
        text_body = (
            f'Hi {recipient_name},\n\n'
            f'Great news! {product.name} in your DesiKart cart just dropped in price.\n'
            f'Old Price: Rs. {baseline_price:.2f}\n'
            f'New Price: Rs. {new_price:.2f} (Save Rs. {savings:.2f} / {discount_percent}% OFF)\n\n'
            f'View product: {product_url}\n'
            f'View cart: {cart_url}\n'
        )
        html_body = render_to_string('store/emails/price_drop.html', context)

        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=None,
            to=[email],
        )
        msg.attach_alternative(html_body, 'text/html')

        try:
            msg.send(fail_silently=False)
            sent_count += 1
        except Exception:
            logger.exception(
                'Failed to send price drop alert for product_id=%s to %s',
                product.id,
                email,
            )

    return sent_count


def send_order_status_email(order_or_id):
    """
    Send HTML order confirmation or status update notification to the order owner.
    Returns True if sent, False otherwise; never raises on SMTP errors.
    """
    order = _resolve_order(order_or_id)
    if order is None:
        return False

    recipient_email = (order.user.email or '').strip()
    if not recipient_email:
        logger.info('Skipping order status email for order_id=%s: user has no email.', order.id)
        return False

    cfg = _ORDER_STATUS_CONFIG.get(
        order.status,
        {
            'subject_prefix': f'Order {order.status}',
            'header_bg': '#2874f0',
            'badge': order.status,
            'headline': f'Order #{order.id} is now {order.status}',
            'intro': f'the status of your order has been updated to {order.status}.',
            'step_index': -1,
        },
    )

    items = list(order.items.select_related('product').all())
    site = _site_url()
    orders_url = f'{site}{reverse("profile")}'
    subject = f'DesiKart {cfg["subject_prefix"]} - Order #{order.id}'

    step_index = cfg['step_index']
    timeline_steps = [
        {'label': label, 'done': idx <= step_index}
        for idx, label in enumerate(_TIMELINE_LABELS)
    ]

    context = {
        'order': order,
        'items': items,
        'subject': subject,
        'header_bg': cfg['header_bg'],
        'status_badge': cfg['badge'],
        'headline': cfg['headline'],
        'intro_message': cfg['intro'],
        'show_timeline': step_index >= 0,
        'timeline_steps': timeline_steps,
        'orders_url': orders_url,
        'support_email': _support_email(),
        'support_phone': _support_phone(),
    }

    item_lines = '\n'.join(
        f'- {item.display_name} x{item.quantity}: Rs. {item.subtotal:.2f}'
        for item in items
    )
    discount_line = (
        f'Promo Discount ({order.coupon_code}): -Rs. {order.discount_amount:.2f}\n'
        if order.discount_amount and order.discount_amount > 0
        else ''
    )
    text_body = (
        f'Hi {order.full_name},\n\n'
        f'{cfg["headline"]} (Order #{order.id} - Status: {order.status})\n\n'
        f'Items:\n{item_lines}\n\n'
        f'{discount_line}'
        f'Total: Rs. {order.total_amount:.2f}\n'
        f'Delivery Address: {order.shipping_address}, {order.city} - {order.pincode}\n\n'
        f'Track your order: {orders_url}\n'
    )
    html_body = render_to_string('store/emails/order_status.html', context)

    msg = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=None,
        to=[recipient_email],
    )
    msg.attach_alternative(html_body, 'text/html')

    try:
        msg.send(fail_silently=False)
        return True
    except Exception:
        logger.exception(
            'Failed to send order status email for order_id=%s status=%s',
            order.id,
            order.status,
        )
        return False
