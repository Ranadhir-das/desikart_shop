"""
Zero-dependency Mobile JSON REST API (/api/v1/...) for the DesiKart Expo Mobile App.

Supports Bearer Token authentication (`Authorization: Bearer <token>`), CORS preflight
for Expo Web / Expo Go development, and reuses DesiKart's atomic cart, order, coupon,
location, rate-limiting, and upgraded multi-signal AI recommendation services.
"""

from decimal import Decimal, InvalidOperation
from functools import wraps
import json
import re
import secrets

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.db.models.functions import Coalesce
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from store.models import (
    AppRelease,
    Category,
    Coupon,
    CustomerProfile,
    MobileAuthToken,
    Order,
    Product,
    ProductInteraction,
    Review,
    SavedAddress,
    WishlistItem,
)
from store.services.cart_service import (
    CartServiceError,
    add_product_to_cart,
    get_or_create_cart,
    update_cart_item,
)
from store.services.coupon_service import CouponServiceError, validate_coupon_for_subtotal
from store.services.location_service import (
    LocationServiceError,
    estimate_delivery_window,
    lookup_indian_pincode,
    normalize_coordinate,
    reverse_geocode_coordinates,
)
from store.services.order_service import (
    OrderServiceError,
    create_order_from_buy_now,
    create_order_from_cart,
    update_order_status,
)
from store.services.rate_limit import (
    check_rate_limit,
    reset_rate_limit,
    get_client_ip,
    record_rate_limit_hit,
)
from store.services.recommendations import (
    get_budget_based_recommendations,
    get_cart_recommendations,
    get_collaborative_recommendations,
    get_complementary_pairings,
    get_content_based_recommendations,
    get_frequently_bought_together,
    get_hybrid_recommendations,
    get_user_budget_profile,
    record_product_view,
)

SORT_OPTIONS = {
    'newest': ('-created_at',),
    'price_asc': ('_sort_price', '-created_at'),
    'price_desc': ('-_sort_price', '-created_at'),
    'rating': ('-_avg_rating', '-_review_count', '-created_at'),
}

_PHONE_RE = re.compile(r'^[6-9]\d{9}$')
_PIN_RE = re.compile(r'^[1-9]\d{5}$')


# ---------- HTTP, CORS & Bearer Auth Helpers ----------

def _apply_cors(response, request=None):
    origin = request.headers.get('Origin') if request else None
    response['Access-Control-Allow-Origin'] = origin or '*'
    response['Access-Control-Allow-Headers'] = 'Authorization, Content-Type, Accept, X-Requested-With'
    response['Access-Control-Allow-Methods'] = 'GET, POST, PATCH, PUT, DELETE, OPTIONS'
    response['Access-Control-Max-Age'] = '86400'
    response['Vary'] = 'Origin'
    return response


def _json_ok(data=None, status=200, request=None):
    payload = {'ok': True}
    if data:
        payload.update(data)
    return _apply_cors(JsonResponse(payload, status=status), request)


def _json_err(message, status=400, code='error', request=None):
    return _apply_cors(
        JsonResponse({'ok': False, 'error': str(message), 'code': code}, status=status),
        request,
    )


def _parse_json_body(request):
    if not request.body:
        return {}
    try:
        parsed = json.loads(request.body.decode('utf-8'))
        return parsed if isinstance(parsed, dict) else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}


def _parse_decimal(raw):
    if raw is None or str(raw).strip() == '':
        return None
    try:
        val = Decimal(str(raw).strip())
        return val if val >= 0 else None
    except (InvalidOperation, ValueError):
        return None


def _abs_url(request, file_field):
    if not file_field:
        return ''
    try:
        url = file_field.url
    except Exception:
        return ''
    if url.startswith('http://') or url.startswith('https://'):
        return url
    return request.build_absolute_uri(url)


def _resolve_bearer_user(request):
    auth_header = (request.headers.get('Authorization') or '').strip()
    if auth_header.lower().startswith('bearer '):
        raw_key = auth_header[7:].strip()
        if raw_key:
            token = (
                MobileAuthToken.objects.select_related('user')
                .filter(key=raw_key, user__is_active=True)
                .first()
            )
            if token:
                request.mobile_token = token
                return token.user
    request.mobile_token = None
    return None


def mobile_api_view(allowed_methods=('GET',), auth_required=False):
    """Decorator providing CORS handling, Bearer token resolution, and method checks."""
    allowed = {m.upper() for m in allowed_methods}

    def decorator(view_func):
        @csrf_exempt
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            if request.method == 'OPTIONS':
                return _apply_cors(HttpResponse(status=204), request)
            if request.method not in allowed:
                return _json_err(
                    f'Method {request.method} not allowed.',
                    status=405,
                    code='method_not_allowed',
                    request=request,
                )
            user = _resolve_bearer_user(request)
            request.api_user = user
            if auth_required and user is None:
                return _json_err(
                    'Please sign in to continue.',
                    status=401,
                    code='auth_required',
                    request=request,
                )
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator


# ---------- Serializers ----------

def _serialize_user(user):
    profile, _ = CustomerProfile.objects.get_or_create(user=user)
    cart_count = 0
    try:
        cart = user.cart
        cart_count = cart.total_items
    except Exception:
        cart_count = 0

    return {
        'id': user.id,
        'username': user.username,
        'email': user.email,
        'full_name': user.get_full_name().strip() or user.username,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'is_staff': user.is_staff,
        'profile': {
            'phone_number': profile.phone_number,
            'shipping_address': profile.shipping_address,
            'city': profile.city,
            'state': profile.state,
            'zip_code': profile.zip_code,
            'location_label': profile.location_label,
            'location_summary': profile.location_summary,
            'delivery_estimate': estimate_delivery_window(profile.zip_code) if profile.zip_code else '',
            'latitude': float(profile.latitude) if profile.latitude is not None else None,
            'longitude': float(profile.longitude) if profile.longitude is not None else None,
        },
        'counts': {
            'cart': cart_count,
            'orders': Order.objects.filter(user=user).count(),
            'addresses': SavedAddress.objects.filter(user=user).count(),
            'wishlist': WishlistItem.objects.filter(user=user).count(),
            'reviews': Review.objects.filter(user=user).count(),
        },
    }


