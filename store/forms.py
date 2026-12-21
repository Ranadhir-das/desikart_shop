from io import BytesIO
import os
import re

from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import InMemoryUploadedFile, UploadedFile
from PIL import Image, ImageOps, UnidentifiedImageError

from .models import AppRelease, Category, Coupon, Order, Product, ProductVariant, SavedAddress
from .services.location_service import normalize_coordinate

MAX_UPLOAD_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
ALLOWED_PIL_FORMATS = {'JPEG', 'PNG', 'WEBP'}
_EXT_TO_FORMAT = {
    '.jpg': ('JPEG', 'image/jpeg'),
    '.jpeg': ('JPEG', 'image/jpeg'),
    '.png': ('PNG', 'image/png'),
    '.webp': ('WEBP', 'image/webp'),
}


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
    """Validate image size, extension, true binary content, and strip EXIF metadata."""
    if not image:
        return image
    if not isinstance(image, UploadedFile):
        return image
    if image.size > MAX_UPLOAD_IMAGE_BYTES:
        raise ValidationError('Image must be 5 MB or smaller.')
    base_name = os.path.basename(image.name or 'upload.jpg')
    ext = os.path.splitext(base_name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError('Only JPG, PNG, or WEBP images are supported.')

    try:
        image.seek(0)
        with Image.open(image) as probe:
            detected_format = (probe.format or '').upper()
            probe.verify()
        if detected_format not in ALLOWED_PIL_FORMATS:
            raise ValidationError('Uploaded file must be a valid JPG, PNG, or WEBP image.')

        image.seek(0)
        with Image.open(image) as img:
            img = ImageOps.exif_transpose(img)
            save_format, content_type = _EXT_TO_FORMAT[ext]
            if save_format == 'JPEG':
                if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
                    rgba = img.convert('RGBA')
                    bg = Image.new('RGB', rgba.size, (255, 255, 255))
                    bg.paste(rgba, mask=rgba.split()[-1])
                    img = bg
                elif img.mode != 'RGB':
                    img = img.convert('RGB')
                save_kwargs = {'format': 'JPEG', 'quality': 90, 'optimize': True}
            elif save_format == 'PNG':
                if img.mode not in ('RGB', 'RGBA', 'L', 'LA'):
                    img = img.convert('RGBA' if 'transparency' in img.info else 'RGB')
                save_kwargs = {'format': 'PNG', 'optimize': True}
            else:  # WEBP
                if img.mode not in ('RGB', 'RGBA'):
                    img = img.convert('RGBA' if 'A' in img.getbands() else 'RGB')
                save_kwargs = {'format': 'WEBP', 'quality': 90}

            # Strip all EXIF / GPS / IPTC / XMP chunks by re-encoding fresh pixel data
            clean_img = Image.new(img.mode, img.size)
            clean_img.putdata(list(img.getdata()))
            output = BytesIO()
            clean_img.save(output, **save_kwargs)
            sanitized_size = output.tell()
            output.seek(0)
    except ValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        raise ValidationError('Uploaded file is corrupted or not a valid image.')

    if sanitized_size > MAX_UPLOAD_IMAGE_BYTES:
        raise ValidationError('Processed image exceeds the 5 MB limit.')

    return InMemoryUploadedFile(
        file=output,
        field_name=getattr(image, 'field_name', None),
        name=base_name,
        content_type=content_type,
        size=sanitized_size,
        charset=None,
    )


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
            attrs={'class': 'form-control', 'type': 'tel', 'inputmode': 'tel', 'autocomplete': 'tel'}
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
    label = forms.ChoiceField(
        label='Address Type',
        choices=SavedAddress.LABEL_CHOICES,
        required=False,
        initial=SavedAddress.LABEL_HOME,
    )
    full_name = forms.CharField(
        label='Full Name',
        min_length=2,
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'class': 'dk-input',
                'placeholder': 'Recipient full name',
                'autocomplete': 'name',
                'required': True,
            }
        ),
    )
    phone_number = forms.CharField(
        label='10-Digit Mobile Number',
        max_length=15,
        widget=forms.TextInput(
            attrs={
                'class': 'dk-input',
                'type': 'tel',
                'placeholder': 'e.g. 9876543210',
                'inputmode': 'tel',
                'autocomplete': 'tel',
                'required': True,
            }
        ),
    )
    alternate_phone = forms.CharField(
        label='Alternate Mobile (optional)',
        required=False,
        max_length=15,
        widget=forms.TextInput(
            attrs={
                'class': 'dk-input',
                'type': 'tel',
                'placeholder': 'Backup number for delivery',
                'inputmode': 'tel',
                'autocomplete': 'tel',
            }
        ),
    )
    shipping_address = forms.CharField(
        label='House No., Building, Street & Landmark',
        min_length=5,
        max_length=500,
        widget=forms.Textarea(
            attrs={
                'class': 'dk-input',
                'rows': 3,
                'placeholder': 'Flat / House No., Building, Street, Locality, Nearby Landmark',
                'autocomplete': 'street-address',
                'required': True,
            }
        ),
    )
    city = forms.CharField(
        label='City / District',
        min_length=2,
        max_length=100,
        widget=forms.TextInput(
            attrs={
                'class': 'dk-input',
                'placeholder': 'e.g. Asansol, Bengaluru',
                'autocomplete': 'address-level2',
                'required': True,
            }
        ),
    )
    state = forms.CharField(
        label='State / UT',
        required=False,
        max_length=100,
        widget=forms.TextInput(
            attrs={
                'class': 'dk-input',
                'placeholder': 'e.g. West Bengal',
                'autocomplete': 'address-level1',
                'list': 'dkIndianStatesList',
            }
        ),
    )
    zip_code = forms.CharField(
        label='Pincode',
        min_length=6,
        max_length=10,
        widget=forms.TextInput(
            attrs={
                'class': 'dk-input',
                'placeholder': '6-digit pincode',
                'inputmode': 'numeric',
                'maxlength': '6',
                'autocomplete': 'postal-code',
                'required': True,
            }
        ),
    )
    latitude = forms.CharField(required=False, widget=forms.HiddenInput())
    longitude = forms.CharField(required=False, widget=forms.HiddenInput())
    is_default = forms.BooleanField(
        label='Make this my default delivery address',
        required=False,
        initial=True,
    )

    def clean_label(self):
        val = (self.cleaned_data.get('label') or '').strip()
        valid = {choice[0] for choice in SavedAddress.LABEL_CHOICES}
        return val if val in valid else SavedAddress.LABEL_HOME

    def clean_full_name(self):
        return self.cleaned_data['full_name'].strip()

    def clean_phone_number(self):
        return _normalize_indian_phone(self.cleaned_data['phone_number'])

    def clean_alternate_phone(self):
        raw = (self.cleaned_data.get('alternate_phone') or '').strip()
        if not raw:
            return ''
        return _normalize_indian_phone(raw)

    def clean_shipping_address(self):
        return self.cleaned_data['shipping_address'].strip()

    def clean_city(self):
        return self.cleaned_data['city'].strip()

    def clean_state(self):
        return (self.cleaned_data.get('state') or '').strip()

    def clean_zip_code(self):
        return _normalize_indian_pincode(self.cleaned_data['zip_code'])

    def clean_latitude(self):
        return normalize_coordinate(self.cleaned_data.get('latitude'), -90, 90)

    def clean_longitude(self):
        return normalize_coordinate(self.cleaned_data.get('longitude'), -180, 180)


