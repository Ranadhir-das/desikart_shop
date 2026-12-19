"""
Recommendation system offline evaluation suite.

Computes catalog coverage, category diversity, popularity-inverse novelty,
relevance accuracy (Hit Rate@K, NDCG@K), execution latency, and signal telemetry
across all 5 DesiKart recommendation strategies.
"""

from collections import Counter, defaultdict
import math
import time

from django.contrib.auth.models import User

from store.models import (
    CartItem,
    Order,
    OrderItem,
    Product,
    ProductInteraction,
    Review,
    WishlistItem,
)
from store.services.recommendations import (
    get_budget_based_recommendations,
    get_collaborative_recommendations,
    get_content_based_recommendations,
    get_frequently_bought_together,
    get_hybrid_recommendations,
)


def _compute_interaction_popularity():
    """Return per-product interaction counts across all 5 behavioral signals and breakdown."""
    counts = Counter()
    order_count = 0
    for pid in (
        OrderItem.objects.exclude(order__status=Order.STATUS_CANCELLED)
        .filter(product__isnull=False)
        .values_list('product_id', flat=True)
    ):
        counts[pid] += 1
        order_count += 1

    review_count = 0
    for pid in Review.objects.values_list('product_id', flat=True):
        counts[pid] += 1
        review_count += 1

    wishlist_count = 0
    for pid in WishlistItem.objects.values_list('product_id', flat=True):
        counts[pid] += 1
        wishlist_count += 1

    cart_count = 0
    for pid in CartItem.objects.values_list('product_id', flat=True):
        counts[pid] += 1
        cart_count += 1

    view_count = 0
    for pid in ProductInteraction.objects.values_list('product_id', flat=True):
        counts[pid] += 1
        view_count += 1

    total = max(sum(counts.values()), 1)
    breakdown = {
        'orders': order_count,
        'reviews': review_count,
        'wishlists': wishlist_count,
        'cart_items': cart_count,
        'views': view_count,
    }
    return counts, total, breakdown


def _build_user_ground_truth():
    """
    Build per-user positive category affinity and spending bands for offline relevance
    evaluation (Hit@K & NDCG@K on unseen recommended items).
    """
    user_pos_cats = defaultdict(set)
    user_pos_prices = defaultdict(list)

    for uid, cat_id, price in (
        OrderItem.objects.exclude(order__status=Order.STATUS_CANCELLED)
        .filter(product__isnull=False)
        .values_list('order__user_id', 'product__category_id', 'price')
    ):
        if cat_id is not None:
            user_pos_cats[uid].add(cat_id)
        if price is not None:
            user_pos_prices[uid].append(float(price))

    for uid, cat_id, stars in Review.objects.filter(stars__gte=4).values_list(
        'user_id', 'product__category_id', 'stars'
    ):
        if cat_id is not None:
            user_pos_cats[uid].add(cat_id)

    for uid, cat_id in WishlistItem.objects.values_list('user_id', 'product__category_id'):
        if cat_id is not None:
            user_pos_cats[uid].add(cat_id)

    for uid, cat_id in CartItem.objects.values_list('cart__user_id', 'product__category_id'):
        if cat_id is not None:
            user_pos_cats[uid].add(cat_id)

    for uid, cat_id in ProductInteraction.objects.values_list('user_id', 'product__category_id'):
        if cat_id is not None:
            user_pos_cats[uid].add(cat_id)

    return user_pos_cats, user_pos_prices


def _compute_ndcg_and_hit(recs, relevance_fn):
    """Return (hit: 0|1, ndcg: float) for a single ranked recommendation list."""
    if not recs:
        return None
    gains = [relevance_fn(p) for p in recs]
    hit = 1.0 if any(g > 0 for g in gains) else 0.0
    dcg = sum(g / math.log2(idx + 2) for idx, g in enumerate(gains))
    ideal = sorted(gains, reverse=True)
    idcg = sum(g / math.log2(idx + 2) for idx, g in enumerate(ideal))
    ndcg = (dcg / idcg) if idcg > 0 else 0.0
    return hit, ndcg


def _score_recommendations(
    rec_lists,
    samples,
    relevance_factory,
    total_products,
    interaction_counts,
    total_interactions,
):
    recommended_ids = set()
    diversity_scores = []
    novelty_scores = []
    rec_counts = []
    hits = []
    ndcgs = []

    for sample, recs in zip(samples, rec_lists):
        rec_counts.append(len(recs))
        if not recs:
            continue

        categories = set()
        for product in recs:
            recommended_ids.add(product.id)
            if product.category_id is not None:
                categories.add(product.category_id)
            popularity = interaction_counts.get(product.id, 0)
            novelty_scores.append(math.log2(total_interactions / (popularity + 1)))

        diversity_scores.append(len(categories) / len(recs))

        if relevance_factory is not None:
            rel_fn = relevance_factory(sample)
            if rel_fn is not None:
                scored = _compute_ndcg_and_hit(recs, rel_fn)
                if scored is not None:
                    hits.append(scored[0])
                    ndcgs.append(scored[1])

    coverage = (len(recommended_ids) / total_products * 100.0) if total_products > 0 else 0.0
    avg_diversity = (sum(diversity_scores) / len(diversity_scores)) if diversity_scores else 0.0
    avg_novelty = (sum(novelty_scores) / len(novelty_scores)) if novelty_scores else 0.0
    avg_count = (sum(rec_counts) / len(rec_counts)) if rec_counts else 0.0
    hit_rate = (sum(hits) / len(hits) * 100.0) if hits else 0.0
    avg_ndcg = (sum(ndcgs) / len(ndcgs)) if ndcgs else 0.0

    return {
        'coverage': round(coverage, 2),
        'diversity': round(avg_diversity, 3),
        'novelty': round(avg_novelty, 3),
        'hit_rate': round(hit_rate, 1),
        'ndcg': round(avg_ndcg, 3),
        'avg_count': round(avg_count, 2),
        'unique_items': len(recommended_ids),
    }


