from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from store.models import Product, WishlistItem
from store.services.cart_service import CartServiceError, add_product_to_cart


def _is_ajax(request):
    return (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in request.headers.get('Accept', '')
    )


def _safe_next(request, fallback='wishlist_detail'):
    next_url = request.POST.get('next') or request.GET.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return fallback


@login_required(login_url='user_login')
def wishlist_detail(request):
    saved_product_ids = list(
        WishlistItem.objects.filter(user=request.user)
        .order_by('-created_at')
        .values_list('product_id', flat=True)
    )
    products_by_id = {
        p.id: p
        for p in Product.objects.select_related('category')
        .prefetch_related('gallery_images', 'variants')
        .with_rating_stats()
        .filter(id__in=saved_product_ids)
    }
    wishlist_products = [products_by_id[pid] for pid in saved_product_ids if pid in products_by_id]

    return render(
        request,
        'store/wishlist.html',
        {
            'wishlist_products': wishlist_products,
        },
    )


@require_POST
def toggle_wishlist(request, product_id):
    product = get_object_or_404(Product, id=product_id)

    if not request.user.is_authenticated:
        login_url = f"{reverse('user_login')}?next={reverse('product_detail', args=[product.id])}"
        if _is_ajax(request):
            return JsonResponse(
                {
                    'status': 'auth_required',
                    'message': 'Sign in to save items to your wishlist and receive price-drop alerts.',
                    'login_url': login_url,
                },
                status=401,
            )
        return redirect(login_url)

    existing = WishlistItem.objects.filter(user=request.user, product=product).first()
    if existing:
        existing.delete()
        wishlisted = False
        notice = f'Removed {product.name} from your wishlist.'
    else:
        WishlistItem.objects.create(user=request.user, product=product)
        wishlisted = True
        notice = f'Saved {product.name} to your wishlist — we will alert you on price drops!'

    wishlist_count = WishlistItem.objects.filter(user=request.user).count()
    if _is_ajax(request):
        return JsonResponse({
            'status': 'success',
            'wishlisted': wishlisted,
            'wishlist_count': wishlist_count,
            'message': notice,
        })

    messages.info(request, notice)
    return redirect(_safe_next(request, fallback='wishlist_detail'))


@login_required(login_url='user_login')
@require_POST
def move_wishlist_to_cart(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    try:
        add_product_to_cart(request.user, product.id, quantity=1)
        WishlistItem.objects.filter(user=request.user, product=product).delete()
        messages.success(request, f'Moved {product.name} to your shopping cart.')
    except CartServiceError as exc:
        messages.warning(request, str(exc))
    return redirect('wishlist_detail')