class AccountDetailsForm(forms.Form):
    full_name = forms.CharField(
        label='Full Name',
        min_length=2,
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'class': 'dk-input',
                'placeholder': 'Your full name',
                'autocomplete': 'name',
                'required': True,
            }
        ),
    )
    phone_number = forms.CharField(
        label='Primary Mobile Number',
        required=False,
        max_length=15,
        widget=forms.TextInput(
            attrs={
                'class': 'dk-input',
                'type': 'tel',
                'placeholder': '10-digit Indian mobile',
                'inputmode': 'tel',
                'autocomplete': 'tel',
            }
        ),
    )

    def clean_full_name(self):
        return self.cleaned_data['full_name'].strip()

    def clean_phone_number(self):
        raw = (self.cleaned_data.get('phone_number') or '').strip()
        if not raw:
            return ''
        return _normalize_indian_phone(raw)


class StyledPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field_meta = {
            'old_password': ('Current Password', 'Enter current password', 'current-password'),
            'new_password1': ('New Password', 'Create a strong password', 'new-password'),
            'new_password2': ('Confirm New Password', 'Re-enter new password', 'new-password'),
        }
        for name, (label, placeholder, ac) in field_meta.items():
            if name in self.fields:
                self.fields[name].label = label
                self.fields[name].widget.attrs.pop('autofocus', None)
                self.fields[name].widget.attrs.update({
                    'class': 'dk-input',
                    'placeholder': placeholder,
                    'autocomplete': ac,
                })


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
        return validate_uploaded_image(self.cleaned_data.get('image'))

    def clean(self):
        cleaned = super().clean()
        price = cleaned.get('price')
        discount_price = cleaned.get('discount_price')
        if price is not None and discount_price is not None and discount_price >= price:
            self.add_error('discount_price', 'Discount price must be less than regular price.')
        return cleaned


