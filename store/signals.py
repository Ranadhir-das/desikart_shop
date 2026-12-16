from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .models import Category, Order, OrderItem, Product, ProductImage, Review
from .services.notification_service import send_price_drop_email
from .services.recommendations import invalidate_recommendation_cache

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
@receiver([post_save, post_delete], sender=Review)
@receiver([post_save, post_delete], sender=Order)
@receiver([post_save, post_delete], sender=OrderItem)
def invalidate_recs_on_change(sender, **kwargs):
    invalidate_recommendation_cache()
