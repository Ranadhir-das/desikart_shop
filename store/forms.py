import os
import re

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import Category, Order, Product

MAX_UPLOAD_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}


def _normalize_indian_phone(raw_value):
    raw = re.sub(r'[\s\-()]', '', (raw_value or '').strip())
    if raw.startswith('+91'):
        raw = raw[3:]
    elif raw.startswith('91') and len(raw) == 12:
        raw = raw[2:]
    if not re.fullmatch(r'[6-9]\d{9}', raw):
        raise ValidationError('Enter a valid 10-digit Indian mobile number.')
    return raw


def _normalize_indian_pincode(raw_value):
    pincode = (raw_value or '').strip()
    if not re.fullmatch(r'\d{6}', pincode):
        raise ValidationError('Enter a valid 6-digit pincode.')
    return pincode


def validate_uploaded_image(image):
    if not image:
        return image
    if image.size > MAX_UPLOAD_IMAGE_BYTES:
        raise ValidationError('Image must be 5 MB or smaller.')
    ext = os.path.splitext(image.name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError('Only JPG, PNG, or WEBP images are supported.')
    return image


class EmailOrUsernameLoginForm(AuthenticationForm):
    username = forms.CharField(
        label='Email or Username',
        max_length=254,
        widget=forms.TextInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'Enter your email or username',
                'autocomplete': 'username',
            }
        ),
    )
    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'Enter your password',
                'autocomplete': 'current-password',
            }
        ),
    )


class SignupEmailForm(forms.Form):
    email = forms.EmailField(
        label='Email Address',
        max_length=254,
        widget=forms.EmailInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'Enter email to get verification code',
                'autocomplete': 'email',
            }
        ),
    )

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()


class VerifySignupForm(forms.Form):
    otp = forms.CharField(
        label='6-Digit Verification Code',
        min_length=6,
        max_length=6,
        widget=forms.TextInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'Enter 6-digit code',
                'inputmode': 'numeric',
                'autocomplete': 'one-time-code',
            }
        ),
    )
    name = forms.CharField(
        label='Full Name',
        min_length=2,
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'Your full name',
                'autocomplete': 'name',
            }
        ),
    )
    username = forms.CharField(
        label='Choose Username (optional)',
        required=False,
        max_length=30,
        widget=forms.TextInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'e.g. aarav_sharma (auto-created if blank)',
                'autocomplete': 'username',
            }
        ),
    )
    password = forms.CharField(
        label='Choose Password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'Create a strong password',
                'autocomplete': 'new-password',
            }
        ),
    )

    def clean_otp(self):
        otp = self.cleaned_data['otp'].strip()
        if not re.fullmatch(r'\d{6}', otp):
            raise ValidationError('Please enter a valid 6-digit numeric code.')
        return otp

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if len(name) < 2:
            raise ValidationError('Please enter your full name.')
        return name

    def clean_username(self):
        username = (self.cleaned_data.get('username') or '').strip()
        if not username:
            return ''
        if not re.fullmatch(r'[A-Za-z0-9_.+-]{3,30}', username):
            raise ValidationError(
                'Username must be 3–30 characters using letters, numbers, underscores, dots, or hyphens.'
            )
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError('This username is already taken. Please try another.')
        return username

    def clean_password(self):
        password = self.cleaned_data['password']
        validate_password(password)
        return password


class CheckoutForm(forms.Form):
    full_name = forms.CharField(
        label='Full Name',
        min_length=2,
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'name'}),
    )
    phone_number = forms.CharField(
        label='10-Digit Mobile Number',
        max_length=15,
        widget=forms.TextInput(
            attrs={'class': 'form-control', 'inputmode': 'tel', 'autocomplete': 'tel'}
        ),
    )
    shipping_address = forms.CharField(
        label='Detailed Shipping Address (Area and Street)',
        min_length=5,
        max_length=500,
        widget=forms.Textarea(
            attrs={'class': 'form-control', 'rows': 4, 'autocomplete': 'street-address'}
        ),
    )
    city = forms.CharField(
        label='City / District / Town',
        min_length=2,
        max_length=100,
        widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'address-level2'}),
    )
    pincode = forms.CharField(
        label='Pincode',
        min_length=6,
        max_length=10,
        widget=forms.TextInput(
            attrs={'class': 'form-control', 'inputmode': 'numeric', 'autocomplete': 'postal-code'}
        ),
    )
    save_to_profile = forms.BooleanField(
        label='Save this address to my profile for faster checkout',
        required=False,
        initial=True,
    )

    def clean_full_name(self):
        return self.cleaned_data['full_name'].strip()

    def clean_phone_number(self):
        return _normalize_indian_phone(self.cleaned_data['phone_number'])

    def clean_shipping_address(self):
        return self.cleaned_data['shipping_address'].strip()

    def clean_city(self):
        return self.cleaned_data['city'].strip()

    def clean_pincode(self):
        return _normalize_indian_pincode(self.cleaned_data['pincode'])