class ProductVariantForm(forms.ModelForm):
    class Meta:
        model = ProductVariant
        fields = ['size', 'color', 'sku', 'price_override', 'stock', 'is_active']
        widgets = {
            'size': forms.TextInput(attrs={'class': 'dk-input', 'placeholder': 'e.g. M, L, XL, UK 9'}),
            'color': forms.TextInput(attrs={'class': 'dk-input', 'placeholder': 'e.g. Midnight Navy'}),
            'sku': forms.TextInput(
                attrs={'class': 'dk-input', 'placeholder': 'Auto-generated if blank', 'style': 'text-transform: uppercase;'}
            ),
            'price_override': forms.NumberInput(
                attrs={'class': 'dk-input', 'step': '0.01', 'min': '0.01', 'placeholder': 'Uses product price if blank'}
            ),
            'stock': forms.NumberInput(attrs={'class': 'dk-input', 'min': '0'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'dk-checkbox'}),
        }

    def clean_size(self):
        return (self.cleaned_data.get('size') or '').strip()

    def clean_color(self):
        return (self.cleaned_data.get('color') or '').strip()

    def clean_sku(self):
        return (self.cleaned_data.get('sku') or '').strip().upper()

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get('size') and not cleaned.get('color'):
            raise ValidationError('Specify at least a size or a color for this variant.')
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
        return validate_uploaded_image(self.cleaned_data.get('image'))


class CouponForm(forms.ModelForm):
    valid_until = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(
            attrs={'class': 'dk-input', 'type': 'datetime-local'}
        ),
        input_formats=['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'],
    )

    class Meta:
        model = Coupon
        fields = [
            'code',
            'description',
            'discount_type',
            'discount_value',
            'min_order_amount',
            'max_discount_amount',
            'max_uses',
            'valid_until',
            'is_active',
        ]
        widgets = {
            'code': forms.TextInput(
                attrs={'class': 'dk-input', 'placeholder': 'e.g. WELCOME10', 'style': 'text-transform: uppercase;'}
            ),
            'description': forms.TextInput(
                attrs={'class': 'dk-input', 'placeholder': '10% off on orders above ₹499'}
            ),
            'discount_type': forms.Select(attrs={'class': 'dk-input'}),
            'discount_value': forms.NumberInput(attrs={'class': 'dk-input', 'step': '0.01', 'min': '0.01'}),
            'min_order_amount': forms.NumberInput(attrs={'class': 'dk-input', 'step': '0.01', 'min': '0'}),
            'max_discount_amount': forms.NumberInput(attrs={'class': 'dk-input', 'step': '0.01', 'min': '0.01'}),
            'max_uses': forms.NumberInput(attrs={'class': 'dk-input', 'min': '1', 'placeholder': 'Unlimited if blank'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'dk-checkbox'}),
        }

    def clean_code(self):
        code = (self.cleaned_data.get('code') or '').strip().upper()
        if not re.fullmatch(r'[A-Z0-9_-]{3,40}', code):
            raise ValidationError('Code must be 3–40 letters, numbers, underscores, or hyphens.')
        return code

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('discount_type') == Coupon.TYPE_PERCENT:
            value = cleaned.get('discount_value')
            if value is not None and value > 100:
                self.add_error('discount_value', 'Percentage discount cannot exceed 100%.')
        return cleaned


class AppReleaseForm(forms.ModelForm):
    class Meta:
        model = AppRelease
        fields = [
            'version',
            'build_number',
            'platform',
            'apk_download_url',
            'ios_install_url',
            'release_notes',
            'is_mandatory',
            'is_active',
        ]
        widgets = {
            'version': forms.TextInput(
                attrs={'class': 'dk-input', 'placeholder': 'e.g. 1.1.0'}
            ),
            'build_number': forms.NumberInput(
                attrs={'class': 'dk-input', 'min': '1', 'placeholder': 'e.g. 2'}
            ),
            'platform': forms.Select(attrs={'class': 'dk-input'}),
            'apk_download_url': forms.URLInput(
                attrs={
                    'class': 'dk-input',
                    'placeholder': 'https://github.com/Ranadhir-das/desikart_shop/releases/download/v1.1.0/Desikart-v1.1.0.apk',
                }
            ),
            'ios_install_url': forms.URLInput(
                attrs={'class': 'dk-input', 'placeholder': 'Optional iOS TestFlight / direct link'}
            ),
            'release_notes': forms.Textarea(
                attrs={
                    'class': 'dk-input',
                    'rows': 3,
                    'placeholder': 'What is new in this release? (Shown inside Desikart mobile app)',
                }
            ),
            'is_mandatory': forms.CheckboxInput(attrs={'class': 'dk-checkbox'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'dk-checkbox'}),
        }

    def clean_version(self):
        raw = (self.cleaned_data.get('version') or '').strip().lstrip('vV')
        if not re.fullmatch(r'\d+(\.\d+){1,2}', raw):
            raise ValidationError('Enter a semantic version like 1.0.1 or 1.1.0.')
        return raw

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get('apk_download_url') and not cleaned.get('ios_install_url'):
            self.add_error(
                'apk_download_url',
                'Provide a direct APK download URL (e.g. GitHub Release asset link).',
            )
        return cleaned
