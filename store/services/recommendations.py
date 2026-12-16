from collections import Counter, defaultdict
import math
import re

from django.core.cache import cache

from store.models import Order, OrderItem, Product, Review

CACHE_VERSION_KEY = 'store:recommendations:version'
CACHE_TIMEOUT_SECONDS = 300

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

_TOKEN_RE = re.compile(r'[a-z0-9]{2,}')


def _get_cache_version():
    version = cache.get(CACHE_VERSION_KEY)
    if version is None:
        version = 1
        cache.set(CACHE_VERSION_KEY, version, None)
    return version


def invalidate_recommendation_cache():
    try:
        cache.incr(CACHE_VERSION_KEY)
    except ValueError:
        cache.set(CACHE_VERSION_KEY, 2, None)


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


def _tokenize(text):
    return [tok for tok in _TOKEN_RE.findall((text or '').lower()) if tok not in STOP_WORDS]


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


def _fetch_products_in_order(product_ids):
    if not product_ids:
        return []
    products_by_id = {
        p.id: p
        for p in Product.objects.available()
        .select_related('category')
        .prefetch_related('gallery_images')
        .with_rating_stats()
        .filter(id__in=product_ids)
    }
    return [products_by_id[pid] for pid in product_ids if pid in products_by_id]


def _get_popular_product_ids():
    version = _get_cache_version()
    cache_key = f'store:rec:popular_ids:v{version}'
    cached_ids = cache.get(cache_key)
    if cached_ids is not None:
        return cached_ids

    popular_ids = list(
        Product.objects.available()
        .with_rating_stats()
        .order_by('-_avg_rating', '-_review_count', '-created_at')
        .values_list('id', flat=True)
    )
    cache.set(cache_key, popular_ids, CACHE_TIMEOUT_SECONDS)
    return popular_ids


def get_content_based_recommendations(target_product, num_recommendations=4, exclude_products=None):
    """
    Lightweight, cached TF-IDF + Cosine Similarity recommender using product name,
    category, and description metadata (zero pandas/scikit-learn startup overhead).
    """
    if target_product is None or num_recommendations <= 0:
        return []

    excluded_ids = _normalize_excluded_ids(exclude_products)
    excluded_ids.add(target_product.id)

    version = _get_cache_version()
    cache_key = f'store:rec:content:ranked:v{version}:p{target_product.id}'
    ranked_ids = cache.get(cache_key)

    if ranked_ids is None:
        all_products = list(
            Product.objects.available()
            .select_related('category')
            .only('id', 'name', 'description', 'category__name')
        )
        if len(all_products) <= 1:
            ranked_ids = []
        else:
            doc_tokens = {}
            doc_freq = Counter()
            for product in all_products:
                category_name = product.category.name if product.category_id else ''
                combined = f'{product.name} {category_name} {product.description or ""}'
                tokens = _tokenize(combined)
                doc_tokens[product.id] = Counter(tokens)
                for unique_tok in doc_tokens[product.id]:
                    doc_freq[unique_tok] += 1

            if target_product.id not in doc_tokens:
                ranked_ids = []
            else:
                num_docs = len(all_products)
                idf = {
                    term: math.log((1.0 + num_docs) / (1.0 + freq)) + 1.0
                    for term, freq in doc_freq.items()
                }
                vectors = {
                    pid: _normalize_vector({term: tf * idf[term] for term, tf in counts.items()})
                    for pid, counts in doc_tokens.items()
                }
                target_vec = vectors[target_product.id]
                scored = [
                    (pid, _sparse_cosine_similarity(target_vec, vec))
                    for pid, vec in vectors.items()
                    if pid != target_product.id
                ]
                scored.sort(key=lambda pair: (-pair[1], pair[0]))
                ranked_ids = [pid for pid, _ in scored]

        cache.set(cache_key, ranked_ids, CACHE_TIMEOUT_SECONDS)

    selected_ids = [pid for pid in ranked_ids if pid not in excluded_ids][:num_recommendations]
    return _fetch_products_in_order(selected_ids)


