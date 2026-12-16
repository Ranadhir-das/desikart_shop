<div align="center">
  <img src="store/static/store/img/desikart-logo.svg" alt="DesiKart Logo" width="220" />

  <h3>Modern Full-Stack E-Commerce Platform with Pure-Python ML Recommendations, HTML SMTP Alerts &amp; Operations Studio</h3>

  <p>
    <img src="https://img.shields.io/badge/Python-3.11+-141414?style=flat-square&logo=python&logoColor=F5B700" alt="Python 3.11+" />
    <img src="https://img.shields.io/badge/Django-5.2-135BC6?style=flat-square&logo=django&logoColor=white" alt="Django 5.2" />
    <img src="https://img.shields.io/badge/ML%20Engine-Pure%20Python%20(5%20Models)-F5B700?style=flat-square" alt="5-Model Pure-Python ML" />
    <img src="https://img.shields.io/badge/Tests-23%20Passing-16A34A?style=flat-square" alt="23 Automated Tests Passing" />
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
- **Multi-Angle Product Galleries (`ProductImage`)**: Upload unlimited secondary photos per product; supports hover angle swaps on cards, 3D turn transitions on the product page, and native `<dialog>` fullscreen zoom lightbox.
- **AJAX Slide-Over Cart Drawer**: Native `<dialog>` cart drawer synced in real time across add, increment, decrement, and remove actions with stock enforcement and MRP savings breakdown.
- **Smart Checkout & Saved Addresses (`CustomerProfile`)**: Auto-fills delivery details from saved profile addresses, supports 1-click `"Save this address to my profile"`, quantity-aware **Buy Now**, and self-service cancellation for `Pending` orders (automatically restoring inventory).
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
- **Cart Price-Drop Alerts**: Automatically detects effective price drops via `pre_save`/`post_save` signals in [store/signals.py](store/signals.py) and emails shoppers who currently have that item in their cart (deduplicated per email, ignored on stock-only updates or price increases).
- **Order Lifecycle Emails**: Sends branded status emails with an inline 4-step progress tracker for `Pending` (Order Confirmed), `Packed`, `Shipped`, `Delivered`, and `Cancelled` orders.

### Admin Studio Operations Desk
- **Orders & Fulfillment (`/admin-panel/orders/`)**: Monthly Chart.js revenue analytics, AOV & revenue KPIs, status filters with live counts, formula-safe CSV export (`/admin-panel/orders/export-csv/`), and printable packing slip invoices (`/admin-panel/orders/<id>/invoice/`).
- **Products & Multi-Image Studio (`/admin-panel/products/`)**: Create/edit/delete products, drag-and-drop multi-image uploader, inline `+5` restock, 1-click Live/Hidden toggle, and Cart Watchers price-drop preview.
- **Departments Manager (`/admin-panel/categories/`)**: Create, rename, replace circular thumbnails, and safely delete empty departments.
- **Customer Directory (`/admin-panel/customers/`)**: Lifetime spend (LTV), order count, saved shipping contact/city/pincode, and search.
- **Review Moderation (`/admin-panel/reviews/`)**: Rating distribution KPIs, `5★`–`1★` filter pills, attachment previews, and confirmation-guarded deletion.
- **Recommender AI Health (`/admin-panel/recommendations/`)**: Live offline benchmark table and cache reset button.

### Security & Stability Highlights
- Split environment settings (`desikart_project/settings/{base,dev,prod}.py`) driven by `.env` via `django-environ`, with full HTTPS/HSTS/secure-cookie enforcement in `prod.py`.
- Atomic row-locked inventory checkout (`transaction.atomic()` + `select_for_update()`) preventing overselling and restoring stock on cancellation.
- All state-changing endpoints enforce `POST` + CSRF protection; deleted products preserve historical order item snapshots via `OrderItem.product_name`.
- Verified with `manage.py check --deploy` (**0 warnings**) and **23 automated tests** covering models, auth/OTP, cart/checkout, notifications, recommendations, autocomplete, and Admin Studio operations.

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
    ├── models.py                   # Category, Product, ProductImage, Cart, Order, Review, CustomerProfile
    ├── forms.py                    # Validated forms (Auth, OTP, Checkout, ProfileAddress, Product, Contact)
    ├── backends.py                 # EmailOrUsernameModelBackend
    ├── signals.py                  # Cache invalidation + Price Drop alert detection
    ├── context_processors.py       # Cached categories, cart count & saved user pincode
    ├── evaluation.py               # Offline ML benchmark (Coverage, Diversity, Novelty, Latency)
    ├── admin.py                    # Django Admin registrations & inlines
    ├── urls.py                     # All storefront, API, auth & Admin Studio routes
    ├── tests.py                    # 23 automated tests
    ├── services/
    │   ├── auth_service.py         # Secure OTP generation, hashing, expiry & lockout
    │   ├── cart_service.py         # Stock-capped cart mutations
    │   ├── order_service.py        # Atomic checkout, stock deduction & status transitions
    │   ├── notification_service.py # Branded HTML order & price-drop email delivery
    │   └── recommendations.py      # 5-algorithm cached pure-Python ML engine
    ├── views/
    │   ├── catalog.py              # Home, PDP, /api/autocomplete/, About & Contact
    │   ├── cart.py                 # Cart page, AJAX mutations & JSON drawer summary
    │   ├── checkout.py             # Cart/Buy-Now checkout, profile auto-fill & cancel
    │   ├── auth.py                 # Login, OTP signup, profile & saved address updates
    │   ├── reviews.py              # Verified-buyer review submission & updates
    │   └── admin_panel.py          # Full Admin Studio views, CSV export & invoices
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
- **Admin Studio (Orders & Analytics)**: http://127.0.0.1:8000/admin-panel/orders/
- **Products & Media Studio**: http://127.0.0.1:8000/admin-panel/products/
- **Recommender AI Benchmark**: http://127.0.0.1:8000/admin-panel/recommendations/
- **Customer Directory**: http://127.0.0.1:8000/admin-panel/customers/
- **Reviews Moderation**: http://127.0.0.1:8000/admin-panel/reviews/
- **Django Admin**: http://127.0.0.1:8000/admin/

---

## Testing & Useful Commands

```bash
# Run the full automated test suite (23 tests)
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

## Authors

Built by **Ranadhir**, **Deepak**, and **Souvik** — DesiKart Store, Asansol, West Bengal, India.