def _serialize_product_card(request, product, wishlist_ids=None):
    wishlist_ids = wishlist_ids or set()
    return {
        'id': product.id,
        'name': product.name,
        'slug': product.slug,
        'category': {
            'id': product.category_id,
            'name': product.category.name if product.category_id else '',
            'slug': product.category.slug if product.category_id else '',
        },
        'price': float(product.price),
        'discount_price': float(product.discount_price) if product.discount_price is not None else None,
        'effective_price': float(product.effective_price),
        'discount_percentage': int(product.discount_percentage),
        'stock': int(product.stock),
        'is_in_stock': bool(product.is_in_stock),
        'has_variants': bool(product.has_variants),
        'rating': float(product.average_rating),
        'review_count': int(product.total_reviews),
        'image_url': _abs_url(request, product.image),
        'secondary_image_url': (
            request.build_absolute_uri(product.secondary_image_url)
            if product.secondary_image_url
            else ''
        ),
        'wishlisted': product.id in wishlist_ids,
        'rec_reason': getattr(product, 'rec_reason', '') or '',
    }


def _serialize_address(addr):
    return {
        'id': addr.id,
        'label': addr.label,
        'full_name': addr.full_name,
        'phone_number': addr.phone_number,
        'alternate_phone': addr.alternate_phone,
        'shipping_address': addr.shipping_address,
        'city': addr.city,
        'state': addr.state,
        'zip_code': addr.zip_code,
        'latitude': float(addr.latitude) if addr.latitude is not None else None,
        'longitude': float(addr.longitude) if addr.longitude is not None else None,
        'is_default': addr.is_default,
    }


def _serialize_order(request, order):
    steps = [Order.STATUS_PENDING, Order.STATUS_PACKED, Order.STATUS_SHIPPED, Order.STATUS_DELIVERED]
    step_index = steps.index(order.status) if order.status in steps else -1
    return {
        'id': order.id,
        'status': order.status,
        'step_index': step_index,
        'can_cancel': order.status == Order.STATUS_PENDING,
        'can_review': order.status == Order.STATUS_DELIVERED,
        'full_name': order.full_name,
        'phone_number': order.phone_number,
        'shipping_address': order.shipping_address,
        'city': order.city,
        'pincode': order.pincode,
        'coupon_code': order.coupon_code,
        'discount_amount': float(order.discount_amount),
        'total_amount': float(order.total_amount),
        'created_at': timezone.localtime(order.created_at).strftime('%d %b %Y, %I:%M %p'),
        'items': [
            {
                'id': it.id,
                'product_id': it.product_id,
                'name': it.display_name,
                'variant_label': it.variant_label,
                'quantity': it.quantity,
                'price': float(it.price),
                'subtotal': float(it.subtotal),
                'image_url': _abs_url(request, it.product.image) if it.product and it.product.image else '',
            }
            for it in order.items.all()
        ],
    }


def _serialize_cart_payload(request, user):
    cart = get_or_create_cart(user)
    cart_items = list(
        cart.items.select_related('product', 'product__category', 'variant').order_by('id')
    )
    subtotal = sum((item.subtotal for item in cart_items), Decimal('0.00'))
    mrp_total = sum(
        (max(item.product.price, item.unit_price) * item.quantity for item in cart_items),
        Decimal('0.00'),
    )
    product_savings = max(Decimal('0.00'), mrp_total - subtotal)
    total_items = sum(item.quantity for item in cart_items)
    has_stock_issues = any(
        (not item.product.is_available) or (item.quantity > item.available_stock)
        for item in cart_items
    )

    available_coupons = [
        c for c in Coupon.objects.filter(is_active=True).order_by('min_order_amount')[:5]
        if c.is_currently_valid
    ]
    next_coupon = None
    coupon_unlock_gap = None
    if cart_items:
        for c in available_coupons:
            if c.min_order_amount > subtotal:
                next_coupon = c
                coupon_unlock_gap = float((c.min_order_amount - subtotal).quantize(Decimal('0.01')))
                break

    wishlist_ids = set(WishlistItem.objects.filter(user=user).values_list('product_id', flat=True))
    recs = get_cart_recommendations(
        [item.product for item in cart_items],
        user=user,
        num_recommendations=6,
        cart_subtotal=subtotal,
        next_coupon=next_coupon,
    )

    return {
        'total_items': total_items,
        'subtotal': float(subtotal),
        'mrp_total': float(mrp_total),
        'product_savings': float(product_savings),
        'has_stock_issues': has_stock_issues,
        'items': [
            {
                'id': item.id,
                'product_id': item.product_id,
                'variant_id': item.variant_id,
                'variant_label': item.variant_label,
                'name': item.product.name,
                'category': item.product.category.name if item.product.category_id else '',
                'image_url': _abs_url(request, item.product.image),
                'unit_price': float(item.unit_price),
                'mrp': float(item.product.price),
                'discount_percentage': int(item.product.discount_percentage),
                'quantity': item.quantity,
                'available_stock': item.available_stock,
                'subtotal': float(item.subtotal),
                'stock_issue': (not item.product.is_available) or (item.quantity > item.available_stock),
            }
            for item in cart_items
        ],
        'available_coupons': [
            {
                'code': c.code,
                'description': c.description or str(c),
                'min_order_amount': float(c.min_order_amount),
                'eligible': subtotal >= c.min_order_amount,
            }
            for c in available_coupons
        ],
        'next_coupon': (
            {
                'code': next_coupon.code,
                'label': str(next_coupon),
                'gap': coupon_unlock_gap,
            }
            if next_coupon
            else None
        ),
        'recommendations': [_serialize_product_card(request, p, wishlist_ids) for p in recs],
    }


