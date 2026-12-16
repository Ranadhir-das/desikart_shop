from decimal import Decimal
import io
import shutil
import tempfile
import time

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from store.evaluation import evaluate_all_algorithms
from store.models import (
    Cart,
    CartItem,
    Category,
    CustomerProfile,
    Order,
    OrderItem,
    Product,
    ProductImage,
    Review,
)
from store.services.auth_service import (
    SESSION_OTP_ATTEMPTS_KEY,
    SESSION_OTP_EXPIRES_KEY,
)
from store.services.recommendations import (
    get_budget_based_recommendations,
    get_collaborative_recommendations,
    get_content_based_recommendations,
    get_frequently_bought_together,
    get_hybrid_recommendations,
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
            reverse('admin_recommendations_analytics'),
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
        # Anonymous cart summary returns authenticated=False
        anon = self.client.get(reverse('cart_summary_json'))
        self.assertEqual(anon.status_code, 200)
        self.assertFalse(anon.json()['authenticated'])

        # Anonymous AJAX add-to-cart returns 401 JSON
        unauth_add = self.client.post(
            reverse('add_to_cart', args=[self.p_cheap.id]),
            {'quantity': 2},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(unauth_add.status_code, 401)

        # Authenticated AJAX add + drawer summary + increment
        self.client.force_login(self.shopper)
        add_res = self.client.post(
            reverse('add_to_cart', args=[self.p_cheap.id]),
            {'quantity': 2},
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


