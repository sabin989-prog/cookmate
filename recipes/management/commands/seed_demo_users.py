"""Create demo accounts for every role (Member 2, Week 3 Day 3), for manual checks and the Week 5 demo.

    python manage.py seed_demo_users              # development only
    python manage.py seed_demo_users --password x # choose the password

Accounts: demo_regular, demo_premium (active subscription), demo_expired (subscription ended),
demo_chef (approved ChefProfile) and demo_admin (staff and superuser).

The Subscription model (Member 1, app payments) and ChefProfile model (Member 3, app chefs) may not exist yet.
Then the users are still created and the command says what it skipped; run it again once the models land.
Safe to run repeatedly: it resets the demo accounts instead of duplicating them.
"""
from datetime import timedelta

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

DEMO_ACCOUNTS = ("demo_regular", "demo_premium", "demo_expired", "demo_chef", "demo_admin")
SUBSCRIPTION_FIELDS = ["user", "starts_at", "expires_at", "status"]
CHEF_FIELDS = ["user", "bio", "specialties", "experience_years", "service_area", "status", "rejection_reason"]


class Command(BaseCommand):
    help = "Create demo users: regular, premium, expired premium, chef and admin."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="demo-pass-123", help="Password for all demo accounts.")
        parser.add_argument("--force", action="store_true", help="Allow this when DEBUG is off (never on a real site).")

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError("Refusing to create accounts with a known password while DEBUG is off. Use --force only on a throw-away database.")

        User = get_user_model()
        users = {}
        for username in DEMO_ACCOUNTS:
            user, _ = User.objects.get_or_create(username=username, defaults={"email": f"{username}@example.com"})
            user.email = f"{username}@example.com"
            user.is_active = True
            user.is_staff = user.is_superuser = (username == "demo_admin")
            user.set_password(options["password"])
            user.save()
            users[username] = user
        self.stdout.write(self.style.SUCCESS(f"[OK] {len(users)} demo accounts ready"))

        self.make_subscription(users["demo_premium"], active=True)
        self.make_subscription(users["demo_expired"], active=False)
        self.make_chef(users["demo_chef"])

        self.stdout.write("\nLog in with:")
        for username in DEMO_ACCOUNTS:
            self.stdout.write(f"  {username:14} password: {options['password']}")

    # ---- optional pieces that depend on other members' models ----
    def model_or_none(self, app_label, name, required, owner):
        try:
            model = apps.get_model(app_label, name)
        except LookupError:
            self.stdout.write(self.style.WARNING(f"[SKIP] {app_label}.{name} not found yet ({owner}); run this command again once it is on develop"))
            return None
        have = {field.name for field in model._meta.get_fields()}
        missing = [field for field in required if field not in have]
        if missing:
            self.stdout.write(self.style.WARNING(f"[SKIP] {app_label}.{name} has no field(s) {', '.join(missing)}; update this command to match ({owner})"))
            return None
        return model

    def make_subscription(self, user, active):
        Subscription = self.model_or_none("payments", "Subscription", SUBSCRIPTION_FIELDS, "Member 1")
        if Subscription is None:
            return
        now = timezone.now()
        if active:
            values = dict(starts_at=now - timedelta(days=5), expires_at=now + timedelta(days=25), status="active")
        else:
            values = dict(starts_at=now - timedelta(days=40), expires_at=now - timedelta(days=10), status="expired")
        try:
            Subscription.objects.filter(user=user).delete()
            Subscription.objects.create(user=user, **values)
        except Exception as error:  # a required field we did not know about
            self.stdout.write(self.style.ERROR(f"[FAIL] subscription for {user.username}: {error}"))
            return
        label = "active until " if active else "ended on "
        self.stdout.write(self.style.SUCCESS(f"[OK] {user.username}: subscription {label}{values['expires_at']:%Y-%m-%d}"))

    def make_chef(self, user):
        ChefProfile = self.model_or_none("chefs", "ChefProfile", CHEF_FIELDS, "Member 3")
        if ChefProfile is None:
            return
        try:
            ChefProfile.objects.update_or_create(user=user, defaults=dict(
                bio="Demo chef for testing.", specialties="Nepali home cooking", experience_years=5,
                service_area="Kathmandu Valley", status="approved", rejection_reason=""))
        except Exception as error:
            self.stdout.write(self.style.ERROR(f"[FAIL] chef profile for {user.username}: {error}"))
            return
        self.stdout.write(self.style.SUCCESS(f"[OK] {user.username}: approved chef profile"))
