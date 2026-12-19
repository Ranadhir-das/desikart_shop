<div align="center">
  <img src="store/static/store/img/desikart-logo.svg" alt="DesiKart Logo" width="220" />

  <h3>Modern Full-Stack E-Commerce Platform with Pure-Python ML Recommendations, HTML SMTP Alerts &amp; Operations Studio</h3>

  <p>
    <img src="https://img.shields.io/badge/Python-3.11+-141414?style=flat-square&logo=python&logoColor=F5B700" alt="Python 3.11+" />
    <img src="https://img.shields.io/badge/Django-5.2-135BC6?style=flat-square&logo=django&logoColor=white" alt="Django 5.2" />
    <img src="https://img.shields.io/badge/ML%20Engine-Pure%20Python%20(5%20Models)-F5B700?style=flat-square" alt="5-Model Pure-Python ML" />
    <img src="https://img.shields.io/badge/Tests-36%20Passing-16A34A?style=flat-square" alt="36 Automated Tests Passing" />
    <img src="https://img.shields.io/badge/Frontend-Zero%20Frameworks%20%2F%203D%20UI-141414?style=flat-square" alt="Zero-Framework 3D UI" />
  </p>
</div>

---

**DesiKart** is a production-hardened Django e-commerce application built with a clean modular service architecture, a custom obsidian-and-marigold storefront with 3D interactions, a 5-algorithm pure-Python recommendation engine, automated HTML SMTP notifications, and a dedicated **Admin Studio** for managing orders, inventory, multi-angle product galleries, customers, reviews, and live ML benchmarks.

---

## Visual Tour

### 1. Storefront Homepage
Three-tier sticky navigation with live search autocomplete, a rounded cobalt-and-marigold 3D hero carousel, 4-column service guarantees, curated collection tiles, and **Today's Deals of the Day** with a live midnight countdown pill.

![DesiKart Storefront Homepage](docs/screenshots/storefront-home.png)

### 2. Circular Top Categories & Filterable Catalog
Circular department showcase paired with a collapsible filter sidebar (Department, Price Range, In-Stock Only), pill sort tabs, 3D-tilting product cards with hover secondary-angle previews, and instant AJAX Add-to-Cart buttons.

![DesiKart Categories and Catalog](docs/screenshots/storefront-categories-catalog.png)

### 3. Product Detail Page — Multi-Angle 3D Gallery & Verified Reviews
Interactive vertical thumbnail selector, 3D-tilting media stage with native `<dialog>` fullscreen lightbox zoom, quantity-synced **Add to Cart** & **Buy Now**, 5-star rating histogram, **Frequently Bought Together**, and **Similar Products**.

![DesiKart Product Detail Page](docs/screenshots/product-detail.png)

### 4. Responsive Mobile Experience (`390 × 844`)
Adaptive header wrapping, swipeable department pills, zero horizontal overflow, collapsible mobile filters, and 2-column touch-friendly product cards.

<p align="center">
  <img src="docs/screenshots/storefront-mobile.png" alt="DesiKart Mobile Storefront" width="320" />
</p>

### 5. Admin Studio — Orders & Analytics Desk
Obsidian & marigold executive dashboard featuring KPI cards (Gross Revenue, AOV, Pending/Delivered Orders, Catalog Alerts), a Chart.js monthly revenue spline, department revenue share bars, Low Stock Watch with 1-click `+10` restock, CSV export, and printable invoices.

![DesiKart Admin Orders and Analytics](docs/screenshots/admin-orders-analytics.png)

### 6. Admin Studio — Products & Media Manager
Full product CRUD with multi-image drag-and-drop gallery uploads, stock filter pills (`Low Stock`, `Out of Stock`, `On Deal`, `Hidden`), inline `+5` restock, 1-click Live/Hidden publishing, and live **Cart Watchers** notices before triggering price-drop emails.

![DesiKart Admin Products Studio](docs/screenshots/admin-products-studio.png)

### 7. Admin Studio — Live Recommender AI Benchmark
Real-time offline evaluation metrics across all 5 recommendation strategies (Catalog Coverage, Category Diversity, Inverse-Popularity Novelty, Avg Items, and Per-Request Latency in milliseconds) with one-click cache invalidation.

![DesiKart Admin Recommender AI Benchmark](docs/screenshots/admin-recommender-ai.png)

---

## Key Features

