from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import RegexValidator

from .models import UserProfile
from .validators import IMAGE_TYPE_MESSAGE, validate_image_upload

User = get_user_model()


class RegistrationForm(UserCreationForm):
    """Username, email, password and password confirmation."""

    email = forms.EmailField(required=True)

    error_messages = {
        "password_mismatch": "The two passwords do not match.",
    }

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")
        error_messages = {
            "username": {"unique": "This username is already taken."},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password2"].label = "Confirm password"

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class LoginForm(AuthenticationForm):
    """Login form with clearer error messages."""

    error_messages = {
        "invalid_login": "The username or password is incorrect. Please try again.",
        "inactive": "This account has been deactivated.",
    }


class ProfileEditForm(forms.ModelForm):
    """Edit the logged-in user's profile: email, picture, bio, phone and address."""

    email = forms.EmailField(required=True)
    bio = forms.CharField(
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text="Up to 500 characters.",
    )
    phone = forms.CharField(
        required=False,
        max_length=20,
        validators=[
            RegexValidator(
                r"^\+?[0-9][0-9\s\-]{6,19}$",
                "Enter a valid phone number, for example +977 98XXXXXXXX.",
            )
        ],
    )
    remove_image = forms.BooleanField(required=False, label="Remove my current picture")

    class Meta:
        model = UserProfile
        fields = ("profile_image", "bio", "phone", "address")
        labels = {"profile_image": "Profile picture"}
        help_texts = {"profile_image": "JPG, PNG or WebP, up to 2 MB."}
        widgets = {
            "profile_image": forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }
        error_messages = {
            "profile_image": {"invalid_image": IMAGE_TYPE_MESSAGE},
        }

    field_order = ["email", "profile_image", "remove_image", "bio", "phone", "address"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].initial = self.instance.user.email
        self._old_image_name = self.instance.profile_image.name or None

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        taken = User.objects.filter(email__iexact=email).exclude(pk=self.instance.user_id).exists()
        if taken:
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_profile_image(self):
        image = self.cleaned_data.get("profile_image")
        # Only a new upload needs checking; "no change" arrives as the existing file.
        if isinstance(image, UploadedFile):
            validate_image_upload(image)
        return image

    def save(self, commit=True):
        profile = super().save(commit=False)
        uploaded = isinstance(self.cleaned_data.get("profile_image"), UploadedFile)

        if self.cleaned_data.get("remove_image") and not uploaded and profile.profile_image:
            profile.profile_image.delete(save=False)  # removes the file and clears the field
            self._old_image_name = None

        if commit:
            user = profile.user
            user.email = self.cleaned_data["email"]
            user.save(update_fields=["email"])
            profile.save()
            # A new picture replaced the old one: do not leave the old file on disk.
            if uploaded and self._old_image_name and self._old_image_name != profile.profile_image.name:
                profile.profile_image.storage.delete(self._old_image_name)
        return profile
