from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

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
