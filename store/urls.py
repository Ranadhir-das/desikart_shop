from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('user_login/', views.login_view, name='user_login'),
    path('register/', views.register_view, name='register'),
    path('user_logout/', views.logout_view, name='user_logout'),

    # Cart Operations (state mutations require POST)
    path('cart/', views.cart_detail, name='cart_detail'),
    path('cart/summary/', views.cart_summary_json, name='cart_summary_json'),
    path('cart/add/<int:product_id>/', views.add_to_cart, name='add_to_cart'),
    path('cart/update/<int:item_id>/<str:action>/', views.update_cart_quantity, name='update_cart_quantity'),

    # Checkout, Orders & Account
    path('checkout/', views.checkout_view, name='checkout'),
    path('orders/<int:order_id>/cancel/', views.cancel_my_order, name='cancel_my_order'),
    path('profile/', views.profile_view, name='profile'),
    path('profile/update-address/', views.update_profile_address, name='update_profile_address'),
    path('product/<int:product_id>/', views.product_detail_view, name='product_detail'),
    path('buy-now/<int:product_id>/', views.buy_now_view, name='buy_now'),
    path('product/<int:product_id>/add-review/', views.add_review_view, name='add_review'),

    # Search Autocomplete & Store Information
    path('api/autocomplete/', views.autocomplete_suggestions, name='autocomplete_suggestions'),
    path('about/', views.about_us, name='about_us'),
    path('contact/', views.contact_us, name='contact_us'),

    # Staff Operations & Product Studio
    path('admin-panel/orders/', views.admin_orders_dashboard, name='admin_orders_dashboard'),
    path('admin-panel/orders/export-csv/', views.admin_orders_export_csv, name='admin_orders_export_csv'),
    path('admin-panel/orders/<int:order_id>/invoice/', views.admin_order_invoice, name='admin_order_invoice'),
    path('admin-panel/orders/update/<int:order_id>/', views.update_order_status, name='update_order_status'),
    path('admin-panel/products/', views.admin_products_list, name='admin_products_list'),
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
    path('admin-panel/categories/', views.admin_categories_manage, name='admin_categories_manage'),
    path('admin-panel/categories/<int:category_id>/edit/', views.admin_category_edit, name='admin_category_edit'),
    path('admin-panel/categories/<int:category_id>/delete/', views.admin_category_delete, name='admin_category_delete'),
    path('admin-panel/customers/', views.admin_customers_list, name='admin_customers_list'),
    path('admin-panel/reviews/', views.admin_reviews_list, name='admin_reviews_list'),
    path('admin-panel/reviews/<int:review_id>/delete/', views.admin_review_delete, name='admin_review_delete'),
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
