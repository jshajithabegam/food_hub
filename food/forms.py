from decimal import Decimal, InvalidOperation
from django import forms
from django.contrib.auth.models import User
from .models import CustomerProfile
from .sms_service import normalize_phone_number


def validate_coordinates(lat_raw, lng_raw):
    """
    Validates latitude (-90 to 90) and longitude (-180 to 180) on the backend.
    Returns (lat_float, lng_float) or (None, None) if empty.
    Raises ValueError if coordinates are invalid or out of range.
    """
    lat_str = str(lat_raw if lat_raw is not None else '').strip()
    lng_str = str(lng_raw if lng_raw is not None else '').strip()
    if not lat_str and not lng_str:
        return None, None
    if not lat_str or not lng_str:
        raise ValueError("Both latitude and longitude must be provided together.")
    try:
        lat_val = Decimal(lat_str)
        lng_val = Decimal(lng_str)
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Invalid coordinate format.")
    if lat_val < Decimal('-90') or lat_val > Decimal('90'):
        raise ValueError("Latitude must be between -90 and 90 degrees.")
    if lng_val < Decimal('-180') or lng_val > Decimal('180'):
        raise ValueError("Longitude must be between -180 and 180 degrees.")
    return round(float(lat_val), 6), round(float(lng_val), 6)


class CustomerRegistrationForm(forms.Form):
    """
    Registration form strictly adhering to requirements:
    Asks ONLY: username, password, phone_number, address, city, and map coordinates.
    Never asks for: full name, email, or pincode.
    """
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={
            'placeholder': 'Choose a username',
            'autocomplete': 'username',
            'required': True
        })
    )

    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Create a password (min 6 characters)',
            'autocomplete': 'new-password',
            'required': True
        })
    )

    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Confirm your password',
            'autocomplete': 'new-password',
            'required': True
        })
    )

    phone_number = forms.CharField(
        max_length=15,
        widget=forms.TextInput(attrs={
            'placeholder': '10-digit mobile number (e.g. 9876543210)',
            'autocomplete': 'tel',
            'required': True
        })
    )

    address = forms.CharField(
        widget=forms.Textarea(attrs={
            'placeholder': 'Enter street address, building or landmark',
            'rows': 3,
            'required': True
        })
    )

    city = forms.CharField(
        max_length=100,
        initial='Madurai',
        widget=forms.TextInput(attrs={
            'placeholder': 'City name (e.g. Madurai)',
            'required': True
        })
    )

    latitude = forms.CharField(
        required=False,
        widget=forms.HiddenInput()
    )

    longitude = forms.CharField(
        required=False,
        widget=forms.HiddenInput()
    )

    location_confirmed = forms.BooleanField(
        required=False,
        widget=forms.HiddenInput()
    )

    def clean_latitude(self):
        val = (self.cleaned_data.get('latitude') or '').strip()
        if not val:
            return None
        try:
            d = Decimal(val)
            if d < Decimal('-90') or d > Decimal('90'):
                raise forms.ValidationError("Latitude must be between -90 and 90.")
            return round(d, 6)
        except (InvalidOperation, ValueError, TypeError):
            raise forms.ValidationError("Invalid latitude value.")

    def clean_longitude(self):
        val = (self.cleaned_data.get('longitude') or '').strip()
        if not val:
            return None
        try:
            d = Decimal(val)
            if d < Decimal('-180') or d > Decimal('180'):
                raise forms.ValidationError("Longitude must be between -180 and 180.")
            return round(d, 6)
        except (InvalidOperation, ValueError, TypeError):
            raise forms.ValidationError("Invalid longitude value.")

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is already taken. Please choose another.")
        if len(username) < 3:
            raise forms.ValidationError("Username must be at least 3 characters long.")
        return username

    def clean_phone_number(self):
        raw_phone = self.cleaned_data['phone_number']
        norm = normalize_phone_number(raw_phone)
        if not norm['is_valid']:
            raise forms.ValidationError("Please enter a valid 10-digit Indian mobile number (must start with 6, 7, 8, or 9).")

        phone = norm['national']
        if CustomerProfile.objects.filter(phone_number=phone).exists() or CustomerProfile.objects.filter(phone_number=norm['e164']).exists():
            raise forms.ValidationError("This mobile number is already registered. Please login instead.")
        return phone

    def clean(self):
        cleaned_data = super().clean()
        pwd = cleaned_data.get("password")
        confirm_pwd = cleaned_data.get("confirm_password")

        if pwd and len(pwd) < 6:
            self.add_error("password", "Password must be at least 6 characters long.")

        if pwd and confirm_pwd and pwd != confirm_pwd:
            self.add_error("confirm_password", "Passwords do not match. Please re-enter carefully.")

        return cleaned_data


class OTPVerificationForm(forms.Form):
    otp_code = forms.CharField(
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={
            'placeholder': 'Enter 6-digit OTP',
            'maxlength': '6',
            'pattern': '[0-9]{6}',
            'class': 'otp-input',
            'autofocus': True,
            'autocomplete': 'one-time-code',
            'required': True
        })
    )

    def clean_otp_code(self):
        code = self.cleaned_data['otp_code'].strip().replace(" ", "").replace("-", "")
        if not code.isdigit() or len(code) != 6:
            raise forms.ValidationError("Please enter the complete 6-digit OTP code.")
        return code


class CustomerLoginForm(forms.Form):
    username = forms.CharField(
        label="Username or Mobile Number",
        widget=forms.TextInput(attrs={
            'placeholder': 'Enter username or 10-digit mobile number',
            'class': 'form-input',
            'autocomplete': 'username',
            'required': True
        })
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Enter your password',
            'class': 'form-input',
            'autocomplete': 'current-password',
            'required': True
        })
    )


class CustomerProfileUpdateForm(forms.ModelForm):
    latitude = forms.CharField(required=False, widget=forms.HiddenInput())
    longitude = forms.CharField(required=False, widget=forms.HiddenInput())

    class Meta:
        model = CustomerProfile
        fields = ['phone_number', 'address', 'city', 'latitude', 'longitude', 'location_confirmed']
        widgets = {
            'phone_number': forms.TextInput(attrs={'class': 'form-input'}),
            'address': forms.Textarea(attrs={'class': 'form-input', 'rows': 3}),
            'city': forms.TextInput(attrs={'class': 'form-input'}),
            'location_confirmed': forms.HiddenInput(),
        }

    def clean_latitude(self):
        val = str(self.cleaned_data.get('latitude') or '').strip()
        if not val or val.lower() == 'none':
            return None
        try:
            d = Decimal(val)
            if d < Decimal('-90') or d > Decimal('90'):
                raise forms.ValidationError("Latitude must be between -90 and 90.")
            return round(d, 6)
        except (InvalidOperation, ValueError, TypeError):
            raise forms.ValidationError("Invalid latitude value.")

    def clean_longitude(self):
        val = str(self.cleaned_data.get('longitude') or '').strip()
        if not val or val.lower() == 'none':
            return None
        try:
            d = Decimal(val)
            if d < Decimal('-180') or d > Decimal('180'):
                raise forms.ValidationError("Longitude must be between -180 and 180.")
            return round(d, 6)
        except (InvalidOperation, ValueError, TypeError):
            raise forms.ValidationError("Invalid longitude value.")
