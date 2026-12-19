from decimal import Decimal
import re

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from store.forms import (
    AccountDetailsForm,
    EmailOrUsernameLoginForm,
    ProfileAddressForm,
    SignupEmailForm,
    StyledPasswordChangeForm,
    VerifySignupForm,
)
from store.models import CustomerProfile, Order, Review, SavedAddress, WishlistItem
from store.services.auth_service import (
    OTPServiceError,
    SESSION_EMAIL_KEY,
    SESSION_OTP_HASH_KEY,
    issue_signup_otp,
    verify_otp_and_create_user,
)
from store.services.location_service import (
    INDIAN_STATES,
    LocationServiceError,
    estimate_delivery_window,
    lookup_indian_pincode,
    normalize_coordinate,
    reverse_geocode_coordinates,
)
from store.services.rate_limit import (
    check_rate_limit,
    get_client_ip,
    record_rate_limit_hit,
    reset_rate_limit,
)


def _get_safe_next_url(request, default='home'):
    next_url = request.POST.get('next') or request.GET.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return default


def register_view(request):
    """Retire legacy unverified registration route and funnel all signups through OTP."""
    if request.user.is_authenticated:
        return redirect('home')
    return redirect('send_signup_otp')


def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    next_url = request.GET.get('next', '')
    if request.method == 'POST':
        client_ip = get_client_ip(request)
        raw_ident = (request.POST.get('username') or '').strip().lower()
        account_ident = f'{client_ip}:{raw_ident}' if raw_ident else ''

        ip_allowed, ip_retry = check_rate_limit('login_ip', client_ip, limit=15, window_seconds=300)
        acct_allowed, acct_retry = (
            check_rate_limit('login_account', account_ident, limit=10, window_seconds=300)
            if account_ident
            else (True, 0)
        )
        if not ip_allowed or not acct_allowed:
            retry_after = max(ip_retry, acct_retry)
            messages.error(
                request,
                f'Too many failed sign-in attempts. Please wait {retry_after} seconds and try again.',
            )
            form = EmailOrUsernameLoginForm(request, data=request.POST)
            return render(request, 'store/login.html', {'form': form, 'next': next_url}, status=429)

        form = EmailOrUsernameLoginForm(request, data=request.POST)
        if form.is_valid():
            reset_rate_limit('login_ip', client_ip)
            if account_ident:
                reset_rate_limit('login_account', account_ident)
            user = form.get_user()
            login(request, user)
            display_name = user.first_name or user.username
            messages.success(request, f'Welcome back, {display_name}!')
            return redirect(_get_safe_next_url(request, default='home'))

        record_rate_limit_hit('login_ip', client_ip, window_seconds=300)
        if account_ident:
            record_rate_limit_hit('login_account', account_ident, window_seconds=300)
        messages.error(request, 'Invalid email/username or password.')
    else:
        form = EmailOrUsernameLoginForm(request)

    return render(request, 'store/login.html', {'form': form, 'next': next_url})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('home')


def _ensure_saved_address_book(user, profile):
    """Bootstrap a SavedAddress entry if an existing profile has a legacy saved address."""
    addresses = list(SavedAddress.objects.filter(user=user))
    if not addresses and profile.shipping_address.strip() and profile.city.strip() and profile.zip_code.strip():
        addr = SavedAddress.objects.create(
            user=user,
            label=SavedAddress.LABEL_HOME,
            full_name=user.get_full_name().strip() or user.username,
            phone_number=profile.phone_number or '',
            shipping_address=profile.shipping_address,
            city=profile.city,
            state=profile.state,
            zip_code=profile.zip_code,
            latitude=profile.latitude,
            longitude=profile.longitude,
            is_default=True,
        )
        addresses = [addr]
    return addresses


PROFILE_SECTIONS = ('overview', 'addresses', 'orders', 'wishlist', 'reviews', 'security')


