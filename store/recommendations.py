"""Backwards-compatible re-exports for recommendation helpers."""

from store.services.recommendations import (
    get_budget_based_recommendations,
    get_cart_recommendations,
    get_collaborative_recommendations,
    get_complementary_pairings,
    get_content_based_recommendations,
    get_frequently_bought_together,
    get_hybrid_recommendations,
    get_recently_viewed_products,
    get_user_budget_profile,
    invalidate_recommendation_cache,
    invalidate_user_recommendation_cache,
    record_product_view,
)

__all__ = [
    'get_budget_based_recommendations',
    'get_cart_recommendations',
    'get_collaborative_recommendations',
    'get_complementary_pairings',
    'get_content_based_recommendations',
    'get_frequently_bought_together',
    'get_hybrid_recommendations',
    'get_recently_viewed_products',
    'get_user_budget_profile',
    'invalidate_recommendation_cache',
    'invalidate_user_recommendation_cache',
    'record_product_view',
]
