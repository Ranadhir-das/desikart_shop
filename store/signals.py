from django.contrib.auth.models import User
from django.contrib.auth.signals import user_logged_in
from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.urls import reverse

from .models import (
    AdminNotification,
    CartItem,
    Category,
    Order,
    OrderItem,
    Product,
    ProductImage,
    ProductInteraction,
    ProductVariant,
    Review,
    WishlistItem,
)
from .services.admin_notifications import (
    LOW_VARIANT_THRESHOLD,
    create_admin_notification,
    resolve_notifications_by_key,
    sync_product_stock_notification,
)
from .services.cart_service import merge_guest_cart_into_user_cart
from .services.notification_service import send_price_drop_email
from .services.recommendations import (
    invalidate_recommendation_cache,
    invalidate_user_recommendation_cache,
)

CATEGORIES_CACHE_KEY = 'store:global_categories'


@receiver(pre_save, sender=Product)
def capture_previous_product_price(sender, instance, raw=False, update_fields=None, **kwargs):
    """Track previous effective price before save so price drops notify cart owners on commit."""
    if raw or not instance.pk:
        return
    if update_fields is not None and not ({'price', 'discount_price'} & set(update_fields)):
        return

    previous = (
        Product.objects.filter(pk=instance.pk)
        .values('price', 'discount_price')
        .first()
    )
    if not previous:
        return

    old_effective = (
        previous['discount_price']
        if previous['discount_price'] is not None
        else previous['price']
    )
    new_effective = instance.effective_price
    if (
        old_effective is not None
        and new_effective is not None
        and new_effective < old_effective
        and instance.is_available
    ):
        instance._price_drop_previous_price = old_effective
    else:
        instance._price_drop_previous_price = None


@receiver(post_save, sender=Product)
def notify_cart_owners_on_price_drop(sender, instance, created, raw=False, **kwargs):
    if raw or created:
        return
    previous_price = getattr(instance, '_price_drop_previous_price', None)
    if previous_price is None:
        return
    instance._price_drop_previous_price = None
    product_id = instance.pk
    transaction.on_commit(
        lambda pid=product_id, prev=previous_price: send_price_drop_email(pid, old_price=prev)
    )


@receiver([post_save, post_delete], sender=Category)
def invalidate_category_cache(sender, **kwargs):
    cache.delete(CATEGORIES_CACHE_KEY)
    invalidate_recommendation_cache()


@receiver([post_save, post_delete], sender=Product)
@receiver([post_save, post_delete], sender=ProductImage)
@receiver([post_save, post_delete], sender=ProductVariant)
@receiver([post_save, post_delete], sender=Review)
@receiver([post_save, post_delete], sender=WishlistItem)
@receiver([post_save, post_delete], sender=CartItem)
@receiver([post_save, post_delete], sender=Order)
@receiver([post_save, post_delete], sender=OrderItem)
def invalidate_recs_on_change(sender, **kwargs):
    invalidate_recommendation_cache()


@receiver([post_save, post_delete], sender=ProductInteraction)
def invalidate_user_recs_on_view(sender, instance, **kwargs):
    if getattr(instance, 'user_id', None):
        invalidate_user_recommendation_cache(instance.user_id)


@receiver(user_logged_in)
def merge_guest_cart_on_login(sender, request, user, **kwargs):
    if request is not None and hasattr(request, 'session'):
        merge_guest_cart_into_user_cart(request.session, user)


# ---------- Automatic Admin Studio Bell Notifications ----------

@receiver(post_save, sender=Order)
def notify_admin_on_order_event(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    try:
        order_url = f"{reverse('admin_orders_dashboard')}?q=%23{instance.pk}"
    except Exception:
        order_url = '/admin-panel/orders/'

    if created:
        create_admin_notification(
            category=AdminNotification.CAT_ORDER,
            severity=AdminNotification.SEV_INFO,
            title=f'New Order #{instance.pk} — ₹{instance.total_amount}',
            message=f'{instance.full_name} ({instance.city}) placed a new order.',
            action_url=order_url,
            action_label='Process',
            related_order=instance,
            dedupe_key=f'order:pending:{instance.pk}',
        )
    elif instance.status == Order.STATUS_CANCELLED:
        resolve_notifications_by_key(f'order:pending:{instance.pk}')
        create_admin_notification(
            category=AdminNotification.CAT_ORDER,
            severity=AdminNotification.SEV_WARNING,
            title=f'Order #{instance.pk} Cancelled',
            message=f'Order by {instance.full_name} (₹{instance.total_amount}) was cancelled; stock restored.',
            action_url=order_url,
            action_label='Inspect',
            related_order=instance,
            dedupe_key=f'order:cancelled:{instance.pk}',
        )
    elif instance.status != Order.STATUS_PENDING:
        resolve_notifications_by_key(f'order:pending:{instance.pk}')


@receiver(post_save, sender=Product)
def notify_admin_on_product_stock(sender, instance, raw=False, **kwargs):
    if raw:
        return
    try:
        sync_product_stock_notification(instance)
    except Exception:
        pass


@receiver(post_save, sender=ProductVariant)
def notify_admin_on_variant_stock(sender, instance, raw=False, **kwargs):
    if raw or not instance.product_id:
        return
    key = f'stock:variant:v{instance.pk}'
    if instance.is_active and instance.stock <= LOW_VARIANT_THRESHOLD:
        try:
            url = reverse('admin_product_edit', args=[instance.product_id])
        except Exception:
            url = '/admin-panel/products/'
        create_admin_notification(
            category=AdminNotification.CAT_INVENTORY,
            severity=AdminNotification.SEV_DANGER if instance.stock == 0 else AdminNotification.SEV_WARNING,
            title=f'Variant stock ({instance.stock}): {instance.product.name} ({instance.label})',
            message=f'SKU {instance.sku} is running low.',
            action_url=url,
            action_label='Restock',
            related_product=instance.product,
            dedupe_key=key,
        )
    else:
        resolve_notifications_by_key(key)


@receiver(post_save, sender=Review)
def notify_admin_on_review(sender, instance, created, raw=False, **kwargs):
    if raw or not created:
        return
    try:
        url = reverse('admin_reviews_list')
    except Exception:
        url = '/admin-panel/reviews/'
    sev = AdminNotification.SEV_DANGER if instance.stars <= 2 else AdminNotification.SEV_INFO
    create_admin_notification(
        category=AdminNotification.CAT_REVIEW,
        severity=sev,
        title=f'New {instance.stars}★ Review on {instance.product.name}',
        message=(instance.review_text or f'Rated {instance.stars}/5 by {instance.user.username}.')[:180],
        action_url=url,
        action_label='Review',
        related_product=instance.product,
        dedupe_key=f'review:r{instance.pk}',
    )


@receiver(post_save, sender=User)
def notify_admin_on_new_customer(sender, instance, created, raw=False, **kwargs):
    if raw or not created or instance.is_staff or instance.is_superuser:
        return
    try:
        url = reverse('admin_customers_list')
    except Exception:
        url = '/admin-panel/customers/'
    create_admin_notification(
        category=AdminNotification.CAT_CUSTOMER,
        severity=AdminNotification.SEV_SUCCESS,
        title=f'New Customer Joined: {instance.get_full_name() or instance.username}',
        message=instance.email or f'@{instance.username}',
        action_url=url,
        action_label='Directory',
        dedupe_key=f'customer:u{instance.pk}',
    )