def _build_profile_context(
    user,
    active_section='overview',
    has_explicit_section=False,
    address_form=None,
    show_address_editor=False,
    editing_address=None,
    account_form=None,
    password_form=None,
):
    if active_section not in PROFILE_SECTIONS:
        active_section = 'overview'

    orders = list(
        Order.objects.filter(user=user)
        .prefetch_related('items__product')
        .order_by('-created_at')
    )
    profile, _ = CustomerProfile.objects.get_or_create(user=user)
    saved_addresses = _ensure_saved_address_book(user, profile)
    default_address = next((a for a in saved_addresses if a.is_default), saved_addresses[0] if saved_addresses else None)
    latest_order = orders[0] if orders else None

    display_name = (
        user.get_full_name().strip()
        or (default_address.full_name if default_address else '')
        or (latest_order.full_name if latest_order else '')
        or user.username
    )
    display_phone = (
        profile.phone_number
        or (default_address.phone_number if default_address else '')
        or (latest_order.phone_number if latest_order else '')
    )

    active_statuses = {Order.STATUS_PENDING, Order.STATUS_PACKED, Order.STATUS_SHIPPED}
    order_stats = {
        'total': len(orders),
        'active': sum(1 for o in orders if o.status in active_statuses),
        'delivered': sum(1 for o in orders if o.status == Order.STATUS_DELIVERED),
        'cancelled': sum(1 for o in orders if o.status == Order.STATUS_CANCELLED),
        'total_spent': sum(
            (o.total_amount for o in orders if o.status != Order.STATUS_CANCELLED),
            Decimal('0.00'),
        ),
    }

    wishlist_items = list(
        WishlistItem.objects.filter(user=user)
        .select_related('product', 'product__category')
        .order_by('-created_at')
    )
    wishlist_total = len(wishlist_items)
    wishlist_preview = wishlist_items[:4]

    user_reviews = list(
        Review.objects.filter(user=user)
        .select_related('product')
        .order_by('-created_at')
    )

    if address_form is None:
        if editing_address is not None:
            initial = {
                'label': editing_address.label,
                'full_name': editing_address.full_name,
                'phone_number': editing_address.phone_number,
                'alternate_phone': editing_address.alternate_phone,
                'shipping_address': editing_address.shipping_address,
                'city': editing_address.city,
                'state': editing_address.state,
                'zip_code': editing_address.zip_code,
                'latitude': f'{editing_address.latitude:.6f}' if editing_address.latitude is not None else '',
                'longitude': f'{editing_address.longitude:.6f}' if editing_address.longitude is not None else '',
                'is_default': editing_address.is_default,
            }
        else:
            initial = {
                'label': SavedAddress.LABEL_HOME if not saved_addresses else SavedAddress.LABEL_WORK,
                'full_name': display_name if display_name != user.username else '',
                'phone_number': display_phone,
                'shipping_address': '' if saved_addresses else (
                    profile.shipping_address or (latest_order.shipping_address if latest_order else '')
                ),
                'city': '' if saved_addresses else (
                    profile.city or (latest_order.city if latest_order else '')
                ),
                'state': '' if saved_addresses else profile.state,
                'zip_code': '' if saved_addresses else (
                    profile.zip_code or (latest_order.pincode if latest_order else '')
                ),
                'latitude': f'{profile.latitude:.6f}' if (not saved_addresses and profile.latitude is not None) else '',
                'longitude': f'{profile.longitude:.6f}' if (not saved_addresses and profile.longitude is not None) else '',
                'is_default': not saved_addresses,
            }
        address_form = ProfileAddressForm(initial=initial)

    if account_form is None:
        account_form = AccountDetailsForm(
            initial={
                'full_name': user.get_full_name().strip() or (display_name if display_name != user.username else ''),
                'phone_number': display_phone,
            }
        )

    if password_form is None:
        password_form = StyledPasswordChangeForm(user)

    delivery_estimate = estimate_delivery_window(profile.zip_code) if profile.zip_code else ''

    # Build crisp raster map embed (works everywhere without WebGL) when GPS coordinates exist
    map_embed_url = ''
    map_open_url = ''
    if profile.has_coordinates:
        lat_f = float(profile.latitude)
        lon_f = float(profile.longitude)
        map_embed_url = f'https://maps.google.com/maps?q={lat_f:.6f},{lon_f:.6f}&z=15&output=embed'
        map_open_url = f'https://www.google.com/maps?q={lat_f:.6f},{lon_f:.6f}'

    return {
        'active_section': active_section,
        'has_explicit_section': has_explicit_section,
        'orders': orders,
        'recent_orders': orders[:3],
        'order_stats': order_stats,
        'profile': profile,
        'saved_addresses': saved_addresses,
        'default_address': default_address,
        'editing_address': editing_address,
        'address_form': address_form,
        'account_form': account_form,
        'password_form': password_form,
        'wishlist_items': wishlist_items,
        'wishlist_preview': wishlist_preview,
        'wishlist_total': wishlist_total,
        'user_reviews': user_reviews,
        'display_name': display_name,
        'display_phone': display_phone,
        'show_address_editor': show_address_editor,
        'indian_states': INDIAN_STATES,
        'delivery_estimate': delivery_estimate,
        'map_embed_url': map_embed_url,
        'map_open_url': map_open_url,
    }