def get_collaborative_recommendations(user, num_recommendations=4, exclude_products=None):
    """
    User-based collaborative filtering over explicit ratings (Reviews) and implicit
    purchase signals (non-cancelled OrderItems), using sparse cosine similarity
    with popular-item backfill so returning shoppers always get full shelves.
    """
    if not user or not user.is_authenticated or num_recommendations <= 0:
        return []

    excluded_ids = _normalize_excluded_ids(exclude_products)
    version = _get_cache_version()
    cache_key = f'store:rec:collab:ranked:v{version}:u{user.id}'
    cached_payload = cache.get(cache_key)

    if cached_payload is None:
        available_ids = set(Product.objects.available().values_list('id', flat=True))
        if not available_ids:
            cached_payload = {'ranked_ids': [], 'seen_ids': [], 'has_history': False}
        else:
            user_profiles = defaultdict(dict)

            # 1. Implicit positive purchase signals (ignore cancelled orders & deleted products)
            purchased_pairs = (
                OrderItem.objects.exclude(order__status=Order.STATUS_CANCELLED)
                .filter(product_id__in=available_ids)
                .values_list('order__user_id', 'product_id')
            )
            for uid, pid in purchased_pairs:
                user_profiles[uid].setdefault(pid, 3.0)

            # 2. Explicit review ratings override implicit purchase score
            review_rows = Review.objects.filter(product_id__in=available_ids).values_list(
                'user_id', 'product_id', 'stars'
            )
            for uid, pid, stars in review_rows:
                user_profiles[uid][pid] = float(stars)

            target_raw = user_profiles.get(user.id)
            if not target_raw:
                cached_payload = {'ranked_ids': [], 'seen_ids': [], 'has_history': False}
            else:
                seen_ids = list(target_raw.keys())
                target_vec = _normalize_vector(target_raw)
                neighbors = []
                for other_uid, other_raw in user_profiles.items():
                    if other_uid == user.id:
                        continue
                    sim = _sparse_cosine_similarity(target_vec, _normalize_vector(other_raw))
                    if sim > 0.1:
                        neighbors.append((other_uid, sim))

                unseen_ids = available_ids - set(seen_ids)
                product_scores = {}
                if neighbors and unseen_ids:
                    for pid in unseen_ids:
                        weighted_sum = 0.0
                        sim_sum = 0.0
                        for neighbor_uid, sim in neighbors:
                            rating = user_profiles[neighbor_uid].get(pid)
                            if rating:
                                weighted_sum += rating * sim
                                sim_sum += sim
                        if sim_sum > 0.0:
                            product_scores[pid] = weighted_sum / sim_sum

                ranked_ids = [
                    pid
                    for pid, _ in sorted(
                        product_scores.items(), key=lambda item: (-item[1], item[0])
                    )
                ]
                cached_payload = {
                    'ranked_ids': ranked_ids,
                    'seen_ids': seen_ids,
                    'has_history': True,
                }

        cache.set(cache_key, cached_payload, CACHE_TIMEOUT_SECONDS)

    if not cached_payload['has_history']:
        return []

    seen_set = set(cached_payload['seen_ids'])
    selected_ids = [
        pid for pid in cached_payload['ranked_ids'] if pid not in excluded_ids
    ][:num_recommendations]

    # Popular-item backfill for returning shoppers when neighbor overlap is sparse
    if len(selected_ids) < num_recommendations:
        skip_ids = excluded_ids | seen_set | set(selected_ids)
        for pid in _get_popular_product_ids():
            if pid not in skip_ids:
                selected_ids.append(pid)
                skip_ids.add(pid)
                if len(selected_ids) >= num_recommendations:
                    break

    return _fetch_products_in_order(selected_ids)


