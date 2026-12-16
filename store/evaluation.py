"""
Recommendation system offline evaluation suite.

Computes catalog coverage, category diversity, popularity-inverse novelty,
execution latency, and average recommendation count across all 5 DesiKart
recommendation strategies.
"""

from collections import Counter
import math
import time

from django.contrib.auth.models import User

from store.models import Order, OrderItem, Product, Review
from store.services.recommendations import (
    get_budget_based_recommendations,
    get_collaborative_recommendations,
    get_content_based_recommendations,
    get_frequently_bought_together,
    get_hybrid_recommendations,
)


def _compute_interaction_popularity():
    """Return per-product interaction counts (orders + reviews) and total count."""
    counts = Counter()
    for pid in (
        OrderItem.objects.exclude(order__status=Order.STATUS_CANCELLED)
        .filter(product__isnull=False)
        .values_list('product_id', flat=True)
    ):
        counts[pid] += 1

    for pid in Review.objects.values_list('product_id', flat=True):
        counts[pid] += 1

    total = max(sum(counts.values()), 1)
    return counts, total


def _score_recommendations(rec_lists, total_products, interaction_counts, total_interactions):
    recommended_ids = set()
    diversity_scores = []
    novelty_scores = []
    rec_counts = []

    for recs in rec_lists:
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

    coverage = (len(recommended_ids) / total_products * 100.0) if total_products > 0 else 0.0
    avg_diversity = (sum(diversity_scores) / len(diversity_scores)) if diversity_scores else 0.0
    avg_novelty = (sum(novelty_scores) / len(novelty_scores)) if novelty_scores else 0.0
    avg_count = (sum(rec_counts) / len(rec_counts)) if rec_counts else 0.0

    return {
        'coverage': round(coverage, 2),
        'diversity': round(avg_diversity, 3),
        'novelty': round(avg_novelty, 3),
        'avg_count': round(avg_count, 2),
        'unique_items': len(recommended_ids),
    }


def _benchmark_strategy(label, samples, runner, total_products, interaction_counts, total_interactions):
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
    """Run all 5 recommenders and return structured benchmark metrics."""
    products = list(Product.objects.available().select_related('category'))
    users = list(User.objects.filter(is_active=True))
    total_products = len(products)
    interaction_counts, total_interactions = _compute_interaction_popularity()

    results = [
        _benchmark_strategy(
            label='Content-Based (TF-IDF)',
            samples=products,
            runner=lambda p: get_content_based_recommendations(p, num_recommendations),
            total_products=total_products,
            interaction_counts=interaction_counts,
            total_interactions=total_interactions,
        ),
        _benchmark_strategy(
            label='Collaborative Filtering',
            samples=users,
            runner=lambda u: get_collaborative_recommendations(u, num_recommendations),
            total_products=total_products,
            interaction_counts=interaction_counts,
            total_interactions=total_interactions,
        ),
        _benchmark_strategy(
            label='Hybrid Recommender',
            samples=users,
            runner=lambda u: get_hybrid_recommendations(u, num_recommendations=num_recommendations),
            total_products=total_products,
            interaction_counts=interaction_counts,
            total_interactions=total_interactions,
        ),
        _benchmark_strategy(
            label='Category & Budget-Based',
            samples=users,
            runner=lambda u: get_budget_based_recommendations(u, num_recommendations),
            total_products=total_products,
            interaction_counts=interaction_counts,
            total_interactions=total_interactions,
        ),
        _benchmark_strategy(
            label='Frequently Bought Together',
            samples=products,
            runner=lambda p: get_frequently_bought_together(p, num_recommendations),
            total_products=total_products,
            interaction_counts=interaction_counts,
            total_interactions=total_interactions,
        ),
    ]

    return {
        'total_products': total_products,
        'total_users': len(users),
        'total_interactions': sum(interaction_counts.values()),
        'num_recommendations': num_recommendations,
        'algorithms': results,
    }


def print_evaluation_report(num_recommendations=4):
    report = evaluate_all_algorithms(num_recommendations=num_recommendations)
    print('\nDesiKart Recommendation Engine Benchmark')
    print(
        f"Catalog: {report['total_products']} active products | "
        f"Users: {report['total_users']} | "
        f"Interactions: {report['total_interactions']}"
    )
    print('-' * 92)
    print(
        f"{'Algorithm':<28} {'Samples':>7} {'Coverage':>10} {'Diversity':>10} "
        f"{'Novelty':>9} {'AvgCnt':>8} {'Avg(ms)':>10}"
    )
    print('-' * 92)
    for row in report['algorithms']:
        print(
            f"{row['name']:<28} {row['samples']:>7} {row['coverage']:>9.2f}% "
            f"{row['diversity']:>10.3f} {row['novelty']:>9.3f} "
            f"{row['avg_count']:>8.2f} {row['avg_time_ms']:>9.2f}"
        )
    print('-' * 92)
    return report