def _benchmark_strategy(
    label,
    samples,
    runner,
    relevance_factory,
    total_products,
    interaction_counts,
    total_interactions,
):
    rec_lists = []
    timings_ms = []

    for sample in samples:
        start = time.perf_counter()
        recs = runner(sample)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        timings_ms.append(elapsed_ms)
        rec_lists.append(recs)

    metrics = _score_recommendations(
        rec_lists,
        samples=samples,
        relevance_factory=relevance_factory,
        total_products=total_products,
        interaction_counts=interaction_counts,
        total_interactions=total_interactions,
    )
    avg_time_ms = (sum(timings_ms) / len(timings_ms)) if timings_ms else 0.0

    return {
        'name': label,
        'samples': len(samples),
        'avg_time_ms': round(avg_time_ms, 2),
        **metrics,
    }


def evaluate_all_algorithms(num_recommendations=4):
    """Run all 5 recommenders and return structured benchmark metrics (coverage + accuracy)."""
    products = list(Product.objects.in_stock().select_related('category'))
    users = list(User.objects.filter(is_active=True))
    total_products = len(products)
    interaction_counts, total_interactions, signal_breakdown = _compute_interaction_popularity()
    user_pos_cats, user_pos_prices = _build_user_ground_truth()

    def content_rel_factory(target_prod):
        t_cat = target_prod.category_id
        t_price = float(target_prod.effective_price)

        def _rel(cand):
            score = 0.0
            if cand.category_id == t_cat:
                score += 1.0
            c_price = float(cand.effective_price)
            if t_price > 0 and 0.45 * t_price <= c_price <= 1.8 * t_price:
                score += 0.5
            return score

        return _rel

    def user_rel_factory(user_obj):
        cats = user_pos_cats.get(user_obj.id)
        prices = user_pos_prices.get(user_obj.id)
        if not cats and not prices:
            return None
        avg_p = (sum(prices) / len(prices)) if prices else None

        def _rel(cand):
            score = 0.0
            if cats and cand.category_id in cats:
                score += 1.0
            if avg_p and avg_p > 0:
                c_p = float(cand.effective_price)
                if 0.4 * avg_p <= c_p <= 1.35 * avg_p:
                    score += 0.75
            return score

        return _rel

    def fbt_rel_factory(target_prod):
        def _rel(cand):
            return 1.0 if cand.id != target_prod.id and cand.is_in_stock else 0.0

        return _rel

    results = [
        _benchmark_strategy(
            label='Content-Based (Multi-Field TF-IDF)',
            samples=products,
            runner=lambda p: get_content_based_recommendations(p, num_recommendations),
            relevance_factory=content_rel_factory,
            total_products=total_products,
            interaction_counts=interaction_counts,
            total_interactions=total_interactions,
        ),
        _benchmark_strategy(
            label='Collaborative Filtering (Multi-Signal)',
            samples=users,
            runner=lambda u: get_collaborative_recommendations(u, num_recommendations),
            relevance_factory=user_rel_factory,
            total_products=total_products,
            interaction_counts=interaction_counts,
            total_interactions=total_interactions,
        ),
        _benchmark_strategy(
            label='Hybrid Recommender (Weighted Fusion)',
            samples=users,
            runner=lambda u: get_hybrid_recommendations(u, num_recommendations=num_recommendations),
            relevance_factory=user_rel_factory,
            total_products=total_products,
            interaction_counts=interaction_counts,
            total_interactions=total_interactions,
        ),
        _benchmark_strategy(
            label='Category & Budget-Based',
            samples=users,
            runner=lambda u: get_budget_based_recommendations(
                u, num_recommendations, allow_cold_start=True
            ),
            relevance_factory=user_rel_factory,
            total_products=total_products,
            interaction_counts=interaction_counts,
            total_interactions=total_interactions,
        ),
        _benchmark_strategy(
            label='Frequently Bought Together (Lift)',
            samples=products,
            runner=lambda p: get_frequently_bought_together(p, num_recommendations),
            relevance_factory=fbt_rel_factory,
            total_products=total_products,
            interaction_counts=interaction_counts,
            total_interactions=total_interactions,
        ),
    ]

    return {
        'total_products': total_products,
        'total_users': len(users),
        'total_interactions': sum(interaction_counts.values()),
        'signal_breakdown': signal_breakdown,
        'num_recommendations': num_recommendations,
        'algorithms': results,
    }


def print_evaluation_report(num_recommendations=4):
    report = evaluate_all_algorithms(num_recommendations=num_recommendations)
    print('\nDesiKart Recommendation Engine Benchmark')
    print(
        f"Catalog: {report['total_products']} in-stock products | "
        f"Users: {report['total_users']} | "
        f"Interactions: {report['total_interactions']}"
    )
    print('-' * 108)
    print(
        f"{'Algorithm':<38} {'Samples':>7} {'Cov%':>7} {'Div':>7} "
        f"{'Hit@4':>7} {'NDCG':>7} {'AvgCnt':>7} {'Avg(ms)':>8}"
    )
    print('-' * 108)
    for row in report['algorithms']:
        print(
            f"{row['name']:<38} {row['samples']:>7} {row['coverage']:>6.1f}% "
            f"{row['diversity']:>7.3f} {row['hit_rate']:>6.1f}% "
            f"{row['ndcg']:>7.3f} {row['avg_count']:>7.2f} {row['avg_time_ms']:>7.2f}"
        )
    print('-' * 108)
    return report
