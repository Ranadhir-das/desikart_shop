from django.core.cache import cache
from django.db.models import Sum

from .models import CartItem, Category, CustomerProfile, WishlistItem
from .services.cart_service import get_guest_cart_item_count
from .signals import CATEGORIES_CACHE_KEY


def global_categories(request):
    categories = cache.get(CATEGORIES_CACHE_KEY)
    if categories is None:
        categories = list(Category.objects.all())
        cache.set(CATEGORIES_CACHE_KEY, categories, 300)

    cart_item_count = 0
    user_pincode = ''
    user_city = ''
    wishlist_product_ids = set()
    user = getattr(request, 'user', None)
    if user and user.is_authenticated:
        cart_item_count = (
            CartItem.objects.filter(cart__user=user).aggregate(total=Sum('quantity'))['total'] or 0
        )
        loc_row = (
            CustomerProfile.objects.filter(user=user)
            .values_list('city', 'zip_code')
            .first()
        )
        if loc_row:
            user_city = (loc_row[0] or '').strip()
            user_pincode = (loc_row[1] or '').strip()
        wishlist_product_ids = set(
            WishlistItem.objects.filter(user=user).values_list('product_id', flat=True)
        )
    elif hasattr(request, 'session'):
        cart_item_count = get_guest_cart_item_count(request.session)

    return {
        'categories': categories,
        'cart_item_count': cart_item_count,
        'user_city': user_city,
        'user_pincode': user_pincode,
        'wishlist_product_ids': wishlist_product_ids,
        'wishlist_count': len(wishlist_product_ids),
    }