# ---------- Auth Endpoints ----------

@mobile_api_view(allowed_methods=('POST',), auth_required=False)
def api_v1_login(request):
    client_ip = get_client_ip(request)
    allowed, retry_after = check_rate_limit('mobile_login', client_ip, limit=12, window_seconds=300)
    if not allowed:
        return _json_err(
            f'Too many login attempts. Try again in {retry_after}s.',
            status=429,
            code='rate_limited',
            request=request,
        )

    data = _parse_json_body(request)
    identifier = (data.get('username') or data.get('email') or '').strip()
    password = data.get('password') or ''
    device_name = (data.get('device_name') or 'DesiKart Mobile').strip()[:120]

    if not identifier or not password:
        return _json_err('Enter both email/username and password.', status=400, request=request)

    user = authenticate(request, username=identifier, password=password)
    if user is None:
        record_rate_limit_hit('mobile_login', client_ip, window_seconds=300)
        return _json_err('Invalid email/username or password.', status=401, code='invalid_credentials', request=request)

    reset_rate_limit('mobile_login', client_ip)
    token = MobileAuthToken.objects.create(
        user=user,
        key=secrets.token_urlsafe(32),
        device_name=device_name,
    )
    return _json_ok({'token': token.key, 'user': _serialize_user(user)}, request=request)


@mobile_api_view(allowed_methods=('POST',), auth_required=False)
def api_v1_register(request):
    client_ip = get_client_ip(request)
    allowed, retry_after = check_rate_limit('mobile_register', client_ip, limit=6, window_seconds=900)
    if not allowed:
        return _json_err(
            f'Too many signup attempts. Try again in {retry_after}s.',
            status=429,
            code='rate_limited',
            request=request,
        )

    data = _parse_json_body(request)
    full_name = (data.get('full_name') or '').strip()
    username = (data.get('username') or '').strip()
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    device_name = (data.get('device_name') or 'DesiKart Mobile').strip()[:120]

    if not email or '@' not in email:
        return _json_err('Please enter a valid email address.', status=400, request=request)
    if not username:
        base = re.sub(r'[^a-z0-9_]', '', email.split('@')[0].lower())[:20] or 'shopper'
        username = base
        counter = 2
        while User.objects.filter(username__iexact=username).exists():
            username = f'{base}{counter}'
            counter += 1
    elif User.objects.filter(username__iexact=username).exists():
        return _json_err('That username is already taken.', status=400, request=request)

    if User.objects.filter(email__iexact=email).exists():
        return _json_err('An account with this email already exists. Please sign in.', status=400, request=request)

    try:
        validate_password(password)
    except ValidationError as exc:
        return _json_err(' '.join(exc.messages), status=400, request=request)

    record_rate_limit_hit('mobile_register', client_ip, window_seconds=900)
    parts = full_name.split(None, 1) if full_name else []
    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=parts[0] if parts else '',
        last_name=parts[1] if len(parts) > 1 else '',
    )
    CustomerProfile.objects.get_or_create(user=user)
    token = MobileAuthToken.objects.create(
        user=user,
        key=secrets.token_urlsafe(32),
        device_name=device_name,
    )
    return _json_ok({'token': token.key, 'user': _serialize_user(user)}, status=201, request=request)


@mobile_api_view(allowed_methods=('POST',), auth_required=True)
def api_v1_logout(request):
    if getattr(request, 'mobile_token', None):
        request.mobile_token.delete()
    return _json_ok({'message': 'Signed out cleanly.'}, request=request)


@mobile_api_view(allowed_methods=('GET', 'PATCH'), auth_required=True)
def api_v1_me(request):
    user = request.api_user
    if request.method == 'PATCH':
        data = _parse_json_body(request)
        full_name = (data.get('full_name') or '').strip()
        phone_number = (data.get('phone_number') or '').strip()
        if full_name:
            parts = full_name.split(None, 1)
            user.first_name = parts[0]
            user.last_name = parts[1] if len(parts) > 1 else ''
            user.save(update_fields=['first_name', 'last_name'])
        if phone_number:
            if not _PHONE_RE.match(phone_number):
                return _json_err('Enter a valid 10-digit Indian mobile number.', status=400, request=request)
            profile, _ = CustomerProfile.objects.get_or_create(user=user)
            profile.phone_number = phone_number
            profile.save(update_fields=['phone_number', 'updated_at'])
    return _json_ok({'user': _serialize_user(user)}, request=request)


# ---------- Storefront, Search & AI Recommendations ----------