### Shopper Experience & Storefront
- **3-Tier Navigation & Live Autocomplete**: Debounced, XSS-safe, keyboard-navigable (`/api/autocomplete/`) search dropdown with product thumbnails, department labels, prices, and discount percentages.
- **Product Variants (`ProductVariant` — Size / Color / SKU)**: Interactive pill picker on the Product Detail Page with live price override, SKU badge, and variant stock updates; distinct `(product, variant)` cart lines across both guest and logged-in carts; atomic variant stock deduction/restoration synced automatically to `Product.stock`; and full variant CRUD + `+5` restock in Admin Studio.
- **Guest Session Cart & Auto-Merge**: Anonymous shoppers can add, increment, decrement, and remove items (including variants) inside the native `<dialog>` AJAX cart drawer without logging in; signing in or completing OTP signup seamlessly merges guest cart items into the database cart while enforcing available stock caps.
- **Wishlist (`WishlistItem`) & Price-Drop Synergy**: One-click AJAX heart toggles on product cards and PDPs, dedicated `/wishlist/` page with `Move to Cart`, and automatic inclusion in both **Price Drop Alert** emails and personalized ML recommendations.
- **Promo Codes & Coupons (`Coupon`)**: Percentage (with optional max discount cap) and fixed-amount promo codes with minimum spend, expiry windows, usage limits, 1-click offer chips in Cart/Checkout (seeded demo codes: `WELCOME10` and `DESI200`), atomic `used_count` increment on checkout, automatic restoration on `Pending` order cancellation, and a dedicated Admin Studio Coupons Desk (`/admin-panel/coupons/`).
- **Multi-Angle Product Galleries (`ProductImage`)**: Upload unlimited secondary photos per product; supports hover angle swaps on cards, 3D turn transitions on the product page, and native `<dialog>` fullscreen zoom lightbox.
- **Smart Account Hub, Live Current Location & Multi-Address Book (`SavedAddress`, `CustomerProfile`)**: Dedicated `/profile/` hub with account KPI cards, browser **HTML5 GPS Current Location** + reverse-geocoding (`/api/location/reverse-geocode/`) with live OpenStreetMap preview, instant 6-digit Indian pincode serviceability & City/State auto-fill (`/api/location/pincode/<pincode>/`), labeled multi-address book (`Home`, `Work`, `Other` + 1-click default & Checkout selector), inline personal details & password change, wishlist preview, order status filters, and verified buyer reviews.
- **OTP-Verified Account Registration**: Cryptographically secure 6-digit email OTP (`secrets`), 10-minute expiry, attempt lockout, resend cooldown, optional custom username selection, and login via either email or username (`EmailOrUsernameModelBackend`).
- **Verified Buyer Reviews**: Only shoppers with a `Delivered` order for a product can rate and review it (1–5 stars + optional photo attachment), enforced by a database uniqueness constraint (`UniqueConstraint(product, user)`).

### 5-Algorithm Pure-Python Recommendation Engine
Implemented in [store/services/recommendations.py](store/services/recommendations.py) using pure Python (`math`, `collections`, `re`) + versioned Django `cache` invalidated via model signals — **zero `pandas`/`scikit-learn` startup bloat**:

| Algorithm | How It Works | Storefront Placement |
| :--- | :--- | :--- |
| **Content-Based (TF-IDF)** | Tokenizes product title, department, and description into L2-normalized TF-IDF vectors and ranks by sparse cosine similarity. | Product Detail (`Similar Products`) |
| **Collaborative Filtering** | User-based sparse cosine similarity over implicit purchases (non-cancelled orders) and explicit review ratings, with popular-item backfill. | Homepage (`Recommended For You`) |
| **Category & Budget-Based** | Computes each shopper's average historical spend per purchased department and scores unpurchased items by price proximity (50%), rating (30%), and review popularity (20%). | Homepage (`Within Your Budget`) |
| **Frequently Bought Together** | Market-basket co-occurrence ranking products purchased together in the same non-cancelled orders. | Product Detail (`Frequently Bought Together`) |
| **Hybrid Recommender** | Combines collaborative, content-based, and top-rated signals with `exclude_products` cross-shelf deduplication. | Homepage (`Today's Deals of the Day`) |

### Automated HTML SMTP Notifications
Implemented in [store/services/notification_service.py](store/services/notification_service.py) using Django HTML templates + plain-text fallbacks and `transaction.on_commit(...)` (gracefully logging SMTP errors without crashing transactions):
- **Cart & Wishlist Price-Drop Alerts**: Automatically detects effective price drops via `pre_save`/`post_save` signals in [store/signals.py](store/signals.py) and emails shoppers who currently have that item in their cart or wishlist (deduplicated per email, ignored on stock-only updates or price increases).
- **Order Lifecycle Emails**: Sends branded status emails with an inline 4-step progress tracker for `Pending` (Order Confirmed), `Packed`, `Shipped`, `Delivered`, and `Cancelled` orders.