@login_required(login_url='user_login')
def profile_view(request):
    raw_param = (request.GET.get('section') or '').strip().lower()
    raw_section = raw_param if raw_param in PROFILE_SECTIONS else 'overview'
    edit_id = (request.GET.get('edit_address') or '').strip()
    editing_address = None
    show_editor = request.GET.get('add_address') == '1'
    if edit_id.isdigit():
        editing_address = SavedAddress.objects.filter(id=int(edit_id), user=request.user).first()
        if editing_address is not None:
            show_editor = True
            raw_section = 'addresses'
    elif show_editor:
        raw_section = 'addresses'

    has_explicit_section = bool(
        raw_param in PROFILE_SECTIONS or editing_address is not None or show_editor
    )

    context = _build_profile_context(
        request.user,
        active_section=raw_section,
        has_explicit_section=has_explicit_section,
        show_address_editor=show_editor,
        editing_address=editing_address,
    )
    return render(request, 'store/profile.html', context)


@login_required(login_url='user_login')
@require_POST
def update_profile_address(request):
    raw_address_id = (request.POST.get('address_id') or '').strip()
    address_mode = (request.POST.get('address_mode') or '').strip()
    editing_address = None
    if raw_address_id.isdigit():
        editing_address = SavedAddress.objects.filter(id=int(raw_address_id), user=request.user).first()

    form = ProfileAddressForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            has_any = SavedAddress.objects.filter(user=request.user).exists()
            explicit_default_field = 'is_default' in request.POST or address_mode == 'new'
            make_default = (
                bool(data.get('is_default'))
                if explicit_default_field
                else True
            ) or not has_any

            if editing_address is not None:
                addr = editing_address
            elif address_mode == 'new':
                addr = SavedAddress(user=request.user)
            else:
                addr = (
                    SavedAddress.objects.filter(user=request.user, is_default=True).first()
                    or SavedAddress(user=request.user)
                )

            addr.label = data['label']
            addr.full_name = data['full_name']
            addr.phone_number = data['phone_number']
            addr.alternate_phone = data.get('alternate_phone', '')
            addr.shipping_address = data['shipping_address']
            addr.city = data['city']
            addr.state = data['state']
            addr.zip_code = data['zip_code']
            if data.get('latitude') is not None and data.get('longitude') is not None:
                addr.latitude = data['latitude']
                addr.longitude = data['longitude']
            addr.is_default = make_default
            addr.save()

            if make_default:
                SavedAddress.objects.filter(user=request.user).exclude(pk=addr.pk).update(is_default=False)
                addr.sync_to_profile()
                if not request.user.get_full_name().strip() or address_mode != 'new':
                    name_parts = data['full_name'].split(None, 1)
                    request.user.first_name = name_parts[0][:150]
                    request.user.last_name = name_parts[1][:150] if len(name_parts) > 1 else ''
                    request.user.save(update_fields=['first_name', 'last_name'])

        verb = 'updated' if editing_address is not None else 'saved'
        messages.success(request, f'{addr.label} delivery address {verb} successfully.')
        if request.POST.get('return_section') == 'addresses':
            return redirect(f"{reverse('profile')}?section=addresses")
        return redirect('profile')

    messages.error(request, 'Please fix the highlighted address fields below.')
    context = _build_profile_context(
        request.user,
        active_section='addresses',
        has_explicit_section=True,
        address_form=form,
        show_address_editor=True,
        editing_address=editing_address,
    )
    return render(request, 'store/profile.html', context, status=400)


@login_required(login_url='user_login')
@require_POST
def set_default_address(request, address_id):
    addr = get_object_or_404(SavedAddress, id=address_id, user=request.user)
    with transaction.atomic():
        SavedAddress.objects.filter(user=request.user).exclude(pk=addr.pk).update(is_default=False)
        addr.is_default = True
        addr.save(update_fields=['is_default', 'updated_at'])
        addr.sync_to_profile()
    messages.success(
        request,
        f'Default delivery address switched to {addr.label} ({addr.city} — {addr.zip_code}).',
    )
    return redirect(f"{reverse('profile')}?section=addresses")


@login_required(login_url='user_login')
@require_POST
def delete_profile_address(request, address_id):
    addr = get_object_or_404(SavedAddress, id=address_id, user=request.user)
    was_default = addr.is_default
    label = addr.label
    with transaction.atomic():
        addr.delete()
        if was_default:
            next_addr = SavedAddress.objects.filter(user=request.user).first()
            if next_addr is not None:
                next_addr.is_default = True
                next_addr.save(update_fields=['is_default', 'updated_at'])
                next_addr.sync_to_profile()
            else:
                profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
                profile.shipping_address = ''
                profile.city = ''
                profile.state = ''
                profile.zip_code = ''
                profile.location_label = ''
                profile.latitude = None
                profile.longitude = None
                profile.save()
    messages.info(request, f'Removed {label} address from your address book.')
    return redirect(f"{reverse('profile')}?section=addresses")


