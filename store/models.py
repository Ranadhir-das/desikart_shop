from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count, Q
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
    def is_in_stock(self):
        return self.is_available and self.stock > 0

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


class Cart(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='cart')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Cart for {self.user.username}'

    @property
    def total_price(self):
        return sum((item.subtotal for item in self.items.select_related('product').all()), Decimal('0.00'))

    @property
    def total_items(self):
        return sum(item.quantity for item in self.items.all())


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['cart', 'product'], name='unique_cart_product'),
            models.CheckConstraint(condition=Q(quantity__gte=1), name='cartitem_quantity_gte_1'),
        ]

    def __str__(self):
        return f'{self.quantity} x {self.product.name}'

    @property
    def subtotal(self):
        return self.product.effective_price * self.quantity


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
    product_name = models.CharField(max_length=200, blank=True)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )

    def save(self, *args, **kwargs):
        if self.product and not self.product_name:
            self.product_name = self.product.name
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        if self.product:
            return self.product.name
        return self.product_name or 'Deleted Product'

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