@mobile_api_view(allowed_methods=('GET',), auth_required=False)
def api_v1_home(request):
    user = request.api_user
    wishlist_ids = (
        set(WishlistItem.objects.filter(user=user).values_list('product_id', flat=True))
        if user
        else set()
    )

    categories_qs = Category.objects.annotate(
        product_count=Count('products', filter=Q(products__is_available=True))
    ).order_by('name')
    categories = [
        {
            'id': c.id,
            'name': c.name,
            'slug': c.slug,
            'product_count': c.product_count,
            'image_url': _abs_url(request, c.image),
        }
        for c in categories_qs
    ]

    # Recent product interactions for logged-in mobile user
    recent_ids = (
        list(
            ProductInteraction.objects.filter(user=user)
            .order_by('-last_viewed_at')
            .values_list('product_id', flat=True)[:8]
        )
        if user
        else []
    )

    shown_ids = set()
    deals = get_hybrid_recommendations(user, num_recommendations=6, recent_product_ids=recent_ids)
    shown_ids.update(p.id for p in deals)

    recommended = []
    if user:
        recommended = get_collaborative_recommendations(
            user, num_recommendations=6, exclude_products=shown_ids
        )
        shown_ids.update(p.id for p in recommended)

    budget_profile = get_user_budget_profile(user=user, recent_product_ids=recent_ids)
    budget_items = get_budget_based_recommendations(
        user=user,
        num_recommendations=6,
        exclude_products=shown_ids,
        recent_product_ids=recent_ids,
        allow_cold_start=True,
    )

    recently_viewed = []
    if recent_ids:
        rv_map = {
            p.id: p
            for p in Product.objects.in_stock()
            .select_related('category')
            .prefetch_related('gallery_images', 'variants')
            .with_rating_stats()
            .filter(id__in=recent_ids)
        }
        for pid in recent_ids:
            if pid in rv_map:
                rv_map[pid].rec_reason = 'Recently viewed'
                recently_viewed.append(rv_map[pid])

    # Hero promo slides anchored to real in-stock catalog showcase items
    recent_catalog = list(
        Product.objects.in_stock().select_related('category').order_by('-created_at')[:16]
    )
    by_slug = {}
    for p in recent_catalog:
        if p.category_id and p.category.slug not in by_slug:
            by_slug[p.category.slug] = p

    hero_specs = [
        ('electronics', 'Flagship Audio & Wearables', 'LATEST TECH & ESSENTIALS', 'UP TO 45% OFF · FREE DELIVERY', '#135BC6', '#0A3B8F'),
        ('home-kitchen', 'Modern Living Collection', 'SMART HOME & KITCHEN', 'SAVE UP TO 40% · COD READY', '#141414', '#2A2D35'),
        ('footwear', 'Featherlight Knit & Linen', 'ACTIVE FOOTWEAR & FASHION', 'FLAT 42% OFF · FAST DISPATCH', '#0F766E', '#115E59'),
    ]
    hero_banners = []
    for slug, kicker, title, offer, bg_start, bg_end in hero_specs:
        prod = by_slug.get(slug) or (recent_catalog[0] if recent_catalog else None)
        hero_banners.append({
            'id': slug,
            'kicker': kicker,
            'title': title,
            'offer': offer,
            'category_slug': slug,
            'bg_start': bg_start,
            'bg_end': bg_end,
            'product_id': prod.id if prod else None,
            'product_name': prod.name if prod else '',
            'product_price': float(prod.effective_price) if prod else None,
            'product_image_url': _abs_url(request, prod.image) if prod else '',
        })

    trending_qs = (
        Product.objects.in_stock()
        .select_related('category')
        .prefetch_related('gallery_images', 'variants')
        .with_rating_stats()
        .order_by('-created_at')[:10]
    )

    return _json_ok({
        'hero_banners': hero_banners,
        'categories': categories,
        'deals': [_serialize_product_card(request, p, wishlist_ids) for p in deals],
        'recommended': [_serialize_product_card(request, p, wishlist_ids) for p in recommended],
        'budget': {
            'summary_label': budget_profile['summary_label'],
            'has_personal_budget': budget_profile['has_personal_budget'],
            'overall_budget': budget_profile['overall_budget'],
            'items': [_serialize_product_card(request, p, wishlist_ids) for p in budget_items],
        },
        'recently_viewed': [_serialize_product_card(request, p, wishlist_ids) for p in recently_viewed],
        'trending': [_serialize_product_card(request, p, wishlist_ids) for p in trending_qs],
        'user': _serialize_user(user) if user else None,
    }, request=request)


@mobile_api_view(allowed_methods=('GET',), auth_required=False)
def api_v1_products_list(request):
    user = request.api_user
    wishlist_ids = (
        set(WishlistItem.objects.filter(user=user).values_list('product_id', flat=True))
        if user
        else set()
    )

    q = (request.GET.get('q') or request.GET.get('search') or '').strip()
    category = (request.GET.get('category') or '').strip()
    sort_by = (request.GET.get('sort') or 'newest').strip()
    in_stock = request.GET.get('in_stock') == '1'
    min_price = _parse_decimal(request.GET.get('min_price'))
    max_price = _parse_decimal(request.GET.get('max_price'))
    if sort_by not in SORT_OPTIONS:
        sort_by = 'newest'

    qs = (
        Product.objects.available()
        .select_related('category')
        .prefetch_related('gallery_images', 'variants')
        .with_rating_stats()
        .annotate(_sort_price=Coalesce('discount_price', 'price'))
    )
    if category:
        qs = qs.filter(Q(category__slug__iexact=category) | Q(category__name__iexact=category))
    if q:
        qs = qs.filter(
            Q(name__icontains=q) | Q(description__icontains=q) | Q(category__name__icontains=q)
        )
    if in_stock:
        qs = qs.filter(stock__gt=0)
    if min_price is not None:
        qs = qs.filter(_sort_price__gte=min_price)
    if max_price is not None:
        qs = qs.filter(_sort_price__lte=max_price)

    qs = qs.order_by(*SORT_OPTIONS[sort_by])
    paginator = Paginator(qs, 16)
    page_obj = paginator.get_page(request.GET.get('page') or 1)

    return _json_ok({
        'total': paginator.count,
        'page': page_obj.number,
        'num_pages': paginator.num_pages,
        'has_next': page_obj.has_next(),
        'items': [_serialize_product_card(request, p, wishlist_ids) for p in page_obj.object_list],
    }, request=request)


