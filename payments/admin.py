from django.contrib import admin

from .models import Payment, Subscription


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    """Payments are financial records: staff can read them, not create, change or delete them."""

    list_display = ("transaction_uuid", "user", "amount", "status", "esewa_ref_id", "created_at", "verified_at")
    list_filter = ("status",)
    search_fields = ("transaction_uuid", "esewa_ref_id", "user__username", "user__email")
    list_select_related = ("user",)
    date_hierarchy = "created_at"

    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    """Editable on purpose: support can give or end premium by hand, for example to fix a failed payment."""

    list_display = ("user", "starts_at", "expires_at", "status")
    search_fields = ("user__username", "user__email")
    list_select_related = ("user",)
