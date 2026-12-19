from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from django.db import transaction
from django.shortcuts import get_object_or_404

from store.models import Cart, CartItem, Product, ProductVariant

GUEST_CART_SESSION_KEY = 'guest_cart'


class CartServiceError(Exception):
    """Domain error raised for invalid cart operations."""


@dataclass
class GuestCartLine:
    """Lightweight adapter matching CartItem attributes for templates and serializers."""

    id: str
    product: Product
    quantity: int
    variant: Optional[ProductVariant] = None

    @property
    def unit_price(self) -> Decimal:
        if self.variant is not None:
            return self.variant.effective_price
        return self.product.effective_price

    @property
    def available_stock(self) -> int:
        if self.variant is not None:
            return self.variant.stock if self.variant.is_active else 0
        return self.product.stock

    @property
    def variant_label(self) -> str:
        return self.variant.label if self.variant is not None else ''

    @property
    def subtotal(self) -> Decimal:
        return self.unit_price * self.quantity


def get_or_create_cart(user):
    cart, _ = Cart.objects.get_or_create(user=user)
    return cart


def resolve_variant_for_product(product, variant_id=None):
    """
    Resolve an explicit or default active ProductVariant for `product`.
    Returns None when `product` does not use variants.
    """
    active_variants = list(product.variants.filter(is_active=True).order_by('id'))
    if variant_id is not None and str(variant_id).strip() != '':
        try:
            vid = int(variant_id)
        except (TypeError, ValueError):
            raise CartServiceError('Invalid product option selected.')
        variant = next((v for v in active_variants if v.id == vid), None)
        if variant is None:
            raise CartServiceError(f'Selected option for {product.name} is no longer available.')
        if variant.stock <= 0:
            raise CartServiceError(f'{product.name} ({variant.label}) is currently out of stock.')
        return variant

    if active_variants:
        in_stock = next((v for v in active_variants if v.stock > 0), None)
        if in_stock is None:
            raise CartServiceError(f'{product.name} is currently out of stock in all options.')
        return in_stock

    return None


def add_product_to_cart(user, product_id, quantity=1, variant_id=None):
    product = get_object_or_404(Product, id=product_id)

    if not product.is_available:
        raise CartServiceError(f'{product.name} is currently unavailable.')

    variant = resolve_variant_for_product(product, variant_id=variant_id)
    max_stock = variant.stock if variant is not None else product.stock
    display_label = f'{product.name} ({variant.label})' if variant else product.name

    if max_stock <= 0:
        raise CartServiceError(f'{display_label} is currently out of stock.')

    qty_to_add = max(1, int(quantity))
    cart = get_or_create_cart(user)
    cart_item, created = CartItem.objects.get_or_create(
        cart=cart,
        product=product,
        variant=variant,
        defaults={'quantity': min(qty_to_add, max_stock)},
    )

    if not created:
        desired = cart_item.quantity + qty_to_add
        if desired > max_stock:
            raise CartServiceError(
                f'Only {max_stock} unit(s) of {display_label} available in stock.'
            )
        cart_item.quantity = desired
        cart_item.save(update_fields=['quantity'])

    return cart_item


def update_cart_item(user, item_id, action):
    try:
        numeric_id = int(item_id)
    except (TypeError, ValueError):
        raise CartServiceError('Cart item not found.')

    cart_item = get_object_or_404(
        CartItem.objects.select_related('product', 'variant'),
        id=numeric_id,
        cart__user=user,
    )
    product = cart_item.product
    max_stock = cart_item.available_stock
    label = f'{product.name} ({cart_item.variant_label})' if cart_item.variant_label else product.name

    if action == 'increment':
        if not product.is_available or cart_item.quantity >= max_stock:
            raise CartServiceError(f'Only {max_stock} unit(s) of {label} available in stock.')
        cart_item.quantity += 1
        cart_item.save(update_fields=['quantity'])
        return f'Increased quantity of {label}.'

    if action == 'decrement':
        if cart_item.quantity <= 1:
            cart_item.delete()
            return f'Removed {label} from your cart.'
        cart_item.quantity -= 1
        cart_item.save(update_fields=['quantity'])
        return f'Decreased quantity of {label}.'

    if action == 'remove':
        cart_item.delete()
        return f'Removed {label} from your cart.'

    raise CartServiceError('Unsupported cart action.')


# ---------------------------------------------------------------------------
# Guest Session Cart + Automatic Merge on Login/Signup (Variant-Aware)
# ---------------------------------------------------------------------------

def _make_guest_key(product_id, variant_id=None):
    if variant_id:
        return f'{int(product_id)}-{int(variant_id)}'
    return str(int(product_id))


def _parse_guest_key(raw_key):
    text = str(raw_key).strip()
    if '-' in text:
        p_str, v_str = text.split('-', 1)
        return int(p_str), int(v_str)
    return int(text), None


def _read_raw_guest_cart(session):
    raw = session.get(GUEST_CART_SESSION_KEY)
    if not isinstance(raw, dict):
        return {}
    cleaned = {}
    for k, v in raw.items():
        try:
            pid, vid = _parse_guest_key(k)
            qty = int(v)
            if pid > 0 and qty > 0:
                cleaned[_make_guest_key(pid, vid)] = qty
        except (TypeError, ValueError):
            continue
    return cleaned


def _save_raw_guest_cart(session, data):
    if data:
        session[GUEST_CART_SESSION_KEY] = data
    else:
        session.pop(GUEST_CART_SESSION_KEY, None)
    session.modified = True


