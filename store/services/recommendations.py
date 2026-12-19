from collections import Counter, defaultdict
from decimal import Decimal
import math
import re

from django.core.cache import cache
from django.db.models import F
from django.utils import timezone

from store.models import (
    CartItem,
    Category,
    Order,
    OrderItem,
    Product,
    ProductInteraction,
    Review,
    WishlistItem,
)

CACHE_VERSION_KEY = 'store:recommendations:version'
USER_CACHE_VERSION_PREFIX = 'store:recommendations:uversion:'
CACHE_TIMEOUT_SECONDS = 300
RECENTLY_VIEWED_SESSION_KEY = 'recently_viewed_products'
MAX_RECENTLY_VIEWED = 12

STOP_WORDS = frozenset({
    'a', 'about', 'above', 'after', 'again', 'against', 'all', 'am', 'an', 'and',
    'any', 'are', 'as', 'at', 'be', 'because', 'been', 'before', 'being', 'below',
    'between', 'both', 'but', 'by', 'can', 'did', 'do', 'does', 'doing', 'down',
    'during', 'each', 'few', 'for', 'from', 'further', 'had', 'has', 'have',
    'having', 'he', 'her', 'here', 'hers', 'herself', 'him', 'himself', 'his',
    'how', 'if', 'in', 'into', 'is', 'it', 'its', 'itself', 'just', 'me', 'more',
    'most', 'my', 'myself', 'no', 'nor', 'not', 'now', 'of', 'off', 'on', 'once',
    'only', 'or', 'other', 'our', 'ours', 'ourselves', 'out', 'over', 'own',
    'same', 'she', 'should', 'so', 'some', 'such', 'than', 'that', 'the', 'their',
    'theirs', 'them', 'themselves', 'then', 'there', 'these', 'they', 'this',
    'those', 'through', 'to', 'too', 'under', 'until', 'up', 'very', 'was', 'we',
    'were', 'what', 'when', 'where', 'which', 'while', 'who', 'whom', 'why',
    'will', 'with', 'you', 'your', 'yours', 'yourself', 'yourselves',
})

# Cross-department complementary pairing graph for smart cart & PDP suggestions
COMPLEMENTARY_CATEGORY_SLUGS = {
    'clothes': ('footwear', 'accessories', 'personal-care'),
    'footwear': ('clothes', 'accessories', 'personal-care'),
    'electronics': ('accessories', 'home-kitchen', 'clothes'),
    'accessories': ('clothes', 'footwear', 'electronics'),
    'home-kitchen': ('electronics', 'personal-care', 'accessories'),
    'personal-care': ('accessories', 'home-kitchen', 'clothes'),
}

# Explicit star-rating affinity map (mean-centered so 1-star & 2-star reviews penalize!)
STAR_AFFINITY_MAP = {
    5: 2.0,
    4: 1.25,
    3: 0.25,
    2: -1.0,
    1: -2.0,
}

_TOKEN_RE = re.compile(r'[a-z0-9]{2,}')


def _get_cache_version():
    version = cache.get(CACHE_VERSION_KEY)
    if version is None:
        version = 1
        cache.set(CACHE_VERSION_KEY, version, None)
    return version


def _get_user_cache_version(user_id):
    if not user_id:
        return 1
    key = f'{USER_CACHE_VERSION_PREFIX}{user_id}'
    version = cache.get(key)
    if version is None:
        version = 1
        cache.set(key, version, CACHE_TIMEOUT_SECONDS * 4)
    return version


def invalidate_recommendation_cache():
    try:
        cache.incr(CACHE_VERSION_KEY)
    except ValueError:
        cache.set(CACHE_VERSION_KEY, 2, None)


def invalidate_user_recommendation_cache(user_id):
    if not user_id:
        return
    key = f'{USER_CACHE_VERSION_PREFIX}{user_id}'
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 2, CACHE_TIMEOUT_SECONDS * 4)


def _normalize_excluded_ids(exclude_products):
    if not exclude_products:
        return set()
    excluded = set()
    for item in exclude_products:
        if item is None:
            continue
        if isinstance(item, int):
            excluded.add(item)
        elif hasattr(item, 'id') and item.id is not None:
            excluded.add(item.id)
    return excluded


def _stem_token(tok):
    """Lightweight plural/suffix normalizer so 'shirts'=='shirt', 'sneakers'=='sneaker'."""
    if len(tok) <= 3 or tok.isdigit():
        return tok
    if tok.endswith('ies') and len(tok) > 4:
        return tok[:-3] + 'y'
    if tok.endswith('ing') and len(tok) > 5:
        return tok[:-3]
    if tok.endswith('ed') and len(tok) > 4:
        return tok[:-2]
    if tok.endswith('es') and len(tok) > 4 and tok[-3] in ('s', 'x', 'z', 'h'):
        return tok[:-2]
    if tok.endswith('s') and not tok.endswith('ss') and len(tok) > 3:
        return tok[:-1]
    return tok


def _tokenize(text):
    return [
        _stem_token(tok)
        for tok in _TOKEN_RE.findall((text or '').lower())
        if tok not in STOP_WORDS
    ]


def _extract_weighted_features(name, category_name, description):
    """Multi-field weighted unigrams + bigrams (title 3x, category 2.5x, description 1x)."""
    weights = defaultdict(float)
    fields = (
        (name, 3.0, 2.4),
        (category_name, 2.5, 2.0),
        (description, 1.0, 0.7),
    )
    for raw_text, uni_w, bi_w in fields:
        tokens = _tokenize(raw_text)
        for tok in tokens:
            weights[tok] += uni_w
        for idx in range(len(tokens) - 1):
            a, b = tokens[idx], tokens[idx + 1]
            if a != b:
                weights[f'{a}_{b}'] += bi_w
    return weights


def _normalize_vector(weights):
    norm = math.sqrt(sum(v * v for v in weights.values()))
    if norm == 0.0:
        return {}
    return {k: v / norm for k, v in weights.items()}


def _sparse_cosine_similarity(vec_a, vec_b):
    if not vec_a or not vec_b:
        return 0.0
    if len(vec_a) > len(vec_b):
        vec_a, vec_b = vec_b, vec_a
    return sum(val * vec_b[k] for k, val in vec_a.items() if k in vec_b)


def _bayesian_rating_score(avg_rating, review_count, global_mean=4.2, prior_weight=3.0):
    """Bayesian-smoothed rating in [0.0, 1.0] so 1-review items don't outrank proven bestsellers."""
    if review_count <= 0 or avg_rating <= 0:
        return (global_mean * 0.92) / 5.0
    smoothed = ((avg_rating * review_count) + (global_mean * prior_weight)) / (
        review_count + prior_weight
    )
    return max(0.0, min(1.0, smoothed / 5.0))


