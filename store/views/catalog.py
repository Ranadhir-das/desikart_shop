from decimal import Decimal, InvalidOperation
import logging

from django.conf import settings
from django.contrib import messages
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Case, Count, IntegerField, Q, Value, When
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.http import require_GET

from store.forms import ContactInquiryForm, ReviewForm
from store.models import Category, Order, Product, Review, WishlistItem
from store.services.rate_limit import (
    check_rate_limit,
    get_client_ip,
    record_rate_limit_hit,
)
from store.services.recommendations import (
    get_budget_based_recommendations,
    get_collaborative_recommendations,
    get_complementary_pairings,
    get_content_based_recommendations,
    get_frequently_bought_together,
    get_hybrid_recommendations,
    get_recently_viewed_products,
    get_session_recent_product_ids,
    get_user_budget_profile,
    record_product_view,
)

logger = logging.getLogger(__name__)

SORT_OPTIONS = {
    'newest': ('-created_at',),
    'price_asc': ('_sort_price', '-created_at'),
    'price_desc': ('-_sort_price', '-created_at'),
    'rating': ('-_avg_rating', '-_review_count', '-created_at'),
}


def _parse_decimal(raw):
    if not raw:
        return None
    try:
        val = Decimal(raw)
        return val if val >= 0 else None
    except (InvalidOperation, ValueError):
        return None