@login_required(login_url='user_login')
@require_POST
def save_current_location(request):
    """Persist quick GPS or Pincode detected location onto CustomerProfile."""
    city = (request.POST.get('city') or '').strip()[:100]
    state = (request.POST.get('state') or '').strip()[:100]
    zip_code = re.sub(r'\D', '', (request.POST.get('zip_code') or '').strip())[:6]
    location_label = (request.POST.get('location_label') or '').strip()[:180]
    lat = normalize_coordinate(request.POST.get('latitude'), -90, 90)
    lon = normalize_coordinate(request.POST.get('longitude'), -180, 180)

    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or (
        'application/json' in request.headers.get('Accept', '')
    )

    if not city and not zip_code:
        msg = 'Provide at least a city or valid 6-digit pincode to update your location.'
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': msg}, status=400)
        messages.warning(request, msg)
        return redirect(f"{reverse('profile')}#current-location")

    if zip_code and not re.fullmatch(r'[1-9]\d{5}', zip_code):
        msg = 'Please enter a valid 6-digit Indian pincode.'
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': msg}, status=400)
        messages.warning(request, msg)
        return redirect(f"{reverse('profile')}#current-location")

    profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
    if city:
        profile.city = city
    if state:
        profile.state = state
    if zip_code:
        profile.zip_code = zip_code
    profile.location_label = location_label or ', '.join(p for p in (profile.city, profile.state) if p)
    if lat is not None and lon is not None:
        profile.latitude = lat
        profile.longitude = lon
    profile.save()

    estimate = estimate_delivery_window(profile.zip_code)
    summary = profile.location_summary
    if is_ajax:
        return JsonResponse({
            'status': 'success',
            'message': f'Delivery location updated to {summary}.',
            'city': profile.city,
            'state': profile.state,
            'zip_code': profile.zip_code,
            'location_label': profile.location_label,
            'location_summary': summary,
            'latitude': f'{profile.latitude:.6f}' if profile.latitude is not None else '',
            'longitude': f'{profile.longitude:.6f}' if profile.longitude is not None else '',
            'delivery_estimate': estimate,
        })

    messages.success(request, f'Delivery location updated to {summary}.')
    return redirect(f"{reverse('profile')}?section=addresses")


@login_required(login_url='user_login')
@require_POST
def update_profile_account(request):
    form = AccountDetailsForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        name_parts = data['full_name'].split(None, 1)
        request.user.first_name = name_parts[0][:150]
        request.user.last_name = name_parts[1][:150] if len(name_parts) > 1 else ''
        request.user.save(update_fields=['first_name', 'last_name'])

        profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
        if data.get('phone_number'):
            profile.phone_number = data['phone_number']
            profile.save(update_fields=['phone_number', 'updated_at'])

        messages.success(request, 'Account details updated successfully.')
        return redirect(f"{reverse('profile')}?section=security")

    messages.error(request, 'Please fix the highlighted account fields.')
    context = _build_profile_context(
        request.user,
        active_section='security',
        has_explicit_section=True,
        account_form=form,
    )
    return render(request, 'store/profile.html', context, status=400)


@login_required(login_url='user_login')
@require_POST
def change_profile_password(request):
    form = StyledPasswordChangeForm(request.user, request.POST)
    if form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, 'Your password has been updated securely.')
        return redirect(f"{reverse('profile')}?section=security")

    messages.error(request, 'Could not change password. Please check the errors below.')
    context = _build_profile_context(
        request.user,
        active_section='security',
        has_explicit_section=True,
        password_form=form,
    )
    return render(request, 'store/profile.html', context, status=400)


@require_GET
def pincode_lookup_api(request, pincode):
    client_ip = get_client_ip(request)
    allowed, retry_after = check_rate_limit('loc_lookup', client_ip, limit=40, window_seconds=300)
    if not allowed:
        return JsonResponse(
            {'status': 'error', 'message': f'Too many location lookups. Try again in {retry_after}s.'},
            status=429,
        )
    record_rate_limit_hit('loc_lookup', client_ip, window_seconds=300)

    try:
        data = lookup_indian_pincode(pincode)
        return JsonResponse({'status': 'success', **data})
    except LocationServiceError as exc:
        return JsonResponse({'status': 'error', 'message': str(exc)}, status=400)


