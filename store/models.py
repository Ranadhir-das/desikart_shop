from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count, Q
from django.utils import timezone
from django.utils.text import slugify


def _generate_unique_slug(instance, source_text, max_length=220):
    base_slug = slugify(source_text or '')[:max_length] or 'item'
    slug = base_slug
    model_cls = instance.__class__
    counter = 2
    while model_cls.objects.filter(slug=slug).exclude(pk=instance.pk).exists():
        suffix = f'-{counter}'
        slug = f'{base_slug[: max_length - len(suffix)]}{suffix}'
        counter += 1
    return slug


class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    image = models.ImageField(upload_to='categories/', blank=True, null=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _generate_unique_slug(self, self.name, max_length=120)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class ProductQuerySet(models.QuerySet):
    def available(self):
        return self.filter(is_available=True)

    def in_stock(self):
        return self.filter(is_available=True, stock__gt=0)

    def with_rating_stats(self):
        return self.annotate(
            _avg_rating=Avg('reviews__stars'),
            _review_count=Count('reviews', distinct=True),
        )


class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='products')
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    discount_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    stock = models.PositiveIntegerField(default=10)
    is_available = models.BooleanField(default=True)
    image = models.ImageField(upload_to='products/')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['is_available', 'category']),
            models.Index(fields=['-created_at']),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gt=0),
                name='product_price_gt_zero',
            ),
            models.CheckConstraint(
                condition=Q(discount_price__isnull=True)
                | (Q(discount_price__gt=0) & Q(discount_price__lt=models.F('price'))),
                name='product_discount_lt_price',
            ),
        ]

    def clean(self):
        super().clean()
        if self.discount_price is not None and self.price is not None:
            if self.discount_price >= self.price:
                raise ValidationError({'discount_price': 'Discount price must be less than regular price.'})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _generate_unique_slug(self, self.name, max_length=220)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    @property
    def effective_price(self):
        return self.discount_price if self.discount_price is not None else self.price

    @property
    def discount_percentage(self):
        if self.discount_price is not None and self.price and self.discount_price < self.price:
            return int(round(((self.price - self.discount_price) / self.price) * 100))
        return 0

    @property
    def active_variants(self):
        return [v for v in self.variants.all() if v.is_active]

    @property
    def has_variants(self):
        return bool(self.active_variants)

    @property
    def is_in_stock(self):
        if not self.is_available:
            return False
        variants = self.active_variants
        if variants:
            return any(v.stock > 0 for v in variants)
        return self.stock > 0

    def sync_stock_from_variants(self):
        """Keep denormalized Product.stock in sync with active ProductVariant totals."""
        active_qs = self.variants.filter(is_active=True)
        if active_qs.exists():
            total = active_qs.aggregate(total=models.Sum('stock'))['total'] or 0
            if self.stock != total:
                self.stock = total
                self.save(update_fields=['stock', 'updated_at'])

    @property
    def average_rating(self):
        if hasattr(self, '_avg_rating'):
            return round(float(self._avg_rating), 1) if self._avg_rating is not None else 0.0
        avg = self.reviews.aggregate(avg=Avg('stars'))['avg']
        return round(float(avg), 1) if avg is not None else 0.0

    @property
    def total_reviews(self):
        if hasattr(self, '_review_count'):
            return int(self._review_count)
        return self.reviews.count()

    @property
    def all_images(self):
        """Return ordered gallery starting with cover image followed by extra ProductImage records."""
        items = []
        if self.image:
            items.append({
                'id': None,
                'url': self.image.url,
                'alt': self.name,
                'is_primary': True,
            })
        for extra in self.gallery_images.all():
            if extra.image:
                items.append({
                    'id': extra.id,
                    'url': extra.image.url,
                    'alt': extra.alt_text or self.name,
                    'is_primary': False,
                })
        return items

    @property
    def secondary_image_url(self):
        """Return first additional gallery image URL for subtle card hover preview."""
        gallery = list(self.gallery_images.all())
        if gallery and gallery[0].image:
            return gallery[0].image.url
        return None


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='gallery_images')
    image = models.ImageField(upload_to='products/gallery/')
    alt_text = models.CharField(max_length=200, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['sort_order', 'id']
        indexes = [
            models.Index(fields=['product', 'sort_order']),
        ]

    def __str__(self):
        return f'Image #{self.id} for {self.product.name}'


class ProductVariant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants')
    size = models.CharField(max_length=40, blank=True, default='')
    color = models.CharField(max_length=50, blank=True, default='')
    sku = models.CharField(max_length=64, unique=True, blank=True)
    price_override = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    stock = models.PositiveIntegerField(default=5)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(
                fields=['product', 'size', 'color'],
                name='unique_product_size_color',
            ),
        ]

    def clean(self):
        super().clean()
        if not (self.size or '').strip() and not (self.color or '').strip():
            raise ValidationError('Specify at least a size or a color for a product variant.')

    def save(self, *args, **kwargs):
        self.size = (self.size or '').strip()
        self.color = (self.color or '').strip()
        if not self.sku:
            parts = [f'DK{self.product_id or 0}']
            if self.size:
                parts.append(slugify(self.size).upper()[:12])
            if self.color:
                parts.append(slugify(self.color).upper()[:12])
            base_sku = '-'.join(p for p in parts if p) or f'DK{self.product_id or 0}-VAR'
            candidate = base_sku[:64]
            counter = 2
            while ProductVariant.objects.filter(sku=candidate).exclude(pk=self.pk).exists():
                suffix = f'-{counter}'
                candidate = f'{base_sku[: 64 - len(suffix)]}{suffix}'
                counter += 1
            self.sku = candidate
        super().save(*args, **kwargs)

    @property
    def label(self):
        parts = [p for p in (self.size, self.color) if p]
        return ' · '.join(parts) or self.sku

    @property
    def effective_price(self):
        if self.price_override is not None:
            return self.price_override
        return self.product.effective_price

    @property
    def is_in_stock(self):
        return self.is_active and self.product.is_available and self.stock > 0

    def __str__(self):
        return f'{self.product.name} ({self.label})'