def _recency_decay(dt, half_life_days=60.0):
    """Smooth exponential recency multiplier in [0.35, 1.0]."""
    if not dt:
        return 0.75
    now = timezone.now()
    try:
        age_days = max(0.0, (now - dt).total_seconds() / 86400.0)
    except TypeError:
        return 0.75
    return 0.35 + 0.65 * math.exp(-age_days / half_life_days)


def _weighted_median(weighted_pairs):
    """Compute weighted median of [(value, weight), ...] resilient to price outliers."""
    cleaned = [(float(v), float(w)) for v, w in weighted_pairs if v is not None and v > 0 and w > 0]
    if not cleaned:
        return None
    cleaned.sort(key=lambda pair: pair[0])
    total_w = sum(w for _, w in cleaned)
    midpoint = total_w / 2.0
    cumulative = 0.0
    for val, w in cleaned:
        cumulative += w
        if cumulative >= midpoint:
            return val
    return cleaned[-1][0]


def _asymmetric_budget_similarity(price, target_budget, strict_max=None):
    """
    Shopper-friendly asymmetric budget fit in [0.0, 1.0]:
    - At or slightly below target budget (70%–105%) scores peak (0.90–1.00).
    - Great-value cheaper picks (35%–70%) still score strong (0.68–0.90).
    - Over-budget prices drop off sharply so ₹25,000 items never invade a ₹1,000 shelf.
    """
    if price <= 0 or target_budget <= 0:
        return 0.5
    if strict_max is not None and price > strict_max:
        return 0.0
    ratio = price / target_budget
    if 0.75 <= ratio <= 1.08:
        # Peak sweet spot right around target budget
        return 1.0 - 0.12 * abs(1.0 - ratio) / 0.25
    if ratio < 0.75:
        # Cheaper than budget is helpful, gently decays only for ultra-tiny accessories
        return max(0.35, 0.90 - 0.55 * (0.75 - ratio))
    # Above budget (> 1.08x): steep exponential penalty
    excess = ratio - 1.08
    return max(0.0, 0.88 * math.exp(-2.6 * excess))


def _format_inr(amount):
    rounded = int(round(float(amount)))
    return f'₹{rounded:,}'


def _attach_reasons(products, reasons_map=None, default_reason=''):
    reasons_map = reasons_map or {}
    for product in products:
        product.rec_reason = reasons_map.get(product.id) or default_reason
    return products


def _fetch_products_in_order(product_ids, in_stock_only=True, reasons_map=None, default_reason=''):
    if not product_ids:
        return []
    qs = Product.objects.in_stock() if in_stock_only else Product.objects.available()
    products_by_id = {
        p.id: p
        for p in qs.select_related('category')
        .prefetch_related('gallery_images', 'variants')
        .with_rating_stats()
        .filter(id__in=product_ids)
    }
    ordered = [products_by_id[pid] for pid in product_ids if pid in products_by_id]
    return _attach_reasons(ordered, reasons_map=reasons_map, default_reason=default_reason)


def _get_catalog_snapshot():
    """
    Cached in-stock catalog metadata + multi-field TF-IDF vectors built ONCE per cache version.
    Dramatically cuts repeated DB & TF-IDF overhead across all 5 recommenders.
    """
    version = _get_cache_version()
    cache_key = f'store:rec:catalog_snapshot:v{version}'
    snapshot = cache.get(cache_key)
    if snapshot is not None:
        return snapshot

    products = list(
        Product.objects.in_stock()
        .select_related('category')
        .with_rating_stats()
    )
    meta = {}
    raw_features = {}
    doc_freq = Counter()
    all_ratings = []

    for product in products:
        cat_name = product.category.name if product.category_id else ''
        cat_slug = product.category.slug if product.category_id else ''
        eff_price = float(product.effective_price)
        avg_rating = float(product.average_rating)
        review_count = int(product.total_reviews)
        if review_count > 0 and avg_rating > 0:
            all_ratings.append(avg_rating)

        meta[product.id] = {
            'id': product.id,
            'name': product.name,
            'category_id': product.category_id,
            'category_name': cat_name,
            'category_slug': cat_slug,
            'price': eff_price,
            'mrp': float(product.price),
            'discount_pct': int(product.discount_percentage),
            'avg_rating': avg_rating,
            'review_count': review_count,
            'stock': int(product.stock),
            'created_ts': product.created_at.timestamp() if product.created_at else 0.0,
        }
        feats = _extract_weighted_features(product.name, cat_name, product.description)
        raw_features[product.id] = feats
        for term in feats:
            doc_freq[term] += 1

    global_mean = (sum(all_ratings) / len(all_ratings)) if all_ratings else 4.2
    num_docs = len(products)
    idf = {
        term: math.log((1.0 + num_docs) / (1.0 + freq)) + 1.0
        for term, freq in doc_freq.items()
    }
    vectors = {
        pid: _normalize_vector({term: tf * idf[term] for term, tf in feats.items()})
        for pid, feats in raw_features.items()
    }

    # Precompute Bayesian quality & trending score per in-stock product
    max_reviews = max((m['review_count'] for m in meta.values()), default=1) or 1
    for pid, m in meta.items():
        bayes = _bayesian_rating_score(m['avg_rating'], m['review_count'], global_mean=global_mean)
        pop = math.log1p(m['review_count']) / math.log1p(max_reviews)
        deal_bonus = min(m['discount_pct'] / 60.0, 1.0)
        m['bayesian_score'] = bayes
        m['popularity_score'] = pop
        m['deal_score'] = deal_bonus
        m['quality_score'] = 0.55 * bayes + 0.25 * pop + 0.20 * deal_bonus

    popular_ids = [
        pid
        for pid, _ in sorted(
            meta.items(),
            key=lambda kv: (
                -kv[1]['quality_score'],
                -kv[1]['review_count'],
                -kv[1]['created_ts'],
                kv[0],
            ),
        )
    ]

    snapshot = {
        'meta': meta,
        'vectors': vectors,
        'popular_ids': popular_ids,
        'global_mean': global_mean,
    }
    cache.set(cache_key, snapshot, CACHE_TIMEOUT_SECONDS)
    return snapshot


def _get_popular_product_ids():
    return _get_catalog_snapshot()['popular_ids']


