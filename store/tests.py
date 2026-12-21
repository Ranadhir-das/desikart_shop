from decimal import Decimal
import io
import json
import shutil
import tempfile
import time
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from store.evaluation import evaluate_all_algorithms
from store.forms import validate_uploaded_image
from store.models import (
    AdminNotification,
    Cart,
    CartItem,
    Category,
    Coupon,
    CustomerProfile,
    Order,
    OrderItem,
    Product,
    ProductInteraction,
    ProductVariant,
    Review,
    SavedAddress,
    WishlistItem,
)
from store.services.auth_service import (
    SESSION_OTP_ATTEMPTS_KEY,
    SESSION_OTP_EXPIRES_KEY,
)
from store.services.recommendations import (
    get_budget_based_recommendations,
    get_cart_recommendations,
    get_collaborative_recommendations,
    get_complementary_pairings,
    get_content_based_recommendations,
    get_frequently_bought_together,
    get_hybrid_recommendations,
    get_user_budget_profile,
)


class StoreTestMixin:
    @classmethod
    def create_category(cls, name='Clothes'):
        return Category.objects.create(name=name)

    @classmethod
    def create_product(
        cls,
        category,
        name='Classic Cotton Shirt',
        price=Decimal('999.00'),
        discount_price=Decimal('699.00'),
        stock=5,
        is_available=True,
        description='Soft breathable cotton shirt for everyday wear.',
    ):
        return Product.objects.create(
            category=category,
            name=name,
            description=description,
            price=price,
            discount_price=discount_price,
            stock=stock,
            is_available=is_available,
            image='products/test.jpg',
        )


