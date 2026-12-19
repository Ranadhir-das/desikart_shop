"""
Operational Notification Center service for DesiKart Admin Studio.

Handles deduplicated alert creation, live sync of actionable tasks (pending orders,
low/out-of-stock products & variants, expiring/near-limit coupons), auto-resolution
when inventory is restocked, and JSON serialization for the topbar bell widget.
"""

from datetime import timedelta

from django.db.models import F
from django.urls import reverse
from django.utils import timezone

from store.models import (
    AdminNotification,
    Coupon,
    Order,
    Product,
    ProductVariant,
)

LOW_STOCK_THRESHOLD = 5
LOW_VARIANT_THRESHOLD = 3


def create_admin_notification(
    *,
    category,
    severity,
    title,
    message='',
    action_url='',
    action_label='View',
    related_product=None,
    related_order=None,
    dedupe_key='',
):
    """Create an AdminNotification, updating an existing unread entry if dedupe_key matches."""
    if dedupe_key:
        existing = AdminNotification.objects.filter(
            dedupe_key=dedupe_key, is_read=False
        ).first()
        if existing:
            existing.title = title[:160]
            existing.message = (message or '')[:320]
            existing.severity = severity
            existing.action_url = action_url[:255]
            existing.action_label = action_label[:40]
            existing.save(
                update_fields=['title', 'message', 'severity', 'action_url', 'action_label']
            )
            return existing

    return AdminNotification.objects.create(
        category=category,
        severity=severity,
        title=title[:160],
        message=(message or '')[:320],
        action_url=action_url[:255],
        action_label=action_label[:40],
        related_product=related_product,
        related_order=related_order,
        dedupe_key=dedupe_key[:120],
    )


def resolve_notifications_by_key(dedupe_key):
    if not dedupe_key:
        return
    AdminNotification.objects.filter(dedupe_key=dedupe_key, is_read=False).update(is_read=True)


def sync_product_stock_notification(product):
    """Create or auto-resolve inventory alerts whenever a product's stock changes."""
    if product is None or not product.pk:
        return
    oos_key = f'stock:oos:p{product.pk}'
    low_key = f'stock:low:p{product.pk}'

    if not product.is_available:
        resolve_notifications_by_key(oos_key)
        resolve_notifications_by_key(low_key)
        return

    edit_url = reverse('admin_product_edit', args=[product.pk])
    if product.stock == 0:
        resolve_notifications_by_key(low_key)
        create_admin_notification(
            category=AdminNotification.CAT_INVENTORY,
            severity=AdminNotification.SEV_DANGER,
            title=f'Out of stock: {product.name}',
            message='0 units remaining — shoppers cannot buy this product until restocked.',
            action_url=edit_url,
            action_label='Edit',
            related_product=product,
            dedupe_key=oos_key,
        )
    elif product.stock <= LOW_STOCK_THRESHOLD:
        resolve_notifications_by_key(oos_key)
        create_admin_notification(
            category=AdminNotification.CAT_INVENTORY,
            severity=AdminNotification.SEV_WARNING,
            title=f'Low stock ({product.stock} left): {product.name}',
            message=f'Only {product.stock} unit{"s" if product.stock != 1 else ""} left in inventory. Restock soon to prevent stockouts.',
            action_url=edit_url,
            action_label='Edit',
            related_product=product,
            dedupe_key=low_key,
        )
    else:
        resolve_notifications_by_key(oos_key)
        resolve_notifications_by_key(low_key)