class Cart(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='cart')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Cart for {self.user.username}'

    @property
    def total_price(self):
        return sum(
            (item.subtotal for item in self.items.select_related('product', 'variant').all()),
            Decimal('0.00'),
        )

    @property
    def total_items(self):
        return sum(item.quantity for item in self.items.all())


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cart_items',
    )
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['cart', 'product'],
                condition=Q(variant__isnull=True),
                name='unique_cart_product_no_variant',
            ),
            models.UniqueConstraint(
                fields=['cart', 'product', 'variant'],
                condition=Q(variant__isnull=False),
                name='unique_cart_product_variant',
            ),
            models.CheckConstraint(condition=Q(quantity__gte=1), name='cartitem_quantity_gte_1'),
        ]

    def __str__(self):
        suffix = f' ({self.variant.label})' if self.variant_id else ''
        return f'{self.quantity} x {self.product.name}{suffix}'

    @property
    def unit_price(self):
        if self.variant_id and self.variant:
            return self.variant.effective_price
        return self.product.effective_price

    @property
    def available_stock(self):
        if self.variant_id and self.variant:
            return self.variant.stock if self.variant.is_active else 0
        return self.product.stock

    @property
    def variant_label(self):
        return self.variant.label if self.variant_id and self.variant else ''

    @property
    def subtotal(self):
        return self.unit_price * self.quantity