@mobile_api_view(allowed_methods=('GET',), auth_required=False)
def api_v1_product_detail(request, product_id):
    product = get_object_or_404(
        Product.objects.select_related('category')
        .prefetch_related('gallery_images', 'variants')
        .with_rating_stats(),
        id=product_id,
    )
    user = request.api_user
    if user:
        request.user = user
        record_product_view(request, product)

    wishlist_ids = (
        set(WishlistItem.objects.filter(user=user).values_list('product_id', flat=True))
        if user
        else set()
    )

    fbt = get_frequently_bought_together(product, num_recommendations=4)
    pair_with = [] if fbt else get_complementary_pairings(product, num_recommendations=4)
    similar = get_content_based_recommendations(
        product,
        num_recommendations=6,
        exclude_products=list(fbt) + list(pair_with),
    )

    shown_ids = {product.id} | {p.id for p in fbt} | {p.id for p in pair_with} | {p.id for p in similar}
    more_products = list(
        Product.objects.in_stock()
        .select_related('category')
        .prefetch_related('gallery_images', 'variants')
        .with_rating_stats()
        .exclude(id__in=shown_ids)
        .order_by('-created_at')[:8]
    )
    if len(more_products) < 6:
        extra_ids = shown_ids | {p.id for p in more_products}
        fallback_more = list(
            Product.objects.in_stock()
            .select_related('category')
            .prefetch_related('gallery_images', 'variants')
            .with_rating_stats()
            .exclude(id=product.id)
            .exclude(id__in={p.id for p in more_products})
            .order_by('-created_at')[: 8 - len(more_products)]
        )
        more_products.extend(fallback_more)

    star_counts = dict(
        product.reviews.values('stars').annotate(c=Count('id')).values_list('stars', 'c')
    )
    total_rev = sum(star_counts.values())
    rating_breakdown = [
        {
            'star': s,
            'count': star_counts.get(s, 0),
            'pct': int(round((star_counts.get(s, 0) / total_rev) * 100)) if total_rev else 0,
        }
        for s in (5, 4, 3, 2, 1)
    ]

    reviews_list = [
        {
            'id': r.id,
            'author': r.user.get_full_name().strip() or r.user.username,
            'stars': r.stars,
            'review_text': r.review_text or '',
            'created_at': timezone.localtime(r.created_at).strftime('%d %b %Y'),
            'image_url': _abs_url(request, r.review_image),
        }
        for r in product.reviews.select_related('user').order_by('-created_at')[:15]
    ]

    can_review = False
    if user:
        can_review = Order.objects.filter(
            user=user, status=Order.STATUS_DELIVERED, items__product=product
        ).exists()

    active_variants = sorted([v for v in product.variants.all() if v.is_active], key=lambda v: v.id)
    seen_gallery_urls = set()
    gallery = []
    for img in product.all_images:
        raw_url = (img.get('url') or '').strip()
        if not raw_url:
            continue
        abs_img_url = (
            raw_url
            if raw_url.startswith(('http://', 'https://'))
            else request.build_absolute_uri(raw_url)
        )
        if abs_img_url in seen_gallery_urls:
            continue
        seen_gallery_urls.add(abs_img_url)
        gallery.append({
            'url': abs_img_url,
            'alt': img.get('alt') or product.name,
            'is_primary': bool(img.get('is_primary')),
        })

    return _json_ok({
        'product': {
            **_serialize_product_card(request, product, wishlist_ids),
            'description': product.description,
            'gallery': gallery,
            'variants': [
                {
                    'id': v.id,
                    'size': v.size,
                    'color': v.color,
                    'label': v.label,
                    'sku': v.sku,
                    'price': float(v.effective_price),
                    'stock': int(v.stock),
                    'in_stock': bool(v.is_in_stock),
                }
                for v in active_variants
            ],
            'can_review': can_review,
            'rating_breakdown': rating_breakdown,
            'reviews': reviews_list,
        },
        'frequently_bought': [_serialize_product_card(request, p, wishlist_ids) for p in fbt],
        'pair_with': [_serialize_product_card(request, p, wishlist_ids) for p in pair_with],
        'similar': [_serialize_product_card(request, p, wishlist_ids) for p in similar],
        'more_products': [_serialize_product_card(request, p, wishlist_ids) for p in more_products],
    }, request=request)


@mobile_api_view(allowed_methods=('POST',), auth_required=True)
def api_v1_product_review(request, product_id):
    user = request.api_user
    product = get_object_or_404(Product, id=product_id)
    verified = Order.objects.filter(
        user=user, status=Order.STATUS_DELIVERED, items__product=product
    ).exists()
    if not verified:
        return _json_err(
            'Only verified buyers with a delivered order can review this product.',
            status=403,
            code='not_verified_buyer',
            request=request,
        )

    data = _parse_json_body(request)
    try:
        stars = int(data.get('stars', 5))
    except (TypeError, ValueError):
        stars = 0
    if stars < 1 or stars > 5:
        return _json_err('Rating must be between 1 and 5 stars.', status=400, request=request)

    review_text = (data.get('review_text') or '').strip()[:1500]
    review, created = Review.objects.update_or_create(
        product=product,
        user=user,
        defaults={'stars': stars, 'review_text': review_text},
    )
    return _json_ok({
        'created': created,
        'review': {
            'id': review.id,
            'stars': review.stars,
            'review_text': review.review_text or '',
        },
        'message': 'Review submitted!' if created else 'Review updated!',
    }, status=201 if created else 200, request=request)