def get_budget_based_recommendations(user, num_recommendations=4, exclude_products=None):
    """
    Category & Budget-Based Recommendations:
    Computes the shopper's average historical spend per purchased category and ranks
    unpurchased available products in those categories by price proximity (50%),
    rating quality (30%), and review popularity (20%).
    """
    if not user or not user.is_authenticated or num_recommendations <= 0:
        return []

    excluded_ids = _normalize_excluded_ids(exclude_products)
    version = _get_cache_version()
    cache_key = f'store:rec:budget:ranked:v{version}:u{user.id}'
    ranked_ids = cache.get(cache_key)

    if ranked_ids is None:
        order_items = (
            OrderItem.objects.filter(order__user=user, product__isnull=False)
            .exclude(order__status=Order.STATUS_CANCELLED)
            .select_related('product')
            .values_list('product_id', 'product__category_id', 'price')
        )

        category_prices = defaultdict(list)
        purchased_ids = set()
        for pid, cat_id, unit_price in order_items:
            purchased_ids.add(pid)
            if cat_id is not None and unit_price is not None:
                category_prices[cat_id].append(float(unit_price))

        if not category_prices:
            ranked_ids = []
        else:
            category_avg_budget = {
                cat_id: (sum(prices) / len(prices))
                for cat_id, prices in category_prices.items()
                if prices
            }
            candidates = (
                Product.objects.available()
                .filter(category_id__in=category_avg_budget.keys())
                .exclude(id__in=purchased_ids)
                .with_rating_stats()
            )
            scored = []
            for product in candidates:
                avg_budget = category_avg_budget.get(product.category_id, 0.0)
                effective_price = float(product.effective_price)
                if avg_budget > 0.0:
                    price_similarity = max(
                        0.0,
                        1.0 - (abs(effective_price - avg_budget) / avg_budget),
                    )
                else:
                    price_similarity = 0.5

                rating_val = product.average_rating
                rating_score = (rating_val / 5.0) if rating_val > 0 else 0.6
                popularity_score = min(product.total_reviews / 100.0, 1.0)
                final_score = (
                    0.50 * price_similarity
                    + 0.30 * rating_score
                    + 0.20 * popularity_score
                )
                scored.append((product.id, final_score))

            scored.sort(key=lambda pair: (-pair[1], pair[0]))
            ranked_ids = [pid for pid, _ in scored]

        cache.set(cache_key, ranked_ids, CACHE_TIMEOUT_SECONDS)

    selected_ids = [pid for pid in ranked_ids if pid not in excluded_ids][:num_recommendations]
    return _fetch_products_in_order(selected_ids)


def get_frequently_bought_together(target_product, num_recommendations=4, exclude_products=None):
    """
    Market-basket co-occurrence recommender: finds available products most often
    purchased in the same non-cancelled orders as `target_product`.
    """
    if target_product is None or num_recommendations <= 0:
        return []

    excluded_ids = _normalize_excluded_ids(exclude_products)
    excluded_ids.add(target_product.id)

    version = _get_cache_version()
    cache_key = f'store:rec:fbt:ranked:v{version}:p{target_product.id}'
    ranked_ids = cache.get(cache_key)

    if ranked_ids is None:
        order_ids = list(
            OrderItem.objects.filter(product_id=target_product.id)
            .exclude(order__status=Order.STATUS_CANCELLED)
            .values_list('order_id', flat=True)
            .distinct()
        )
        if not order_ids:
            ranked_ids = []
        else:
            co_items = (
                OrderItem.objects.filter(
                    order_id__in=order_ids,
                    product__isnull=False,
                    product__is_available=True,
                )
                .exclude(product_id=target_product.id)
                .values_list('product_id', flat=True)
            )
            counts = Counter(co_items)
            ranked_ids = [
                pid for pid, _ in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
            ]

        cache.set(cache_key, ranked_ids, CACHE_TIMEOUT_SECONDS)

    selected_ids = [pid for pid in ranked_ids if pid not in excluded_ids][:num_recommendations]
    return _fetch_products_in_order(selected_ids)


def get_hybrid_recommendations(
    user,
    current_product=None,
    num_recommendations=4,
    exclude_products=None,
):
    """
    Hybrid recommender: collaborative filtering -> content-based (when viewing a
    product) -> top-rated/trending fallback, honoring `exclude_products` across shelves.
    """
    if num_recommendations <= 0:
        return []

    excluded_ids = _normalize_excluded_ids(exclude_products)
    selected = []
    selected_ids = set(excluded_ids)

    if user and user.is_authenticated:
        collab = get_collaborative_recommendations(
            user,
            num_recommendations=num_recommendations,
            exclude_products=selected_ids,
        )
        for product in collab:
            if product.id not in selected_ids:
                selected.append(product)
                selected_ids.add(product.id)

    if len(selected) < num_recommendations and current_product is not None:
        needed = num_recommendations - len(selected)
        content = get_content_based_recommendations(
            current_product,
            num_recommendations=needed,
            exclude_products=selected_ids,
        )
        for product in content:
            if product.id not in selected_ids:
                selected.append(product)
                selected_ids.add(product.id)

    if len(selected) < num_recommendations:
        needed = num_recommendations - len(selected)
        fallback_ids = [
            pid for pid in _get_popular_product_ids() if pid not in selected_ids
        ][:needed]
        selected.extend(_fetch_products_in_order(fallback_ids))

    return selected[:num_recommendations]