class Order(models.Model):
    STATUS_PENDING = 'Pending'
    STATUS_PACKED = 'Packed'
    STATUS_SHIPPED = 'Shipped'
    STATUS_DELIVERED = 'Delivered'
    STATUS_CANCELLED = 'Cancelled'

    STATUS_CHOICES = (
        (STATUS_PENDING, 'Pending'),
        (STATUS_PACKED, 'Packed'),
        (STATUS_SHIPPED, 'Shipped'),
        (STATUS_DELIVERED, 'Delivered'),
        (STATUS_CANCELLED, 'Cancelled'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='orders')
    full_name = models.CharField(max_length=150)
    phone_number = models.CharField(max_length=15)
    shipping_address = models.TextField()
    city = models.CharField(max_length=100)
    pincode = models.CharField(max_length=10)
    coupon = models.ForeignKey(
        'Coupon',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='orders',
    )
    coupon_code = models.CharField(max_length=40, blank=True, default='')
    discount_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    total_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['user', '-created_at']),
        ]

    def __str__(self):
        return f'Order #{self.id} by {self.user.username}'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True)
    variant = models.ForeignKey(ProductVariant, on_delete=models.SET_NULL, null=True, blank=True)
    product_name = models.CharField(max_length=200, blank=True)
    variant_label = models.CharField(max_length=120, blank=True, default='')
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )

    def save(self, *args, **kwargs):
        if self.product and not self.product_name:
            self.product_name = self.product.name
        if self.variant and not self.variant_label:
            self.variant_label = self.variant.label
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        base = self.product.name if self.product else (self.product_name or 'Deleted Product')
        if self.variant_label:
            return f'{base} ({self.variant_label})'
        return base

    def __str__(self):
        return f'{self.quantity} x {self.display_name}'

    @property
    def subtotal(self):
        return self.price * self.quantity


class Review(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reviews')
    stars = models.PositiveSmallIntegerField(
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    review_text = models.TextField(blank=True, null=True)
    review_image = models.ImageField(upload_to='reviews/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['product', 'user'], name='unique_product_user_review'),
            models.CheckConstraint(
                condition=Q(stars__gte=1) & Q(stars__lte=5),
                name='review_stars_between_1_and_5',
            ),
        ]

    def __str__(self):
        return f'{self.user.username} - {self.product.name} ({self.stars} Stars)'


class CustomerProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    phone_number = models.CharField(max_length=15, blank=True, default='')
    shipping_address = models.TextField(blank=True, default='')
    city = models.CharField(max_length=100, blank=True, default='')
    state = models.CharField(max_length=100, blank=True, default='')
    zip_code = models.CharField(max_length=10, blank=True, default='')
    location_label = models.CharField(max_length=180, blank=True, default='')
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Customer Profile'
        verbose_name_plural = 'Customer Profiles'

    def __str__(self):
        return f'Profile for {self.user.username}'

    @property
    def has_saved_address(self):
        return bool(
            (self.shipping_address or '').strip()
            or (self.city or '').strip()
            or (self.zip_code or '').strip()
        )

    @property
    def has_coordinates(self):
        return self.latitude is not None and self.longitude is not None

    @property
    def location_summary(self):
        parts = [p for p in (self.city.strip(), self.state.strip()) if p]
        base = ', '.join(parts)
        if base and self.zip_code.strip():
            return f'{base} — {self.zip_code.strip()}'
        return base or self.location_label.strip() or self.zip_code.strip()


class SavedAddress(models.Model):
    LABEL_HOME = 'Home'
    LABEL_WORK = 'Work'
    LABEL_OTHER = 'Other'
    LABEL_CHOICES = (
        (LABEL_HOME, 'Home'),
        (LABEL_WORK, 'Work'),
        (LABEL_OTHER, 'Other'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='saved_addresses')
    label = models.CharField(max_length=20, choices=LABEL_CHOICES, default=LABEL_HOME)
    full_name = models.CharField(max_length=150)
    phone_number = models.CharField(max_length=15)
    alternate_phone = models.CharField(max_length=15, blank=True, default='')
    shipping_address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100, blank=True, default='')
    zip_code = models.CharField(max_length=10)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_default', '-updated_at', '-id']
        verbose_name = 'Saved Address'
        verbose_name_plural = 'Saved Addresses'

    def __str__(self):
        return f'{self.label} — {self.full_name} ({self.city} {self.zip_code})'

    @property
    def has_coordinates(self):
        return self.latitude is not None and self.longitude is not None

    def sync_to_profile(self):
        """Mirror this default address to CustomerProfile so header & checkout stay in sync."""
        profile, _ = CustomerProfile.objects.get_or_create(user=self.user)
        profile.phone_number = self.phone_number
        profile.shipping_address = self.shipping_address
        profile.city = self.city
        profile.state = self.state
        profile.zip_code = self.zip_code
        parts = [p for p in (self.city, self.state) if p]
        profile.location_label = ', '.join(parts)
        if self.latitude is not None and self.longitude is not None:
            profile.latitude = self.latitude
            profile.longitude = self.longitude
        profile.save()
        return profile


class WishlistItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='wishlist_items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='wishlisted_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'product'],
                name='unique_user_wishlist_product',
            ),
        ]

    def __str__(self):
        return f'{self.user.username} saved {self.product.name}'