@mobile_api_view(allowed_methods=('GET',), auth_required=False)
def api_v1_budget_recommendations(request):
    user = request.api_user
    max_budget = _parse_decimal(request.GET.get('max_budget'))
    min_budget = _parse_decimal(request.GET.get('min_budget'))
    category_slug = (request.GET.get('category') or '').strip()
    try:
        limit = min(max(int(request.GET.get('limit') or 6), 1), 12)
    except (TypeError, ValueError):
        limit = 6

    recent_ids = (
        list(
            ProductInteraction.objects.filter(user=user)
            .order_by('-last_viewed_at')
            .values_list('product_id', flat=True)[:8]
        )
        if user
        else []
    )
    profile = get_user_budget_profile(user=user, recent_product_ids=recent_ids)
    items = get_budget_based_recommendations(
        user=user,
        num_recommendations=limit,
        max_budget=max_budget,
        min_budget=min_budget,
        category_slug=category_slug or None,
        recent_product_ids=recent_ids,
        allow_cold_start=True,
    )

    if max_budget is not None and min_budget is not None:
        summary = f'Best value picks between ₹{int(min_budget):,} and ₹{int(max_budget):,}'
    elif max_budget is not None:
        summary = f'Top-rated value picks under ₹{int(max_budget):,}'
    elif min_budget is not None:
        summary = f'Premium picks above ₹{int(min_budget):,}'
    else:
        summary = profile['summary_label']

    wishlist_ids = (
        set(WishlistItem.objects.filter(user=user).values_list('product_id', flat=True))
        if user
        else set()
    )
    return _json_ok({
        'summary_label': summary,
        'has_personal_budget': profile['has_personal_budget'],
        'detected_budget': profile['overall_budget'],
        'items': [_serialize_product_card(request, p, wishlist_ids) for p in items],
    }, request=request)


# ---------- Cart, Coupons & Atomic Checkout ----------

@mobile_api_view(allowed_methods=('GET',), auth_required=True)
def api_v1_cart(request):
    return _json_ok({'cart': _serialize_cart_payload(request, request.api_user)}, request=request)


@mobile_api_view(allowed_methods=('POST',), auth_required=True)
def api_v1_cart_add(request):
    data = _parse_json_body(request)
    product_id = data.get('product_id')
    if not str(product_id or '').isdigit():
        return _json_err('Valid product_id is required.', status=400, request=request)
    try:
        quantity = max(1, int(data.get('quantity', 1)))
    except (TypeError, ValueError):
        quantity = 1
    variant_id = data.get('variant_id')

    try:
        cart_item = add_product_to_cart(
            request.api_user,
            int(product_id),
            quantity=quantity,
            variant_id=variant_id,
        )
    except CartServiceError as exc:
        return _json_err(str(exc), status=400, code='cart_error', request=request)

    suffix = f' ({cart_item.variant_label})' if cart_item.variant_label else ''
    return _json_ok({
        'message': f'{cart_item.product.name}{suffix} added to cart.',
        'cart': _serialize_cart_payload(request, request.api_user),
    }, request=request)


@mobile_api_view(allowed_methods=('PATCH', 'DELETE'), auth_required=True)
def api_v1_cart_item_detail(request, item_id):
    if request.method == 'DELETE':
        action = 'remove'
    else:
        data = _parse_json_body(request)
        action = (data.get('action') or '').strip()
        if action not in ('increment', 'decrement', 'remove'):
            return _json_err('action must be increment, decrement, or remove.', status=400, request=request)
    try:
        notice = update_cart_item(request.api_user, item_id, action)
    except CartServiceError as exc:
        return _json_err(str(exc), status=400, code='cart_error', request=request)

    return _json_ok({
        'message': notice,
        'cart': _serialize_cart_payload(request, request.api_user),
    }, request=request)


@mobile_api_view(allowed_methods=('POST',), auth_required=True)
def api_v1_validate_coupon(request):
    data = _parse_json_body(request)
    code = (data.get('code') or '').strip()
    subtotal_raw = _parse_decimal(data.get('subtotal'))
    if subtotal_raw is None:
        cart = get_or_create_cart(request.api_user)
        subtotal_raw = cart.total_price

    try:
        coupon, discount = validate_coupon_for_subtotal(code, subtotal_raw)
    except CouponServiceError as exc:
        return _json_err(str(exc), status=400, code='invalid_coupon', request=request)

    final_total = max(Decimal('0.00'), subtotal_raw - discount)
    return _json_ok({
        'coupon': {
            'code': coupon.code,
            'description': coupon.description or str(coupon),
            'discount_amount': float(discount),
            'final_total': float(final_total),
        },
        'message': f'Promo "{coupon.code}" applied — you save ₹{discount:.0f}!',
    }, request=request)


@mobile_api_view(allowed_methods=('POST',), auth_required=True)
def api_v1_checkout(request):
    data = _parse_json_body(request)
    full_name = (data.get('full_name') or '').strip()
    phone_number = (data.get('phone_number') or '').strip()
    shipping_address = (data.get('shipping_address') or '').strip()
    city = (data.get('city') or '').strip()
    pincode = (data.get('pincode') or '').strip()
    coupon_code = (data.get('coupon_code') or '').strip() or None

    if not full_name:
        return _json_err('Full name is required.', status=400, request=request)
    if not _PHONE_RE.match(phone_number):
        return _json_err('Enter a valid 10-digit Indian mobile number.', status=400, request=request)
    if not shipping_address or not city:
        return _json_err('Delivery address and city are required.', status=400, request=request)
    if not _PIN_RE.match(pincode):
        return _json_err('Enter a valid 6-digit Indian pincode.', status=400, request=request)

    shipping_data = {
        'full_name': full_name,
        'phone_number': phone_number,
        'shipping_address': shipping_address,
        'city': city,
        'pincode': pincode,
    }

    buy_now_pid = data.get('buy_now_product_id')
    try:
        if buy_now_pid and str(buy_now_pid).isdigit():
            qty = max(1, int(data.get('quantity', 1)))
            variant_id = data.get('variant_id')
            order = create_order_from_buy_now(
                user=request.api_user,
                product_id=int(buy_now_pid),
                shipping_data=shipping_data,
                quantity=qty,
                coupon_code=coupon_code,
                variant_id=int(variant_id) if str(variant_id or '').isdigit() else None,
            )
        else:
            order = create_order_from_cart(
                user=request.api_user,
                shipping_data=shipping_data,
                coupon_code=coupon_code,
            )
    except OrderServiceError as exc:
        return _json_err(str(exc), status=400, code='order_error', request=request)

    order = Order.objects.prefetch_related('items__product').get(id=order.id)
    return _json_ok({
        'message': f'Order #{order.id} placed successfully!',
        'order': _serialize_order(request, order),
    }, status=201, request=request)