def _apply_category_diversity(scored_pairs, meta, limit, max_per_category=2):
    """
    Soft diversity re-ranker (MMR-style): preserves top scores while avoiding a
    monotonous 4-item shelf from a single category when multi-category candidates exist.
    """
    if not scored_pairs or limit <= 0:
        return []
    distinct_cats = {
        meta[pid]['category_id']
        for pid, _ in scored_pairs
        if pid in meta and meta[pid]['category_id'] is not None
    }
    if len(distinct_cats) <= 1:
        return [pid for pid, _ in scored_pairs[:limit]]

    pool = list(scored_pairs)
    chosen = []
    cat_counts = Counter()

    while pool and len(chosen) < limit:
        best_idx = 0
        best_adj = -1e9
        for idx, (pid, raw_score) in enumerate(pool):
            cat_id = meta.get(pid, {}).get('category_id')
            seen_in_cat = cat_counts[cat_id]
            penalty = 1.0 if seen_in_cat == 0 else (0.86 if seen_in_cat < max_per_category else 0.55)
            adj = raw_score * penalty
            if adj > best_adj:
                best_adj = adj
                best_idx = idx
        picked_pid, _ = pool.pop(best_idx)
        chosen.append(picked_pid)
        cat_counts[meta.get(picked_pid, {}).get('category_id')] += 1

    return chosen


def record_product_view(request, product):
    """
    Record a product view in session (works for guests & logged-in users) and
    persist to ProductInteraction for authenticated shoppers.
    """
    if product is None or not getattr(product, 'id', None):
        return

    if request is not None and hasattr(request, 'session'):
        recent = list(request.session.get(RECENTLY_VIEWED_SESSION_KEY, []))
        pid = int(product.id)
        recent = [x for x in recent if isinstance(x, int) and x != pid]
        recent.insert(0, pid)
        request.session[RECENTLY_VIEWED_SESSION_KEY] = recent[:MAX_RECENTLY_VIEWED]
        request.session.modified = True

    user = getattr(request, 'user', None) if request is not None else None
    if user and user.is_authenticated:
        updated = ProductInteraction.objects.filter(user=user, product=product).update(
            view_count=F('view_count') + 1,
            last_viewed_at=timezone.now(),
        )
        if not updated:
            ProductInteraction.objects.get_or_create(
                user=user,
                product=product,
                defaults={'view_count': 1},
            )
        invalidate_user_recommendation_cache(user.id)


def get_session_recent_product_ids(request):
    if request is None or not hasattr(request, 'session'):
        return []
    raw = request.session.get(RECENTLY_VIEWED_SESSION_KEY, [])
    return [int(x) for x in raw if isinstance(x, int)]


def get_recently_viewed_products(request, num_recommendations=6, exclude_products=None):
    """Return recently viewed in-stock products (merging session history + DB history)."""
    if num_recommendations <= 0:
        return []
    excluded_ids = _normalize_excluded_ids(exclude_products)
    ordered_ids = []
    seen = set(excluded_ids)

    for pid in get_session_recent_product_ids(request):
        if pid not in seen:
            ordered_ids.append(pid)
            seen.add(pid)

    user = getattr(request, 'user', None) if request is not None else None
    if user and user.is_authenticated and len(ordered_ids) < num_recommendations:
        db_ids = (
            ProductInteraction.objects.filter(user=user)
            .order_by('-last_viewed_at')
            .values_list('product_id', flat=True)[: MAX_RECENTLY_VIEWED]
        )
        for pid in db_ids:
            if pid not in seen:
                ordered_ids.append(pid)
                seen.add(pid)

    return _fetch_products_in_order(
        ordered_ids[:num_recommendations],
        in_stock_only=True,
        default_reason='Recently viewed',
    )


def get_content_based_recommendations(target_product, num_recommendations=4, exclude_products=None):
    """
    Enhanced Multi-Field TF-IDF + Bigram + Price-Tier + Category-Coherence recommender.
    Uses a globally cached corpus index for sub-millisecond lookups.
    """
    if target_product is None or num_recommendations <= 0:
        return []

    excluded_ids = _normalize_excluded_ids(exclude_products)
    excluded_ids.add(target_product.id)

    snapshot = _get_catalog_snapshot()
    meta = snapshot['meta']
    vectors = snapshot['vectors']

    if len(meta) <= 1:
        return []

    # Support target_product even if it just went out of stock (e.g. viewing an OOS product page!)
    if target_product.id in vectors:
        target_vec = vectors[target_product.id]
        target_meta = meta[target_product.id]
    else:
        cat_name = target_product.category.name if target_product.category_id else ''
        feats = _extract_weighted_features(target_product.name, cat_name, target_product.description)
        target_vec = _normalize_vector(feats)
        target_meta = {
            'category_id': target_product.category_id,
            'category_name': cat_name,
            'price': float(target_product.effective_price),
        }

    version = _get_cache_version()
    cache_key = f'store:rec:content:ranked:v{version}:p{target_product.id}'
    cached_ranked = cache.get(cache_key)

    if cached_ranked is None:
        target_price = max(target_meta['price'], 1.0)
        target_cat_id = target_meta['category_id']
        scored = []
        for pid, vec in vectors.items():
            if pid == target_product.id:
                continue
            cand = meta[pid]
            tfidf_sim = _sparse_cosine_similarity(target_vec, vec)
            same_cat = 1.0 if (target_cat_id and cand['category_id'] == target_cat_id) else 0.0
            # Log-scale price proximity so ₹900 matches ₹1,100 much closer than ₹9,000
            price_gap = abs(math.log((cand['price'] + 1.0) / (target_price + 1.0)))
            price_sim = math.exp(-1.1 * price_gap)
            quality = cand['bayesian_score']

            score = (
                0.62 * tfidf_sim
                + 0.18 * same_cat
                + 0.12 * price_sim
                + 0.08 * quality
            )
            if same_cat and tfidf_sim >= 0.18:
                reason = f'Similar in {cand["category_name"]}'
            elif same_cat:
                reason = f'More in {cand["category_name"]}'
            else:
                reason = 'Similar style & attributes'
            scored.append((pid, score, reason))

        scored.sort(key=lambda item: (-item[1], item[0]))
        cached_ranked = [(pid, reason) for pid, _, reason in scored]
        cache.set(cache_key, cached_ranked, CACHE_TIMEOUT_SECONDS)

    selected_pairs = [(pid, reason) for pid, reason in cached_ranked if pid not in excluded_ids][
        :num_recommendations
    ]
    selected_ids = [pid for pid, _ in selected_pairs]
    reasons_map = {pid: reason for pid, reason in selected_pairs}
    return _fetch_products_in_order(selected_ids, in_stock_only=True, reasons_map=reasons_map)


