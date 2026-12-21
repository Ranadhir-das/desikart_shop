from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('user_login/', views.login_view, name='user_login'),
    path('register/', views.register_view, name='register'),
    path('user_logout/', views.logout_view, name='user_logout'),

    # Cart & Promo Codes (state mutations require POST; supports guest session cart)
    path('cart/', views.cart_detail, name='cart_detail'),
    path('cart/summary/', views.cart_summary_json, name='cart_summary_json'),
    path('cart/add/<int:product_id>/', views.add_to_cart, name='add_to_cart'),
    path('cart/update/<str:item_id>/<str:action>/', views.update_cart_quantity, name='update_cart_quantity'),
    path('cart/apply-coupon/', views.apply_coupon_view, name='apply_coupon'),
    path('cart/remove-coupon/', views.remove_coupon_view, name='remove_coupon'),

    # Wishlist (Save for Later + Price-Drop Alert Synergy)
    path('wishlist/', views.wishlist_detail, name='wishlist_detail'),
    path('wishlist/toggle/<int:product_id>/', views.toggle_wishlist, name='toggle_wishlist'),
    path('wishlist/move-to-cart/<int:product_id>/', views.move_wishlist_to_cart, name='move_wishlist_to_cart'),

    # Checkout, Orders & Account
    path('checkout/', views.checkout_view, name='checkout'),
    path('orders/<int:order_id>/cancel/', views.cancel_my_order, name='cancel_my_order'),
    path('profile/', views.profile_view, name='profile'),
    path('profile/update-address/', views.update_profile_address, name='update_profile_address'),
    path('profile/addresses/<int:address_id>/default/', views.set_default_address, name='set_default_address'),
    path('profile/addresses/<int:address_id>/delete/', views.delete_profile_address, name='delete_profile_address'),
    path('profile/location/save/', views.save_current_location, name='save_current_location'),
    path('profile/update-account/', views.update_profile_account, name='update_profile_account'),
    path('profile/change-password/', views.change_profile_password, name='change_profile_password'),
    path('product/<int:product_id>/', views.product_detail_view, name='product_detail'),
    path('buy-now/<int:product_id>/', views.buy_now_view, name='buy_now'),
    path('product/<int:product_id>/add-review/', views.add_review_view, name='add_review'),

    # Mobile App REST JSON API v1 (Bearer Token Auth, Zero Extra Packages)
    path('api/v1/auth/login/', views.api_v1_login, name='api_v1_login'),
    path('api/v1/auth/register/', views.api_v1_register, name='api_v1_register'),
    path('api/v1/auth/logout/', views.api_v1_logout, name='api_v1_logout'),
    path('api/v1/auth/me/', views.api_v1_me, name='api_v1_me'),
    path('api/v1/home/', views.api_v1_home, name='api_v1_home'),
    path('api/v1/products/', views.api_v1_products_list, name='api_v1_products_list'),
    path('api/v1/products/<int:product_id>/', views.api_v1_product_detail, name='api_v1_product_detail'),
    path('api/v1/products/<int:product_id>/reviews/', views.api_v1_product_review, name='api_v1_product_review'),
    path('api/v1/recommendations/budget/', views.api_v1_budget_recommendations, name='api_v1_budget_recommendations'),
    path('api/v1/cart/', views.api_v1_cart, name='api_v1_cart'),
    path('api/v1/cart/items/', views.api_v1_cart_add, name='api_v1_cart_add'),
    path('api/v1/cart/items/<int:item_id>/', views.api_v1_cart_item_detail, name='api_v1_cart_item_detail'),
    path('api/v1/coupons/validate/', views.api_v1_validate_coupon, name='api_v1_validate_coupon'),
    path('api/v1/checkout/', views.api_v1_checkout, name='api_v1_checkout'),
    path('api/v1/wishlist/', views.api_v1_wishlist, name='api_v1_wishlist'),
    path('api/v1/wishlist/toggle/<int:product_id>/', views.api_v1_wishlist_toggle, name='api_v1_wishlist_toggle'),
    path('api/v1/wishlist/move-to-cart/<int:product_id>/', views.api_v1_wishlist_move_to_cart, name='api_v1_wishlist_move_to_cart'),
    path('api/v1/orders/', views.api_v1_orders, name='api_v1_orders'),
    path('api/v1/orders/<int:order_id>/cancel/', views.api_v1_order_cancel, name='api_v1_order_cancel'),
    path('api/v1/addresses/', views.api_v1_addresses, name='api_v1_addresses'),
    path('api/v1/addresses/<int:address_id>/', views.api_v1_address_detail, name='api_v1_address_detail'),
    path('api/v1/location/pincode/<str:pincode>/', views.api_v1_pincode_lookup, name='api_v1_pincode_lookup'),
    path('api/v1/location/reverse-geocode/', views.api_v1_reverse_geocode, name='api_v1_reverse_geocode'),
    path('api/v1/location/save/', views.api_v1_save_location, name='api_v1_save_location'),
    path('api/v1/app/version/', views.api_v1_app_version, name='api_v1_app_version'),

    # Search Autocomplete, Recommendations API, Location Lookup & Store Information
    path('api/autocomplete/', views.autocomplete_suggestions, name='autocomplete_suggestions'),
    path('api/recommendations/budget/', views.budget_recommendations_api, name='budget_recommendations_api'),
    path('api/location/pincode/<str:pincode>/', views.pincode_lookup_api, name='pincode_lookup_api'),
    path('api/location/reverse-geocode/', views.reverse_geocode_api, name='reverse_geocode_api'),
    path('about/', views.about_us, name='about_us'),
    path('contact/', views.contact_us, name='contact_us'),

    # Staff Operations, Analytics, Notifications & Product Studio
    path('admin-panel/orders/', views.admin_orders_dashboard, name='admin_orders_dashboard'),
    path('admin-panel/orders/bulk-status/', views.admin_orders_bulk_status, name='admin_orders_bulk_status'),
    path('admin-panel/orders/export-csv/', views.admin_orders_export_csv, name='admin_orders_export_csv'),
    path('admin-panel/orders/<int:order_id>/invoice/', views.admin_order_invoice, name='admin_order_invoice'),
    path('admin-panel/orders/update/<int:order_id>/', views.update_order_status, name='update_order_status'),
    path('admin-panel/analytics/', views.admin_analytics_reports, name='admin_analytics_reports'),
    path('admin-panel/analytics/export-csv/', views.admin_analytics_export_csv, name='admin_analytics_export_csv'),
    path('admin-panel/api/notifications/', views.admin_notifications_api, name='admin_notifications_api'),
    path(
        'admin-panel/api/notifications/<int:notification_id>/read/',
        views.admin_notification_mark_read,
        name='admin_notification_mark_read',
    ),
    path(
        'admin-panel/api/notifications/read-all/',
        views.admin_notifications_mark_all_read,
        name='admin_notifications_mark_all_read',
    ),
    path(
        'admin-panel/api/notifications/clear-read/',
        views.admin_notifications_clear_read,
        name='admin_notifications_clear_read',
    ),
    path('admin-panel/api/search/', views.admin_global_search_api, name='admin_global_search_api'),
    path('admin-panel/products/', views.admin_products_list, name='admin_products_list'),
    path('admin-panel/products/bulk-restock/', views.admin_products_bulk_restock, name='admin_products_bulk_restock'),
    path('admin-panel/products/export-csv/', views.admin_products_export_csv, name='admin_products_export_csv'),
    path('admin-panel/products/new/', views.admin_product_create, name='admin_product_create'),
    path('admin-panel/products/<int:product_id>/edit/', views.admin_product_edit, name='admin_product_edit'),
    path('admin-panel/products/<int:product_id>/delete/', views.admin_product_delete, name='admin_product_delete'),
    path(
        'admin-panel/products/<int:product_id>/quick-restock/',
        views.admin_product_quick_restock,
        name='admin_product_quick_restock',
    ),
    path(
        'admin-panel/products/<int:product_id>/toggle-visibility/',
        views.admin_product_toggle_visibility,
        name='admin_product_toggle_visibility',
    ),
    path(
        'admin-panel/products/<int:product_id>/images/<int:image_id>/delete/',
        views.admin_product_image_delete,
        name='admin_product_image_delete',
    ),
    path(
        'admin-panel/products/<int:product_id>/variants/add/',
        views.admin_product_variant_add,
        name='admin_product_variant_add',
    ),
    path(
        'admin-panel/products/<int:product_id>/variants/<int:variant_id>/restock/',
        views.admin_product_variant_restock,
        name='admin_product_variant_restock',
    ),
    path(
        'admin-panel/products/<int:product_id>/variants/<int:variant_id>/toggle/',
        views.admin_product_variant_toggle,
        name='admin_product_variant_toggle',
    ),
    path(
        'admin-panel/products/<int:product_id>/variants/<int:variant_id>/delete/',
        views.admin_product_variant_delete,
        name='admin_product_variant_delete',
    ),
    path('admin-panel/categories/', views.admin_categories_manage, name='admin_categories_manage'),
    path('admin-panel/categories/<int:category_id>/edit/', views.admin_category_edit, name='admin_category_edit'),
    path('admin-panel/categories/<int:category_id>/delete/', views.admin_category_delete, name='admin_category_delete'),
    path('admin-panel/customers/', views.admin_customers_list, name='admin_customers_list'),
    path('admin-panel/customers/export-csv/', views.admin_customers_export_csv, name='admin_customers_export_csv'),
    path(
        'admin-panel/customers/<int:user_id>/toggle-active/',
        views.admin_customer_toggle_active,
        name='admin_customer_toggle_active',
    ),
    path(
        'admin-panel/customers/<int:user_id>/toggle-staff/',
        views.admin_customer_toggle_staff,
        name='admin_customer_toggle_staff',
    ),
    path('admin-panel/reviews/', views.admin_reviews_list, name='admin_reviews_list'),
    path('admin-panel/reviews/<int:review_id>/delete/', views.admin_review_delete, name='admin_review_delete'),
    path('admin-panel/coupons/', views.admin_coupons_manage, name='admin_coupons_manage'),
    path('admin-panel/coupons/<int:coupon_id>/toggle/', views.admin_coupon_toggle, name='admin_coupon_toggle'),
    path('admin-panel/coupons/<int:coupon_id>/delete/', views.admin_coupon_delete, name='admin_coupon_delete'),
    path('admin-panel/app-releases/', views.admin_app_releases_manage, name='admin_app_releases_manage'),
    path(
        'admin-panel/app-releases/<int:release_id>/toggle/',
        views.admin_app_release_toggle,
        name='admin_app_release_toggle',
    ),
    path(
        'admin-panel/app-releases/<int:release_id>/delete/',
        views.admin_app_release_delete,
        name='admin_app_release_delete',
    ),
    path(
        'admin-panel/recommendations/',
        views.admin_recommendations_analytics,
        name='admin_recommendations_analytics',
    ),

    # OTP-Verified Signup Flow
    path('register/email/', views.send_signup_otp, name='send_signup_otp'),
    path('register/resend-otp/', views.resend_signup_otp, name='resend_signup_otp'),
    path('register/verify/', views.verify_and_register, name='verify_and_register'),

    # Django Password Reset Flow
    path(
        'password-reset/',
        auth_views.PasswordResetView.as_view(template_name='store/password_reset.html'),
        name='password_reset',
    ),
    path(
        'password-reset/done/',
        auth_views.PasswordResetDoneView.as_view(template_name='store/password_reset_done.html'),
        name='password_reset_done',
    ),
    path(
        'password-reset-confirm/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(template_name='store/password_reset_confirm.html'),
        name='password_reset_confirm',
    ),
    path(
        'password-reset-complete/',
        auth_views.PasswordResetCompleteView.as_view(template_name='store/password_reset_complete.html'),
        name='password_reset_complete',
    ),
]
