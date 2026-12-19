from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from store.models import (
    Category,
    Coupon,
    CustomerProfile,
    Product,
    ProductImage,
    ProductVariant,
    Review,
)


class Command(BaseCommand):
    help = 'Seed rich DesiKart dummy categories, multi-image products, and verified buyer reviews idempotently.'

    @transaction.atomic
    def handle(self, *args, **options):
        # 1. Categories with crisp thumbnails
        categories_spec = [
            ('Clothes', 'clothes', 'categories/cat_clothes.jpg'),
            ('Personal Care', 'personal-care', 'categories/cat_personal_care.jpg'),
            ('Electronics', 'electronics', 'categories/cat_electronics.jpg'),
            ('Footwear', 'footwear', 'categories/cat_footwear.jpg'),
            ('Home & Kitchen', 'home-kitchen', 'categories/cat_home_kitchen.jpg'),
            ('Accessories', 'accessories', 'categories/cat_accessories.jpg'),
        ]

        cat_map = {}
        for name, slug, image_path in categories_spec:
            cat = Category.objects.filter(slug=slug).first() or Category.objects.filter(name__iexact=name).first()
            if cat is None:
                cat = Category.objects.create(name=name, slug=slug, image=image_path)
            else:
                cat.image = image_path
                cat.save(update_fields=['image'])
            cat_map[slug] = cat

        # 2. Rich dummy products with multi-angle galleries
        products_spec = [
            {
                'slug': 'sonicpro-anc-wireless-headphones',
                'category': 'electronics',
                'name': 'SonicPro Studio ANC Wireless Over-Ear Headphones',
                'description': (
                    'Active Noise Cancellation up to 40 dB with 40mm dynamic drivers, '
                    '45-hour battery backup, plush memory-foam earcups, and USB-C fast charging. '
                    'Includes foldable travel carrying case for work and flights.'
                ),
                'price': Decimal('4999.00'),
                'discount_price': Decimal('2799.00'),
                'stock': 18,
                'image': 'products/headphones_main.jpg',
                'gallery': [
                    ('products/gallery/headphones_side.jpg', 'Folded headphones with travel carry case'),
                ],
                'reviews': [
                    (5, 'Noise cancellation blocks train and office chatter easily. Very comfortable over long sessions.'),
                    (4, 'Crisp bass and the included travel pouch feels sturdy.'),
                ],
            },
            {
                'slug': 'pulsefit-amoled-smartwatch-midnight',
                'category': 'electronics',
                'name': 'PulseFit Pro 1.43" AMOLED Bluetooth Calling Smartwatch',
                'description': (
                    'Always-on 1.43-inch AMOLED display housed in a brushed graphite aluminum bezel '
                    'with rotating crown, 100+ sports modes, SpO2 & heart-rate tracking, and 7-day battery life.'
                ),
                'price': Decimal('5499.00'),
                'discount_price': Decimal('2999.00'),
                'stock': 14,
                'image': 'products/smartwatch_main.jpg',
                'gallery': [
                    ('products/gallery/smartwatch_angle.jpg', 'Side crown and aluminum bezel close-up'),
                    ('products/gallery/smartwatch_side.jpg', 'Tilted dial and midnight blue strap profile'),
                ],
                'reviews': [
                    (5, 'AMOLED screen stays sharp even in bright afternoon sunlight. Great battery backup.'),
                    (5, 'Strap feels soft on the wrist and rotating crown scrolls smoothly.'),
                ],
            },
            {
                'slug': 'aquabeat-waterproof-bluetooth-speaker',
                'category': 'electronics',
                'name': 'AquaBeat 20W IPX7 Waterproof Portable Bluetooth Speaker',
                'description': (
                    '360-degree rich stereo sound wrapped in durable ocean-blue woven acoustic mesh. '
                    'IPX7 waterproof rating, 14-hour playback, and dual-speaker stereo pairing.'
                ),
                'price': Decimal('2999.00'),
                'discount_price': Decimal('1699.00'),
                'stock': 22,
                'image': 'products/speaker_main.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Surprising punchy bass for its compact size. Great for balcony and weekend trips.'),
                ],
            },
            {
                'slug': 'aerostride-knit-running-sneakers',
                'category': 'footwear',
                'name': 'AeroStride Breathable Knit Mesh Running Sneakers',
                'description': (
                    'Featherlight engineered knit upper paired with responsive dual-density cushioning '
                    'and high-traction rubber outsole. Built for daily jogs, gym sessions, and all-day walking.'
                ),
                'price': Decimal('3299.00'),
                'discount_price': Decimal('1899.00'),
                'stock': 16,
                'image': 'products/sneakers_main.jpg',
                'gallery': [
                    ('products/gallery/sneakers_top.jpg', 'Pair top three-quarter view'),
                ],
                'reviews': [
                    (5, 'Super lightweight and zero heel rub right out of the box. Looks clean with jeans too.'),
                    (4, 'Comfortable cushion for morning 5K runs, true to size.'),
                ],
            },
            {
                'slug': 'handloom-indigo-pure-linen-shirt',
                'category': 'clothes',
                'name': 'Handloom Indigo Pure Linen Casual Shirt for Men',
                'description': (
                    '100% breathable European-flax woven linen shirt tailored in a relaxed modern fit '
                    'with coconut-shell style buttons and soft washed finish tailored for Indian summers.'
                ),
                'price': Decimal('2199.00'),
                'discount_price': Decimal('1299.00'),
                'stock': 11,
                'image': 'products/linen_shirt_main.jpg',
                'gallery': [
                    ('products/gallery/linen_shirt_detail.jpg', 'Collar buttons and woven linen texture detail'),
                ],
                'reviews': [
                    (5, 'Authentic breathable linen weave and neat stitching around the collar.'),
                    (5, 'Wore it all day in humid weather and stayed comfortable.'),
                ],
            },
            {
                'slug': 'nomad-water-resistant-laptop-backpack',
                'category': 'clothes',
                'name': 'Nomad 28L Water-Resistant 16" Laptop Commuter Backpack',
                'description': (
                    'Structured charcoal weather-resistant weave with tan vegan-leather accents, '
                    'padded 16-inch laptop compartment, luggage pass-through strap, and quick-access organizer.'
                ),
                'price': Decimal('2699.00'),
                'discount_price': Decimal('1499.00'),
                'stock': 15,
                'image': 'products/backpack_main.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Fits my 15.6-inch laptop, charger, and lunchbox cleanly without looking bulky.'),
                ],
            },
            {
                'slug': 'radiance-20-vitamin-c-glow-serum',
                'category': 'personal-care',
                'name': 'Radiance 20% Vitamin C + Hyaluronic Brightening Serum (30ml)',
                'description': (
                    'Dermatologically tested stable Vitamin C serum enriched with Ferulic Acid and '
                    'Hyaluronic Acid to fade dullness, boost natural glow, and hydrate without greasiness.'
                ),
                'price': Decimal('899.00'),
                'discount_price': Decimal('549.00'),
                'stock': 26,
                'image': 'products/serum_main.jpg',
                'gallery': [
                    ('products/gallery/serum_angle.jpg', 'Amber glass bottle and pipette dropper detail'),
                ],
                'reviews': [
                    (5, 'Absorbs fast under sunscreen with zero stickiness. Noticeable brightness in two weeks.'),
                    (4, 'Clean amber bottle and smooth dropper dispenser.'),
                ],
            },
            {
                'slug': 'brewglass-electric-borosilicate-kettle',
                'category': 'home-kitchen',
                'name': 'BrewGlass 1.8L Borosilicate Glass & Steel Electric Kettle',
                'description': (
                    '1500W rapid-boil electric kettle crafted from thermal-shock-resistant borosilicate glass '
                    'and 304 stainless steel base with auto shut-off, boil-dry protection, and 360-degree swivel.'
                ),
                'price': Decimal('2199.00'),
                'discount_price': Decimal('1199.00'),
                'stock': 19,
                'image': 'products/kettle_main.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Boils 1 litre of water in under 3 minutes and super easy to clean.'),
                ],
            },
            {
                'slug': 'thermacore-insulated-vacuum-flask-1l',
                'category': 'home-kitchen',
                'name': 'ThermaCore 1L Double-Wall Vacuum Insulated Steel Flask',
                'description': (
                    'Food-grade 304 stainless steel double-wall vacuum bottle in matte navy finish. '
                    'Keeps water ice-cold for 24 hours or chai piping hot for 12 hours with a leak-proof steel lid.'
                ),
                'price': Decimal('1199.00'),
                'discount_price': Decimal('699.00'),
                'stock': 30,
                'image': 'products/flask_main.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Zero condensation in my bag and water stays chilled through the whole office day.'),
                    (4, 'Nice matte finish and leak-proof screw cap.'),
                ],
            },
            {
                'slug': 'keychronix-75-wireless-mechanical-keyboard',
                'category': 'electronics',
                'name': 'KeyChronix 75% Wireless Hot-Swappable Mechanical Keyboard',
                'description': (
                    'Compact 75% layout wireless mechanical keyboard featuring matte charcoal chassis, '
                    'double-shot PBT keycaps with warm gold Escape accent, tactile brown switches, '
                    'and multi-device Bluetooth 5.1 + USB-C wired connectivity.'
                ),
                'price': Decimal('3499.00'),
                'discount_price': Decimal('2699.00'),
                'stock': 4,
                'image': 'products/keyboard_main.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Thocky typing feel right out of the box and pairs instantly with my Mac and Windows PC.'),
                    (5, 'Compact footprint frees up loads of desk space.'),
                ],
            },
            {
                'slug': 'voltdock-65w-gan-fast-charger',
                'category': 'electronics',
                'name': 'VoltDock 65W GaN 3-Port USB-C Fast Wall Charger',
                'description': (
                    'Pocket-sized Gallium Nitride 65W fast adapter with dual USB-C PD ports and one USB-A '
                    'Quick Charge port. Safely fast-charges laptops, smartphones, and earbuds simultaneously.'
                ),
                'price': Decimal('1999.00'),
                'discount_price': Decimal('1399.00'),
                'stock': 24,
                'image': 'products/gan_charger_main.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Replaced both my laptop brick and phone charger on work trips. Runs surprisingly cool.'),
                ],
            },
            {
                'slug': 'poco-c85x-5g-smartphone-sunset-gold',
                'category': 'electronics',
                'name': 'POCO C85x 5G Smartphone (Sunset Gold, 4GB RAM, 128GB)',
                'description': (
                    'Ultra-smooth 120Hz HD+ display paired with a power-efficient 5G processor, '
                    '50MP AI dual rear camera, 5160mAh all-day battery, and side-mounted fingerprint sensor.'
                ),
                'price': Decimal('17999.00'),
                'discount_price': Decimal('15469.00'),
                'stock': 9,
                'image': 'products/poco_c85x.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Sunset Gold finish looks gorgeous in hand and battery easily lasts a day and a half.'),
                    (4, 'Great value 5G phone with smooth scrolling.'),
                ],
            },
            {
                'slug': 'zebronics-phero-rgb-optical-gaming-mouse',
                'category': 'electronics',
                'name': 'Zebronics Phero Wired Optical Gaming Mouse (1600 DPI)',
                'description': (
                    'Ergonomic ambidextrous optical mouse featuring dedicated on-the-fly DPI switch, '
                    'responsive left/right microswitches, braided USB cable, and subtle breathing RGB glow.'
                ),
                'price': Decimal('499.00'),
                'discount_price': Decimal('249.00'),
                'stock': 35,
                'image': 'products/zeb_mouse.webp',
                'gallery': [],
                'reviews': [
                    (4, 'Smooth tracking and comfortable palm grip at an unbeatable price.'),
                ],
            },
            {
                'slug': 'frontech-rgb-gaming-keyboard-mouse-combo',
                'category': 'electronics',
                'name': 'Frontech KB-0040 RGB Gaming Keyboard & Optical Mouse Combo',
                'description': (
                    'Full-size rainbow backlit multimedia gaming keyboard bundled with an ergonomic '
                    'high-precision optical mouse. Plug-and-play USB setup built for study and gaming desks.'
                ),
                'price': Decimal('1199.00'),
                'discount_price': Decimal('699.00'),
                'stock': 16,
                'image': 'products/gaming_combo.webp',
                'gallery': [
                    ('products/gallery/gaming_combo_alt.webp', 'RGB desk lighting alternate view'),
                ],
                'reviews': [
                    (5, 'Bright LED keys and responsive combo — ideal budget desktop bundle.'),
                ],
            },
            {
                'slug': 'aerowalk-cognac-full-grain-leather-loafers',
                'category': 'footwear',
                'name': 'AeroWalk Cognac Full-Grain Leather Penny Loafers',
                'description': (
                    'Hand-finished cognac tan full-grain leather slip-on loafers lined with breathable '
                    'cushioned footbeds and flexible rubber grip soles for office and smart-casual evenings.'
                ),
                'price': Decimal('2999.00'),
                'discount_price': Decimal('2199.00'),
                'stock': 3,
                'image': 'products/loafers_main.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Rich cognac leather finish and soft insole — comfortable from day one.'),
                ],
            },
            {
                'slug': 'cloudstep-ergonomic-comfort-slide-sandals',
                'category': 'footwear',
                'name': 'CloudStep Ergonomic Cushioned EVA Slide Sandals',
                'description': (
                    'Ultra-lightweight contoured EVA recovery slides with deep arch support, '
                    'water-friendly anti-skid textured sole, and minimalist charcoal matte finish.'
                ),
                'price': Decimal('1199.00'),
                'discount_price': Decimal('799.00'),
                'stock': 28,
                'image': 'products/slides_main.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Like walking on memory foam around the house and after gym workouts.'),
                    (4, 'True to size and dries in minutes.'),
                ],
            },
            {
                'slug': 'denimcraft-straight-fit-utility-cargo-jeans',
                'category': 'clothes',
                'name': "DenimCraft Men's Straight Fit Multi-Pocket Utility Cargo Jeans",
                'description': (
                    'Heavyweight washed cotton denim cut in a relaxed straight silhouette with dual side '
                    'flap cargo pockets, reinforced bar-tack stitching, and all-day comfort stretch.'
                ),
                'price': Decimal('1699.00'),
                'discount_price': Decimal('999.00'),
                'stock': 14,
                'image': 'products/denim_cargo.webp',
                'gallery': [],
                'reviews': [
                    (5, 'Great streetwear fit and spacious side pockets without sagging.'),
                ],
            },
            {
                'slug': 'redtape-classic-straight-indigo-jeans',
                'category': 'clothes',
                'name': "RedTape Classic Straight Fit Indigo Denim Jeans for Men",
                'description': (
                    'Timeless mid-rise indigo blue cotton-elastane denim featuring 5-pocket styling, '
                    'clean enzyme wash, and durable brass rivet detailing for effortless everyday wear.'
                ),
                'price': Decimal('1499.00'),
                'discount_price': Decimal('799.00'),
                'stock': 21,
                'image': 'products/indigo_jeans.webp',
                'gallery': [],
                'reviews': [
                    (5, 'Solid fabric weight and neat straight taper that pairs with shirts or sneakers.'),
                    (4, 'Color stays rich after multiple washes.'),
                ],
            },
            {
                'slug': 'bluertone-floral-a-line-maxi-dress',
                'category': 'clothes',
                'name': "BluerTone Women's A-Line Blue & White Floral Maxi Dress",
                'description': (
                    'Breezy ankle-length A-line maxi dress crafted in soft printed rayon-cotton blend '
                    'with flattering cinched waist and airy flutter sleeves for brunches and holidays.'
                ),
                'price': Decimal('1999.00'),
                'discount_price': Decimal('1299.00'),
                'stock': 12,
                'image': 'products/maxi_dress.webp',
                'gallery': [],
                'reviews': [
                    (5, 'Lightweight flowy fabric and exact print colors as pictured!'),
                ],
            },
            {
                'slug': 'plum-niacinamide-rice-water-face-wash',
                'category': 'personal-care',
                'name': 'Plum Simply Bright 2% Niacinamide & Rice Water Face Wash',
                'description': (
                    'Gentle soap-free daily gel cleanser powered by 2% Niacinamide and fermented rice water '
                    'to remove excess oil, soften blemishes, and preserve skin barrier hydration.'
                ),
                'price': Decimal('399.00'),
                'discount_price': Decimal('299.00'),
                'stock': 32,
                'image': 'products/niacinamide_wash.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Leaves skin fresh and supple without any tight dry feeling.'),
                ],
            },
            {
                'slug': 'avca-hyaluronic-acid-pore-toner',
                'category': 'personal-care',
                'name': 'AVCA Hyaluronic Acid Hydration & Pore Refining Toner',
                'description': (
                    'Alcohol-free Korean-inspired hydrating essence toner packed with multi-weight '
                    'Hyaluronic Acid to visibly calm redness, tighten pores, and prep skin for serums.'
                ),
                'price': Decimal('699.00'),
                'discount_price': Decimal('459.00'),
                'stock': 19,
                'image': 'products/hyaluronic_toner.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Super refreshing under Vitamin C serum — bottle lasts months.'),
                ],
            },
            {
                'slug': 'matrix-day-date-steel-analog-watch',
                'category': 'accessories',
                'name': 'Matrix Day & Date Classic Stainless Steel Analog Watch',
                'description': (
                    'Precision quartz movement set in a sunburst dial with luminous markers, live day-date '
                    'complication, scratch-resistant mineral glass, and brushed stainless steel link strap.'
                ),
                'price': Decimal('1799.00'),
                'discount_price': Decimal('999.00'),
                'stock': 15,
                'image': 'products/matrix_watch.jpg',
                'gallery': [
                    ('products/gallery/watch_alt.jpg', 'Classic dark dial strap detail view'),
                ],
                'reviews': [
                    (5, 'Looks far more expensive than its price tag — clean day-date window.'),
                    (4, 'Sturdy clasp and comfortable link weight.'),
                ],
            },
            {
                'slug': 'mesmera-crystal-mixed-cut-earrings',
                'category': 'accessories',
                'name': 'Mesmera Crystal Mixed-Cut Rhodium Drop Earring Jackets',
                'description': (
                    'Delicate rhodium-plated mixed-cut cubic zirconia drop earring jackets designed to '
                    'transition effortlessly from festive evenings to minimalist stud daytime wear.'
                ),
                'price': Decimal('799.00'),
                'discount_price': Decimal('428.00'),
                'stock': 5,
                'image': 'products/crystal_earrings.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Sparkles nicely under warm lighting and super lightweight on the ears.'),
                ],
            },
            {
                'slug': 'shining-diva-rose-gold-tulip-bracelet',
                'category': 'accessories',
                'name': 'Shining Diva Rose-Gold Plated Tulip Charm Bracelet',
                'description': (
                    'Fine rose-gold plated adjustable wrist bracelet accented with delicate pearlescent '
                    'tulip charms and secure lobster clasp. Gift-box ready for birthdays and anniversaries.'
                ),
                'price': Decimal('599.00'),
                'discount_price': Decimal('249.00'),
                'stock': 23,
                'image': 'products/tulip_bracelet.jpg',
                'gallery': [],
                'reviews': [
                    (5, 'Dainty finish and adjustable chain fits comfortably.'),
                ],
            },
        ]

        # Ensure 2 clean reviewer accounts & CustomerProfiles exist for realistic ratings & CRM
        reviewers = []
        for uname, email, fname, lname, phone, addr, city, state, pin in [
            (
                'ananya_verified',
                'ananya.buyer@desikart.local',
                'Ananya',
                'Bose',
                '9830123456',
                '24 Park Street, Salt Lake Sector II',
                'Kolkata',
                'West Bengal',
                '700091',
            ),
            (
                'rohit_verified',
                'rohit.buyer@desikart.local',
                'Rohit',
                'Verma',
                '9876512340',
                '18 Station Road, Civil Lines',
                'Asansol',
                'West Bengal',
                '713301',
            ),
        ]:
            user, created = User.objects.get_or_create(
                username=uname,
                defaults={'email': email, 'first_name': fname, 'last_name': lname},
            )
            if created:
                user.set_unusable_password()
                user.save(update_fields=['password'])
            CustomerProfile.objects.update_or_create(
                user=user,
                defaults={
                    'phone_number': phone,
                    'shipping_address': addr,
                    'city': city,
                    'state': state,
                    'zip_code': pin,
                },
            )
            reviewers.append(user)

        created_count = 0
        updated_count = 0
        for spec in products_spec:
            product, created = Product.objects.update_or_create(
                slug=spec['slug'],
                defaults={
                    'category': cat_map[spec['category']],
                    'name': spec['name'],
                    'description': spec['description'],
                    'price': spec['price'],
                    'discount_price': spec['discount_price'],
                    'stock': spec['stock'],
                    'is_available': True,
                    'image': spec['image'],
                },
            )
            if created:
                created_count += 1
            else:
                updated_count += 1

            # Sync multi-angle gallery images idempotently
            existing_paths = set(product.gallery_images.values_list('image', flat=True))
            for idx, (gal_path, alt_text) in enumerate(spec['gallery'], start=1):
                if gal_path not in existing_paths:
                    ProductImage.objects.create(
                        product=product,
                        image=gal_path,
                        alt_text=alt_text,
                        sort_order=idx,
                    )

            # Seed realistic verified reviews idempotently
            for r_idx, (stars, text) in enumerate(spec['reviews']):
                reviewer = reviewers[r_idx % len(reviewers)]
                Review.objects.get_or_create(
                    product=product,
                    user=reviewer,
                    defaults={'stars': stars, 'review_text': text},
                )

            # Seed realistic Size / Color variants for Clothes and Footwear products
            variant_templates = []
            if spec['category'] == 'clothes':
                variant_templates = [
                    ('S', '', max(2, spec['stock'] // 5)),
                    ('M', '', max(3, spec['stock'] // 3)),
                    ('L', '', max(3, spec['stock'] // 3)),
                    ('XL', '', max(2, spec['stock'] // 4)),
                ]
            elif spec['category'] == 'footwear':
                variant_templates = [
                    ('UK 7', '', max(1, spec['stock'] // 4)),
                    ('UK 8', '', max(2, spec['stock'] // 3)),
                    ('UK 9', '', max(2, spec['stock'] // 3)),
                    ('UK 10', '', max(1, spec['stock'] // 4)),
                ]

            if variant_templates:
                for size_val, color_val, var_stock in variant_templates:
                    ProductVariant.objects.get_or_create(
                        product=product,
                        size=size_val,
                        color=color_val,
                        defaults={'stock': var_stock, 'is_active': True},
                    )
                product.sync_stock_from_variants()

        # Seed idempotent demo promo codes so shoppers can test Cart & Checkout discounts right away
        for code, desc, dtype, dval, min_amt, max_cap in [
            (
                'WELCOME10',
                '10% off (up to ₹500) on orders above ₹499',
                Coupon.TYPE_PERCENT,
                Decimal('10.00'),
                Decimal('499.00'),
                Decimal('500.00'),
            ),
            (
                'DESI200',
                'Flat ₹200 off on orders above ₹1,499',
                Coupon.TYPE_FIXED,
                Decimal('200.00'),
                Decimal('1499.00'),
                None,
            ),
        ]:
            Coupon.objects.get_or_create(
                code=code,
                defaults={
                    'description': desc,
                    'discount_type': dtype,
                    'discount_value': dval,
                    'min_order_amount': min_amt,
                    'max_discount_amount': max_cap,
                    'is_active': True,
                },
            )

        self.stdout.write(
            self.style.SUCCESS(
                f'Seeded catalog: {len(cat_map)} categories, {created_count} new products, '
                f'{updated_count} updated products (total products: {Product.objects.count()}, '
                f'variants: {ProductVariant.objects.count()}, coupons: {Coupon.objects.count()}).'
            )
        )