### Admin Studio Operations Desk
- **Orders & Fulfillment (`/admin-panel/orders/`)**: Monthly Chart.js revenue analytics, AOV & revenue KPIs, status filters with live counts, formula-safe CSV export (`/admin-panel/orders/export-csv/`), and printable packing slip invoices (`/admin-panel/orders/<id>/invoice/`).
- **Products, Variants & Multi-Image Studio (`/admin-panel/products/`)**: Create/edit/delete products, drag-and-drop multi-image uploader, Size/Color/SKU variant manager with per-variant `+5` restock & pause toggle, inline `+5` restock, 1-click Live/Hidden toggle, and Cart & Wishlist Watchers price-drop preview.
- **Promo Codes & Coupons Desk (`/admin-panel/coupons/`)**: Create percentage or flat-amount coupons with min spend, max cap, usage limits, expiry dates, live Active/Paused toggle, and deletion.
- **Departments Manager (`/admin-panel/categories/`)**: Create, rename, replace circular thumbnails, and safely delete empty departments.
- **Customer Directory (`/admin-panel/customers/`)**: Lifetime spend (LTV), order count, saved shipping contact/city/pincode, and search.
- **Review Moderation (`/admin-panel/reviews/`)**: Rating distribution KPIs, `5★`–`1★` filter pills, attachment previews, and confirmation-guarded deletion.
- **Recommender AI Health (`/admin-panel/recommendations/`)**: Live offline benchmark table and cache reset button.

### Security & Stability Highlights
- Split environment settings (`desikart_project/settings/{base,dev,prod}.py`) driven by `.env` via `django-environ`, with full HTTPS/HSTS/secure-cookie enforcement in `prod.py`.
- Atomic row-locked inventory checkout (`transaction.atomic()` + `select_for_update()`) preventing overselling and restoring stock on cancellation.
- All state-changing endpoints enforce `POST` + CSRF protection; deleted products preserve historical order item snapshots via `OrderItem.product_name`.
- **Cache-Backed Rate Limiting & Anti-Abuse**: Protects login (IP + account brute-force limits returning HTTP `429`), OTP email issuance (IP limit + cache-backed email cooldown that resists cookie-clearing bypasses), and the Contact form.
- **Pillow Image Verification & EXIF Sanitization**: Every uploaded product, gallery, category, and review image is verified with `Image.verify()`, auto-oriented, and re-encoded to strip EXIF/GPS metadata and reject spoofed files.
- **Branded Error Pages**: Dedicated `404`, `403`, and `500` templates matching the DesiKart storefront aesthetic.
- Verified with `manage.py check --deploy` (**0 warnings**) and **36 automated tests** covering models, variants, auth/OTP, rate limiting, EXIF sanitization, guest cart + merge, wishlist, coupons, checkout, live location/pincode APIs, multi-address book, notifications, recommendations, autocomplete, and Admin Studio operations.

---

## Project Architecture

```text
desikart_shop/
├── manage.py
├── requirements.txt
├── .env.example
├── docs/
│   └── screenshots/                # Storefront & Admin Studio screenshots
├── desikart_project/
│   ├── urls.py
│   ├── wsgi.py / asgi.py
│   └── settings/
│       ├── __init__.py             # Loads dev.py or prod.py via DJANGO_ENV
│       ├── base.py                 # Core apps, cache, SMTP, OTP policy, logging
│       ├── dev.py                  # Local development settings
│       └── prod.py                 # Production HTTPS/HSTS/cookie hardening
└── store/
    ├── models.py                   # Category, Product, ProductImage, ProductVariant, Cart, WishlistItem, Coupon, Order, Review, CustomerProfile
    ├── forms.py                    # Validated forms + Pillow EXIF image sanitization
    ├── backends.py                 # EmailOrUsernameModelBackend
    ├── signals.py                  # Cache invalidation, Guest-Cart auto-merge & Price Drop alerts
    ├── context_processors.py       # Cached categories, guest/DB cart count, wishlist IDs & saved pincode
    ├── evaluation.py               # Offline ML benchmark (Coverage, Diversity, Novelty, Latency)
    ├── admin.py                    # Django Admin registrations & inlines
    ├── urls.py                     # All storefront, API, auth & Admin Studio routes
    ├── tests.py                    # 33 automated tests
    ├── services/
    │   ├── auth_service.py         # Secure OTP generation, hashing, expiry, cache cooldown & lockout
    │   ├── cart_service.py         # Variant-aware DB + Guest Session Cart & auto-merge
    │   ├── coupon_service.py       # Promo code validation, discount calculation & session state
    │   ├── order_service.py        # Atomic checkout, variant/product stock sync, coupons & status emails
    │   ├── rate_limit.py           # Cache-backed IP & account rate limiting
    │   ├── notification_service.py # Branded HTML order & price-drop email delivery
    │   └── recommendations.py      # 5-algorithm cached pure-Python ML engine
    ├── views/
    │   ├── catalog.py              # Home, PDP (variants + gallery), /api/autocomplete/, About & Contact
    │   ├── cart.py                 # Guest/DB Cart page, AJAX mutations, promo codes & JSON drawer summary
    │   ├── wishlist.py             # Wishlist page, AJAX heart toggle & Move to Cart
    │   ├── checkout.py             # Variant-aware Cart/Buy-Now checkout, profile auto-fill & cancel
    │   ├── auth.py                 # Rate-limited Login, OTP signup, profile & saved address updates
    │   ├── reviews.py              # Verified-buyer review submission & updates
    │   └── admin_panel.py          # Admin Studio (Orders, Products/Variants, Coupons, Categories, Customers, Reviews, AI)
    ├── management/commands/
    │   ├── seed_demo_catalog.py    # Idempotent 6-category, 30-product catalog seeder
    │   └── evaluate_recommendations.py  # CLI benchmark for all 5 recommendation models
    ├── static/store/
    │   ├── css/                    # tokens.css, storefront.css, admin.css
    │   ├── js/                     # storefront.js (3D tilt, gallery, drawer, autocomplete, countdown), admin.js
    │   └── img/                    # Custom DesiKart SVG logos & SVG/PNG favicons
    └── templates/store/            # Storefront, Admin Studio, partials & HTML email templates
```