def sync_operational_notifications():
    """
    Reconcile live store state into actionable Admin Studio notifications:
    - Pending orders awaiting packing
    - Out-of-stock & low-stock products
    - Low-stock active variants
    - Coupons expiring within 7 days or reaching >=85% usage limit
    """
    now = timezone.now()

    # 1. Pending orders awaiting fulfillment
    pending_orders = list(
        Order.objects.filter(status=Order.STATUS_PENDING).order_by('-created_at')[:10]
    )
    active_pending_keys = set()
    for order in pending_orders:
        key = f'order:pending:{order.pk}'
        active_pending_keys.add(key)
        # Only create if no notification (read or unread) exists for this pending order yet
        if not AdminNotification.objects.filter(dedupe_key=key).exists():
            create_admin_notification(
                category=AdminNotification.CAT_ORDER,
                severity=AdminNotification.SEV_INFO,
                title=f'Pending Order #{order.pk} — ₹{order.total_amount}',
                message=f'{order.full_name} ({order.city}) is awaiting packing & dispatch.',
                action_url=f"{reverse('admin_orders_dashboard')}?q=%23{order.pk}",
                action_label='Process',
                related_order=order,
                dedupe_key=key,
            )
    # Auto-resolve pending-order alerts for orders already moved out of Pending
    open_pending_qs = AdminNotification.objects.filter(
        dedupe_key__startswith='order:pending:', is_read=False
    )
    if active_pending_keys:
        open_pending_qs.exclude(dedupe_key__in=active_pending_keys).update(is_read=True)
    else:
        open_pending_qs.update(is_read=True)

    # 2. Low-stock & Out-of-stock products (also auto-resolve restocked products)
    low_products = list(
        Product.objects.filter(is_available=True, stock__lte=LOW_STOCK_THRESHOLD)
        .order_by('stock', 'name')[:15]
    )
    low_product_keys = set()
    for product in low_products:
        key = f'stock:oos:p{product.pk}' if product.stock == 0 else f'stock:low:p{product.pk}'
        low_product_keys.add(key)
        if not AdminNotification.objects.filter(dedupe_key=key).exists():
            sync_product_stock_notification(product)

    # Auto-resolve stock alerts for products now healthy (>5)
    healthy_ids = list(
        Product.objects.filter(stock__gt=LOW_STOCK_THRESHOLD).values_list('id', flat=True)
    )
    if healthy_ids:
        AdminNotification.objects.filter(
            related_product_id__in=healthy_ids,
            category=AdminNotification.CAT_INVENTORY,
            is_read=False,
        ).update(is_read=True)

    # 3. Low-stock active variants
    low_variants = list(
        ProductVariant.objects.select_related('product')
        .filter(is_active=True, product__is_available=True, stock__lte=LOW_VARIANT_THRESHOLD)
        .order_by('stock', 'id')[:8]
    )
    for var in low_variants:
        key = f'stock:variant:v{var.pk}'
        if not AdminNotification.objects.filter(dedupe_key=key).exists():
            create_admin_notification(
                category=AdminNotification.CAT_INVENTORY,
                severity=AdminNotification.SEV_DANGER if var.stock == 0 else AdminNotification.SEV_WARNING,
                title=f'Variant stock ({var.stock}): {var.product.name} ({var.label})',
                message=f'SKU {var.sku} needs restocking.',
                action_url=reverse('admin_product_edit', args=[var.product_id]),
                action_label='Restock',
                related_product=var.product,
                dedupe_key=key,
            )

    # 4. Expiring or near-limit active promo codes
    soon = now + timedelta(days=7)
    for coupon in Coupon.objects.filter(is_active=True):
        if coupon.valid_until and now <= coupon.valid_until <= soon:
            key = f'coupon:expiring:{coupon.pk}'
            if not AdminNotification.objects.filter(dedupe_key=key).exists():
                days_left = max(0, (coupon.valid_until - now).days)
                create_admin_notification(
                    category=AdminNotification.CAT_TASK,
                    severity=AdminNotification.SEV_WARNING,
                    title=f'Promo {coupon.code} expires in {days_left}d',
                    message=f'{coupon.used_count} redemptions so far. Extend or replace before expiry.',
                    action_url=reverse('admin_coupons_manage'),
                    action_label='Coupons',
                    dedupe_key=key,
                )
        elif coupon.max_uses and coupon.used_count >= int(coupon.max_uses * 0.85):
            key = f'coupon:usage:{coupon.pk}'
            if not AdminNotification.objects.filter(dedupe_key=key).exists():
                create_admin_notification(
                    category=AdminNotification.CAT_TASK,
                    severity=AdminNotification.SEV_INFO,
                    title=f'Promo {coupon.code} near redemption cap',
                    message=f'{coupon.used_count} / {coupon.max_uses} uses claimed.',
                    action_url=reverse('admin_coupons_manage'),
                    action_label='Manage',
                    dedupe_key=key,
                )


