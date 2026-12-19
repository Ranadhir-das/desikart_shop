from decimal import Decimal

from django.utils import timezone

from store.models import Coupon

SESSION_COUPON_KEY = 'applied_coupon_code'


class CouponServiceError(Exception):
    """Domain error raised when a promo code cannot be applied."""


def get_applied_coupon_code(session):
    return (session.get(SESSION_COUPON_KEY) or '').strip().upper()


def set_applied_coupon_code(session, code):
    session[SESSION_COUPON_KEY] = (code or '').strip().upper()
    session.modified = True


def clear_applied_coupon_code(session):
    if SESSION_COUPON_KEY in session:
        session.pop(SESSION_COUPON_KEY, None)
        session.modified = True


def validate_coupon_for_subtotal(raw_code, subtotal, for_update=False):
    """
    Validate promo code against active flag, dates, usage limit, and minimum order amount.
    Returns (coupon, discount_amount) or raises CouponServiceError.
    """
    code = (raw_code or '').strip().upper()
    if not code:
        raise CouponServiceError('Please enter a promo code.')

    qs = Coupon.objects.select_for_update() if for_update else Coupon.objects
    coupon = qs.filter(code__iexact=code).first()
    if coupon is None:
        raise CouponServiceError(f'Promo code "{code}" is not valid.')

    if not coupon.is_active:
        raise CouponServiceError(f'Promo code "{coupon.code}" is currently inactive.')

    now = timezone.now()
    if coupon.valid_from and now < coupon.valid_from:
        raise CouponServiceError(f'Promo code "{coupon.code}" is not active yet.')
    if coupon.valid_until and now > coupon.valid_until:
        raise CouponServiceError(f'Promo code "{coupon.code}" has expired.')

    if coupon.max_uses is not None and coupon.used_count >= coupon.max_uses:
        raise CouponServiceError(f'Promo code "{coupon.code}" has reached its redemption limit.')

    subtotal_dec = Decimal(subtotal)
    if subtotal_dec < coupon.min_order_amount:
        shortfall = (coupon.min_order_amount - subtotal_dec).quantize(Decimal('0.01'))
        raise CouponServiceError(
            f'Add ₹{shortfall} more to meet the ₹{coupon.min_order_amount} minimum for "{coupon.code}".'
        )

    discount = coupon.compute_discount(subtotal_dec)
    if discount <= Decimal('0.00'):
        raise CouponServiceError(f'Promo code "{coupon.code}" does not apply to this cart.')

    return coupon, discount


def evaluate_session_coupon(session, subtotal):
    """
    Evaluate the session's currently applied promo code against `subtotal`.
    Returns (coupon_or_None, discount_amount, info_message_or_None).
    """
    code = get_applied_coupon_code(session)
    if not code:
        return None, Decimal('0.00'), None

    try:
        coupon, discount = validate_coupon_for_subtotal(code, subtotal, for_update=False)
        return coupon, discount, None
    except CouponServiceError as exc:
        # Keep the code if the shopper only fell slightly below minimum order value,
        # otherwise clear expired/invalid codes cleanly.
        msg = str(exc)
        if 'minimum for' not in msg:
            clear_applied_coupon_code(session)
        return None, Decimal('0.00'), msg