def _build_interaction_matrix(available_ids):
    """
    Build signed, recency-weighted user-product affinity matrix across all 5 behavioral signals:
    Reviews (5★=+2.0 .. 1★=-2.0) > Purchases (+1.35 * decay) > Cart (+1.15) > Wishlist (+0.95) > Views (+0.45..0.90).
    Cached globally per catalog/interaction version.
    """
    version = _get_cache_version()
    cache_key = f'store:rec:cf_matrix:v{version}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    profiles = defaultdict(dict)
    disliked_by_user = defaultdict(set)
    owned_or_active = defaultdict(set)

    # 1. Persistent product views (soft positive signal)
    view_rows = ProductInteraction.objects.filter(product_id__in=available_ids).values_list(
        'user_id', 'product_id', 'view_count', 'last_viewed_at'
    )
    for uid, pid, view_count, last_viewed in view_rows:
        view_weight = 0.45 * min(math.log2(max(view_count, 1) + 1.0), 2.0) * _recency_decay(last_viewed, 30.0)
        profiles[uid][pid] = max(profiles[uid].get(pid, 0.0), view_weight)

    # 2. Wishlist saves (strong stated interest)
    wishlist_rows = WishlistItem.objects.filter(product_id__in=available_ids).values_list(
        'user_id', 'product_id', 'created_at'
    )
    for uid, pid, created_at in wishlist_rows:
        w = 0.95 * _recency_decay(created_at, 90.0)
        profiles[uid][pid] = max(profiles[uid].get(pid, 0.0), w)

    # 3. Active Shopping Cart items (strongest real-time intent)
    cart_rows = CartItem.objects.filter(product_id__in=available_ids).values_list(
        'cart__user_id', 'product_id'
    )
    for uid, pid in cart_rows:
        profiles[uid][pid] = max(profiles[uid].get(pid, 0.0), 1.15)
        owned_or_active[uid].add(pid)

    # 4. Non-cancelled historical purchases (with recency decay)
    order_rows = (
        OrderItem.objects.exclude(order__status=Order.STATUS_CANCELLED)
        .filter(product_id__in=available_ids)
        .values_list('order__user_id', 'product_id', 'order__created_at')
    )
    for uid, pid, ordered_at in order_rows:
        w = 1.35 * _recency_decay(ordered_at, 120.0)
        profiles[uid][pid] = max(profiles[uid].get(pid, 0.0), w)
        owned_or_active[uid].add(pid)

    # 5. Explicit verified Reviews override implicit signals (signed: 1★/2★ are NEGATIVE!)
    review_rows = Review.objects.filter(product_id__in=available_ids).values_list(
        'user_id', 'product_id', 'stars'
    )
    for uid, pid, stars in review_rows:
        affinity = STAR_AFFINITY_MAP.get(int(stars), 0.25)
        profiles[uid][pid] = affinity
        owned_or_active[uid].add(pid)
        if affinity < 0:
            disliked_by_user[uid].add(pid)

    payload = {
        'profiles': dict(profiles),
        'owned_or_active': {uid: set(pids) for uid, pids in owned_or_active.items()},
        'disliked_by_user': {uid: set(pids) for uid, pids in disliked_by_user.items()},
    }
    cache.set(cache_key, payload, CACHE_TIMEOUT_SECONDS)
    return payload


def _score_collaborative_candidates(user, snapshot):
    """
    Internal CF scorer returning:
    {'scores': {pid: float}, 'reasons': {pid: str}, 'seen_ids': set[int], 'has_history': bool}
    """
    meta = snapshot['meta']
    available_ids = set(meta.keys())
    if not user or not user.is_authenticated or not available_ids:
        return {'scores': {}, 'reasons': {}, 'seen_ids': set(), 'has_history': False}

    version = _get_cache_version()
    u_ver = _get_user_cache_version(user.id)
    cache_key = f'store:rec:cf_scores:v{version}:u{user.id}:uv{u_ver}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    matrix = _build_interaction_matrix(available_ids)
    user_profiles = matrix['profiles']
    target_raw = user_profiles.get(user.id)

    if not target_raw:
        result = {'scores': {}, 'reasons': {}, 'seen_ids': set(), 'has_history': False}
        cache.set(cache_key, result, CACHE_TIMEOUT_SECONDS)
        return result

    # Seen = already purchased, in cart, reviewed, or explicitly rated
    seen_ids = set(matrix['owned_or_active'].get(user.id, set())) | set(target_raw.keys())
    target_vec = _normalize_vector(target_raw)
    target_keys = set(target_raw.keys())

    # User-User neighbors with significance weighting (overlap shrinkage)
    neighbors = []
    for other_uid, other_raw in user_profiles.items():
        if other_uid == user.id:
            continue
        overlap = len(target_keys & set(other_raw.keys()))
        if overlap == 0:
            continue
        raw_sim = _sparse_cosine_similarity(target_vec, _normalize_vector(other_raw))
        if raw_sim > 0.08:
            shrinkage = overlap / (overlap + 1.5)
            neighbors.append((other_uid, raw_sim * shrinkage))

    neighbors.sort(key=lambda pair: -pair[1])
    top_neighbors = neighbors[:25]

    unseen_ids = available_ids - seen_ids
    raw_scores = {}
    reasons = {}

    if top_neighbors and unseen_ids:
        for pid in unseen_ids:
            weighted_sum = 0.0
            sim_sum = 0.0
            positive_voters = 0
            for neighbor_uid, eff_sim in top_neighbors:
                affinity = user_profiles[neighbor_uid].get(pid)
                if affinity is not None:
                    weighted_sum += affinity * eff_sim
                    sim_sum += eff_sim
                    if affinity > 0:
                        positive_voters += 1
            if sim_sum > 0.0:
                predicted = weighted_sum / sim_sum
                # Only recommend items with strictly POSITIVE predicted affinity!
                if predicted > 0.15 and positive_voters > 0:
                    # Normalize smoothly into (0, 1] + tiny Bayesian quality blend
                    norm_pred = min(predicted / 2.0, 1.0)
                    raw_scores[pid] = 0.85 * norm_pred + 0.15 * meta[pid]['bayesian_score']
                    reasons[pid] = (
                        'Loved by similar shoppers'
                        if predicted >= 1.2
                        else 'Popular with shoppers like you'
                    )

    # Item-Item content bridge if user has history (e.g., views/wishlist/orders) but few neighbors
    if len(raw_scores) < 8:
        vectors = snapshot['vectors']
        positive_seeds = sorted(
            [(pid, w) for pid, w in target_raw.items() if w > 0.25 and pid in vectors],
            key=lambda pair: -pair[1],
        )[:6]
        if positive_seeds:
            seed_weight_total = sum(w for _, w in positive_seeds)
            for pid in unseen_ids:
                if pid in raw_scores or pid not in vectors:
                    continue
                sim_acc = 0.0
                best_seed_cat = ''
                best_seed_sim = 0.0
                for seed_pid, sw in positive_seeds:
                    s = _sparse_cosine_similarity(vectors[seed_pid], vectors[pid])
                    if meta[seed_pid]['category_id'] == meta[pid]['category_id']:
                        s += 0.12
                    sim_acc += s * sw
                    if s > best_seed_sim:
                        best_seed_sim = s
                        best_seed_cat = meta[seed_pid]['category_name']
                avg_sim = sim_acc / seed_weight_total
                if avg_sim > 0.08:
                    raw_scores[pid] = 0.55 * min(avg_sim, 1.0) + 0.20 * meta[pid]['bayesian_score']
                    reasons[pid] = (
                        f'Matches your {best_seed_cat} interest'
                        if best_seed_cat
                        else 'Matches your shopping history'
                    )

    result = {
        'scores': raw_scores,
        'reasons': reasons,
        'seen_ids': seen_ids,
        'has_history': True,
    }
    cache.set(cache_key, result, CACHE_TIMEOUT_SECONDS)
    return result


