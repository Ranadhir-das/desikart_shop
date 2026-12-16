from django.core.cache import cache
from django.db.models import Sum

from .models import CartItem, Category, CustomerProfile
from .signals import CATEGORIES_CACHE_KEY


def global_categories(request):
    categories = cache.get(CATEGORIES_CACHE_KEY)
    if categories is None:
        categories = list(Category.objects.all())
        cache.set(CATEGORIES_CACHE_KEY, categories, 300)

    cart_item_count = 0
    user_pincode = ''
    user = getattr(request, 'user', None)
    if user and user.is_authenticated:
        cart_item_count = (
            CartItem.objects.filter(cart__user=user).aggregate(total=Sum('quantity'))['total'] or 0
        )
        user_pincode = (
            CustomerProfile.objects.filter(user=user)
            .values_list('zip_code', flat=True)
            .first()
            or ''
        )

    return {
        'categories': categories,
        'cart_item_count': cart_item_count,
        'user_pincode': user_pincode,
    }