class ProductInteraction(models.Model):
    """Lightweight behavioral browsing history per shopper × product for real-time AI recommendations."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='product_interactions')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='user_interactions')
    view_count = models.PositiveIntegerField(default=1)
    first_viewed_at = models.DateTimeField(auto_now_add=True)
    last_viewed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-last_viewed_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'product'],
                name='unique_user_product_interaction',
            ),
        ]
        indexes = [
            models.Index(fields=['user', '-last_viewed_at']),
            models.Index(fields=['product', '-last_viewed_at']),
        ]

    def __str__(self):
        return f'{self.user.username} viewed {self.product.name} ({self.view_count}x)'


class AdminNotification(models.Model):
    """Persistent operational notifications for Admin Studio bell center."""

    CAT_ORDER = 'order'
    CAT_INVENTORY = 'inventory'
    CAT_REVIEW = 'review'
    CAT_CUSTOMER = 'customer'
    CAT_COUPON = 'coupon'
    CAT_TASK = 'task'
    CATEGORY_CHOICES = (
        (CAT_ORDER, 'Orders'),
        (CAT_INVENTORY, 'Inventory'),
        (CAT_REVIEW, 'Reviews'),
        (CAT_CUSTOMER, 'Customers'),
        (CAT_COUPON, 'Promo Codes'),
        (CAT_TASK, 'Tasks'),
    )

    SEV_INFO = 'info'
    SEV_SUCCESS = 'success'
    SEV_WARNING = 'warning'
    SEV_DANGER = 'danger'
    SEVERITY_CHOICES = (
        (SEV_INFO, 'Info'),
        (SEV_SUCCESS, 'Success'),
        (SEV_WARNING, 'Warning'),
        (SEV_DANGER, 'Urgent'),
    )

    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default=CAT_TASK)
    severity = models.CharField(max_length=12, choices=SEVERITY_CHOICES, default=SEV_INFO)
    title = models.CharField(max_length=160)
    message = models.CharField(max_length=320, blank=True, default='')
    action_url = models.CharField(max_length=255, blank=True, default='')
    action_label = models.CharField(max_length=40, blank=True, default='View')
    related_product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='admin_notifications',
    )
    related_order = models.ForeignKey(
        Order,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='admin_notifications',
    )
    dedupe_key = models.CharField(max_length=120, blank=True, default='', db_index=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['is_read', '-created_at', '-id']
        indexes = [
            models.Index(fields=['is_read', '-created_at']),
            models.Index(fields=['category', 'is_read']),
        ]

    def __str__(self):
        state = 'Read' if self.is_read else 'Unread'
        return f'[{state}] {self.title}'


class MobileAuthToken(models.Model):
    """Lightweight Bearer auth token for the DesiKart Expo mobile app (zero extra pip packages)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mobile_tokens')
    key = models.CharField(max_length=64, unique=True, db_index=True)
    device_name = models.CharField(max_length=120, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Mobile token for {self.user.username} ({self.device_name or "device"})'


class Coupon(models.Model):
    TYPE_PERCENT = 'percent'
    TYPE_FIXED = 'fixed'
    DISCOUNT_TYPE_CHOICES = (
        (TYPE_PERCENT, 'Percentage (%)'),
        (TYPE_FIXED, 'Flat Amount (₹)'),
    )

    code = models.CharField(max_length=40, unique=True)
    description = models.CharField(max_length=200, blank=True, default='')
    discount_type = models.CharField(
        max_length=12,
        choices=DISCOUNT_TYPE_CHOICES,
        default=TYPE_PERCENT,
    )
    discount_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    min_order_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    max_discount_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    max_uses = models.PositiveIntegerField(null=True, blank=True)
    used_count = models.PositiveIntegerField(default=0)
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(
                condition=Q(discount_value__gt=0),
                name='coupon_discount_value_gt_zero',
            ),
            models.CheckConstraint(
                condition=Q(min_order_amount__gte=0),
                name='coupon_min_order_gte_zero',
            ),
        ]

    def clean(self):
        super().clean()
        if self.code:
            self.code = self.code.strip().upper()
        if self.discount_type == self.TYPE_PERCENT and self.discount_value is not None:
            if self.discount_value > Decimal('90.00'):
                raise ValidationError({'discount_value': 'Percentage discount cannot exceed 90%.'})
        if self.valid_from and self.valid_until and self.valid_until <= self.valid_from:
            raise ValidationError({'valid_until': 'Expiry date must be after start date.'})

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    @property
    def is_currently_valid(self):
        if not self.is_active:
            return False
        now = timezone.now()
        if self.valid_from and now < self.valid_from:
            return False
        if self.valid_until and now > self.valid_until:
            return False
        if self.max_uses is not None and self.used_count >= self.max_uses:
            return False
        return True

    def compute_discount(self, subtotal):
        subtotal = Decimal(subtotal)
        if subtotal <= Decimal('0.00'):
            return Decimal('0.00')
        if self.discount_type == self.TYPE_PERCENT:
            raw = (subtotal * self.discount_value / Decimal('100')).quantize(Decimal('0.01'))
            if self.max_discount_amount is not None:
                raw = min(raw, self.max_discount_amount)
        else:
            raw = self.discount_value
        return min(raw, subtotal).quantize(Decimal('0.01'))

    def __str__(self):
        if self.discount_type == self.TYPE_PERCENT:
            return f'{self.code} ({self.discount_value:.0f}% OFF)'
        return f'{self.code} (₹{self.discount_value:.0f} OFF)'