def get_collaborative_recommendations(user, num_recommendations=4, exclude_products=None):
    """
    Multi-signal Collaborative Filtering over signed reviews, recency-decayed orders,
    active cart items, wishlist saves, and product views — with significance weighting
    and Bayesian-rated backfill.
    """
    if not user or not user.is_authenticated or num_recommendations <= 0:
        return []

    excluded_ids = _normalize_excluded_ids(exclude_products)
    snapshot = _get_catalog_snapshot()
    meta = snapshot['meta']
    cf = _score_collaborative_candidates(user, snapshot)

    if not cf['has_history']:
        return []

    eligible_scored = [
        (pid, score)
        for pid, score in sorted(cf['scores'].items(), key=lambda kv: (-kv[1], kv[0]))
        if pid not in excluded_ids and pid in meta
    ]
    selected_ids = _apply_category_diversity(
        eligible_scored, meta, limit=num_recommendations, max_per_category=2
    )
    reasons_map = dict(cf['reasons'])

    # Bayesian-rated popular backfill if shopper has sparse neighbor overlap
    if len(selected_ids) < num_recommendations:
        skip_ids = excluded_ids | cf['seen_ids'] | set(selected_ids)
        for pid in snapshot['popular_ids']:
            if pid not in skip_ids:
                selected_ids.append(pid)
                reasons_map.setdefault(pid, 'Top rated on DesiKart')
                skip_ids.add(pid)
                if len(selected_ids) >= num_recommendations:
                    break

    return _fetch_products_in_order(
        selected_ids,
        in_stock_only=True,
        reasons_map=reasons_map,
        default_reason='Popular with similar shoppers',
    )


def get_user_budget_profile(user=None, recent_product_ids=None):
    """
    Derive a shopper's personal spending & category budget profile using weighted
    medians across non-cancelled Orders (3.0x), Cart (2.4x), Wishlist (1.8x),
    and Views (1.0x). Resilient to outliers and works for both logged-in & guest shoppers.
    """
    snapshot = _get_catalog_snapshot()
    meta = snapshot['meta']
    cat_prices = defaultdict(list)  # cat_id -> [(price, weight)]
    overall_prices = []
    seen_ids = set()
    has_orders = False
    has_activity = False

    if user and user.is_authenticated:
        # 1. Historical non-cancelled Orders (highest budget signal)
        order_rows = (
            OrderItem.objects.filter(order__user=user, product__isnull=False)
            .exclude(order__status=Order.STATUS_CANCELLED)
            .values_list('product_id', 'product__category_id', 'price', 'order__created_at')
        )
        for pid, cat_id, unit_price, ordered_at in order_rows:
            seen_ids.add(pid)
            if unit_price is not None and float(unit_price) > 0:
                w = 3.0 * _recency_decay(ordered_at, 120.0)
                price_f = float(unit_price)
                overall_prices.append((price_f, w))
                if cat_id is not None:
                    cat_prices[cat_id].append((price_f, w))
                has_orders = True

        # 2. Active Cart items (immediate purchase budget)
        cart_rows = CartItem.objects.filter(cart__user=user, product__isnull=False).select_related(
            'product', 'variant'
        )
        for item in cart_rows:
            seen_ids.add(item.product_id)
            price_f = float(item.unit_price)
            if price_f > 0:
                overall_prices.append((price_f, 2.4))
                if item.product.category_id is not None:
                    cat_prices[item.product.category_id].append((price_f, 2.4))
                has_activity = True

        # 3. Wishlist items
        wish_rows = WishlistItem.objects.filter(user=user).select_related('product')
        for witem in wish_rows:
            price_f = float(witem.product.effective_price)
            if price_f > 0:
                overall_prices.append((price_f, 1.8))
                if witem.product.category_id is not None:
                    cat_prices[witem.product.category_id].append((price_f, 1.8))
                has_activity = True

        # 4. Persistent DB product views
        view_rows = (
            ProductInteraction.objects.filter(user=user)
            .select_related('product')
            .order_by('-last_viewed_at')[:12]
        )
        for vi in view_rows:
            price_f = float(vi.product.effective_price)
            if price_f > 0:
                w = 1.0 * _recency_decay(vi.last_viewed_at, 30.0)
                overall_prices.append((price_f, w))
                if vi.product.category_id is not None:
                    cat_prices[vi.product.category_id].append((price_f, w))
                has_activity = True

    # 5. Session recently viewed products (powers instant personalization for guests too!)
    if recent_product_ids:
        for idx, pid in enumerate(recent_product_ids[:8]):
            cand = meta.get(pid)
            if cand and cand['price'] > 0:
                w = max(0.5, 1.2 - idx * 0.1)
                overall_prices.append((cand['price'], w))
                if cand['category_id'] is not None:
                    cat_prices[cand['category_id']].append((cand['price'], w))
                has_activity = True

    category_budgets = {}
    category_weights = {}
    for cat_id, pairs in cat_prices.items():
        med = _weighted_median(pairs)
        if med:
            category_budgets[cat_id] = round(med, 2)
            category_weights[cat_id] = sum(w for _, w in pairs)

    cat_names = dict(Category.objects.filter(id__in=category_budgets.keys()).values_list('id', 'name'))
    overall_budget = _weighted_median(overall_prices)
    if overall_budget is not None:
        overall_budget = round(overall_budget, 2)

    if has_orders and overall_budget:
        top_cat_id = max(category_weights, key=category_weights.get) if category_weights else None
        top_cat_name = cat_names.get(top_cat_id, '')
        summary_label = (
            f'Tailored to your ~{_format_inr(overall_budget)} spend in {top_cat_name}'
            if top_cat_name
            else f'Tailored to your ~{_format_inr(overall_budget)} shopping budget'
        )
        source = 'orders'
    elif has_activity and overall_budget:
        summary_label = f'Matched to your ~{_format_inr(overall_budget)} browsing & cart budget'
        source = 'activity'
    else:
        # Catalog median fallback for interactive budget explorer
        catalog_prices = [(m['price'], 1.0) for m in meta.values() if m['price'] > 0]
        catalog_median = _weighted_median(catalog_prices) or 1000.0
        overall_budget = round(catalog_median, 2)
        summary_label = 'Smart value picks across top-rated categories'
        source = 'catalog'

    return {
        'has_personal_budget': bool(has_orders or has_activity),
        'overall_budget': overall_budget,
        'category_budgets': category_budgets,
        'category_names': cat_names,
        'category_weights': category_weights,
        'source': source,
        'summary_label': summary_label,
        'seen_product_ids': seen_ids,
    }