class ProfileAddressForm(forms.Form):
    full_name = forms.CharField(
        label='Full Name',
        min_length=2,
        max_length=150,
        widget=forms.TextInput(
            attrs={'class': 'dk-input', 'placeholder': 'Recipient full name', 'autocomplete': 'name'}
        ),
    )
    phone_number = forms.CharField(
        label='10-Digit Mobile Number',
        max_length=15,
        widget=forms.TextInput(
            attrs={'class': 'dk-input', 'placeholder': 'e.g. 9876543210', 'inputmode': 'tel', 'autocomplete': 'tel'}
        ),
    )
    shipping_address = forms.CharField(
        label='Street / House No. / Locality',
        min_length=5,
        max_length=500,
        widget=forms.Textarea(
            attrs={'class': 'dk-input', 'rows': 3, 'placeholder': 'House No, Building, Street, Landmark', 'autocomplete': 'street-address'}
        ),
    )
    city = forms.CharField(
        label='City / District',
        min_length=2,
        max_length=100,
        widget=forms.TextInput(
            attrs={'class': 'dk-input', 'placeholder': 'e.g. Bengaluru', 'autocomplete': 'address-level2'}
        ),
    )
    state = forms.CharField(
        label='State',
        required=False,
        max_length=100,
        widget=forms.TextInput(
            attrs={'class': 'dk-input', 'placeholder': 'e.g. Karnataka', 'autocomplete': 'address-level1'}
        ),
    )
    zip_code = forms.CharField(
        label='Pincode',
        min_length=6,
        max_length=10,
        widget=forms.TextInput(
            attrs={'class': 'dk-input', 'placeholder': '6-digit pincode', 'inputmode': 'numeric', 'autocomplete': 'postal-code'}
        ),
    )

    def clean_full_name(self):
        return self.cleaned_data['full_name'].strip()

    def clean_phone_number(self):
        return _normalize_indian_phone(self.cleaned_data['phone_number'])

    def clean_shipping_address(self):
        return self.cleaned_data['shipping_address'].strip()

    def clean_city(self):
        return self.cleaned_data['city'].strip()

    def clean_state(self):
        return (self.cleaned_data.get('state') or '').strip()

    def clean_zip_code(self):
        return _normalize_indian_pincode(self.cleaned_data['zip_code'])


class ContactInquiryForm(forms.Form):
    name = forms.CharField(
        label='Your Name',
        min_length=2,
        max_length=120,
        widget=forms.TextInput(attrs={'class': 'dk-input', 'placeholder': 'Enter your full name'}),
    )
    email = forms.EmailField(
        label='Email Address',
        max_length=254,
        widget=forms.EmailInput(attrs={'class': 'dk-input', 'placeholder': 'you@example.com'}),
    )
    subject = forms.CharField(
        label='Topic / Subject',
        min_length=3,
        max_length=160,
        widget=forms.TextInput(attrs={'class': 'dk-input', 'placeholder': 'Order inquiry, feedback, partnership...'}),
    )
    message = forms.CharField(
        label='Message',
        min_length=10,
        max_length=2000,
        widget=forms.Textarea(attrs={'class': 'dk-input', 'rows': 4, 'placeholder': 'Tell us how we can help...'}),
    )

    def clean_name(self):
        return self.cleaned_data['name'].strip()

    def clean_subject(self):
        return self.cleaned_data['subject'].strip()

    def clean_message(self):
        return self.cleaned_data['message'].strip()


class ReviewForm(forms.Form):
    stars = forms.IntegerField(min_value=1, max_value=5, initial=5)
    review_text = forms.CharField(
        min_length=3,
        max_length=2000,
        widget=forms.Textarea(attrs={'rows': 4}),
    )
    review_image = forms.ImageField(required=False)

    def clean_review_text(self):
        return self.cleaned_data['review_text'].strip()

    def clean_review_image(self):
        return validate_uploaded_image(self.cleaned_data.get('review_image'))


class OrderStatusForm(forms.Form):
    status = forms.ChoiceField(choices=Order.STATUS_CHOICES)


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            'category',
            'name',
            'description',
            'price',
            'discount_price',
            'stock',
            'is_available',
            'image',
        ]
        widgets = {
            'category': forms.Select(attrs={'class': 'dk-input'}),
            'name': forms.TextInput(attrs={'class': 'dk-input', 'placeholder': 'e.g. Handloom Cotton Kurta'}),
            'description': forms.Textarea(
                attrs={'class': 'dk-input', 'rows': 4, 'placeholder': 'Material, fit, care instructions...'}
            ),
            'price': forms.NumberInput(attrs={'class': 'dk-input', 'step': '0.01', 'min': '0.01'}),
            'discount_price': forms.NumberInput(attrs={'class': 'dk-input', 'step': '0.01', 'min': '0.01'}),
            'stock': forms.NumberInput(attrs={'class': 'dk-input', 'min': '0'}),
            'is_available': forms.CheckboxInput(attrs={'class': 'dk-checkbox'}),
            'image': forms.ClearableFileInput(
                attrs={'class': 'dk-file-input', 'accept': 'image/jpeg,image/png,image/webp'}
            ),
        }

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if image and hasattr(image, 'size'):
            validate_uploaded_image(image)
        return image

    def clean(self):
        cleaned = super().clean()
        price = cleaned.get('price')
        discount_price = cleaned.get('discount_price')
        if price is not None and discount_price is not None and discount_price >= price:
            self.add_error('discount_price', 'Discount price must be less than regular price.')
        return cleaned


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'image']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'dk-input', 'placeholder': 'e.g. Footwear'}),
            'image': forms.ClearableFileInput(
                attrs={'class': 'dk-file-input', 'accept': 'image/jpeg,image/png,image/webp'}
            ),
        }

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if image and hasattr(image, 'size'):
            validate_uploaded_image(image)
        return image
