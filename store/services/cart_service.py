from django.shortcuts import get_object_or_404

from store.models import Cart, CartItem, Product


class CartServiceError(Exception):
    """Domain error raised for invalid cart operations."""


def get_or_create_cart(user):
    cart, _ = Cart.objects.get_or_create(user=user)
    return cart


def add_product_to_cart(user, product_id, quantity=1):
    product = get_object_or_404(Product, id=product_id)

    if not product.is_available or product.stock <= 0:
        raise CartServiceError(f'{product.name} is currently out of stock.')

    cart = get_or_create_cart(user)
    cart_item, created = CartItem.objects.get_or_create(
        cart=cart,
        product=product,
        defaults={'quantity': min(max(1, quantity), product.stock)},
    )

    if not created:
        desired = cart_item.quantity + max(1, quantity)
        if desired > product.stock:
            raise CartServiceError(
                f'Only {product.stock} unit(s) of {product.name} available in stock.'
            )
        cart_item.quantity = desired
        cart_item.save(update_fields=['quantity'])

    return cart_item


def update_cart_item(user, item_id, action):
    cart_item = get_object_or_404(
        CartItem.objects.select_related('product'),
        id=item_id,
        cart__user=user,
    )
    product = cart_item.product

    if action == 'increment':
        if not product.is_available or cart_item.quantity >= product.stock:
            raise CartServiceError(
                f'Only {product.stock} unit(s) of {product.name} available in stock.'
            )
        cart_item.quantity += 1
        cart_item.save(update_fields=['quantity'])
        return f'Increased quantity of {product.name}.'

    if action == 'decrement':
        if cart_item.quantity <= 1:
            cart_item.delete()
            return f'Removed {product.name} from your cart.'
        cart_item.quantity -= 1
        cart_item.save(update_fields=['quantity'])
        return f'Decreased quantity of {product.name}.'

    if action == 'remove':
        cart_item.delete()
        return f'Removed {product.name} from your cart.'

    raise CartServiceError('Unsupported cart action.')
