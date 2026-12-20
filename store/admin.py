from django.contrib import admin

from .models import (
    AdminNotification,
    AppRelease,
    Cart,
    CartItem,
    Category,
    Coupon,
    CustomerProfile,
    MobileAuthToken,
    Order,
    OrderItem,
    Product,
    ProductImage,
    ProductInteraction,
    ProductVariant,
    Review,
    SavedAddress,
    WishlistItem,
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug']
    search_fields = ['name', 'slug']
    prepopulated_fields = {'slug': ('name',)}


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ['image', 'alt_text', 'sort_order']


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 1
    fields = ['size', 'color', 'sku', 'price_override', 'stock', 'is_active']


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'price', 'discount_price', 'stock', 'is_available', 'updated_at']
    list_filter = ['category', 'is_available', 'created_at']
    list_editable = ['price', 'discount_price', 'stock', 'is_available']
    search_fields = ['name', 'slug', 'description']
    prepopulated_fields = {'slug': ('name',)}
    inlines = [ProductVariantInline, ProductImageInline]


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0
    raw_id_fields = ['product']


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ['user', 'total_items', 'total_price', 'created_at']
    search_fields = ['user__username', 'user__email']
    inlines = [CartItemInline]


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ['product_name', 'subtotal']
    raw_id_fields = ['product']


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'full_name', 'city', 'total_amount', 'status', 'created_at']
    list_filter = ['status', 'created_at', 'city']
    search_fields = ['id', 'user__username', 'user__email', 'full_name', 'phone_number', 'pincode']
    readonly_fields = ['created_at', 'updated_at']
    inlines = [OrderItemInline]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ['product', 'user', 'stars', 'created_at']
    list_filter = ['stars', 'created_at']
    search_fields = ['product__name', 'user__username', 'review_text']
    readonly_fields = ['created_at']


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'phone_number', 'city', 'state', 'zip_code', 'updated_at']
    search_fields = ['user__username', 'user__email', 'phone_number', 'city', 'state', 'zip_code']
    readonly_fields = ['updated_at']


@admin.register(SavedAddress)
class SavedAddressAdmin(admin.ModelAdmin):
    list_display = ['user', 'label', 'full_name', 'city', 'state', 'zip_code', 'is_default', 'updated_at']
    list_filter = ['label', 'is_default', 'state']
    search_fields = ['user__username', 'full_name', 'phone_number', 'city', 'zip_code', 'shipping_address']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(WishlistItem)
class WishlistItemAdmin(admin.ModelAdmin):
    list_display = ['user', 'product', 'created_at']
    search_fields = ['user__username', 'product__name']
    readonly_fields = ['created_at']


@admin.register(ProductInteraction)
class ProductInteractionAdmin(admin.ModelAdmin):
    list_display = ['user', 'product', 'view_count', 'last_viewed_at']
    search_fields = ['user__username', 'product__name']
    readonly_fields = ['first_viewed_at', 'last_viewed_at']


@admin.register(AdminNotification)
class AdminNotificationAdmin(admin.ModelAdmin):
    list_display = ['title', 'category', 'severity', 'is_read', 'created_at']
    list_filter = ['category', 'severity', 'is_read']
    search_fields = ['title', 'message', 'dedupe_key']
    readonly_fields = ['created_at']


@admin.register(MobileAuthToken)
class MobileAuthTokenAdmin(admin.ModelAdmin):
    list_display = ['user', 'device_name', 'created_at', 'last_used_at']
    search_fields = ['user__username', 'user__email', 'device_name']
    readonly_fields = ['key', 'created_at', 'last_used_at']


@admin.register(AppRelease)
class AppReleaseAdmin(admin.ModelAdmin):
    list_display = [
        'version',
        'build_number',
        'platform',
        'is_mandatory',
        'is_active',
        'created_at',
    ]
    list_filter = ['platform', 'is_active', 'is_mandatory']
    search_fields = ['version', 'release_notes', 'apk_download_url']
    readonly_fields = ['created_at']


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = [
        'code',
        'discount_type',
        'discount_value',
        'min_order_amount',
        'used_count',
        'max_uses',
        'is_active',
        'valid_until',
    ]
    list_filter = ['discount_type', 'is_active']
    search_fields = ['code', 'description']
    readonly_fields = ['used_count', 'created_at']