class ModelIntegrityTests(StoreTestMixin, TestCase):
    def test_duplicate_names_generate_unique_slugs(self):
        cat1 = self.create_category('Personal Care')
        cat2 = self.create_category('Personal Care')
        self.assertEqual(cat1.slug, 'personal-care')
        self.assertEqual(cat2.slug, 'personal-care-2')

        p1 = self.create_product(cat1, name='Herbal Face Wash')
        p2 = self.create_product(cat1, name='Herbal Face Wash')
        self.assertEqual(p1.slug, 'herbal-face-wash')
        self.assertEqual(p2.slug, 'herbal-face-wash-2')

    def test_product_discount_constraint_and_properties(self):
        cat = self.create_category()
        p = self.create_product(cat, price=Decimal('1000.00'), discount_price=Decimal('750.00'))
        self.assertEqual(p.effective_price, Decimal('750.00'))
        self.assertEqual(p.discount_percentage, 25)
        self.assertTrue(p.is_in_stock)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_product(
                    cat,
                    name='Bad Discount',
                    price=Decimal('500.00'),
                    discount_price=Decimal('600.00'),
                )

    def test_review_uniqueness_and_star_bounds(self):
        cat = self.create_category()
        product = self.create_product(cat)
        user = User.objects.create_user(username='buyer', email='buyer@example.com', password='StrongPassword123!')

        Review.objects.create(product=product, user=user, stars=4, review_text='Good quality')

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Review.objects.create(product=product, user=user, stars=5, review_text='Duplicate review')

        other = User.objects.create_user(username='buyer2', email='buyer2@example.com', password='StrongPassword123!')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Review.objects.create(product=product, user=other, stars=9, review_text='Invalid stars')

    def test_rating_stats_annotation(self):
        cat = self.create_category()
        product = self.create_product(cat)
        u1 = User.objects.create_user(username='u1', password='StrongPassword123!')
        u2 = User.objects.create_user(username='u2', password='StrongPassword123!')
        Review.objects.create(product=product, user=u1, stars=5, review_text='Great')
        Review.objects.create(product=product, user=u2, stars=4, review_text='Nice')

        annotated = Product.objects.with_rating_stats().get(pk=product.pk)
        with self.assertNumQueries(0):
            self.assertEqual(annotated.average_rating, 4.5)
            self.assertEqual(annotated.total_reviews, 2)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AuthAndOTPFlowTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_legacy_register_redirects_to_otp_signup(self):
        response = self.client.get(reverse('register'))
        self.assertRedirects(response, reverse('send_signup_otp'))

    def test_login_with_email_or_username_and_safe_next_redirect(self):
        User.objects.create_user(
            username='ranadhir',
            email='ranadhir@example.com',
            password='StrongPassword123!',
            first_name='Ranadhir',
        )

        # Login with email + valid local next URL
        res = self.client.post(
            reverse('user_login'),
            {'username': 'ranadhir@example.com', 'password': 'StrongPassword123!', 'next': '/cart/'},
        )
        self.assertRedirects(res, '/cart/')

        # Logout requires POST (GET rejected with 405)
        self.assertEqual(self.client.get(reverse('user_logout')).status_code, 405)
        logout_res = self.client.post(reverse('user_logout'))
        self.assertRedirects(logout_res, reverse('home'))

        # Open redirect blocked -> falls back to home
        evil_res = self.client.post(
            reverse('user_login'),
            {'username': 'ranadhir', 'password': 'StrongPassword123!', 'next': 'https://evil.example/phish'},
        )
        self.assertRedirects(evil_res, reverse('home'))

    def test_otp_signup_end_to_end_and_auto_login(self):
        res = self.client.post(
            reverse('send_signup_otp'),
            {'email': 'newshopper@example.com'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['status'], 'success')
        self.assertEqual(len(mail.outbox), 1)

        # Extract 6-digit OTP from email body
        import re
        otp_match = re.search(r'\b(\d{6})\b', mail.outbox[0].body)
        self.assertIsNotNone(otp_match)
        otp_code = otp_match.group(1)

        # Weak password rejected by Django password validators
        weak_res = self.client.post(
            reverse('verify_and_register'),
            {'otp': otp_code, 'name': 'New Shopper', 'password': '123'},
        )
        self.assertEqual(weak_res.status_code, 200)
        self.assertFalse(User.objects.filter(email='newshopper@example.com').exists())

        # Valid password succeeds and logs user in immediately
        ok_res = self.client.post(
            reverse('verify_and_register'),
            {'otp': otp_code, 'name': 'New Shopper', 'password': 'ValidPassword#2026'},
        )
        self.assertRedirects(ok_res, reverse('home'))
        self.assertTrue(User.objects.filter(email='newshopper@example.com').exists())
        self.assertIn('_auth_user_id', self.client.session)

    def test_otp_expiry_and_attempt_lockout(self):
        self.client.post(
            reverse('send_signup_otp'),
            {'email': 'lockout@example.com'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        # Cooldown blocks immediate re-send
        second = self.client.post(
            reverse('send_signup_otp'),
            {'email': 'lockout@example.com'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(second.status_code, 400)

        # Force expiration
        session = self.client.session
        session[SESSION_OTP_EXPIRES_KEY] = time.time() - 5
        session.save()

        expired_res = self.client.post(
            reverse('verify_and_register'),
            {'otp': '000000', 'name': 'User Name', 'password': 'ValidPassword#2026'},
        )
        self.assertRedirects(expired_res, reverse('send_signup_otp'))

        # Verify lockout on max failed attempts
        self.client.post(
            reverse('send_signup_otp'),
            {'email': 'attempts@example.com'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        session = self.client.session
        session[SESSION_OTP_ATTEMPTS_KEY] = 4
        session.save()

        lockout_res = self.client.post(
            reverse('verify_and_register'),
            {'otp': '000000', 'name': 'User Name', 'password': 'ValidPassword#2026'},
        )
        self.assertRedirects(lockout_res, reverse('send_signup_otp'))


class CartCheckoutAndOrderLifecycleTests(StoreTestMixin, TestCase):
    def setUp(self):
        self.cat = self.create_category('Clothes')
        self.product = self.create_product(self.cat, stock=2)
        self.user = User.objects.create_user(
            username='shopper',
            email='shopper@example.com',
            password='StrongPassword123!',
        )
        self.staff = User.objects.create_user(
            username='manager',
            email='manager@example.com',
            password='StrongPassword123!',
            is_staff=True,
        )
        self.client.force_login(self.user)

    def test_cart_mutations_require_post_and_enforce_stock(self):
        add_url = reverse('add_to_cart', args=[self.product.id])
        self.assertEqual(self.client.get(add_url).status_code, 405)

        self.client.post(add_url)
        self.client.post(add_url)
        item = CartItem.objects.get(cart__user=self.user, product=self.product)
        self.assertEqual(item.quantity, 2)

        # Exceeding stock is rejected without raising quantity above 2
        self.client.post(add_url)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 2)

        # GET on update_cart_quantity rejected
        inc_url = reverse('update_cart_quantity', args=[item.id, 'increment'])
        self.assertEqual(self.client.get(inc_url).status_code, 405)
        self.client.post(inc_url)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 2)

        # Decrement works via POST
        self.client.post(reverse('update_cart_quantity', args=[item.id, 'decrement']))
        item.refresh_from_db()
        self.assertEqual(item.quantity, 1)

    def test_checkout_validates_fields_deducts_stock_and_cancel_restores_stock(self):
        self.client.post(reverse('add_to_cart', args=[self.product.id]))

        # Invalid phone & pincode rejected without creating an order
        bad_res = self.client.post(
            reverse('checkout'),
            {
                'full_name': 'A',
                'phone_number': '123',
                'shipping_address': 'Short',
                'city': 'Asansol',
                'pincode': '12',
            },
        )
        self.assertEqual(bad_res.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)

        # Valid checkout creates order, deducts stock, and clears cart
        ok_res = self.client.post(
            reverse('checkout'),
            {
                'full_name': 'Test Buyer',
                'phone_number': '9876543210',
                'shipping_address': '12 Railway Colony Main Road',
                'city': 'Asansol',
                'pincode': '713301',
            },
        )
        self.assertRedirects(ok_res, reverse('profile'))
        self.assertEqual(Order.objects.count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 1)
        self.assertEqual(CartItem.objects.filter(cart__user=self.user).count(), 0)

        order = Order.objects.first()
        self.assertEqual(order.items.first().product_name, self.product.name)

        # Staff cancels order -> stock is restored back to 2
        self.client.force_login(self.staff)
        cancel_res = self.client.post(
            reverse('update_order_status', args=[order.id]),
            {'status': Order.STATUS_CANCELLED},
        )
        self.assertRedirects(cancel_res, reverse('admin_orders_dashboard'))
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 2)

    def test_deleted_product_does_not_crash_profile_or_admin_dashboard(self):
        order = Order.objects.create(
            user=self.user,
            full_name='Test Buyer',
            phone_number='9876543210',
            shipping_address='12 Station Road',
            city='Asansol',
            pincode='713301',
            total_amount=Decimal('699.00'),
        )
        OrderItem.objects.create(
            order=order,
            product=self.product,
            quantity=1,
            price=Decimal('699.00'),
        )
        product_name = self.product.name
        self.product.delete()

        # Customer profile renders safely with preserved snapshot name
        profile_res = self.client.get(reverse('profile'))
        self.assertEqual(profile_res.status_code, 200)
        self.assertContains(profile_res, product_name)

        # Admin dashboard renders safely and escapes XSS category names via json_script
        Category.objects.create(name="Men's </script><script>alert(1)</script>")
        self.client.force_login(self.staff)
        dash_res = self.client.get(reverse('admin_orders_dashboard'))
        self.assertEqual(dash_res.status_code, 200)
        self.assertContains(dash_res, product_name)
        self.assertNotContains(dash_res, '<script>alert(1)</script>')


class ReviewAndRecommendationTests(StoreTestMixin, TestCase):
    def setUp(self):
        cache.clear()
        self.cat_clothes = self.create_category('Clothes')
        self.cat_care = self.create_category('Personal Care')
        self.p1 = self.create_product(
            self.cat_clothes,
            name='Blue Cotton Polo Shirt',
            description='Breathable cotton polo shirt for summer.',
        )
        self.p2 = self.create_product(
            self.cat_clothes,
            name='Grey Cotton Formal Shirt',
            description='Classic cotton formal shirt tailored fit.',
        )
        self.p3 = self.create_product(
            self.cat_care,
            name='Sandalwood Saffron Face Wash',
            description='Herbal face cleanser with natural sandalwood.',
        )
        self.u1 = User.objects.create_user(username='alice', password='StrongPassword123!')
        self.u2 = User.objects.create_user(username='bob', password='StrongPassword123!')

    def test_verified_buyer_review_and_update_without_duplicates(self):
        self.client.force_login(self.u1)
        url = reverse('add_review', args=[self.p1.id])

        # Unverified buyer cannot review
        self.client.post(url, {'stars': 5, 'review_text': 'Trying before buying'})
        self.assertEqual(Review.objects.count(), 0)

        # Delivered order enables review
        order = Order.objects.create(
            user=self.u1,
            full_name='Alice',
            phone_number='9876543210',
            shipping_address='10 Park Street',
            city='Kolkata',
            pincode='700016',
            total_amount=self.p1.effective_price,
            status=Order.STATUS_DELIVERED,
        )
        OrderItem.objects.create(order=order, product=self.p1, quantity=1, price=self.p1.effective_price)

        # Invalid star rating rejected
        self.client.post(url, {'stars': 99, 'review_text': 'Out of bounds'})
        self.assertEqual(Review.objects.count(), 0)

        # Valid review created, then updated cleanly on second submission
        self.client.post(url, {'stars': 4, 'review_text': 'Comfortable fabric!'})
        self.assertEqual(Review.objects.count(), 1)
        self.client.post(url, {'stars': 5, 'review_text': 'Updated: love this shirt!'})
        self.assertEqual(Review.objects.count(), 1)
        self.assertEqual(Review.objects.first().stars, 5)

    def test_content_collaborative_and_hybrid_recommendations(self):
        # Content-based ranks the other cotton shirt above the face wash
        similar = get_content_based_recommendations(self.p1, num_recommendations=2)
        self.assertEqual(similar[0].id, self.p2.id)

        # Collaborative filtering works from purchase signals even with zero reviews
        o1 = Order.objects.create(
            user=self.u1,
            full_name='Alice',
            phone_number='9876543210',
            shipping_address='Street 1',
            city='Kolkata',
            pincode='700001',
            total_amount=self.p1.effective_price,
        )
        OrderItem.objects.create(order=o1, product=self.p1, quantity=1, price=self.p1.effective_price)

        o2 = Order.objects.create(
            user=self.u2,
            full_name='Bob',
            phone_number='9876543211',
            shipping_address='Street 2',
            city='Kolkata',
            pincode='700002',
            total_amount=self.p1.effective_price + self.p3.effective_price,
        )
        OrderItem.objects.create(order=o2, product=self.p1, quantity=1, price=self.p1.effective_price)
        OrderItem.objects.create(order=o2, product=self.p3, quantity=1, price=self.p3.effective_price)

        collab = get_collaborative_recommendations(self.u1, num_recommendations=2)
        self.assertEqual(collab[0].id, self.p3.id)
        self.assertEqual(len(collab), 2)

        # Excluding p3 deduplicates across shelves cleanly
        collab_excl = get_collaborative_recommendations(
            self.u1, num_recommendations=2, exclude_products=[self.p3]
        )
        self.assertNotIn(self.p3.id, [p.id for p in collab_excl])

        # Hybrid fallback works for anonymous cold-start visitors
        from django.contrib.auth.models import AnonymousUser
        cold = get_hybrid_recommendations(AnonymousUser(), num_recommendations=3)
        self.assertEqual(len(cold), 3)


class StorefrontSmokeTests(StoreTestMixin, TestCase):
    def setUp(self):
        self.cat = self.create_category('Clothes')
        self.product = self.create_product(self.cat, stock=4)
        self.out_of_stock = self.create_product(self.cat, name='Sold Out Jacket', stock=0)
        self.staff = User.objects.create_user(
            username='adminuser',
            email='admin@example.com',
            password='StrongPassword123!',
            is_staff=True,
        )

    def test_all_primary_pages_render_without_errors(self):
        # Public pages
        for url in [
            reverse('home'),
            f"{reverse('home')}?category={self.cat.slug}",
            f"{reverse('home')}?search_query=Cotton",
            reverse('product_detail', args=[self.product.id]),
            reverse('product_detail', args=[self.out_of_stock.id]),
            reverse('about_us'),
            reverse('contact_us'),
            reverse('user_login'),
            reverse('send_signup_otp'),
            reverse('password_reset'),
        ]:
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200, f'Failed to render {url}')

        # Out-of-stock Buy Now redirects cleanly instead of proceeding to checkout
        self.client.force_login(self.staff)
        oos_res = self.client.get(reverse('buy_now', args=[self.out_of_stock.id]))
        self.assertRedirects(oos_res, reverse('product_detail', args=[self.out_of_stock.id]))

        # Authenticated + Staff pages
        self.client.post(reverse('add_to_cart', args=[self.product.id]))
        for url in [
            reverse('cart_detail'),
            reverse('checkout'),
            f"{reverse('checkout')}?buy_now={self.product.id}",
            reverse('profile'),
            reverse('admin_orders_dashboard'),
            reverse('admin_products_list'),
            reverse('admin_product_create'),
            reverse('admin_product_edit', args=[self.product.id]),
            reverse('admin_categories_manage'),
            reverse('admin_customers_list'),
            reverse('admin_reviews_list'),
            reverse('admin_coupons_manage'),
            reverse('admin_recommendations_analytics'),
            reverse('wishlist_detail'),
        ]:
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200, f'Failed to render {url}')


def _make_test_image(name='sample.png', color=(27, 107, 70)):
    buf = io.BytesIO()
    Image.new('RGB', (40, 40), color=color).save(buf, format='PNG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')


class MultiImageGalleryAndEnhancedFlowTests(StoreTestMixin, TestCase):
    def setUp(self):
        self._media_dir = tempfile.mkdtemp(prefix='desikart_test_media_')
        self._override = override_settings(MEDIA_ROOT=self._media_dir)
        self._override.enable()
        self.addCleanup(self._override.disable)
        self.addCleanup(lambda: shutil.rmtree(self._media_dir, ignore_errors=True))

        self.cat = self.create_category('Clothes')
        self.p_cheap = self.create_product(
            self.cat,
            name='Cotton Tee',
            price=Decimal('499.00'),
            discount_price=Decimal('399.00'),
            stock=5,
        )
        self.p_expensive = self.create_product(
            self.cat,
            name='Linen Overshirt',
            price=Decimal('1999.00'),
            discount_price=None,
            stock=0,
        )
        self.shopper = User.objects.create_user(
            username='flowbuyer',
            email='flowbuyer@example.com',
            password='StrongPassword123!',
        )
        self.staff = User.objects.create_user(
            username='studioadmin',
            email='studioadmin@example.com',
            password='StrongPassword123!',
            is_staff=True,
        )

    def test_catalog_sorting_and_in_stock_filter(self):
        res_asc = self.client.get(f"{reverse('home')}?sort=price_asc")
        self.assertEqual(res_asc.status_code, 200)
        names_asc = [p.name for p in res_asc.context['products']]
        self.assertEqual(names_asc, ['Cotton Tee', 'Linen Overshirt'])

        res_in_stock = self.client.get(f"{reverse('home')}?in_stock=1")
        names_stock = [p.name for p in res_in_stock.context['products']]
        self.assertEqual(names_stock, ['Cotton Tee'])

        res_under_500 = self.client.get(f"{reverse('home')}?max_price=500")
        self.assertEqual([p.name for p in res_under_500.context['products']], ['Cotton Tee'])

        res_above_1000 = self.client.get(f"{reverse('home')}?min_price=1000")
        self.assertEqual([p.name for p in res_above_1000.context['products']], ['Linen Overshirt'])

    def test_ajax_cart_drawer_and_quantity_buy_now_and_customer_cancel(self):
        # Anonymous cart summary returns authenticated=False with empty guest cart
        anon = self.client.get(reverse('cart_summary_json'))
        self.assertEqual(anon.status_code, 200)
        self.assertFalse(anon.json()['authenticated'])
        self.assertEqual(anon.json()['cart_count'], 0)

        # Anonymous AJAX add-to-cart populates guest session cart (200 OK!)
        guest_add = self.client.post(
            reverse('add_to_cart', args=[self.p_cheap.id]),
            {'quantity': 1},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(guest_add.status_code, 200)
        self.assertEqual(guest_add.json()['cart_count'], 1)
        self.assertEqual(self.client.get(reverse('cart_detail')).status_code, 200)

        # Logging in automatically merges guest session cart into DB Cart!
        self.client.login(username='flowbuyer', password='StrongPassword123!')
        merged_item = CartItem.objects.get(cart__user=self.shopper, product=self.p_cheap)
        self.assertEqual(merged_item.quantity, 1)

        # Authenticated AJAX add increments DB cart to 2
        add_res = self.client.post(
            reverse('add_to_cart', args=[self.p_cheap.id]),
            {'quantity': 1},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(add_res.status_code, 200)
        payload = add_res.json()
        self.assertEqual(payload['cart_count'], 2)
        self.assertEqual(len(payload['items']), 1)

        # Quantity-aware Buy Now checkout
        checkout_res = self.client.post(
            reverse('checkout'),
            {
                'buy_now': self.p_cheap.id,
                'qty': 2,
                'full_name': 'Flow Buyer',
                'phone_number': '9876543210',
                'shipping_address': '42 MG Road',
                'city': 'Kolkata',
                'pincode': '700001',
            },
        )
        self.assertRedirects(checkout_res, reverse('profile'))
        self.p_cheap.refresh_from_db()
        self.assertEqual(self.p_cheap.stock, 3)

        order = Order.objects.get(user=self.shopper)
        self.assertEqual(order.items.first().quantity, 2)

        # Customer cancels Pending order -> stock restored back to 5
        cancel_res = self.client.post(reverse('cancel_my_order', args=[order.id]))
        self.assertRedirects(cancel_res, reverse('profile'))
        order.refresh_from_db()
        self.p_cheap.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)
        self.assertEqual(self.p_cheap.stock, 5)

    def test_admin_product_studio_multi_image_upload_display_and_delete(self):
        # Non-staff blocked from product studio
        self.client.force_login(self.shopper)
        blocked = self.client.get(reverse('admin_products_list'))
        self.assertEqual(blocked.status_code, 302)

        # Staff creates product with cover + 2 extra gallery images in one submit
        self.client.force_login(self.staff)
        create_res = self.client.post(
            reverse('admin_product_create'),
            {
                'category': self.cat.id,
                'name': 'Handloom Indigo Kurta',
                'description': 'Soft woven indigo cotton kurta.',
                'price': '1499.00',
                'discount_price': '1199.00',
                'stock': 8,
                'is_available': 'on',
                'image': _make_test_image('cover.png', (27, 107, 70)),
                'gallery_images': [
                    _make_test_image('angle1.png', (185, 78, 34)),
                    _make_test_image('angle2.png', (60, 60, 60)),
                ],
            },
        )
        product = Product.objects.get(name='Handloom Indigo Kurta')
        self.assertRedirects(create_res, reverse('admin_product_edit', args=[product.id]))
        self.assertEqual(product.gallery_images.count(), 2)
        self.assertEqual(len(product.all_images), 3)
        self.assertIsNotNone(product.secondary_image_url)

        # Product detail page renders all 3 gallery images in JSON + thumbnails
        pdp_res = self.client.get(reverse('product_detail', args=[product.id]))
        self.assertEqual(pdp_res.status_code, 200)
        self.assertEqual(len(pdp_res.context['gallery_images']), 3)
        self.assertContains(pdp_res, 'pdp-gallery-json')
        self.assertContains(pdp_res, '1 / 3')

        # Staff deletes one gallery image safely
        extra_img = product.gallery_images.first()
        del_res = self.client.post(
            reverse('admin_product_image_delete', args=[product.id, extra_img.id])
        )
        self.assertRedirects(del_res, reverse('admin_product_edit', args=[product.id]))
        self.assertEqual(product.gallery_images.count(), 1)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class SMTPNotificationTests(StoreTestMixin, TestCase):
    def setUp(self):
        self.cat = self.create_category('Electronics')
        self.product = self.create_product(
            self.cat,
            name='Studio ANC Headphones',
            price=Decimal('4999.00'),
            discount_price=Decimal('3999.00'),
            stock=6,
        )
        self.shopper = User.objects.create_user(
            username='alertuser',
            email='alertuser@example.com',
            password='StrongPassword123!',
            first_name='Aarav',
        )
        self.staff = User.objects.create_user(
            username='opsstaff',
            email='opsstaff@example.com',
            password='StrongPassword123!',
            is_staff=True,
        )

    def test_price_drop_alert_notifies_cart_owners_and_ignores_stock_or_increase(self):
        cart = Cart.objects.create(user=self.shopper)
        CartItem.objects.create(cart=cart, product=self.product, quantity=1)
        mail.outbox.clear()

        # Stock-only update must NOT trigger price drop email
        with self.captureOnCommitCallbacks(execute=True):
            self.product.stock = 5
            self.product.save(update_fields=['stock', 'updated_at'])
        self.assertEqual(len(mail.outbox), 0)

        # Price increase must NOT trigger email
        with self.captureOnCommitCallbacks(execute=True):
            self.product.discount_price = Decimal('4299.00')
            self.product.save()
        self.assertEqual(len(mail.outbox), 0)

        # Price drop triggers HTML + text email to cart owner
        with self.captureOnCommitCallbacks(execute=True):
            self.product.discount_price = Decimal('2999.00')
            self.product.save()
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ['alertuser@example.com'])
        self.assertIn('Price Drop Alert', msg.subject)
        self.assertIn('2999.00', msg.body)
        self.assertEqual(len(msg.alternatives), 1)
        self.assertEqual(msg.alternatives[0][1], 'text/html')

    def test_order_confirmation_status_update_and_cancel_emails(self):
        self.client.force_login(self.shopper)
        self.client.post(reverse('add_to_cart', args=[self.product.id]))
        mail.outbox.clear()

        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                reverse('checkout'),
                {
                    'full_name': 'Aarav Sen',
                    'phone_number': '9876543210',
                    'shipping_address': '44 Park Lane',
                    'city': 'Kolkata',
                    'pincode': '700016',
                    'save_to_profile': 'on',
                },
            )
        self.assertRedirects(res, reverse('profile'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Order Confirmed', mail.outbox[0].subject)

        order = Order.objects.get(user=self.shopper)
        mail.outbox.clear()

        # Staff ships order -> Shipped HTML email sent
        self.client.force_login(self.staff)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                reverse('update_order_status', args=[order.id]),
                {'status': Order.STATUS_SHIPPED},
            )
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Order Shipped', mail.outbox[0].subject)

        # Deleted product does not break cancellation email
        self.product.delete()
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                reverse('update_order_status', args=[order.id]),
                {'status': Order.STATUS_CANCELLED},
            )
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Order Cancelled', mail.outbox[0].subject)
        self.assertIn('Studio ANC Headphones', mail.outbox[0].body)


class AdvancedRecommendationsAndEvaluationTests(StoreTestMixin, TestCase):
    def setUp(self):
        cache.clear()
        self.cat_tech = self.create_category('Electronics')
        self.cat_home = self.create_category('Home & Kitchen')
        self.p_bought = self.create_product(
            self.cat_tech,
            name='Wireless Mouse',
            price=Decimal('1000.00'),
            discount_price=Decimal('900.00'),
        )
        self.p_budget_match = self.create_product(
            self.cat_tech,
            name='USB-C Hub',
            price=Decimal('950.00'),
            discount_price=None,
        )
        self.p_budget_far = self.create_product(
            self.cat_tech,
            name='4K Cinema Projector',
            price=Decimal('25000.00'),
            discount_price=None,
        )
        self.p_bundle = self.create_product(
            self.cat_home,
            name='Insulated Steel Flask',
            price=Decimal('799.00'),
            discount_price=Decimal('699.00'),
        )
        self.buyer = User.objects.create_user(username='budgeter', password='StrongPassword123!')
        self.staff = User.objects.create_user(
            username='recadmin', password='StrongPassword123!', is_staff=True
        )

    def test_budget_and_frequently_bought_together_and_evaluation(self):
        order = Order.objects.create(
            user=self.buyer,
            full_name='Budget Buyer',
            phone_number='9876543210',
            shipping_address='12 Lake Road',
            city='Kolkata',
            pincode='700029',
            total_amount=Decimal('1599.00'),
            status=Order.STATUS_DELIVERED,
        )
        OrderItem.objects.create(order=order, product=self.p_bought, quantity=1, price=Decimal('900.00'))
        OrderItem.objects.create(order=order, product=self.p_bundle, quantity=1, price=Decimal('699.00'))

        # Cancelled order with expensive product should NOT influence FBT or budget
        cancelled = Order.objects.create(
            user=self.buyer,
            full_name='Budget Buyer',
            phone_number='9876543210',
            shipping_address='12 Lake Road',
            city='Kolkata',
            pincode='700029',
            total_amount=Decimal('25000.00'),
            status=Order.STATUS_CANCELLED,
        )
        OrderItem.objects.create(order=cancelled, product=self.p_bought, quantity=1, price=Decimal('900.00'))
        OrderItem.objects.create(order=cancelled, product=self.p_budget_far, quantity=1, price=Decimal('25000.00'))

        # Budget-based ranks ₹950 USB-C Hub ahead of ₹25,000 projector and excludes purchased mouse
        budget_recs = get_budget_based_recommendations(self.buyer, num_recommendations=4)
        self.assertEqual(budget_recs[0].id, self.p_budget_match.id)
        self.assertNotIn(self.p_bought.id, [p.id for p in budget_recs])

        # Frequently bought together returns the co-purchased flask and ignores cancelled projector
        fbt = get_frequently_bought_together(self.p_bought, num_recommendations=4)
        self.assertEqual([p.id for p in fbt], [self.p_bundle.id])

        # Evaluation suite scores all 5 algorithms cleanly
        report = evaluate_all_algorithms(num_recommendations=4)
        self.assertEqual(len(report['algorithms']), 5)
        for row in report['algorithms']:
            self.assertGreaterEqual(row['coverage'], 0.0)
            self.assertGreaterEqual(row['avg_time_ms'], 0.0)

        # Admin recommendations view works for staff and supports cache refresh
        self.client.force_login(self.staff)
        get_res = self.client.get(reverse('admin_recommendations_analytics'))
        self.assertEqual(get_res.status_code, 200)
        self.assertContains(get_res, 'Category &amp; Budget-Based')
        post_res = self.client.post(
            reverse('admin_recommendations_analytics'), {'action': 'refresh_cache'}
        )
        self.assertRedirects(post_res, reverse('admin_recommendations_analytics'))


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class ProfileAddressAutocompleteAndStaticPagesTests(StoreTestMixin, TestCase):
    def setUp(self):
        self.cat = self.create_category('Footwear')
        self.p1 = self.create_product(self.cat, name='Mesh Running Sneakers', stock=4)
        self.p_hidden = self.create_product(
            self.cat, name='Mesh Hidden Prototype', stock=4, is_available=False
        )
        self.user = User.objects.create_user(
            username='savedaddr',
            email='savedaddr@example.com',
            password='StrongPassword123!',
        )

    def test_profile_address_save_does_not_mutate_historical_orders_and_autofills_checkout(self):
        old_order = Order.objects.create(
            user=self.user,
            full_name='Old Name',
            phone_number='9111111111',
            shipping_address='Old Street 1',
            city='Asansol',
            pincode='713301',
            total_amount=Decimal('699.00'),
        )
        self.client.force_login(self.user)

        res = self.client.post(
            reverse('update_profile_address'),
            {
                'full_name': 'Priya Das',
                'phone_number': '9876543210',
                'shipping_address': '88 Salt Lake Sector V',
                'city': 'Kolkata',
                'state': 'West Bengal',
                'zip_code': '700091',
            },
        )
        self.assertRedirects(res, reverse('profile'))

        profile = CustomerProfile.objects.get(user=self.user)
        self.assertEqual(profile.phone_number, '9876543210')
        self.assertEqual(profile.zip_code, '700091')

        # Historical order must remain untouched
        old_order.refresh_from_db()
        self.assertEqual(old_order.full_name, 'Old Name')
        self.assertEqual(old_order.phone_number, '9111111111')

        # Checkout auto-fills from saved CustomerProfile
        self.client.post(reverse('add_to_cart', args=[self.p1.id]))
        checkout_get = self.client.get(reverse('checkout'))
        self.assertEqual(checkout_get.status_code, 200)
        form = checkout_get.context['form']
        self.assertEqual(form.initial['full_name'], 'Priya Das')
        self.assertEqual(form.initial['phone_number'], '9876543210')
        self.assertEqual(form.initial['pincode'], '700091')

    def test_autocomplete_api_and_static_pages_and_custom_signup_username(self):
        # Short query returns empty results
        short_res = self.client.get(f"{reverse('autocomplete_suggestions')}?term=a")
        self.assertEqual(short_res.status_code, 200)
        self.assertEqual(short_res.json()['results'], [])

        # Valid query returns available matches only
        rich_res = self.client.get(f"{reverse('autocomplete_suggestions')}?term=Mesh")
        results = rich_res.json()['results']
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['name'], 'Mesh Running Sneakers')

        # Simple format compatibility
        simple_res = self.client.get(
            f"{reverse('autocomplete_suggestions')}?term=Mesh&format=simple"
        )
        self.assertEqual(simple_res.json(), ['Mesh Running Sneakers'])

        # Contact page accepts inquiry and sends email
        mail.outbox.clear()
        contact_res = self.client.post(
            reverse('contact_us'),
            {
                'name': 'Rohan Roy',
                'email': 'rohan@example.com',
                'subject': 'Bulk Order Query',
                'message': 'Hello DesiKart team, do you offer bulk corporate orders?',
            },
        )
        self.assertRedirects(contact_res, reverse('contact_us'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Bulk Order Query', mail.outbox[0].subject)

        # Custom username during OTP signup works & rejects taken username cleanly
        mail.outbox.clear()
        self.client.post(
            reverse('send_signup_otp'),
            {'email': 'customuser@example.com'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        import re
        otp_code = re.search(r'\b(\d{6})\b', mail.outbox[0].body).group(1)

        # Taken username rejected without losing session
        dup_res = self.client.post(
            reverse('verify_and_register'),
            {
                'otp': otp_code,
                'name': 'Custom Buyer',
                'username': 'savedaddr',
                'password': 'ValidPassword#2026',
            },
        )
        self.assertEqual(dup_res.status_code, 200)
        self.assertFalse(User.objects.filter(email='customuser@example.com').exists())

        # Fresh custom username succeeds
        ok_res = self.client.post(
            reverse('verify_and_register'),
            {
                'otp': otp_code,
                'name': 'Custom Buyer',
                'username': 'custom_desikart',
                'password': 'ValidPassword#2026',
            },
        )
        self.assertRedirects(ok_res, reverse('home'))
        created = User.objects.get(email='customuser@example.com')
        self.assertEqual(created.username, 'custom_desikart')
        self.assertTrue(CustomerProfile.objects.filter(user=created).exists())


class AdminStudioOperationsTests(StoreTestMixin, TestCase):
    def setUp(self):
        self.cat_used = self.create_category('Electronics')
        self.cat_empty = self.create_category('Empty Dept')
        self.product = self.create_product(
            self.cat_used,
            name='Studio Keyboard',
            price=Decimal('3499.00'),
            discount_price=Decimal('2699.00'),
            stock=2,
        )
        self.buyer = User.objects.create_user(
            username='crmbuyer',
            email='crmbuyer@example.com',
            password='StrongPassword123!',
            first_name='Meera',
        )
        CustomerProfile.objects.create(
            user=self.buyer,
            phone_number='9876543210',
            shipping_address='14 College Street',
            city='Kolkata',
            zip_code='700073',
        )
        self.staff = User.objects.create_user(
            username='opslead',
            email='opslead@example.com',
            password='StrongPassword123!',
            is_staff=True,
        )
        self.order = Order.objects.create(
            user=self.buyer,
            full_name='=Meera Sen',
            phone_number='9876543210',
            shipping_address='14 College Street',
            city='Kolkata',
            pincode='700073',
            total_amount=Decimal('2699.00'),
            status=Order.STATUS_DELIVERED,
        )
        OrderItem.objects.create(
            order=self.order,
            product=self.product,
            quantity=1,
            price=Decimal('2699.00'),
        )
        self.review = Review.objects.create(
            product=self.product,
            user=self.buyer,
            stars=5,
            review_text='Super tactile keyboard!',
        )

    def test_admin_studio_exports_invoices_restock_toggle_categories_customers_and_reviews(self):
        # Non-staff blocked from new admin endpoints
        self.client.force_login(self.buyer)
        for url in [
            reverse('admin_orders_export_csv'),
            reverse('admin_order_invoice', args=[self.order.id]),
            reverse('admin_customers_list'),
            reverse('admin_reviews_list'),
        ]:
            self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.staff)

        # CSV export sanitizes leading formula characters (=Meera Sen -> '=Meera Sen)
        csv_res = self.client.get(reverse('admin_orders_export_csv'))
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn('text/csv', csv_res['Content-Type'])
        csv_text = csv_res.content.decode('utf-8')
        self.assertIn("'=Meera Sen", csv_text)
        self.assertIn('Studio Keyboard', csv_text)

        # Printable invoice renders order items and logo
        inv_res = self.client.get(reverse('admin_order_invoice', args=[self.order.id]))
        self.assertEqual(inv_res.status_code, 200)
        self.assertContains(inv_res, f'Order #{self.order.id}')
        self.assertContains(inv_res, 'desikart-logo.svg')

        # Quick restock (+5) and visibility toggle
        self.client.post(
            reverse('admin_product_quick_restock', args=[self.product.id]),
            {'delta': 5},
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 7)

        self.client.post(reverse('admin_product_toggle_visibility', args=[self.product.id]))
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_available)

        # Category edit works; deleting non-empty category is blocked; empty category deletes cleanly
        self.client.post(
            reverse('admin_category_edit', args=[self.cat_empty.id]),
            {'name': 'Renamed Dept'},
        )
        self.cat_empty.refresh_from_db()
        self.assertEqual(self.cat_empty.name, 'Renamed Dept')

        self.client.post(reverse('admin_category_delete', args=[self.cat_used.id]))
        self.assertTrue(Category.objects.filter(id=self.cat_used.id).exists())

        self.client.post(reverse('admin_category_delete', args=[self.cat_empty.id]))
        self.assertFalse(Category.objects.filter(id=self.cat_empty.id).exists())

        # Customers directory & review moderation delete
        cust_res = self.client.get(f"{reverse('admin_customers_list')}?q=Kolkata")
        self.assertEqual(cust_res.status_code, 200)
        self.assertContains(cust_res, 'crmbuyer')
        self.assertContains(cust_res, '2699.00')

        rev_res = self.client.get(f"{reverse('admin_reviews_list')}?stars=5")
        self.assertEqual(rev_res.status_code, 200)
        self.assertContains(rev_res, 'Super tactile keyboard!')

        self.client.post(reverse('admin_review_delete', args=[self.review.id]))
        self.assertFalse(Review.objects.filter(id=self.review.id).exists())

        # Favicon & custom SVG logo wired into storefront & admin base
        home_res = self.client.get(reverse('home'))
        self.assertContains(home_res, 'favicon.svg')
        self.assertContains(home_res, 'desikart-logo.svg')
        admin_res = self.client.get(reverse('admin_orders_dashboard'))
        self.assertContains(admin_res, 'favicon.svg')
        self.assertContains(admin_res, 'desikart-logo-dark.svg')


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class GuestCartWishlistAndCouponTests(StoreTestMixin, TestCase):
    def setUp(self):
        self.cat = self.create_category('Electronics')
        self.p1 = self.create_product(
            self.cat,
            name='Studio Headphones',
            price=Decimal('2000.00'),
            discount_price=Decimal('1500.00'),
            stock=5,
        )
        self.shopper = User.objects.create_user(
            username='wishbuyer',
            email='wishbuyer@example.com',
            password='StrongPassword123!',
            first_name='Kabir',
        )
        self.staff = User.objects.create_user(
            username='couponadmin',
            email='couponadmin@example.com',
            password='StrongPassword123!',
            is_staff=True,
        )
        self.coupon = Coupon.objects.create(
            code='SAVE200',
            description='Flat ₹200 off above ₹1000',
            discount_type=Coupon.TYPE_FIXED,
            discount_value=Decimal('200.00'),
            min_order_amount=Decimal('1000.00'),
            max_uses=2,
            is_active=True,
        )

    def test_guest_cart_quantity_update_and_stock_cap_on_merge(self):
        # Guest adds 3, increments to 4, decrements back to 3
        self.client.post(
            reverse('add_to_cart', args=[self.p1.id]),
            {'quantity': 3},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        inc = self.client.post(
            reverse('update_cart_quantity', args=[self.p1.id, 'increment']),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(inc.json()['cart_count'], 4)

        # User already has 3 in DB cart; merging 4 caps safely at stock=5
        cart = Cart.objects.create(user=self.shopper)
        CartItem.objects.create(cart=cart, product=self.p1, quantity=3)
        self.client.login(username='wishbuyer', password='StrongPassword123!')

        db_item = CartItem.objects.get(cart=cart, product=self.p1)
        self.assertEqual(db_item.quantity, 5)

    def test_wishlist_toggle_price_drop_alert_and_move_to_cart(self):
        # Guest AJAX toggle returns 401 with login_url
        anon_toggle = self.client.post(
            reverse('toggle_wishlist', args=[self.p1.id]),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(anon_toggle.status_code, 401)

        # Authenticated toggle saves item
        self.client.force_login(self.shopper)
        save_res = self.client.post(
            reverse('toggle_wishlist', args=[self.p1.id]),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(save_res.status_code, 200)
        self.assertTrue(save_res.json()['wishlisted'])
        self.assertEqual(save_res.json()['wishlist_count'], 1)

        # Price drop alerts wishlisted user even when cart is empty!
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.p1.discount_price = Decimal('1199.00')
            self.p1.save()
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['wishbuyer@example.com'])

        # Move from wishlist to cart removes wishlist item and populates CartItem
        move_res = self.client.post(reverse('move_wishlist_to_cart', args=[self.p1.id]))
        self.assertRedirects(move_res, reverse('wishlist_detail'))
        self.assertEqual(WishlistItem.objects.filter(user=self.shopper).count(), 0)
        self.assertEqual(CartItem.objects.filter(cart__user=self.shopper, product=self.p1).count(), 1)

    def test_coupon_apply_atomic_checkout_cancel_restore_and_admin_crud(self):
        self.client.force_login(self.shopper)
        self.client.post(reverse('add_to_cart', args=[self.p1.id]))

        # Apply valid promo code on cart
        apply_res = self.client.post(reverse('apply_coupon'), {'code': 'save200'})
        self.assertRedirects(apply_res, reverse('cart_detail'))

        # Checkout applies ₹200 discount (1500 - 200 = 1300) and increments used_count
        with self.captureOnCommitCallbacks(execute=True):
            chk_res = self.client.post(
                reverse('checkout'),
                {
                    'full_name': 'Kabir Roy',
                    'phone_number': '9876543210',
                    'shipping_address': '90 MG Road',
                    'city': 'Kolkata',
                    'pincode': '700001',
                },
            )
        self.assertRedirects(chk_res, reverse('profile'))
        order = Order.objects.get(user=self.shopper)
        self.assertEqual(order.coupon_code, 'SAVE200')
        self.assertEqual(order.discount_amount, Decimal('200.00'))
        self.assertEqual(order.total_amount, Decimal('1300.00'))

        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.used_count, 1)

        # Confirmation email includes promo discount line
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('SAVE200', mail.outbox[0].body)

        # Cancelling Pending order restores coupon used_count back to 0!
        self.client.post(reverse('cancel_my_order', args=[order.id]))
        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.used_count, 0)

        # Admin Studio coupon creation, toggle, and delete
        self.client.force_login(self.staff)
        create_res = self.client.post(
            reverse('admin_coupons_manage'),
            {
                'code': 'FLASH15',
                'description': '15% off up to ₹300',
                'discount_type': Coupon.TYPE_PERCENT,
                'discount_value': '15.00',
                'min_order_amount': '500.00',
                'max_discount_amount': '300.00',
                'is_active': 'on',
            },
        )
        self.assertRedirects(create_res, reverse('admin_coupons_manage'))
        created_coupon = Coupon.objects.get(code='FLASH15')
        self.assertEqual(created_coupon.compute_discount(Decimal('1000.00')), Decimal('150.00'))

        self.client.post(reverse('admin_coupon_toggle', args=[created_coupon.id]))
        created_coupon.refresh_from_db()
        self.assertFalse(created_coupon.is_active)

        self.client.post(reverse('admin_coupon_delete', args=[created_coupon.id]))
        self.assertFalse(Coupon.objects.filter(code='FLASH15').exists())


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class ProductVariantFlowTests(StoreTestMixin, TestCase):
    def setUp(self):
        cache.clear()
        self.cat = self.create_category('Clothes')
        self.product = self.create_product(
            self.cat,
            name='Handloom Linen Overshirt',
            price=Decimal('1999.00'),
            discount_price=Decimal('1499.00'),
            stock=10,
        )
        self.v_med = ProductVariant.objects.create(
            product=self.product,
            size='M',
            color='Navy',
            stock=4,
            is_active=True,
        )
        self.v_lrg = ProductVariant.objects.create(
            product=self.product,
            size='L',
            color='Olive',
            price_override=Decimal('1799.00'),
            stock=3,
            is_active=True,
        )
        self.v_oos = ProductVariant.objects.create(
            product=self.product,
            size='XL',
            color='Charcoal',
            stock=0,
            is_active=True,
        )
        self.product.sync_stock_from_variants()

        self.shopper = User.objects.create_user(
            username='varbuyer',
            email='varbuyer@example.com',
            password='StrongPassword123!',
            first_name='Meera',
        )
        self.staff = User.objects.create_user(
            username='varstaff',
            email='varstaff@example.com',
            password='StrongPassword123!',
            is_staff=True,
        )

    def test_variant_pdp_guest_cart_distinct_variants_and_merge(self):
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 7)
        self.assertTrue(self.v_med.sku.startswith(f'DK{self.product.id}-'))
        self.assertEqual(self.v_med.label, 'M · Navy')

        # PDP renders variant selector and JSON payload
        pdp = self.client.get(reverse('product_detail', args=[self.product.id]))
        self.assertEqual(pdp.status_code, 200)
        self.assertContains(pdp, 'pdp-variants-json')
        self.assertContains(pdp, 'M · Navy')
        self.assertContains(pdp, 'L · Olive')

        # Guest adds two distinct variants of the same product
        res1 = self.client.post(
            reverse('add_to_cart', args=[self.product.id]),
            {'quantity': 2, 'variant_id': self.v_med.id},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res1.status_code, 200)
        res2 = self.client.post(
            reverse('add_to_cart', args=[self.product.id]),
            {'quantity': 1, 'variant_id': self.v_lrg.id},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res2.status_code, 200)
        payload = res2.json()
        self.assertEqual(payload['cart_count'], 3)
        self.assertEqual(len(payload['items']), 2)
        # 2 * 1499 + 1 * 1799 = 4797.00
        self.assertEqual(payload['total_price'], '4797.00')

        # Increment guest variant line via composite key "<product_id>-<variant_id>"
        composite_key = f'{self.product.id}-{self.v_lrg.id}'
        inc = self.client.post(
            reverse('update_cart_quantity', args=[composite_key, 'increment']),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(inc.status_code, 200)
        self.assertEqual(inc.json()['cart_count'], 4)

        # Logging in auto-merges both variant lines cleanly into DB CartItems
        self.client.login(username='varbuyer', password='StrongPassword123!')
        db_items = list(
            CartItem.objects.filter(cart__user=self.shopper)
            .select_related('variant')
            .order_by('variant_id')
        )
        self.assertEqual(len(db_items), 2)
        by_vid = {item.variant_id: item.quantity for item in db_items}
        self.assertEqual(by_vid[self.v_med.id], 2)
        self.assertEqual(by_vid[self.v_lrg.id], 2)

    def test_variant_atomic_checkout_buy_now_and_cancel_stock_sync(self):
        self.client.force_login(self.shopper)
        self.client.post(
            reverse('add_to_cart', args=[self.product.id]),
            {'quantity': 2, 'variant_id': self.v_med.id},
        )

        # Cart checkout deducts variant stock and syncs Product.stock
        with self.captureOnCommitCallbacks(execute=True):
            chk = self.client.post(
                reverse('checkout'),
                {
                    'full_name': 'Meera Nair',
                    'phone_number': '9876543210',
                    'shipping_address': '21 Indiranagar',
                    'city': 'Bengaluru',
                    'pincode': '560038',
                },
            )
        self.assertRedirects(chk, reverse('profile'))
        order = Order.objects.filter(user=self.shopper).first()
        order_item = order.items.first()
        self.assertEqual(order_item.variant_id, self.v_med.id)
        self.assertEqual(order_item.variant_label, 'M · Navy')
        self.assertIn('(M · Navy)', order_item.display_name)

        self.v_med.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.v_med.stock, 2)
        self.assertEqual(self.product.stock, 5)

        # Cancelling Pending order restores variant stock + Product.stock
        self.client.post(reverse('cancel_my_order', args=[order.id]))
        self.v_med.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.v_med.stock, 4)
        self.assertEqual(self.product.stock, 7)

        # Variant-aware Buy Now charges custom variant price_override (₹1799.00)
        bn = self.client.get(
            f"{reverse('buy_now', args=[self.product.id])}?qty=1&variant={self.v_lrg.id}"
        )
        self.assertRedirects(
            bn,
            f"{reverse('checkout')}?buy_now={self.product.id}&qty=1&variant={self.v_lrg.id}",
        )
        with self.captureOnCommitCallbacks(execute=True):
            bn_post = self.client.post(
                reverse('checkout'),
                {
                    'buy_now': self.product.id,
                    'qty': 1,
                    'variant': self.v_lrg.id,
                    'full_name': 'Meera Nair',
                    'phone_number': '9876543210',
                    'shipping_address': '21 Indiranagar',
                    'city': 'Bengaluru',
                    'pincode': '560038',
                },
            )
        self.assertRedirects(bn_post, reverse('profile'))
        bn_order = Order.objects.filter(user=self.shopper).order_by('-id').first()
        self.assertEqual(bn_order.total_amount, Decimal('1799.00'))
        self.v_lrg.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.v_lrg.stock, 2)
        self.assertEqual(self.product.stock, 6)

    def test_admin_studio_variant_crud_and_stock_sync(self):
        self.client.force_login(self.staff)
        # Add new variant
        add_res = self.client.post(
            reverse('admin_product_variant_add', args=[self.product.id]),
            {'size': 'S', 'color': 'Sand', 'stock': 6, 'is_active': 'on'},
        )
        self.assertRedirects(add_res, reverse('admin_product_edit', args=[self.product.id]))
        new_var = ProductVariant.objects.get(product=self.product, size='S', color='Sand')
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 13)  # 4 + 3 + 0 + 6

        # Restock +5
        self.client.post(
            reverse('admin_product_variant_restock', args=[self.product.id, new_var.id]),
            {'delta': '5'},
        )
        new_var.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(new_var.stock, 11)
        self.assertEqual(self.product.stock, 18)

        # Pause variant excludes its stock from Product.stock
        self.client.post(
            reverse('admin_product_variant_toggle', args=[self.product.id, new_var.id])
        )
        new_var.refresh_from_db()
        self.product.refresh_from_db()
        self.assertFalse(new_var.is_active)
        self.assertEqual(self.product.stock, 7)

        # Delete variant
        self.client.post(
            reverse('admin_product_variant_delete', args=[self.product.id, new_var.id])
        )
        self.assertFalse(ProductVariant.objects.filter(pk=new_var.pk).exists())


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class SecurityHardeningTests(StoreTestMixin, TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='secuser',
            email='secuser@example.com',
            password='StrongPassword123!',
        )

    def test_login_rate_limiting_blocks_brute_force_and_isolates_clients(self):
        for _ in range(10):
            res = self.client.post(
                reverse('user_login'),
                {'username': 'secuser', 'password': 'WrongPassword!'},
                REMOTE_ADDR='198.51.100.5',
            )
            self.assertEqual(res.status_code, 200)

        # 11th attempt from same IP/account gets HTTP 429
        blocked = self.client.post(
            reverse('user_login'),
            {'username': 'secuser', 'password': 'StrongPassword123!'},
            REMOTE_ADDR='198.51.100.5',
        )
        self.assertEqual(blocked.status_code, 429)

        # Legitimate login from a different IP still succeeds
        ok = self.client.post(
            reverse('user_login'),
            {'username': 'secuser', 'password': 'StrongPassword123!'},
            REMOTE_ADDR='203.0.113.42',
        )
        self.assertRedirects(ok, reverse('home'))

    def test_otp_cache_cooldown_prevents_cookie_clear_bypass(self):
        first = self.client.post(
            reverse('send_signup_otp'),
            {'email': 'cooldown-test@example.com'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

        # Attacker clears cookies/session and tries spamming the same email immediately
        self.client.cookies.clear()
        second = self.client.post(
            reverse('send_signup_otp'),
            {'email': 'cooldown-test@example.com'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(second.status_code, 400)
        self.assertIn('Please wait', second.json()['message'])
        self.assertEqual(len(mail.outbox), 1)

    def test_contact_form_rate_limiting(self):
        payload = {
            'name': 'Riya Sharma',
            'email': 'riya@example.com',
            'subject': 'Order inquiry',
            'message': 'Checking estimated delivery time for my recent order.',
        }
        for _ in range(5):
            res = self.client.post(
                reverse('contact_us'), payload, REMOTE_ADDR='198.51.100.99'
            )
            self.assertRedirects(res, reverse('contact_us'))

        throttled = self.client.post(
            reverse('contact_us'), payload, REMOTE_ADDR='198.51.100.99'
        )
        self.assertEqual(throttled.status_code, 429)

    def test_image_validator_strips_exif_metadata_and_rejects_spoofed_files(self):
        # Create JPEG carrying EXIF Artist + Software metadata
        img = Image.new('RGB', (40, 40), (20, 90, 180))
        exif = Image.Exif()
        exif[0x013B] = 'Secret Photographer GPS'
        exif[0x0131] = 'Camera Firmware 9.9'
        buf = io.BytesIO()
        img.save(buf, format='JPEG', exif=exif.tobytes())
        raw_bytes = buf.getvalue()

        # Verify source image really has EXIF before sanitization
        with Image.open(io.BytesIO(raw_bytes)) as before:
            self.assertGreater(len(before.getexif()), 0)

        uploaded = SimpleUploadedFile('photo.jpg', raw_bytes, content_type='image/jpeg')
        sanitized = validate_uploaded_image(uploaded)

        with Image.open(sanitized) as after:
            self.assertEqual(after.size, (40, 40))
            self.assertEqual(len(after.getexif()), 0)

        # Spoofed non-image payload with .jpg extension must raise ValidationError
        spoofed = SimpleUploadedFile(
            'evil.jpg', b'<html><script>alert(1)</script></html>', content_type='image/jpeg'
        )
        with self.assertRaises(ValidationError):
            validate_uploaded_image(spoofed)


class ProfileAccountHubAndLocationTests(StoreTestMixin, TestCase):
    def setUp(self):
        cache.clear()
        self.cat = self.create_category('Electronics')
        self.product = self.create_product(self.cat, name='Smart Desk Lamp', stock=5)
        self.user = User.objects.create_user(
            username='ranadhir_test',
            email='ranadhir_test@example.com',
            password='StrongPassword123!',
            first_name='Ranadhir',
        )

    def test_multi_address_book_default_switch_edit_delete_and_checkout_sync(self):
        self.client.force_login(self.user)

        # Save Home address (becomes default automatically)
        res_home = self.client.post(
            reverse('update_profile_address'),
            {
                'label': SavedAddress.LABEL_HOME,
                'full_name': 'Ranadhir Das',
                'phone_number': '9876543210',
                'shipping_address': '14 GT Road, Burnpur',
                'city': 'Asansol',
                'state': 'West Bengal',
                'zip_code': '713301',
                'latitude': '23.673945',
                'longitude': '86.952395',
                'is_default': 'on',
            },
        )
        self.assertRedirects(res_home, reverse('profile'))
        home_addr = SavedAddress.objects.get(user=self.user, label=SavedAddress.LABEL_HOME)
        self.assertTrue(home_addr.is_default)
        self.assertEqual(str(home_addr.latitude), '23.673945')

        # Add secondary Work address (non-default)
        res_work = self.client.post(
            reverse('update_profile_address'),
            {
                'address_mode': 'new',
                'label': SavedAddress.LABEL_WORK,
                'full_name': 'Ranadhir Das',
                'phone_number': '9876543211',
                'alternate_phone': '9876543212',
                'shipping_address': 'Tower B, Sector V, Salt Lake',
                'city': 'Kolkata',
                'state': 'West Bengal',
                'zip_code': '700091',
            },
        )
        self.assertRedirects(res_work, reverse('profile'))
        self.assertEqual(SavedAddress.objects.filter(user=self.user).count(), 2)
        work_addr = SavedAddress.objects.get(user=self.user, label=SavedAddress.LABEL_WORK)
        self.assertFalse(work_addr.is_default)

        # Switch default to Work -> mirrors into CustomerProfile + Checkout picker
        self.client.post(reverse('set_default_address', args=[work_addr.id]))
        home_addr.refresh_from_db()
        work_addr.refresh_from_db()
        self.assertFalse(home_addr.is_default)
        self.assertTrue(work_addr.is_default)

        profile = CustomerProfile.objects.get(user=self.user)
        self.assertEqual(profile.city, 'Kolkata')
        self.assertEqual(profile.zip_code, '700091')

        # Checkout exposes both saved addresses for 1-click selection
        self.client.post(reverse('add_to_cart', args=[self.product.id]))
        chk = self.client.get(reverse('checkout'))
        self.assertEqual(chk.status_code, 200)
        self.assertEqual(len(chk.context['saved_addresses']), 2)
        self.assertContains(chk, 'Quick Select Saved Address')

        # Deleting current default promotes remaining Home address back to default
        self.client.post(reverse('delete_profile_address', args=[work_addr.id]))
        home_addr.refresh_from_db()
        profile.refresh_from_db()
        self.assertTrue(home_addr.is_default)
        self.assertEqual(profile.city, 'Asansol')
        self.assertEqual(profile.zip_code, '713301')

    def test_save_current_location_and_mocked_pincode_and_reverse_geocode_apis(self):
        self.client.force_login(self.user)

        # Mocked India Post Pincode lookup
        fake_pin_response = [
            {
                'Status': 'Success',
                'PostOffice': [
                    {
                        'Name': 'Asansol H.O',
                        'District': 'Paschim Bardhaman',
                        'Block': 'Asansol',
                        'State': 'West Bengal',
                    }
                ],
            }
        ]
        with patch('store.services.location_service._fetch_json', return_value=fake_pin_response):
            pin_res = self.client.get(reverse('pincode_lookup_api', args=['713301']))
        self.assertEqual(pin_res.status_code, 200)
        pin_json = pin_res.json()
        self.assertEqual(pin_json['status'], 'success')
        self.assertEqual(pin_json['state'], 'West Bengal')
        self.assertTrue(pin_json['serviceable'])

        # Invalid pincode rejected cleanly
        bad_pin = self.client.get(reverse('pincode_lookup_api', args=['000123']))
        self.assertEqual(bad_pin.status_code, 400)

        # Mocked Nominatim GPS reverse geocode
        fake_geo_response = {
            'display_name': 'GT Road, Asansol, West Bengal, 713301, India',
            'address': {
                'road': 'GT Road',
                'suburb': 'Burnpur',
                'city': 'Asansol',
                'state': 'West Bengal',
                'postcode': '713301',
            },
        }
        with patch('store.services.location_service._fetch_json', return_value=fake_geo_response):
            geo_res = self.client.get(
                f"{reverse('reverse_geocode_api')}?lat=23.6739&lon=86.9524"
            )
        self.assertEqual(geo_res.status_code, 200)
        geo_json = geo_res.json()
        self.assertEqual(geo_json['city'], 'Asansol')
        self.assertEqual(geo_json['pincode'], '713301')
        self.assertIn('GT Road', geo_json['street_address'])

        # Save detected live location via AJAX -> updates CustomerProfile & navbar context
        save_res = self.client.post(
            reverse('save_current_location'),
            {
                'city': 'Asansol',
                'state': 'West Bengal',
                'zip_code': '713301',
                'location_label': 'Burnpur, Asansol',
                'latitude': '23.673900',
                'longitude': '86.952400',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(save_res.status_code, 200)
        self.assertEqual(save_res.json()['status'], 'success')
        profile = CustomerProfile.objects.get(user=self.user)
        self.assertEqual(profile.city, 'Asansol')
        self.assertEqual(profile.zip_code, '713301')
        self.assertTrue(profile.has_coordinates)

        prof_page = self.client.get(f"{reverse('profile')}?section=addresses")
        self.assertContains(prof_page, 'Deliver to <strong>Asansol 713301</strong>')
        self.assertContains(prof_page, 'Asansol, West Bengal')
        self.assertContains(prof_page, 'Use current location')

        # Verify all dedicated profile sections render cleanly with HTTP 200
        for sec in ('overview', 'addresses', 'orders', 'wishlist', 'reviews', 'security'):
            sec_res = self.client.get(f"{reverse('profile')}?section={sec}")
            self.assertEqual(sec_res.status_code, 200)

    def test_profile_personal_details_and_password_change_keep_session_active(self):
        self.client.force_login(self.user)

        acc_res = self.client.post(
            reverse('update_profile_account'),
            {'full_name': 'Ranadhir Kumar Das', 'phone_number': '9830011223'},
        )
        self.assertEqual(acc_res.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Ranadhir')
        self.assertEqual(self.user.last_name, 'Kumar Das')

        pw_res = self.client.post(
            reverse('change_profile_password'),
            {
                'old_password': 'StrongPassword123!',
                'new_password1': 'EvenStrongerPass456!',
                'new_password2': 'EvenStrongerPass456!',
            },
        )
        self.assertEqual(pw_res.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('EvenStrongerPass456!'))
        # User stays authenticated on profile after password change
        still_authed = self.client.get(reverse('profile'))
        self.assertEqual(still_authed.status_code, 200)


class UpgradedAIRecommendationEngineTests(StoreTestMixin, TestCase):
    def setUp(self):
        cache.clear()
        self.cat_clothes = self.create_category('Clothes')
        self.cat_footwear = self.create_category('Footwear')
        self.cat_tech = self.create_category('Electronics')
        self.cat_acc = self.create_category('Accessories')

        self.p_shirt = self.create_product(
            self.cat_clothes,
            name='Pure Linen Casual Shirt',
            description='Breathable indigo linen shirt for daily wear.',
            price=Decimal('1499.00'),
            discount_price=Decimal('999.00'),
            stock=10,
        )
        self.p_shirt_oos = self.create_product(
            self.cat_clothes,
            name='Pure Linen Sold Out Shirt',
            description='Breathable indigo linen shirt for daily wear.',
            price=Decimal('1499.00'),
            discount_price=Decimal('999.00'),
            stock=0,
        )
        self.p_sneaker = self.create_product(
            self.cat_footwear,
            name='FeatherKnit Running Shoes',
            description='Lightweight running sneakers for everyday walks.',
            price=Decimal('1999.00'),
            discount_price=Decimal('1299.00'),
            stock=8,
        )
        self.p_budget_cap = self.create_product(
            self.cat_acc,
            name='Minimalist Leather Card Holder',
            description='Compact RFID wallet everyday accessory.',
            price=Decimal('699.00'),
            discount_price=Decimal('399.00'),
            stock=12,
        )
        self.p_premium_watch = self.create_product(
            self.cat_tech,
            name='Flagship AMOLED Pro Smartwatch',
            description='High-end GPS smartwatch with sapphire display.',
            price=Decimal('8999.00'),
            discount_price=None,
            stock=6,
        )

        self.u_main = User.objects.create_user(username='aimain', password='StrongPassword123!')
        self.u_peer = User.objects.create_user(username='aipeer', password='StrongPassword123!')
        self.u_hater = User.objects.create_user(username='aihater', password='StrongPassword123!')
        self.staff = User.objects.create_user(
            username='aistaff', password='StrongPassword123!', is_staff=True
        )

    def test_recommenders_exclude_out_of_stock_and_penalize_one_star_reviews(self):
        # Content-based must skip p_shirt_oos even though its text is near-identical to p_shirt
        similar = get_content_based_recommendations(self.p_shirt, num_recommendations=4)
        self.assertNotIn(self.p_shirt_oos.id, [p.id for p in similar])
        self.assertTrue(all(getattr(p, 'rec_reason', '') for p in similar))

        # u_main & u_peer both loved p_shirt (5★); u_peer loved p_sneaker (5★) but hated p_premium_watch (1★)
        Review.objects.create(user=self.u_main, product=self.p_shirt, stars=5)
        Review.objects.create(user=self.u_peer, product=self.p_shirt, stars=5)
        Review.objects.create(user=self.u_peer, product=self.p_sneaker, stars=5)
        Review.objects.create(user=self.u_peer, product=self.p_premium_watch, stars=1)

        # u_hater hated p_shirt (1★) and loved p_budget_cap (5★) -> opposite taste should not dominate
        Review.objects.create(user=self.u_hater, product=self.p_shirt, stars=1)
        Review.objects.create(user=self.u_hater, product=self.p_budget_cap, stars=5)

        collab = get_collaborative_recommendations(self.u_main, num_recommendations=3)
        self.assertEqual(collab[0].id, self.p_sneaker.id)
        self.assertNotIn(self.p_shirt_oos.id, [p.id for p in collab])

    def test_view_tracking_drives_recently_viewed_and_budget_profile(self):
        self.client.force_login(self.u_main)
        res1 = self.client.get(reverse('product_detail', args=[self.p_shirt.id]))
        self.assertEqual(res1.status_code, 200)
        # No FBT orders exist yet -> PDP should show smart cross-category Pair It With shelf
        self.assertContains(res1, 'Pair It <span>With</span>')

        res2 = self.client.get(reverse('product_detail', args=[self.p_sneaker.id]))
        self.assertEqual(res2.status_code, 200)

        self.assertTrue(
            ProductInteraction.objects.filter(user=self.u_main, product=self.p_shirt).exists()
        )
        self.assertEqual(
            self.client.session.get('recently_viewed_products')[:2],
            [self.p_sneaker.id, self.p_shirt.id],
        )

        # Budget profile now derives from browsing activity even with 0 orders
        profile = get_user_budget_profile(user=self.u_main)
        self.assertTrue(profile['has_personal_budget'])
        self.assertEqual(profile['source'], 'activity')
        self.assertGreater(profile['overall_budget'], 0)

        # Home page displays Recently Viewed & interactive Budget Finder
        home_res = self.client.get(reverse('home'))
        self.assertEqual(home_res.status_code, 200)
        self.assertContains(home_res, 'Recently <span>Viewed</span>')
        self.assertContains(home_res, 'data-budget-finder')

    def test_interactive_budget_api_enforces_price_cap_and_category_for_guests(self):
        # Guest shopper hitting /api/recommendations/budget/?max_budget=500
        api_url = reverse('budget_recommendations_api')
        res = self.client.get(f'{api_url}?max_budget=500&limit=4')
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertEqual(payload['status'], 'ok')
        self.assertGreaterEqual(payload['count'], 1)
        for item in payload['items']:
            self.assertLessEqual(Decimal(item['price']), Decimal('500.00'))
            self.assertTrue(item['reason'])
        self.assertIn('Minimalist Leather Card Holder', payload['rendered_html'])
        self.assertNotIn('Flagship AMOLED Pro Smartwatch', payload['rendered_html'])

        # Category + budget cap combination
        cat_res = self.client.get(f'{api_url}?max_budget=1500&category={self.cat_footwear.slug}')
        self.assertEqual(cat_res.status_code, 200)
        cat_payload = cat_res.json()
        self.assertEqual([i['id'] for i in cat_payload['items']], [self.p_sneaker.id])

    def test_cart_coupon_unlock_upsells_and_admin_ai_inspector(self):
        # Create valid coupon requiring ₹1,300 minimum order
        Coupon.objects.create(
            code='SAVE200',
            description='Flat ₹200 off orders above ₹1,300',
            discount_type=Coupon.TYPE_FIXED,
            discount_value=Decimal('200.00'),
            min_order_amount=Decimal('1300.00'),
            is_active=True,
        )
        self.client.force_login(self.u_main)
        # Add ₹999 shirt -> ₹301 short of SAVE200 -> ₹399 wallet closes the gap cleanly!
        self.client.post(reverse('add_to_cart', args=[self.p_shirt.id]), {'quantity': '1'})
        cart_res = self.client.get(reverse('cart_detail'))
        self.assertEqual(cart_res.status_code, 200)
        self.assertContains(cart_res, 'Unlock <span>SAVE200</span> Offer')
        self.assertContains(cart_res, 'Unlocks SAVE200 offer')

        # Complementary pairing never recommends same category or out-of-stock item
        pairings = get_complementary_pairings(self.p_shirt, num_recommendations=4)
        self.assertTrue(all(p.category_id != self.cat_clothes.id for p in pairings))
        self.assertNotIn(self.p_shirt_oos.id, [p.id for p in pairings])

        # Cart recommendations API helper returns in-stock picks
        cart_recs = get_cart_recommendations([self.p_shirt], user=self.u_main, num_recommendations=3)
        self.assertGreaterEqual(len(cart_recs), 1)
        self.assertNotIn(self.p_shirt.id, [p.id for p in cart_recs])

        # Evaluation suite includes Hit@4, NDCG@4, and signal breakdown
        report = evaluate_all_algorithms(num_recommendations=4)
        self.assertEqual(len(report['algorithms']), 5)
        self.assertIn('signal_breakdown', report)
        for row in report['algorithms']:
            self.assertIn('hit_rate', row)
            self.assertIn('ndcg', row)

        # Admin Live Shopper & Budget Inspector renders cleanly
        self.client.force_login(self.staff)
        admin_res = self.client.get(
            f"{reverse('admin_recommendations_analytics')}?preview_user={self.u_main.id}&preview_budget=1000"
        )
        self.assertEqual(admin_res.status_code, 200)
        self.assertContains(admin_res, 'Live Shopper &amp; Budget Inspector')
        self.assertContains(admin_res, 'Override Cap: ≤ ₹1000')


class AdminStudioAnalyticsAndNotificationsTests(StoreTestMixin, TestCase):
    def setUp(self):
        cache.clear()
        self.cat = self.create_category('Electronics')
        self.p_healthy = self.create_product(
            self.cat,
            name='Studio ANC Headphones',
            price=Decimal('2499.00'),
            discount_price=Decimal('1999.00'),
            stock=12,
        )
        self.p_low = self.create_product(
            self.cat,
            name='USB-C Fast Charger',
            price=Decimal('999.00'),
            discount_price=Decimal('799.00'),
            stock=3,
        )
        self.buyer = User.objects.create_user(
            username='analyticsbuyer', email='buyer@example.com', password='StrongPassword123!'
        )
        self.staff = User.objects.create_user(
            username='studioadmin', email='admin@example.com', password='StrongPassword123!', is_staff=True
        )

    def test_admin_bell_notifications_signals_api_and_auto_resolve(self):
        # Product created with stock=3 triggered low-stock notification automatically
        self.assertTrue(
            AdminNotification.objects.filter(
                category=AdminNotification.CAT_INVENTORY,
                related_product=self.p_low,
                is_read=False,
            ).exists()
        )

        # Dropping stock to 0 escalates to Out of Stock (danger)
        self.p_low.stock = 0
        self.p_low.save(update_fields=['stock'])
        self.assertTrue(
            AdminNotification.objects.filter(
                category=AdminNotification.CAT_INVENTORY,
                severity=AdminNotification.SEV_DANGER,
                related_product=self.p_low,
                is_read=False,
            ).exists()
        )

        # Creating a new Order creates an unread New Order notification
        order = Order.objects.create(
            user=self.buyer,
            full_name='Analytics Buyer',
            phone_number='9876543210',
            shipping_address='10 Park Street',
            city='Kolkata',
            pincode='700016',
            total_amount=Decimal('1999.00'),
        )
        OrderItem.objects.create(order=order, product=self.p_healthy, quantity=1, price=Decimal('1999.00'))
        self.assertTrue(
            AdminNotification.objects.filter(
                category=AdminNotification.CAT_ORDER,
                related_order=order,
                is_read=False,
            ).exists()
        )

        # Non-staff cannot access notification API
        self.client.force_login(self.buyer)
        unauth = self.client.get(reverse('admin_notifications_api'))
        self.assertEqual(unauth.status_code, 302)

        # Staff receives live notification JSON payload
        self.client.force_login(self.staff)
        api_res = self.client.get(reverse('admin_notifications_api'))
        self.assertEqual(api_res.status_code, 200)
        payload = api_res.json()
        self.assertEqual(payload['status'], 'ok')
        self.assertGreaterEqual(payload['unread_count'], 2)
        self.assertTrue(any(i['restock_url'] for i in payload['items']))

        # Restocking p_low > 5 auto-resolves its stock notifications
        self.p_low.stock = 15
        self.p_low.save(update_fields=['stock'])
        self.assertFalse(
            AdminNotification.objects.filter(
                category=AdminNotification.CAT_INVENTORY,
                related_product=self.p_low,
                is_read=False,
            ).exists()
        )

        # Mark all read + clear read via AJAX
        read_all = self.client.post(
            reverse('admin_notifications_mark_all_read'),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(read_all.status_code, 200)
        self.assertEqual(read_all.json()['unread_count'], 0)

        clear_res = self.client.post(
            reverse('admin_notifications_clear_read'),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(clear_res.status_code, 200)
        self.assertGreaterEqual(clear_res.json()['deleted'], 1)

    def test_analytics_reports_charts_exports_bulk_actions_and_customer_controls(self):
        o1 = Order.objects.create(
            user=self.buyer,
            full_name='Buyer One',
            phone_number='9876543210',
            shipping_address='12 Salt Lake',
            city='Kolkata',
            pincode='700091',
            total_amount=Decimal('1999.00'),
        )
        OrderItem.objects.create(order=o1, product=self.p_healthy, quantity=1, price=Decimal('1999.00'))
        o2 = Order.objects.create(
            user=self.buyer,
            full_name='Buyer Two',
            phone_number='9876543211',
            shipping_address='45 MG Road',
            city='Bengaluru',
            pincode='560001',
            total_amount=Decimal('799.00'),
        )
        OrderItem.objects.create(order=o2, product=self.p_low, quantity=1, price=Decimal('799.00'))

        self.client.force_login(self.staff)

        # Dashboard & dedicated Reports page render with full chart JSON payloads
        for url_name in ('admin_orders_dashboard', 'admin_analytics_reports'):
            res = self.client.get(reverse(url_name))
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, 'admin-charts-payload-json')
            self.assertContains(res, 'dkOrderStatusDonut')
            self.assertContains(res, 'dkNotifBellBtn')

        # All 3 new CSV reports download cleanly
        for csv_name in ('admin_analytics_export_csv', 'admin_products_export_csv', 'admin_customers_export_csv'):
            csv_res = self.client.get(reverse(csv_name))
            self.assertEqual(csv_res.status_code, 200)
            self.assertIn('text/csv', csv_res['Content-Type'])

        # Bulk Order Status update moves both orders to Packed
        bulk_res = self.client.post(
            reverse('admin_orders_bulk_status'),
            {'order_ids': [str(o1.id), str(o2.id)], 'bulk_status': Order.STATUS_PACKED},
        )
        self.assertRedirects(bulk_res, reverse('admin_orders_dashboard'))
        o1.refresh_from_db()
        o2.refresh_from_db()
        self.assertEqual(o1.status, Order.STATUS_PACKED)
        self.assertEqual(o2.status, Order.STATUS_PACKED)

        # Bulk Restock Low Stock adds +10 to p_low
        restock_res = self.client.post(
            reverse('admin_products_bulk_restock'),
            {'delta': '10', 'next': reverse('admin_products_list')},
        )
        self.assertRedirects(restock_res, reverse('admin_products_list'))
        self.p_low.refresh_from_db()
        self.assertEqual(self.p_low.stock, 13)

        # Customer role & active toggles work for other users and protect self
        self.client.post(reverse('admin_customer_toggle_staff', args=[self.buyer.id]))
        self.buyer.refresh_from_db()
        self.assertTrue(self.buyer.is_staff)

        self.client.post(reverse('admin_customer_toggle_active', args=[self.buyer.id]))
        self.buyer.refresh_from_db()
        self.assertFalse(self.buyer.is_active)

        # Admin cannot suspend or demote themselves
        self.client.post(reverse('admin_customer_toggle_active', args=[self.staff.id]))
        self.client.post(reverse('admin_customer_toggle_staff', args=[self.staff.id]))
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.is_active)
        self.assertTrue(self.staff.is_staff)

        # Global Admin Quick Search returns matching products & orders
        search_res = self.client.get(f"{reverse('admin_global_search_api')}?q=Headphones")
        self.assertEqual(search_res.status_code, 200)
        self.assertTrue(
            any('Studio ANC Headphones' in r['title'] for r in search_res.json()['results'])
        )


class MobileRestApiV1Tests(StoreTestMixin, TestCase):
    def setUp(self):
        cache.clear()
        self.cat_tech = self.create_category('Electronics')
        self.cat_acc = self.create_category('Accessories')
        self.p1 = self.create_product(
            self.cat_tech,
            name='PulseFit Pro Smartwatch',
            price=Decimal('3999.00'),
            discount_price=Decimal('2499.00'),
            stock=6,
        )
        self.v1 = ProductVariant.objects.create(
            product=self.p1, size='44mm', color='Obsidian', stock=6
        )
        self.p2 = self.create_product(
            self.cat_acc,
            name='Minimalist Leather Wallet',
            price=Decimal('799.00'),
            discount_price=Decimal('499.00'),
            stock=10,
        )
        self.coupon = Coupon.objects.create(
            code='MOBILE200',
            description='Flat ₹200 off orders above ₹1000',
            discount_type=Coupon.TYPE_FIXED,
            discount_value=Decimal('200.00'),
            min_order_amount=Decimal('1000.00'),
            is_active=True,
        )

    def test_mobile_api_full_shopper_flow_register_browse_cart_checkout_and_cancel(self):
        # 1. Guest Home & Budget API work with CORS headers
        home_res = self.client.get(reverse('api_v1_home'))
        self.assertEqual(home_res.status_code, 200)
        self.assertEqual(home_res['Access-Control-Allow-Origin'], '*')
        self.assertTrue(home_res.json()['ok'])
        self.assertGreaterEqual(len(home_res.json()['categories']), 2)

        budget_res = self.client.get(f"{reverse('api_v1_budget_recommendations')}?max_budget=600")
        self.assertEqual(budget_res.status_code, 200)
        self.assertEqual([i['id'] for i in budget_res.json()['items']], [self.p2.id])

        # 2. Protected endpoint rejects unauthenticated requests
        unauth_cart = self.client.get(reverse('api_v1_cart'))
        self.assertEqual(unauth_cart.status_code, 401)

        # 3. Register new shopper -> receives Bearer token
        reg_res = self.client.post(
            reverse('api_v1_register'),
            data=json.dumps({
                'full_name': 'Riya Sen',
                'email': 'riya.mobile@example.com',
                'password': 'StrongMobilePassword123!',
                'device_name': 'iPhone 15 Test',
            }),
            content_type='application/json',
        )
        self.assertEqual(reg_res.status_code, 201)
        token = reg_res.json()['token']
        auth = {'HTTP_AUTHORIZATION': f'Bearer {token}'}

        # 4. Product detail returns variants & records interaction
        pdp_res = self.client.get(reverse('api_v1_product_detail', args=[self.p1.id]), **auth)
        self.assertEqual(pdp_res.status_code, 200)
        self.assertEqual(len(pdp_res.json()['product']['variants']), 1)

        # 5. Wishlist toggle + Add to Cart with variant + Coupon validate
        wish_res = self.client.post(reverse('api_v1_wishlist_toggle', args=[self.p2.id]), **auth)
        self.assertTrue(wish_res.json()['wishlisted'])

        add_res = self.client.post(
            reverse('api_v1_cart_add'),
            data=json.dumps({'product_id': self.p1.id, 'variant_id': self.v1.id, 'quantity': 1}),
            content_type='application/json',
            **auth,
        )
        self.assertEqual(add_res.status_code, 200)
        self.assertEqual(add_res.json()['cart']['total_items'], 1)

        cpn_res = self.client.post(
            reverse('api_v1_validate_coupon'),
            data=json.dumps({'code': 'MOBILE200'}),
            content_type='application/json',
            **auth,
        )
        self.assertEqual(cpn_res.status_code, 200)
        self.assertEqual(cpn_res.json()['coupon']['discount_amount'], 200.0)

        # 6. Save address + Atomic Checkout with coupon -> stock deducted
        addr_res = self.client.post(
            reverse('api_v1_addresses'),
            data=json.dumps({
                'label': 'Home',
                'full_name': 'Riya Sen',
                'phone_number': '9876543210',
                'shipping_address': '42 Ballygunge Circular Rd',
                'city': 'Kolkata',
                'state': 'West Bengal',
                'zip_code': '700019',
            }),
            content_type='application/json',
            **auth,
        )
        self.assertEqual(addr_res.status_code, 201)

        checkout_res = self.client.post(
            reverse('api_v1_checkout'),
            data=json.dumps({
                'full_name': 'Riya Sen',
                'phone_number': '9876543210',
                'shipping_address': '42 Ballygunge Circular Rd',
                'city': 'Kolkata',
                'pincode': '700019',
                'coupon_code': 'MOBILE200',
            }),
            content_type='application/json',
            **auth,
        )
        self.assertEqual(checkout_res.status_code, 201)
        order_id = checkout_res.json()['order']['id']
        self.assertEqual(checkout_res.json()['order']['total_amount'], 2299.0)
        self.v1.refresh_from_db()
        self.assertEqual(self.v1.stock, 5)

        # 7. Cancel order via mobile API -> stock restored
        cancel_res = self.client.post(reverse('api_v1_order_cancel', args=[order_id]), **auth)
        self.assertEqual(cancel_res.status_code, 200)
        self.assertEqual(cancel_res.json()['order']['status'], Order.STATUS_CANCELLED)
        self.v1.refresh_from_db()
        self.assertEqual(self.v1.stock, 6)

        # 8. Logout revokes Bearer token cleanly
        out_res = self.client.post(reverse('api_v1_logout'), **auth)
        self.assertEqual(out_res.status_code, 200)
        after_out = self.client.get(reverse('api_v1_me'), **auth)
        self.assertEqual(after_out.status_code, 401)

    def test_app_version_update_check_endpoint(self):
        from store.models import AppRelease

        # Baseline with no DB release returns up-to-date 1.0.0
        base_res = self.client.get(
            f"{reverse('api_v1_app_version')}?current_version=1.0.0&platform=android"
        )
        self.assertEqual(base_res.status_code, 200)
        self.assertFalse(base_res.json()['update_available'])
        self.assertEqual(base_res.json()['latest_version'], '1.0.0')

        # Publishing a newer release marks older app builds as update_available
        AppRelease.objects.create(
            version='1.1.0',
            build_number=2,
            platform=AppRelease.PLATFORM_ANDROID,
            release_notes='Floating rounded bottom nav + multi-image zoom gallery.',
            apk_download_url='https://github.com/Ranadhir-das/desikart_shop/releases/latest/download/desikart-v1.1.0.apk',
            is_mandatory=False,
            is_active=True,
        )

        old_res = self.client.get(
            f"{reverse('api_v1_app_version')}?current_version=1.0.0&platform=android"
        )
        old_data = old_res.json()
        self.assertTrue(old_data['update_available'])
        self.assertEqual(old_data['latest_version'], '1.1.0')
        self.assertIn('desikart-v1.1.0.apk', old_data['download_url'])

        # Same version & build reports up to date
        cur_res = self.client.get(
            f"{reverse('api_v1_app_version')}?current_version=1.1.0&build_number=2&platform=android"
        )
        self.assertFalse(cur_res.json()['update_available'])

    def test_admin_studio_app_releases_workflow(self):
        from store.models import AppRelease

        staff = User.objects.create_user(
            username='releaseadmin', password='StrongPassword123!', is_staff=True
        )
        self.client.force_login(staff)

        get_res = self.client.get(reverse('admin_app_releases_manage'))
        self.assertEqual(get_res.status_code, 200)
        self.assertContains(get_res, 'Mobile App Releases')

        post_res = self.client.post(
            reverse('admin_app_releases_manage'),
            {
                'version': 'v1.2.0',
                'build_number': '3',
                'platform': 'android',
                'apk_download_url': 'https://github.com/Ranadhir-das/desikart_shop/releases/download/v1.2.0/Desikart-v1.2.0.apk',
                'release_notes': 'Faster checkout & bug fixes.',
                'is_active': 'on',
            },
        )
        self.assertRedirects(post_res, reverse('admin_app_releases_manage'))
        rel = AppRelease.objects.get(version='1.2.0')
        self.assertEqual(rel.build_number, 3)

        # Live mobile API immediately reports update available for v1.0.0 apps
        ver_res = self.client.get(
            f"{reverse('api_v1_app_version')}?current_version=1.0.0&build_number=1&platform=android"
        )
        self.assertTrue(ver_res.json()['update_available'])
        self.assertEqual(ver_res.json()['latest_version'], '1.2.0')

        # Pausing release stops prompting users
        self.client.post(reverse('admin_app_release_toggle', args=[rel.id]))
        paused_res = self.client.get(
            f"{reverse('api_v1_app_version')}?current_version=1.0.0&build_number=1&platform=android"
        )
        self.assertFalse(paused_res.json()['update_available'])

        # Deleting removes cleanly
        self.client.post(reverse('admin_app_release_delete', args=[rel.id]))
        self.assertFalse(AppRelease.objects.filter(id=rel.id).exists())







