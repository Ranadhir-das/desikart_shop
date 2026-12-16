from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from store.forms import (
    EmailOrUsernameLoginForm,
    ProfileAddressForm,
    SignupEmailForm,
    VerifySignupForm,
)
from store.models import CustomerProfile, Order
from store.services.auth_service import (
    OTPServiceError,
    SESSION_EMAIL_KEY,
    SESSION_OTP_HASH_KEY,
    issue_signup_otp,
    verify_otp_and_create_user,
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
        form = EmailOrUsernameLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            display_name = user.first_name or user.username
            messages.success(request, f'Welcome back, {display_name}!')
            return redirect(_get_safe_next_url(request, default='home'))
        messages.error(request, 'Invalid email/username or password.')
    else:
        form = EmailOrUsernameLoginForm(request)

    return render(request, 'store/login.html', {'form': form, 'next': next_url})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('home')


def _build_profile_context(user, address_form=None, show_address_editor=False):
    orders = list(
        Order.objects.filter(user=user)
        .prefetch_related('items__product')
        .order_by('-created_at')
    )
    profile, _ = CustomerProfile.objects.get_or_create(user=user)
    latest_order = orders[0] if orders else None

    display_name = (
        user.get_full_name().strip()
        or (latest_order.full_name if latest_order else '')
        or user.username
    )
    display_phone = profile.phone_number or (latest_order.phone_number if latest_order else '')

    if address_form is None:
        initial = {
            'full_name': display_name if display_name != user.username else '',
            'phone_number': display_phone,
            'shipping_address': (
                profile.shipping_address
                or (latest_order.shipping_address if latest_order else '')
            ),
            'city': profile.city or (latest_order.city if latest_order else ''),
            'state': profile.state,
            'zip_code': profile.zip_code or (latest_order.pincode if latest_order else ''),
        }
        address_form = ProfileAddressForm(initial=initial)

    return {
        'orders': orders,
        'profile': profile,
        'address_form': address_form,
        'display_name': display_name,
        'display_phone': display_phone,
        'show_address_editor': show_address_editor,
    }


@login_required(login_url='user_login')
def profile_view(request):
    context = _build_profile_context(request.user)
    return render(request, 'store/profile.html', context)


@login_required(login_url='user_login')
@require_POST
def update_profile_address(request):
    form = ProfileAddressForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
        profile.phone_number = data['phone_number']
        profile.shipping_address = data['shipping_address']
        profile.city = data['city']
        profile.state = data['state']
        profile.zip_code = data['zip_code']
        profile.save()

        name_parts = data['full_name'].split(None, 1)
        request.user.first_name = name_parts[0][:150]
        request.user.last_name = name_parts[1][:150] if len(name_parts) > 1 else ''
        request.user.save(update_fields=['first_name', 'last_name'])

        messages.success(request, 'Saved shipping address updated successfully.')
        return redirect('profile')

    messages.error(request, 'Please fix the highlighted address fields below.')
    context = _build_profile_context(request.user, address_form=form, show_address_editor=True)
    return render(request, 'store/profile.html', context, status=400)


def send_signup_otp(request):
    if request.user.is_authenticated:
        return redirect('home')

    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or (
        'application/json' in request.headers.get('Accept', '')
    )

    if request.method == 'POST':
        form = SignupEmailForm(request.POST)
        if not form.is_valid():
            error_msg = form.errors.get('email', ['Please enter a valid email address.'])[0]
            if is_ajax:
                return JsonResponse({'status': 'error', 'message': error_msg}, status=400)
            messages.error(request, error_msg)
            return render(request, 'store/register_email.html', {'form': form})

        email = form.cleaned_data['email']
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