---

## Quick Start (Local Development)

### Prerequisites
- Python **3.11+**
- `pip` and `venv`

### 1. Clone & Set Up Virtual Environment
```bash
git clone https://github.com/Ranadhir-das/desikart_shop.git
cd desikart_shop

python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure Environment Variables
```bash
cp .env.example .env
```
Edit `.env` if you want real Gmail/SMTP delivery (leave `EMAIL_USER` / `EMAIL_PASS` blank in development to print emails safely to the terminal console):

| Variable | Default (Dev) | Purpose |
| :--- | :--- | :--- |
| `DJANGO_ENV` | `development` | Selects `settings/dev.py` (`production` loads `settings/prod.py`) |
| `DEBUG` | `True` | Always forced `False` in `prod.py` |
| `SECRET_KEY` | Dev fallback | Required strong random key in production |
| `ALLOWED_HOSTS` | `127.0.0.1,localhost` | Comma-separated allowed hostnames |
| `SITE_URL` | `http://127.0.0.1:8000` | Base URL for links & images inside HTML notification emails |
| `EMAIL_USER` / `EMAIL_PASS` | *(blank = console)* | SMTP username and App Password for live email notifications |
| `SUPPORT_EMAIL` / `SUPPORT_PHONE` | `support@desikart.com` | Shown on Contact page, footer, and email footers |

### 3. Migrate, Seed Demo Catalog & Create Admin User
```bash
python manage.py migrate
python manage.py seed_demo_catalog
python manage.py createsuperuser
```

### 4. Start the Server
```bash
python manage.py runserver
```

Open in your browser:
- **Storefront**: http://127.0.0.1:8000/
- **Wishlist**: http://127.0.0.1:8000/wishlist/
- **Admin Studio (Orders & Analytics)**: http://127.0.0.1:8000/admin-panel/orders/
- **Products, Variants & Media Studio**: http://127.0.0.1:8000/admin-panel/products/
- **Promo Codes & Coupons Desk**: http://127.0.0.1:8000/admin-panel/coupons/
- **Recommender AI Benchmark**: http://127.0.0.1:8000/admin-panel/recommendations/
- **Customer Directory**: http://127.0.0.1:8000/admin-panel/customers/
- **Reviews Moderation**: http://127.0.0.1:8000/admin-panel/reviews/
- **Django Admin**: http://127.0.0.1:8000/admin/

---

## Testing & Useful Commands

```bash
# Run the full automated test suite (36 tests)
python manage.py test -v 2

# Benchmark all 5 recommendation algorithms from the CLI
python manage.py evaluate_recommendations

# Verify Django production security checks
DJANGO_ENV=production SECRET_KEY="replace-with-prod-secret" python manage.py check --deploy

# Collect static assets for production hosting
python manage.py collectstatic --noinput
```

---

## Production Deployment (PythonAnywhere / Linux WSGI)

1. Pull `main` and install dependencies:
   ```bash
   git pull origin main
   pip install -r requirements.txt
   ```
2. Set `DJANGO_ENV=production`, a strong `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SITE_URL`, and SMTP credentials (`EMAIL_USER`, `EMAIL_PASS`) in your server `.env`.
3. Run migrations & collect static files:
   ```bash
   python manage.py migrate
   python manage.py collectstatic --noinput
   ```
4. Map `/static/` -> `static_root/` and `/media/` -> `media/` in your WSGI/web server configuration, then reload the web app.

---

## Author

Built by [**Ranadhir**](https://github.com/Ranadhir-das) — DesiKart Store, Asansol, West Bengal, India.
