from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from store.forms import ReviewForm
from store.models import Order, Product, Review


@login_required(login_url='user_login')
@require_POST
def add_review_view(request, product_id):
    product = get_object_or_404(Product, id=product_id)

    has_delivered_order = Order.objects.filter(
        user=request.user,
        status=Order.STATUS_DELIVERED,
        items__product=product,
    ).exists()

    next_url = request.POST.get('next')
    if not next_url or not url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = None

    if not has_delivered_order:
        messages.error(request, 'You can only review products that have been delivered to you.')
        return redirect(next_url) if next_url else redirect('product_detail', product_id=product.id)

    form = ReviewForm(request.POST, request.FILES)
    if not form.is_valid():
        first_error = next(iter(form.errors.values()))[0]
        messages.error(request, first_error)
        return redirect(next_url) if next_url else redirect('product_detail', product_id=product.id)

    defaults = {
        'stars': form.cleaned_data['stars'],
        'review_text': form.cleaned_data['review_text'],
    }
    if form.cleaned_data.get('review_image'):
        defaults['review_image'] = form.cleaned_data['review_image']

    _, created = Review.objects.update_or_create(
        product=product,
        user=request.user,
        defaults=defaults,
    )
    if created:
        messages.success(request, 'Your review has been submitted successfully!')
    else:
        messages.success(request, 'Your review has been updated successfully!')

    return redirect(next_url) if next_url else redirect('product_detail', product_id=product.id)