# ---------- Wishlist, Orders, Addresses & Live Location ----------

@mobile_api_view(allowed_methods=('GET',), auth_required=True)
def api_v1_wishlist(request):
    user = request.api_user
    saved_ids = list(WishlistItem.objects.filter(user=user).values_list('product_id', flat=True))
    products_map = {
        p.id: p
        for p in Product.objects.available()
        .select_related('category')
        .prefetch_related('gallery_images', 'variants')
        .with_rating_stats()
        .filter(id__in=saved_ids)
    }
    ordered = [products_map[pid] for pid in saved_ids if pid in products_map]
    return _json_ok({
        'count': len(ordered),
        'items': [_serialize_product_card(request, p, set(saved_ids)) for p in ordered],
    }, request=request)


@mobile_api_view(allowed_methods=('POST',), auth_required=True)
def api_v1_wishlist_toggle(request, product_id):
    product = get_object_or_404(Product, id=product_id, is_available=True)
    existing = WishlistItem.objects.filter(user=request.api_user, product=product)
    if existing.exists():
        existing.delete()
        wishlisted = False
        msg = f'Removed {product.name} from wishlist.'
    else:
        WishlistItem.objects.create(user=request.api_user, product=product)
        wishlisted = True
        msg = f'Saved {product.name} to wishlist.'
    count = WishlistItem.objects.filter(user=request.api_user).count()
    return _json_ok({'wishlisted': wishlisted, 'wishlist_count': count, 'message': msg}, request=request)


@mobile_api_view(allowed_methods=('POST',), auth_required=True)
def api_v1_wishlist_move_to_cart(request, product_id):
    try:
        add_product_to_cart(request.api_user, product_id, quantity=1)
        WishlistItem.objects.filter(user=request.api_user, product_id=product_id).delete()
    except CartServiceError as exc:
        return _json_err(str(exc), status=400, request=request)
    return _json_ok({
        'message': 'Moved to your cart!',
        'cart': _serialize_cart_payload(request, request.api_user),
    }, request=request)


@mobile_api_view(allowed_methods=('GET',), auth_required=True)
def api_v1_orders(request):
    orders = list(
        Order.objects.filter(user=request.api_user)
        .prefetch_related('items__product')
        .order_by('-created_at')
    )
    return _json_ok({
        'count': len(orders),
        'orders': [_serialize_order(request, o) for o in orders],
    }, request=request)


@mobile_api_view(allowed_methods=('POST',), auth_required=True)
def api_v1_order_cancel(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.api_user)
    if order.status != Order.STATUS_PENDING:
        return _json_err(
            'Only pending orders can be cancelled.',
            status=400,
            code='cannot_cancel',
            request=request,
        )
    try:
        updated = update_order_status(order.id, Order.STATUS_CANCELLED)
    except OrderServiceError as exc:
        return _json_err(str(exc), status=400, request=request)

    updated = Order.objects.prefetch_related('items__product').get(id=updated.id)
    return _json_ok({
        'message': f'Order #{updated.id} cancelled and stock restored.',
        'order': _serialize_order(request, updated),
    }, request=request)


@mobile_api_view(allowed_methods=('GET', 'POST'), auth_required=True)
def api_v1_addresses(request):
    user = request.api_user
    if request.method == 'GET':
        addrs = list(SavedAddress.objects.filter(user=user))
        return _json_ok({'addresses': [_serialize_address(a) for a in addrs]}, request=request)

    data = _parse_json_body(request)
    label = (data.get('label') or SavedAddress.LABEL_HOME).strip()
    if label not in dict(SavedAddress.LABEL_CHOICES):
        label = SavedAddress.LABEL_HOME
    full_name = (data.get('full_name') or '').strip()
    phone_number = (data.get('phone_number') or '').strip()
    shipping_address = (data.get('shipping_address') or '').strip()
    city = (data.get('city') or '').strip()
    state = (data.get('state') or '').strip()
    zip_code = (data.get('zip_code') or '').strip()
    is_default = bool(data.get('is_default')) or not SavedAddress.objects.filter(user=user).exists()

    if not full_name or not shipping_address or not city:
        return _json_err('Full name, street address, and city are required.', status=400, request=request)
    if not _PHONE_RE.match(phone_number):
        return _json_err('Enter a valid 10-digit Indian mobile number.', status=400, request=request)
    if not _PIN_RE.match(zip_code):
        return _json_err('Enter a valid 6-digit Indian pincode.', status=400, request=request)

    lat = normalize_coordinate(data.get('latitude'), -90, 90)
    lon = normalize_coordinate(data.get('longitude'), -180, 180)

    with transaction.atomic():
        if is_default:
            SavedAddress.objects.filter(user=user, is_default=True).update(is_default=False)
        addr = SavedAddress.objects.create(
            user=user,
            label=label,
            full_name=full_name,
            phone_number=phone_number,
            shipping_address=shipping_address,
            city=city,
            state=state,
            zip_code=zip_code,
            latitude=lat,
            longitude=lon,
            is_default=is_default,
        )
        if is_default:
            addr.sync_to_profile()

    return _json_ok({
        'message': f'{addr.label} address saved.',
        'address': _serialize_address(addr),
        'addresses': [_serialize_address(a) for a in SavedAddress.objects.filter(user=user)],
    }, status=201, request=request)