@require_GET
def reverse_geocode_api(request):
    client_ip = get_client_ip(request)
    allowed, retry_after = check_rate_limit('loc_geo', client_ip, limit=25, window_seconds=300)
    if not allowed:
        return JsonResponse(
            {'status': 'error', 'message': f'Too many GPS location requests. Try again in {retry_after}s.'},
            status=429,
        )
    record_rate_limit_hit('loc_geo', client_ip, window_seconds=300)

    lat = request.GET.get('lat')
    lon = request.GET.get('lon')
    try:
        data = reverse_geocode_coordinates(lat, lon)
        return JsonResponse({'status': 'success', **data})
    except LocationServiceError as exc:
        return JsonResponse({'status': 'error', 'message': str(exc)}, status=400)


def send_signup_otp(request):
    if request.user.is_authenticated:
        return redirect('home')

    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or (
        'application/json' in request.headers.get('Accept', '')
    )

    if request.method == 'POST':
        client_ip = get_client_ip(request)
        ip_allowed, retry_after = check_rate_limit('otp_ip', client_ip, limit=10, window_seconds=600)
        if not ip_allowed:
            rate_msg = f'Too many verification code requests. Please wait {retry_after} seconds.'
            if is_ajax:
                return JsonResponse({'status': 'error', 'message': rate_msg}, status=429)
            messages.error(request, rate_msg)
            return render(request, 'store/register_email.html', {'form': SignupEmailForm(request.POST)}, status=429)

        form = SignupEmailForm(request.POST)
        if not form.is_valid():
            error_msg = form.errors.get('email', ['Please enter a valid email address.'])[0]
            if is_ajax:
                return JsonResponse({'status': 'error', 'message': error_msg}, status=400)
            messages.error(request, error_msg)
            return render(request, 'store/register_email.html', {'form': form})

        email = form.cleaned_data['email']
        record_rate_limit_hit('otp_ip', client_ip, window_seconds=600)
        try:
            issue_signup_otp(request.session, email)
        except OTPServiceError as exc:
            if is_ajax:
                return JsonResponse({'status': 'error', 'message': str(exc)}, status=400)
            messages.error(request, str(exc))
            return render(request, 'store/register_email.html', {'form': form})

        if is_ajax:
            return JsonResponse(
                {'status': 'success', 'message': 'Verification code sent to your email.'}
            )
        messages.success(request, f'Verification code sent to {email}.')
        return redirect('verify_and_register')

    form = SignupEmailForm()
    return render(request, 'store/register_email.html', {'form': form})


@require_POST
def resend_signup_otp(request):
    email = request.session.get(SESSION_EMAIL_KEY)
    if not email:
        messages.error(request, 'Please enter your email address first.')
        return redirect('send_signup_otp')

    client_ip = get_client_ip(request)
    ip_allowed, retry_after = check_rate_limit('otp_ip', client_ip, limit=10, window_seconds=600)
    if not ip_allowed:
        messages.error(
            request,
            f'Too many verification code requests. Please wait {retry_after} seconds.',
        )
        return redirect('verify_and_register')

    record_rate_limit_hit('otp_ip', client_ip, window_seconds=600)
    try:
        issue_signup_otp(request.session, email)
        messages.success(request, f'A new verification code was sent to {email}.')
    except OTPServiceError as exc:
        messages.warning(request, str(exc))

    return redirect('verify_and_register')


def verify_and_register(request):
    if request.user.is_authenticated:
        return redirect('home')

    email = request.session.get(SESSION_EMAIL_KEY)
    otp_hash = request.session.get(SESSION_OTP_HASH_KEY)
    if not email or not otp_hash:
        messages.error(request, 'Please enter your email to receive a verification code first.')
        return redirect('send_signup_otp')

    if request.method == 'POST':
        form = VerifySignupForm(request.POST)
        if form.is_valid():
            try:
                user = verify_otp_and_create_user(
                    session=request.session,
                    entered_otp=form.cleaned_data['otp'],
                    full_name=form.cleaned_data['name'],
                    password=form.cleaned_data['password'],
                    chosen_username=form.cleaned_data.get('username'),
                )
            except OTPServiceError as exc:
                messages.error(request, str(exc))
                if not request.session.get(SESSION_OTP_HASH_KEY):
                    return redirect('send_signup_otp')
            else:
                login(request, user, backend='store.backends.EmailOrUsernameModelBackend')
                messages.success(
                    request,
                    f'Welcome to Desi Kart, {user.first_name or user.username}! '
                    f'Your account is ready — you can sign in anytime with {user.email}.',
                )
                return redirect('home')
    else:
        form = VerifySignupForm()

    return render(request, 'store/register_details.html', {'email': email, 'form': form})