def get_budget_based_recommendations(
    user=None,
    num_recommendations=4,
    exclude_products=None,
    max_budget=None,
    min_budget=None,
    category_slug=None,
    recent_product_ids=None,
    allow_cold_start=False,
):
    """
    Upgraded Smart Category & Budget-Based Recommender:
    - Uses weighted median budgets across Orders + Cart + Wishlist + Views (outlier-safe).
    - Supports explicit interactive budget filters (`max_budget`, `min_budget`, `category_slug`)
      and guest/cold-start mode (`allow_cold_start=True`).
    - Ranks candidates by asymmetric value-aware budget proximity (42%), Bayesian rating (24%),
      discount savings (16%), category affinity (10%), and log popularity (8%) with diversity.
    """
    if num_recommendations <= 0:
        return []

    explicit_budget = max_budget is not None or min_budget is not None
    if not explicit_budget and not allow_cold_start:
        if (not user or not user.is_authenticated) and not recent_product_ids:
            return []

    excluded_ids = _normalize_excluded_ids(exclude_products)
    snapshot = _get_catalog_snapshot()
    meta = snapshot['meta']
    if not meta:
        return []

    profile = get_user_budget_profile(user=user, recent_product_ids=recent_product_ids)

    # Preserve strict empty return when non-cold-start caller asks for a brand-new user with zero history
    if not explicit_budget and not allow_cold_start and not profile['has_personal_budget']:
        return []

    max_b = float(max_budget) if max_budget is not None and float(max_budget) > 0 else None
    min_b = float(min_budget) if min_budget is not None and float(min_budget) >= 0 else None
    cat_slug_norm = (category_slug or '').strip().lower()

    category_budgets = profile['category_budgets']
    category_weights = profile['category_weights']
    total_cat_w = sum(category_weights.values()) or 1.0
    overall_budget = profile['overall_budget'] or 1000.0
    purchased_or_cart = profile['seen_product_ids'] if not explicit_budget else set()

    # Determine candidate pool
    candidate_ids = []
    for pid, cand in meta.items():
        if pid in excluded_ids or pid in purchased_or_cart:
            continue
        if cat_slug_norm and cand['category_slug'].lower() != cat_slug_norm:
            continue
        if max_b is not None and cand['price'] > max_b:
            continue
        if min_b is not None and cand['price'] < min_b:
            continue
        candidate_ids.append(pid)

    # When personal category history exists & no explicit budget/category filter is active,
    # strongly focus on preferred categories first, then allow high-value cross-category picks if sparse.
    preferred_cat_ids = set(category_budgets.keys())
    strict_cat_candidates = (
        [pid for pid in candidate_ids if meta[pid]['category_id'] in preferred_cat_ids]
        if (preferred_cat_ids and not explicit_budget and not cat_slug_norm)
        else []
    )
    working_ids = (
        strict_cat_candidates
        if len(strict_cat_candidates) >= num_recommendations or (strict_cat_candidates and not allow_cold_start)
        else candidate_ids
    )

    scored = []
    reasons_map = {}

    for pid in working_ids:
        cand = meta[pid]
        price = cand['price']
        cat_id = cand['category_id']

        if max_b is not None and min_b is not None and max_b > min_b:
            target = (min_b + max_b) / 2.0
            price_fit = _asymmetric_budget_similarity(price, target, strict_max=max_b)
        elif max_b is not None:
            # For "Under ₹1,000", items utilizing 55%–100% of the cap with high value feel most relevant
            target = max_b * 0.85
            price_fit = _asymmetric_budget_similarity(price, target, strict_max=max_b)
        elif min_b is not None:
            target = min_b * 1.35
            price_fit = _asymmetric_budget_similarity(price, target)
        else:
            target = category_budgets.get(cat_id, overall_budget)
            price_fit = _asymmetric_budget_similarity(price, target)

        cat_affinity = (
            (category_weights[cat_id] / total_cat_w) if cat_id in category_weights else 0.25
        )
        rating_score = cand['bayesian_score']
        discount_score = cand['deal_score']
        pop_score = cand['popularity_score']

        final_score = (
            0.42 * price_fit
            + 0.24 * rating_score
            + 0.16 * discount_score
            + 0.10 * cat_affinity
            + 0.08 * pop_score
        )
        # In explicit budget exploration, keep owned items eligible but prioritize fresh discoveries first
        if explicit_budget and pid in profile['seen_product_ids']:
            final_score *= 0.65
        scored.append((pid, final_score))

        # Explainable shopper reason tag
        if max_b is not None and min_b is not None:
            reasons_map[pid] = (
                f'Best value {_format_inr(min_b)}–{_format_inr(max_b)}'
                + (f' · {cand["discount_pct"]}% off' if cand['discount_pct'] >= 15 else '')
            )
        elif max_b is not None:
            reasons_map[pid] = (
                f'Top pick under {_format_inr(max_b)}'
                + (f' · {cand["discount_pct"]}% off' if cand['discount_pct'] >= 15 else '')
            )
        elif min_b is not None:
            reasons_map[pid] = f'Premium pick above {_format_inr(min_b)}'
        elif cat_id in category_budgets:
            reasons_map[pid] = (
                f'Fits ~{_format_inr(category_budgets[cat_id])} {cand["category_name"]} budget'
            )
        elif profile['has_personal_budget']:
            reasons_map[pid] = f'Fits ~{_format_inr(overall_budget)} budget'
        else:
            reasons_map[pid] = (
                f'Great value · {cand["discount_pct"]}% off'
                if cand['discount_pct'] >= 20
                else 'Best everyday value'
            )

    scored.sort(key=lambda pair: (-pair[1], pair[0]))
    selected_ids = _apply_category_diversity(
        scored, meta, limit=num_recommendations, max_per_category=2 if len(preferred_cat_ids) != 1 else 4
    )
    return _fetch_products_in_order(
        selected_ids,
        in_stock_only=True,
        reasons_map=reasons_map,
        default_reason='Within your budget',
    )