def home(request):
    category_param = (request.GET.get('category') or '').strip()
    search_query = (
        request.GET.get('search_query') or request.GET.get('search') or ''
    ).strip()
    sort_by = (request.GET.get('sort') or 'newest').strip()
    in_stock_only = request.GET.get('in_stock') == '1'
    min_price_raw = (request.GET.get('min_price') or '').strip()
    max_price_raw = (request.GET.get('max_price') or '').strip()
    min_price = _parse_decimal(min_price_raw)
    max_price = _parse_decimal(max_price_raw)

    if sort_by not in SORT_OPTIONS:
        sort_by = 'newest'

    products_qs = (
        Product.objects.available()
        .select_related('category')
        .prefetch_related('gallery_images', 'variants')
        .with_rating_stats()
        .annotate(_sort_price=Coalesce('discount_price', 'price'))
    )

    if category_param:
        products_qs = products_qs.filter(
            Q(category__slug__iexact=category_param) | Q(category__name__iexact=category_param)
        )

    if search_query:
        products_qs = products_qs.filter(
            Q(name__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(category__name__icontains=search_query)
        )

    if in_stock_only:
        products_qs = products_qs.filter(stock__gt=0)

    if min_price is not None:
        products_qs = products_qs.filter(_sort_price__gte=min_price)

    if max_price is not None:
        products_qs = products_qs.filter(_sort_price__lte=max_price)

    products_qs = products_qs.order_by(*SORT_OPTIONS[sort_by])

    paginator = Paginator(products_qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    is_filtered = bool(
        category_param
        or search_query
        or in_stock_only
        or min_price is not None
        or max_price is not None
        or sort_by != 'newest'
    )
    collaborative_recommendations = []
    budget_recommendations = []
    personalized_recommendations = []
    recently_viewed_products = []
    budget_profile = None
    active_budget_max = _parse_decimal((request.GET.get('budget_max') or '').strip())
    active_budget_min = _parse_decimal((request.GET.get('budget_min') or '').strip())
    active_budget_cat = (request.GET.get('budget_cat') or '').strip()

    if not category_param and not search_query:
        recent_ids = get_session_recent_product_ids(request)
        shown_ids = set()

        # 1. Top personalized shelf gets the true Multi-Signal Hybrid picks first
        personalized_recommendations = get_hybrid_recommendations(
            request.user,
            num_recommendations=4,
            recent_product_ids=recent_ids,
        )
        shown_ids.update(p.id for p in personalized_recommendations)

        # 2. Collaborative shelf for shoppers with behavioral history
        if request.user.is_authenticated:
            collaborative_recommendations = get_collaborative_recommendations(
                request.user,
                num_recommendations=4,
                exclude_products=shown_ids,
            )
            shown_ids.update(p.id for p in collaborative_recommendations)

        # 3. Interactive Smart Budget Picks (works for returning buyers, active browsers, AND guests)
        budget_profile = get_user_budget_profile(
            user=request.user,
            recent_product_ids=recent_ids,
        )
        explicit_budget_filter = bool(
            active_budget_max is not None
            or active_budget_min is not None
            or active_budget_cat
        )
        budget_recommendations = get_budget_based_recommendations(
            request.user,
            num_recommendations=4,
            exclude_products=None if explicit_budget_filter else shown_ids,
            max_budget=active_budget_max,
            min_budget=active_budget_min,
            category_slug=active_budget_cat or None,
            recent_product_ids=recent_ids,
            allow_cold_start=True,
        )

        # 4. Recently Viewed shelf (when shopper has explored 2+ products)
        recently_viewed_products = get_recently_viewed_products(
            request,
            num_recommendations=6,
        )

    # Pick category-matched showcase items for the hero carousel & promo banners
    available_recent = list(
        Product.objects.available()
        .select_related('category')
        .order_by('-created_at')
    )
    by_cat_slug = {}
    for p in available_recent:
        if p.category_id and p.category.slug not in by_cat_slug:
            by_cat_slug[p.category.slug] = p

    promo_electronics = by_cat_slug.get('electronics') or (available_recent[0] if available_recent else None)
    promo_home = by_cat_slug.get('home-kitchen') or (available_recent[1] if len(available_recent) > 1 else promo_electronics)
    promo_footwear = by_cat_slug.get('footwear') or (available_recent[2] if len(available_recent) > 2 else promo_electronics)
    showcase_products = [p for p in (promo_electronics, promo_home, promo_footwear) if p is not None]
    featured_product = (
        promo_electronics
        or (personalized_recommendations[0] if personalized_recommendations else None)
    )

    has_orders = (
        request.user.is_authenticated and Order.objects.filter(user=request.user).exists()
    )

    context = {
        'products': page_obj.object_list,
        'page_obj': page_obj,
        'total_products_count': paginator.count,
        'search_query': search_query,
        'selected_category': category_param,
        'sort_by': sort_by,
        'in_stock_only': in_stock_only,
        'min_price': min_price_raw,
        'max_price': max_price_raw,
        'is_filtered': is_filtered,
        'collaborative_recommendations': collaborative_recommendations,
        'budget_recommendations': budget_recommendations,
        'budget_profile': budget_profile,
        'active_budget_max': str(int(active_budget_max)) if active_budget_max is not None else '',
        'active_budget_min': str(int(active_budget_min)) if active_budget_min is not None else '',
        'active_budget_cat': active_budget_cat,
        'personalized_recommendations': personalized_recommendations,
        'recently_viewed_products': recently_viewed_products,
        'featured_product': featured_product,
        'showcase_products': showcase_products,
        'promo_electronics': promo_electronics,
        'promo_home': promo_home,
        'promo_footwear': promo_footwear,
        'has_orders': has_orders,
    }
    return render(request, 'store/home.html', context)


def product_detail_view(request, product_id):
    product = get_object_or_404(
        Product.objects.select_related('category')
        .prefetch_related('gallery_images', 'variants')
        .with_rating_stats(),
        id=product_id,
    )
    record_product_view(request, product)
    reviews = product.reviews.select_related('user').order_by('-created_at')
    frequently_bought_products = get_frequently_bought_together(
        product, num_recommendations=4
    )
    pair_with_products = (
        []
        if frequently_bought_products
        else get_complementary_pairings(product, num_recommendations=4)
    )
    similar_products = get_content_based_recommendations(
        product,
        num_recommendations=4,
        exclude_products=list(frequently_bought_products) + list(pair_with_products),
    )

    # 5-star to 1-star histogram breakdown (Flipkart style)
    star_counts_raw = dict(
        product.reviews.values('stars').annotate(c=Count('id')).values_list('stars', 'c')
    )
    total_rev = sum(star_counts_raw.values())
    rating_breakdown = []
    for star in (5, 4, 3, 2, 1):
        count = star_counts_raw.get(star, 0)
        pct = int(round((count / total_rev) * 100)) if total_rev else 0
        rating_breakdown.append({'star': star, 'count': count, 'pct': pct})

    can_review = False
    user_review = None
    review_form = None
    if request.user.is_authenticated:
        can_review = Order.objects.filter(
            user=request.user,
            status=Order.STATUS_DELIVERED,
            items__product=product,
        ).exists()
        if can_review:
            user_review = Review.objects.filter(product=product, user=request.user).first()
            if user_review:
                review_form = ReviewForm(
                    initial={
                        'stars': user_review.stars,
                        'review_text': user_review.review_text or '',
                    }
                )
            else:
                review_form = ReviewForm()

    active_variants = sorted(
        [v for v in product.variants.all() if v.is_active],
        key=lambda v: v.id,
    )
    default_variant = next(
        (v for v in active_variants if v.stock > 0),
        active_variants[0] if active_variants else None,
    )
    variants_json = [
        {
            'id': v.id,
            'size': v.size,
            'color': v.color,
            'label': v.label,
            'sku': v.sku,
            'price': f'{v.effective_price:.2f}',
            'stock': v.stock,
            'in_stock': v.is_in_stock,
        }
        for v in active_variants
    ]

    context = {
        'product': product,
        'gallery_images': product.all_images,
        'active_variants': active_variants,
        'default_variant': default_variant,
        'variants_json': variants_json,
        'reviews': reviews,
        'rating_breakdown': rating_breakdown,
        'can_review': can_review,
        'user_review': user_review,
        'review_form': review_form,
        'frequently_bought_products': frequently_bought_products,
        'pair_with_products': pair_with_products,
        'similar_products': similar_products,
    }
    return render(request, 'store/product_detail.html', context)


@require_GET
def budget_recommendations_api(request):
    """
    Live interactive Smart Budget Recommender API for instant zero-reload switching
    between Auto-Detected Personal Budget and custom budget caps / categories.
    """
    max_budget = _parse_decimal((request.GET.get('max_budget') or '').strip())
    min_budget = _parse_decimal((request.GET.get('min_budget') or '').strip())
    category_slug = (request.GET.get('category') or '').strip()
    try:
        limit = min(max(int(request.GET.get('limit') or 4), 1), 8)
    except (TypeError, ValueError):
        limit = 4

    recent_ids = get_session_recent_product_ids(request)
    profile = get_user_budget_profile(user=request.user, recent_product_ids=recent_ids)
    items = get_budget_based_recommendations(
        user=request.user,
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
        summary = f'Premium top-rated picks above ₹{int(min_budget):,}'
    else:
        summary = profile['summary_label']

    if category_slug:
        cat_obj = Category.objects.filter(slug__iexact=category_slug).first()
        if cat_obj:
            summary = f'{summary} in {cat_obj.name}'

    wishlist_ids = set()
    if request.user.is_authenticated:
        wishlist_ids = set(
            WishlistItem.objects.filter(user=request.user).values_list('product_id', flat=True)
        )

    rendered_html = render_to_string(
        'store/partials/_budget_cards.html',
        {'items': items, 'wishlist_product_ids': wishlist_ids},
        request=request,
    )

    return JsonResponse({
        'status': 'ok',
        'count': len(items),
        'summary_label': summary,
        'has_personal_budget': profile['has_personal_budget'],
        'detected_budget': profile['overall_budget'],
        'rendered_html': rendered_html,
        'items': [
            {
                'id': p.id,
                'name': p.name,
                'category': p.category.name if p.category_id else '',
                'price': str(p.effective_price),
                'mrp': str(p.price),
                'discount_pct': p.discount_percentage,
                'rating': p.average_rating,
                'reason': getattr(p, 'rec_reason', ''),
                'url': reverse('product_detail', kwargs={'product_id': p.id}),
            }
            for p in items
        ],
    })


def autocomplete_suggestions(request):
    """Live product search autocomplete endpoint for the Flipkart-style search bar."""
    term = (request.GET.get('term') or request.GET.get('q') or '').strip()
    simple_format = request.GET.get('format') == 'simple'

    if len(term) < 2:
        return JsonResponse([] if simple_format else {'results': []}, safe=not simple_format)

    matches = list(
        Product.objects.available()
        .select_related('category')
        .filter(Q(name__icontains=term) | Q(category__name__icontains=term))
        .annotate(
            _starts=Case(
                When(name__istartswith=term, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by('_starts', 'name')[:8]
    )

    if simple_format:
        return JsonResponse([p.name for p in matches], safe=False)

    results = [
        {
            'id': p.id,
            'name': p.name,
            'category': p.category.name if p.category_id else '',
            'price': str(p.effective_price),
            'mrp': str(p.price),
            'discount_pct': p.discount_percentage,
            'url': reverse('product_detail', kwargs={'product_id': p.id}),
            'image_url': p.image.url if p.image else '',
        }
        for p in matches
    ]
    return JsonResponse({'results': results})


def about_us(request):
    context = {
        'catalog_count': Product.objects.available().count(),
        'category_count': Category.objects.count(),
        'support_email': getattr(settings, 'SUPPORT_EMAIL', 'support@desikart.com'),
        'support_phone': getattr(settings, 'SUPPORT_PHONE', '+91 89271 21713'),
    }
    return render(request, 'store/about_us.html', context)


def contact_us(request):
    support_email = getattr(settings, 'SUPPORT_EMAIL', 'support@desikart.com')
    support_phone = getattr(settings, 'SUPPORT_PHONE', '+91 89271 21713')

    if request.method == 'POST':
        client_ip = get_client_ip(request)
        allowed, retry_after = check_rate_limit(
            'contact_us', client_ip, limit=5, window_seconds=900
        )
        if not allowed:
            messages.warning(
                request,
                f'You have sent several inquiries recently. Please wait {retry_after} seconds before sending another.',
            )
            form = ContactInquiryForm(request.POST)
            return render(
                request,
                'store/contact_us.html',
                {
                    'form': form,
                    'support_email': support_email,
                    'support_phone': support_phone,
                },
                status=429,
            )

        form = ContactInquiryForm(request.POST)
        if form.is_valid():
            record_rate_limit_hit('contact_us', client_ip, window_seconds=900)
            data = form.cleaned_data
            try:
                send_mail(
                    subject=f'[DesiKart Contact] {data["subject"]}',
                    message=(
                        f'From: {data["name"]} <{data["email"]}>\n\n'
                        f'{data["message"]}'
                    ),
                    from_email=None,
                    recipient_list=[support_email],
                    fail_silently=False,
                )
            except Exception:
                logger.exception('Failed to send contact inquiry email.')
            messages.success(
                request,
                'Thank you for reaching out! Our DesiKart support team has received your message.',
            )
            return redirect('contact_us')
    else:
        initial = {}
        if request.user.is_authenticated:
            full_name = request.user.get_full_name().strip()
            if full_name:
                initial['name'] = full_name
            if request.user.email:
                initial['email'] = request.user.email
        form = ContactInquiryForm(initial=initial)

    return render(
        request,
        'store/contact_us.html',
        {
            'form': form,
            'support_email': support_email,
            'support_phone': support_phone,
        },
    )