class AppRelease(models.Model):
    """Manage direct APK / OTA mobile app releases without Play Store publishing."""

    PLATFORM_ALL = 'all'
    PLATFORM_ANDROID = 'android'
    PLATFORM_IOS = 'ios'
    PLATFORM_CHOICES = [
        (PLATFORM_ALL, 'All Platforms'),
        (PLATFORM_ANDROID, 'Android APK'),
        (PLATFORM_IOS, 'iOS'),
    ]

    version = models.CharField(
        max_length=32,
        help_text='Semantic version string, e.g. 1.1.0',
    )
    build_number = models.PositiveIntegerField(
        default=1,
        help_text='Monotonically increasing build number (1, 2, 3...)',
    )
    platform = models.CharField(
        max_length=16,
        choices=PLATFORM_CHOICES,
        default=PLATFORM_ALL,
        db_index=True,
    )
    release_notes = models.TextField(
        blank=True,
        help_text="What's new in this update (shown inside the mobile app).",
    )
    apk_download_url = models.URLField(
        max_length=500,
        blank=True,
        help_text='Direct Android APK link (GitHub Releases, Drive, or hosted APK URL).',
    )
    ios_install_url = models.URLField(
        max_length=500,
        blank=True,
        help_text='Optional iOS TestFlight / direct install link.',
    )
    ota_channel = models.CharField(max_length=40, default='production')
    is_mandatory = models.BooleanField(
        default=False,
        help_text='Prompt users strongly to install this update.',
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-build_number', '-created_at']

    @staticmethod
    def parse_version(raw):
        parts = []
        for token in str(raw or '0').strip().lstrip('vV').split('.'):
            digits = ''.join(ch for ch in token if ch.isdigit())
            parts.append(int(digits) if digits else 0)
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts[:3])

    def __str__(self):
        return f'DesiKart v{self.version} (build {self.build_number} · {self.platform})'