def get_frequently_bought_together(target_product, num_recommendations=4, exclude_products=None):
    """
    Market-basket co-occurrence recommender ranked by smoothed Confidence + Lift + Quality.
    Strictly returns in-stock products genuinely co-purchased with `target_product` in
    non-cancelled orders.
    """
    if target_product is None or num_recommendations <= 0:
        return []

    excluded_ids = _normalize_excluded_ids(exclude_products)
    excluded_ids.add(target_product.id)

    snapshot = _get_catalog_snapshot()
    meta = snapshot['meta']

    version = _get_cache_version()
    cache_key = f'store:rec:fbt:ranked:v{version}:p{target_product.id}'
    ranked_pairs = cache.get(cache_key)

    if ranked_pairs is None:
        target_order_ids = list(
            OrderItem.objects.filter(product_id=target_product.id)
            .exclude(order__status=Order.STATUS_CANCELLED)
            .values_list('order_id', flat=True)
            .distinct()
        )
        if not target_order_ids:
            ranked_pairs = []
        else:
            total_orders = max(
                Order.objects.exclude(status=Order.STATUS_CANCELLED).count(),
                1,
            )
            co_rows = (
                OrderItem.objects.filter(
                    order_id__in=target_order_ids,
                    product__isnull=False,
                    product__is_available=True,
                    product__stock__gt=0,
                )
                .exclude(product_id=target_product.id)
                .values_list('order_id', 'product_id')
                .distinct()
            )
            co_counts = Counter(pid for _, pid in co_rows)
            if not co_counts:
                ranked_pairs = []
            else:
                # Global order frequency per candidate for Lift calculation
                global_rows = (
                    OrderItem.objects.filter(product_id__in=co_counts.keys())
                    .exclude(order__status=Order.STATUS_CANCELLED)
                    .values_list('order_id', 'product_id')
                    .distinct()
                )
                global_counts = Counter(pid for _, pid in global_rows)
                n_target = len(target_order_ids)

                scored = []
                for pid, co_count in co_counts.items():
                    if pid not in meta:
                        continue
                    confidence = co_count / n_target
                    p_other = max(global_counts.get(pid, co_count) / total_orders, 0.01)
                    lift = confidence / p_other
                    norm_lift = min(lift / 4.0, 1.0)
                    quality = meta[pid]['bayesian_score']
                    score = 0.50 * confidence + 0.35 * norm_lift + 0.15 * quality
                    pct = int(round(confidence * 100))
                    reason = (
                        f'Bought together {co_count}× ({pct}%)'
                        if co_count > 1
                        else 'Frequently paired together'
                    )
                    scored.append((pid, score, reason))

                scored.sort(key=lambda item: (-item[1], item[0]))
                ranked_pairs = [(pid, reason) for pid, _, reason in scored]

        cache.set(cache_key, ranked_pairs, CACHE_TIMEOUT_SECONDS)

    selected_pairs = [(pid, reason) for pid, reason in ranked_pairs if pid not in excluded_ids][
        :num_recommendations
    ]
    return _fetch_products_in_order(
        [pid for pid, _ in selected_pairs],
        in_stock_only=True,
        reasons_map={pid: reason for pid, reason in selected_pairs},
    )


def get_complementary_pairings(target_product, num_recommendations=4, exclude_products=None):
    """
    Smart cross-category pairings for PDP when real order co-occurrence is sparse:
    combines complementary department affinity + add-on price ratio + Bayesian quality.
    """
    if target_product is None or num_recommendations <= 0:
        return []

    excluded_ids = _normalize_excluded_ids(exclude_products)
    excluded_ids.add(target_product.id)

    snapshot = _get_catalog_snapshot()
    meta = snapshot['meta']
    target_slug = (target_product.category.slug if target_product.category_id else '').lower()
    target_price = max(float(target_product.effective_price), 1.0)
    preferred_slugs = COMPLEMENTARY_CATEGORY_SLUGS.get(target_slug, ())

    scored = []
    reasons_map = {}
    for pid, cand in meta.items():
        if pid in excluded_ids:
            continue
        if cand['category_id'] == target_product.category_id:
            continue  # Strictly cross-category pairings (same-category belongs in Similar Products)

        slug = cand['category_slug'].lower()
        if slug in preferred_slugs:
            cat_rank = 1.0 - (preferred_slugs.index(slug) * 0.18)
        else:
            cat_rank = 0.35

        # Ideal add-on price is 25%–115% of the main item's price
        addon_fit = _asymmetric_budget_similarity(cand['price'], target_price * 0.75)
        score = 0.45 * cat_rank + 0.30 * addon_fit + 0.25 * cand['quality_score']
        scored.append((pid, score))
        reasons_map[pid] = f'Pairs well · {cand["category_name"]}'

    scored.sort(key=lambda pair: (-pair[1], pair[0]))
    selected_ids = _apply_category_diversity(scored, meta, limit=num_recommendations, max_per_category=2)
    return _fetch_products_in_order(
        selected_ids,
        in_stock_only=True,
        reasons_map=reasons_map,
    )