@mobile_api_view(allowed_methods=('PATCH', 'DELETE'), auth_required=True)
def api_v1_address_detail(request, address_id):
    user = request.api_user
    addr = get_object_or_404(SavedAddress, id=address_id, user=user)
    if request.method == 'DELETE':
        was_default = addr.is_default
        addr.delete()
        if was_default:
            nxt = SavedAddress.objects.filter(user=user).first()
            if nxt:
                nxt.is_default = True
                nxt.save(update_fields=['is_default'])
                nxt.sync_to_profile()
        return _json_ok({
            'message': 'Address removed.',
            'addresses': [_serialize_address(a) for a in SavedAddress.objects.filter(user=user)],
        }, request=request)

    with transaction.atomic():
        SavedAddress.objects.filter(user=user, is_default=True).exclude(id=addr.id).update(is_default=False)
        addr.is_default = True
        addr.save(update_fields=['is_default', 'updated_at'])
        addr.sync_to_profile()
    return _json_ok({
        'message': f'{addr.label} set as default delivery address.',
        'addresses': [_serialize_address(a) for a in SavedAddress.objects.filter(user=user)],
    }, request=request)


@mobile_api_view(allowed_methods=('GET',), auth_required=False)
def api_v1_pincode_lookup(request, pincode):
    try:
        info = lookup_indian_pincode(pincode)
    except LocationServiceError as exc:
        return _json_err(str(exc), status=400, request=request)
    return _json_ok({'location': info}, request=request)


@mobile_api_view(allowed_methods=('GET',), auth_required=False)
def api_v1_reverse_geocode(request):
    try:
        info = reverse_geocode_coordinates(request.GET.get('lat'), request.GET.get('lon'))
    except LocationServiceError as exc:
        return _json_err(str(exc), status=400, request=request)
    return _json_ok({'location': info}, request=request)


@mobile_api_view(allowed_methods=('POST',), auth_required=True)
def api_v1_save_location(request):
    data = _parse_json_body(request)
    profile, _ = CustomerProfile.objects.get_or_create(user=request.api_user)
    city = (data.get('city') or '').strip()[:100]
    state = (data.get('state') or '').strip()[:100]
    zip_code = (data.get('zip_code') or '').strip()[:10]
    label = (data.get('location_label') or '').strip()[:180]
    lat = normalize_coordinate(data.get('latitude'), -90, 90)
    lon = normalize_coordinate(data.get('longitude'), -180, 180)

    if city:
        profile.city = city
    if state:
        profile.state = state
    if zip_code and _PIN_RE.match(zip_code):
        profile.zip_code = zip_code
    if label:
        profile.location_label = label
    if lat is not None and lon is not None:
        profile.latitude = lat
        profile.longitude = lon
    profile.save()
    return _json_ok({
        'message': 'Delivery location updated.',
        'user': _serialize_user(request.api_user),
    }, request=request)


@mobile_api_view(allowed_methods=('GET',), auth_required=False)
def api_v1_app_version(request):
    """Return latest mobile release metadata for direct in-app APK / OTA updates."""
    current_version = (request.GET.get('current_version') or '1.0.0').strip()
    platform_param = (request.GET.get('platform') or 'all').strip().lower()
    if platform_param not in (AppRelease.PLATFORM_ANDROID, AppRelease.PLATFORM_IOS):
        platform_param = AppRelease.PLATFORM_ALL

    try:
        current_build = int(request.GET.get('build_number') or 0)
    except (TypeError, ValueError):
        current_build = 0

    release = (
        AppRelease.objects.filter(
            is_active=True,
            platform__in=[platform_param, AppRelease.PLATFORM_ALL],
        )
        .order_by('-build_number', '-created_at')
        .first()
    )

    if release is None:
        return _json_ok({
            'current_version': current_version,
            'latest_version': '1.0.0',
            'build_number': 1,
            'update_available': False,
            'is_mandatory': False,
            'release_notes': 'You are on the latest DesiKart release. Future updates published in Django Admin will appear here automatically.',
            'download_url': '',
            'apk_download_url': '',
            'ios_install_url': '',
            'ota_channel': 'production',
            'released_at': '',
        }, request=request)

    latest_tuple = AppRelease.parse_version(release.version)
    current_tuple = AppRelease.parse_version(current_version)
    update_available = latest_tuple > current_tuple or (
        latest_tuple == current_tuple and current_build > 0 and release.build_number > current_build
    )
    download_url = (
        release.ios_install_url
        if platform_param == AppRelease.PLATFORM_IOS and release.ios_install_url
        else release.apk_download_url or release.ios_install_url
    )

    return _json_ok({
        'current_version': current_version,
        'latest_version': release.version,
        'build_number': release.build_number,
        'update_available': update_available,
        'is_mandatory': bool(release.is_mandatory and update_available),
        'release_notes': release.release_notes or f'DesiKart v{release.version} is ready to install.',
        'download_url': download_url,
        'apk_download_url': release.apk_download_url,
        'ios_install_url': release.ios_install_url,
        'ota_channel': release.ota_channel,
        'released_at': timezone.localtime(release.created_at).strftime('%d %b %Y'),
    }, request=request)