def get_guest_cart_item_count(session):
    return sum(_read_raw_guest_cart(session).values())


def get_guest_cart_lines(session):
    raw = _read_raw_guest_cart(session)
    if not raw:
        return []

    parsed_entries = []
    product_ids = set()
    variant_ids = set()
    for key, qty in raw.items():
        pid, vid = _parse_guest_key(key)
        parsed_entries.append((key, pid, vid, qty))
        product_ids.add(pid)
        if vid is not None:
            variant_ids.add(vid)

    products_by_id = {
        p.id: p for p in Product.objects.select_related('category').filter(id__in=product_ids)
    }
    variants_by_id = (
        {v.id: v for v in ProductVariant.objects.filter(id__in=variant_ids)}
        if variant_ids
        else {}
    )

    lines = []
    pruned = {}
    for key, pid, vid, qty in parsed_entries:
        product = products_by_id.get(pid)
        if product is None:
            continue
        variant = None
        if vid is not None:
            variant = variants_by_id.get(vid)
            if variant is None or variant.product_id != product.id:
                continue
        pruned[key] = qty
        lines.append(GuestCartLine(id=key, product=product, quantity=qty, variant=variant))

    if len(pruned) != len(raw):
        _save_raw_guest_cart(session, pruned)

    return lines


def add_product_to_guest_cart(session, product_id, quantity=1, variant_id=None):
    product = get_object_or_404(Product, id=product_id)
    if not product.is_available:
        raise CartServiceError(f'{product.name} is currently unavailable.')

    variant = resolve_variant_for_product(product, variant_id=variant_id)
    max_stock = variant.stock if variant is not None else product.stock
    label = f'{product.name} ({variant.label})' if variant else product.name
    if max_stock <= 0:
        raise CartServiceError(f'{label} is currently out of stock.')

    qty_to_add = max(1, int(quantity))
    raw = _read_raw_guest_cart(session)
    key = _make_guest_key(product.id, variant.id if variant else None)
    current = raw.get(key, 0)
    desired = current + qty_to_add
    if desired > max_stock:
        if current == 0:
            desired = max_stock
        else:
            raise CartServiceError(f'Only {max_stock} unit(s) of {label} available in stock.')

    raw[key] = desired
    _save_raw_guest_cart(session, raw)
    return GuestCartLine(id=key, product=product, quantity=desired, variant=variant)


def update_guest_cart_item(session, line_key, action):
    raw = _read_raw_guest_cart(session)
    key = str(line_key).strip()
    if key not in raw:
        raise CartServiceError('Item not found in your cart.')

    pid, vid = _parse_guest_key(key)
    product = get_object_or_404(Product, id=pid)
    variant = (
        ProductVariant.objects.filter(id=vid, product=product).first()
        if vid is not None
        else None
    )
    max_stock = (variant.stock if variant.is_active else 0) if variant else product.stock
    label = f'{product.name} ({variant.label})' if variant else product.name
    current = raw[key]

    if action == 'increment':
        if not product.is_available or current >= max_stock:
            raise CartServiceError(f'Only {max_stock} unit(s) of {label} available in stock.')
        raw[key] = current + 1
        _save_raw_guest_cart(session, raw)
        return f'Increased quantity of {label}.'

    if action == 'decrement':
        if current <= 1:
            raw.pop(key, None)
            _save_raw_guest_cart(session, raw)
            return f'Removed {label} from your cart.'
        raw[key] = current - 1
        _save_raw_guest_cart(session, raw)
        return f'Decreased quantity of {label}.'

    if action == 'remove':
        raw.pop(key, None)
        _save_raw_guest_cart(session, raw)
        return f'Removed {label} from your cart.'

    raise CartServiceError('Unsupported cart action.')


def merge_guest_cart_into_user_cart(session, user):
    """
    Merge guest session cart lines (including selected variants) into the user's DB Cart,
    capping combined quantities at available variant/product stock.
    """
    if not user or not user.is_authenticated:
        return 0

    raw = _read_raw_guest_cart(session)
    if not raw:
        return 0

    parsed = []
    product_ids = set()
    variant_ids = set()
    for key, qty in raw.items():
        pid, vid = _parse_guest_key(key)
        parsed.append((pid, vid, qty))
        product_ids.add(pid)
        if vid is not None:
            variant_ids.add(vid)

    products_by_id = {
        p.id: p for p in Product.objects.filter(id__in=product_ids, is_available=True)
    }
    variants_by_id = (
        {v.id: v for v in ProductVariant.objects.filter(id__in=variant_ids, is_active=True)}
        if variant_ids
        else {}
    )

    merged = 0
    with transaction.atomic():
        cart = get_or_create_cart(user)
        for pid, vid, guest_qty in parsed:
            product = products_by_id.get(pid)
            if product is None:
                continue
            variant = None
            if vid is not None:
                variant = variants_by_id.get(vid)
                if variant is None or variant.product_id != product.id:
                    continue
            max_stock = variant.stock if variant is not None else product.stock
            if max_stock <= 0:
                continue

            item, created = CartItem.objects.get_or_create(
                cart=cart,
                product=product,
                variant=variant,
                defaults={'quantity': min(guest_qty, max_stock)},
            )
            if not created:
                new_qty = min(item.quantity + guest_qty, max_stock)
                if new_qty != item.quantity:
                    item.quantity = new_qty
                    item.save(update_fields=['quantity'])
            merged += 1

    _save_raw_guest_cart(session, {})
    return merged