def _format_relative_time(dt):
    if not dt:
        return ''
    delta = timezone.now() - dt
    secs = max(0, int(delta.total_seconds()))
    if secs < 60:
        return 'Just now'
    if secs < 3600:
        return f'{secs // 60}m ago'
    if secs < 86400:
        return f'{secs // 3600}h ago'
    return f'{secs // 86400}d ago'


def get_admin_notifications_payload(limit=25, sync=True):
    """Return structured notification payload for both template render & live polling JSON API."""
    if sync:
        sync_operational_notifications()

    qs = AdminNotification.objects.select_related('related_product', 'related_order')
    unread_count = qs.filter(is_read=False).count()
    items = list(qs[:limit])

    counts_by_cat = {
        'all': unread_count,
        'order': qs.filter(is_read=False, category=AdminNotification.CAT_ORDER).count(),
        'inventory': qs.filter(is_read=False, category=AdminNotification.CAT_INVENTORY).count(),
        'task': qs.filter(
            is_read=False,
            category__in=(
                AdminNotification.CAT_TASK,
                AdminNotification.CAT_REVIEW,
                AdminNotification.CAT_CUSTOMER,
                AdminNotification.CAT_COUPON,
            ),
        ).count(),
    }

    serialized = []
    for n in items:
        can_quick_restock = bool(
            n.category == AdminNotification.CAT_INVENTORY
            and n.related_product_id
            and n.related_product
            and n.related_product.stock <= LOW_STOCK_THRESHOLD
        )
        serialized.append({
            'id': n.id,
            'category': n.category,
            'tab_group': (
                'order'
                if n.category == AdminNotification.CAT_ORDER
                else ('inventory' if n.category == AdminNotification.CAT_INVENTORY else 'task')
            ),
            'severity': n.severity,
            'title': n.title,
            'message': n.message,
            'action_url': n.action_url or reverse('admin_orders_dashboard'),
            'action_label': n.action_label or 'View',
            'is_read': n.is_read,
            'time_ago': _format_relative_time(n.created_at),
            'mark_read_url': reverse('admin_notification_mark_read', args=[n.id]),
            'restock_url': (
                reverse('admin_product_quick_restock', args=[n.related_product_id])
                if can_quick_restock
                else ''
            ),
        })

    return {
        'unread_count': unread_count,
        'counts_by_cat': counts_by_cat,
        'items': serialized,
    }


def get_actionable_tasks():
    """Return structured high-priority operational tasks for the Dashboard Action Center."""
    tasks = []
    pending_cnt = Order.objects.filter(status=Order.STATUS_PENDING).count()
    if pending_cnt:
        tasks.append({
            'severity': 'info',
            'label': f'{pending_cnt} pending order{"s" if pending_cnt != 1 else ""} awaiting dispatch',
            'cta': 'Process orders',
            'url': f"{reverse('admin_orders_dashboard')}?status=Pending",
        })

    oos_cnt = Product.objects.filter(is_available=True, stock=0).count()
    if oos_cnt:
        tasks.append({
            'severity': 'danger',
            'label': f'{oos_cnt} out-of-stock product{"s" if oos_cnt != 1 else ""} blocking sales',
            'cta': 'Restock now',
            'url': f"{reverse('admin_products_list')}?stock_filter=oos",
        })

    low_cnt = Product.objects.filter(is_available=True, stock__gt=0, stock__lte=LOW_STOCK_THRESHOLD).count()
    if low_cnt:
        tasks.append({
            'severity': 'warning',
            'label': f'{low_cnt} low-stock item{"s" if low_cnt != 1 else ""} (≤{LOW_STOCK_THRESHOLD} units)',
            'cta': 'Review stock',
            'url': f"{reverse('admin_products_list')}?stock_filter=low",
        })

    now = timezone.now()
    expiring_coupons = Coupon.objects.filter(
        is_active=True,
        valid_until__gte=now,
        valid_until__lte=now + timedelta(days=7),
    ).count()
    if expiring_coupons:
        tasks.append({
            'severity': 'warning',
            'label': f'{expiring_coupons} promo code{"s" if expiring_coupons != 1 else ""} expiring within 7 days',
            'cta': 'Manage promos',
            'url': reverse('admin_coupons_manage'),
        })

    return tasks
