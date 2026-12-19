import logging
import re
import secrets
import time

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.utils.text import slugify

from store.models import CustomerProfile
from store.services.rate_limit import check_rate_limit, record_rate_limit_hit

_USERNAME_RE = re.compile(r'^[A-Za-z0-9_.+-]{3,30}$')

logger = logging.getLogger(__name__)

SESSION_EMAIL_KEY = 'signup_email'
SESSION_OTP_HASH_KEY = 'signup_otp_hash'
SESSION_OTP_EXPIRES_KEY = 'signup_otp_expires_at'
SESSION_OTP_ATTEMPTS_KEY = 'signup_otp_attempts'
SESSION_OTP_SENT_AT_KEY = 'signup_otp_sent_at'


class OTPServiceError(Exception):
    """Domain error raised during OTP generation or verification."""


def clear_signup_otp_session(session):
    for key in (
        SESSION_EMAIL_KEY,
        SESSION_OTP_HASH_KEY,
        SESSION_OTP_EXPIRES_KEY,
        SESSION_OTP_ATTEMPTS_KEY,
        SESSION_OTP_SENT_AT_KEY,
    ):
        session.pop(key, None)


def _generate_unique_username(email):
    local_part = email.split('@')[0]
    base = re_safe_username(local_part)
    candidate = base
    counter = 1
    while User.objects.filter(username__iexact=candidate).exists():
        suffix = str(counter)
        candidate = f'{base[: 150 - len(suffix)]}{suffix}'
        counter += 1
    return candidate


def re_safe_username(local_part):
    cleaned = slugify(local_part).replace('-', '_')
    return (cleaned or 'user')[:140]


def issue_signup_otp(session, email):
    """
    Generate and email a cryptographically secure 6-digit OTP with expiry and cooldown.
    """
    normalized_email = email.strip().lower()

    if User.objects.filter(email__iexact=normalized_email).exists():
        raise OTPServiceError('This email is already registered on Desi Kart. Please log in instead.')

    cooldown = getattr(settings, 'OTP_RESEND_COOLDOWN_SECONDS', 60)
    allowed, retry_after = check_rate_limit(
        'otp_email_cooldown', normalized_email, limit=1, window_seconds=cooldown
    )
    if not allowed:
        raise OTPServiceError(
            f'Please wait {retry_after} seconds before requesting another code.'
        )

    now = time.time()
    last_sent = session.get(SESSION_OTP_SENT_AT_KEY)
    same_email = session.get(SESSION_EMAIL_KEY) == normalized_email
    if same_email and last_sent and (now - last_sent) < cooldown:
        wait_seconds = int(cooldown - (now - last_sent)) + 1
        raise OTPServiceError(f'Please wait {wait_seconds} seconds before requesting another code.')

    otp = f'{secrets.randbelow(900000) + 100000:06d}'
    expiry_seconds = getattr(settings, 'OTP_EXPIRY_SECONDS', 600)

    try:
        send_mail(
            subject='Verify Your Desi Kart Account Email',
            message=(
                f'Your Desi Kart verification code is: {otp}\n\n'
                f'This code expires in {expiry_seconds // 60} minutes. '
                'Do not share this code with anyone.'
            ),
            from_email=None,
            recipient_list=[normalized_email],
            fail_silently=False,
        )
    except Exception:
        logger.exception('Failed to transmit signup OTP email.')
        raise OTPServiceError('Unable to send verification email right now. Please try again shortly.')

    record_rate_limit_hit('otp_email_cooldown', normalized_email, window_seconds=cooldown)
    session[SESSION_EMAIL_KEY] = normalized_email
    session[SESSION_OTP_HASH_KEY] = make_password(otp)
    session[SESSION_OTP_EXPIRES_KEY] = now + expiry_seconds
    session[SESSION_OTP_ATTEMPTS_KEY] = 0
    session[SESSION_OTP_SENT_AT_KEY] = now


def verify_otp_and_create_user(session, entered_otp, full_name, password, chosen_username=None):
    """
    Validate session OTP (expiry, attempts, hash check) and create the User atomically.
    """
    email = session.get(SESSION_EMAIL_KEY)
    otp_hash = session.get(SESSION_OTP_HASH_KEY)
    expires_at = session.get(SESSION_OTP_EXPIRES_KEY, 0)
    attempts = int(session.get(SESSION_OTP_ATTEMPTS_KEY, 0))
    max_attempts = getattr(settings, 'OTP_MAX_ATTEMPTS', 5)

    if not email or not otp_hash:
        raise OTPServiceError('Your verification session has expired. Please request a new code.')

    if time.time() > expires_at:
        clear_signup_otp_session(session)
        raise OTPServiceError('Your verification code has expired. Please request a new one.')

    if attempts >= max_attempts:
        clear_signup_otp_session(session)
        raise OTPServiceError('Too many invalid attempts. Please request a new verification code.')

    if not check_password(entered_otp.strip(), otp_hash):
        attempts += 1
        session[SESSION_OTP_ATTEMPTS_KEY] = attempts
        remaining = max_attempts - attempts
        if remaining <= 0:
            clear_signup_otp_session(session)
            raise OTPServiceError('Too many invalid attempts. Please request a new verification code.')
        raise OTPServiceError(f'Invalid verification code. {remaining} attempt(s) remaining.')

    cleaned_username = (chosen_username or '').strip()
    if cleaned_username:
        if not _USERNAME_RE.fullmatch(cleaned_username):
            raise OTPServiceError(
                'Username must be 3–30 characters using letters, numbers, underscores, dots, or hyphens.'
            )
        if User.objects.filter(username__iexact=cleaned_username).exists():
            raise OTPServiceError('That username is already taken. Please choose another.')

    with transaction.atomic():
        if User.objects.filter(email__iexact=email).exists():
            clear_signup_otp_session(session)
            raise OTPServiceError('This email is already registered. Please sign in.')

        username = cleaned_username or _generate_unique_username(email)
        name_parts = full_name.strip().split(None, 1)
        first_name = name_parts[0][:150]
        last_name = name_parts[1][:150] if len(name_parts) > 1 else ''

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
        )
        CustomerProfile.objects.get_or_create(user=user)

    clear_signup_otp_session(session)
    return user