def get_cart_recommendations(
    cart_products,
    user=None,
    num_recommendations=4,
    cart_subtotal=None,
    next_coupon=None,
    recent_product_ids=None,
):
    """
    Smart Shopping Cart Upsell Recommender:
    1. If shopper is close to unlocking an active coupon's minimum order amount, prioritizes
       high-rated affordable add-ons priced right around the unlock gap!
    2. Blends real FBT co-purchases + complementary cross-category pairings + user budget fit.
    3. Works for empty carts too (falls back to personalized hybrid picks).
    """
    if num_recommendations <= 0:
        return []

    cart_products = [p for p in (cart_products or []) if p is not None]
    cart_ids = {p.id for p in cart_products}

    if not cart_products:
        return get_hybrid_recommendations(
            user,
            num_recommendations=num_recommendations,
            recent_product_ids=recent_product_ids,
        )

    snapshot = _get_catalog_snapshot()
    meta = snapshot['meta']
    selected_ids = []
    reasons_map = {}

    # 1. Coupon-unlock helper (when cart is below a valid coupon's min_order_amount)
    if next_coupon is not None and cart_subtotal is not None:
        gap = float(Decimal(next_coupon.min_order_amount) - Decimal(cart_subtotal))
        if gap > 0:
            unlock_candidates = []
            for pid, cand in meta.items():
                if pid in cart_ids:
                    continue
                if cand['price'] >= gap and cand['price'] <= max(gap * 2.2, gap + 500.0):
                    closeness = math.exp(-abs(cand['price'] - gap) / max(gap, 250.0))
                    score = 0.55 * closeness + 0.45 * cand['quality_score']
                    unlock_candidates.append((pid, score))
            unlock_candidates.sort(key=lambda pair: (-pair[1], pair[0]))
            for pid, _ in unlock_candidates[:2]:
                selected_ids.append(pid)
                reasons_map[pid] = f'Unlocks {next_coupon.code} offer'

    # 2. Frequently Bought Together from items currently in cart
    if len(selected_ids) < num_recommendations:
        skip = cart_ids | set(selected_ids)
        for cart_prod in cart_products[:3]:
            fbt_items = get_frequently_bought_together(
                cart_prod,
                num_recommendations=num_recommendations - len(selected_ids),
                exclude_products=skip,
            )
            for item in fbt_items:
                if item.id not in skip:
                    selected_ids.append(item.id)
                    reasons_map[item.id] = 'Frequently bought with your cart'
                    skip.add(item.id)
                    if len(selected_ids) >= num_recommendations:
                        break
            if len(selected_ids) >= num_recommendations:
                break

    # 3. Complementary pairings for the highest-priced item in cart
    if len(selected_ids) < num_recommendations:
        anchor = max(cart_products, key=lambda p: float(p.effective_price))
        pairings = get_complementary_pairings(
            anchor,
            num_recommendations=num_recommendations - len(selected_ids),
            exclude_products=cart_ids | set(selected_ids),
        )
        for item in pairings:
            if item.id not in cart_ids and item.id not in selected_ids:
                selected_ids.append(item.id)
                reasons_map[item.id] = getattr(item, 'rec_reason', 'Pairs well with your cart')

    # 4. Backfill with hybrid picks if still short
    if len(selected_ids) < num_recommendations:
        hybrid = get_hybrid_recommendations(
            user,
            num_recommendations=num_recommendations - len(selected_ids),
            exclude_products=cart_ids | set(selected_ids),
            recent_product_ids=recent_product_ids,
        )
        for item in hybrid:
            if item.id not in cart_ids and item.id not in selected_ids:
                selected_ids.append(item.id)
                reasons_map[item.id] = getattr(item, 'rec_reason', 'Picked for you')

    return _fetch_products_in_order(
        selected_ids[:num_recommendations],
        in_stock_only=True,
        reasons_map=reasons_map,
    )


def get_hybrid_recommendations(
    user,
    current_product=None,
    num_recommendations=4,
    exclude_products=None,
    recent_product_ids=None,
):
    """
    True Weighted Multi-Signal Hybrid Recommender:
    Fuses Collaborative Filtering + Content Similarity (from current product or recent views)
    + Asymmetric Budget/Category Fit + Bayesian Quality/Deal Value, then applies
    MMR category-diversity re-ranking so shelves stay engaging and balanced.
    """
    if num_recommendations <= 0:
        return []

    excluded_ids = _normalize_excluded_ids(exclude_products)
    if current_product is not None and getattr(current_product, 'id', None):
        excluded_ids.add(current_product.id)

    snapshot = _get_catalog_snapshot()
    meta = snapshot['meta']
    vectors = snapshot['vectors']
    if not meta:
        return []

    cf = _score_collaborative_candidates(user, snapshot) if (user and user.is_authenticated) else {
        'scores': {},
        'reasons': {},
        'seen_ids': set(),
        'has_history': False,
    }
    budget_profile = get_user_budget_profile(user=user, recent_product_ids=recent_product_ids)

    # Build content anchor vector from current_product or recently viewed items (works for guests too!)
    content_anchors = []
    if current_product is not None and current_product.id in vectors:
        content_anchors.append((current_product.id, 1.0))
    if recent_product_ids:
        for idx, pid in enumerate(recent_product_ids[:4]):
            if pid in vectors and pid not in {a[0] for a in content_anchors}:
                content_anchors.append((pid, max(0.4, 0.85 - idx * 0.15)))

    has_cf = bool(cf['scores'])
    has_content = bool(content_anchors)
    has_budget = budget_profile['has_personal_budget']

    # Adaptive weights based on available shopper signals
    w_cf = 0.40 if has_cf else 0.0
    w_cb = 0.28 if has_content else 0.0
    w_bg = 0.20 if has_budget else 0.10
    w_ql = max(0.12, 1.0 - (w_cf + w_cb + w_bg))

    seen_skip = cf['seen_ids'] if has_cf else set()
    category_budgets = budget_profile['category_budgets']
    overall_budget = budget_profile['overall_budget'] or 1000.0

    scored = []
    reasons_map = {}

    for pid, cand in meta.items():
        if pid in excluded_ids or pid in seen_skip:
            continue

        cf_score = cf['scores'].get(pid, 0.0)
        cb_score = 0.0
        if has_content and pid in vectors:
            num = 0.0
            den = 0.0
            for anchor_pid, aw in content_anchors:
                sim = _sparse_cosine_similarity(vectors[anchor_pid], vectors[pid])
                if meta[anchor_pid]['category_id'] == cand['category_id']:
                    sim = min(1.0, sim + 0.15)
                num += sim * aw
                den += aw
            cb_score = (num / den) if den > 0 else 0.0

        target_b = category_budgets.get(cand['category_id'], overall_budget)
        bg_score = _asymmetric_budget_similarity(cand['price'], target_b)
        if cand['category_id'] in category_budgets:
            bg_score = min(1.0, bg_score + 0.15)

        ql_score = cand['quality_score']

        total_score = (
            w_cf * cf_score
            + w_cb * cb_score
            + w_bg * bg_score
            + w_ql * ql_score
        )
        scored.append((pid, total_score))

        # Pick the dominant human-friendly explanation
        contributions = [
            (w_cf * cf_score, cf['reasons'].get(pid, 'Picked for your taste')),
            (w_cb * cb_score, 'Based on what you viewed'),
            (
                w_bg * bg_score if has_budget else 0.0,
                f'Fits ~{_format_inr(target_b)} budget',
            ),
            (
                w_ql * ql_score,
                f'Top rated · {cand["discount_pct"]}% off'
                if cand['discount_pct'] >= 20
                else 'Top rated on DesiKart',
            ),
        ]
        reasons_map[pid] = max(contributions, key=lambda pair: pair[0])[1]

    scored.sort(key=lambda pair: (-pair[1], pair[0]))
    selected_ids = _apply_category_diversity(
        scored, meta, limit=num_recommendations, max_per_category=2
    )

    # Fallback if shopper bought/reviewed almost entire catalog
    if len(selected_ids) < num_recommendations:
        skip = excluded_ids | set(selected_ids)
        for pid in snapshot['popular_ids']:
            if pid not in skip:
                selected_ids.append(pid)
                reasons_map.setdefault(pid, 'Top rated on DesiKart')
                skip.add(pid)
                if len(selected_ids) >= num_recommendations:
                    break

    return _fetch_products_in_order(
        selected_ids,
        in_stock_only=True,
        reasons_map=reasons_map,
    )
