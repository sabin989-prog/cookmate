from django import forms
from django.contrib import admin, messages
from django.contrib.admin import helpers
from django.template.response import TemplateResponse

from .models import ChefProfile


class RejectionForm(forms.Form):
    """Intermediate form that asks for the reason before rejecting."""
    _selected_action = forms.CharField(widget=forms.MultipleHiddenInput)
    reason = forms.CharField(
        label="Reason for rejection",
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text="The applicant sees this and can apply again.",
    )

    def clean_reason(self):
        reason = self.cleaned_data["reason"].strip()
        if not reason:
            raise forms.ValidationError("Please give a reason.")
        return reason


class ChefProfileAdminForm(forms.ModelForm):
    """Keeps status and rejection reason consistent when editing one profile."""
    class Meta:
        model = ChefProfile
        fields = "__all__"

    def clean(self):
        data = super().clean()
        status = data.get("status")
        reason = (data.get("rejection_reason") or "").strip()
        if status == ChefProfile.Status.REJECTED and not reason:
            self.add_error("rejection_reason", "Give a reason when rejecting an application.")
        if status == ChefProfile.Status.APPROVED:
            data["rejection_reason"] = ""
        return data


@admin.register(ChefProfile)
class ChefProfileAdmin(admin.ModelAdmin):
    form = ChefProfileAdminForm
    list_display = ("user", "service_area", "experience_years", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("user__username", "specialties", "service_area")
    list_select_related = ("user",)
    readonly_fields = ("created_at",)
    actions = ["approve_applications", "reject_applications"]

    @admin.action(description="Approve selected applications", permissions=["change"])
    def approve_applications(self, request, queryset):
        count = queryset.update(status=ChefProfile.Status.APPROVED, rejection_reason="")
        self.message_user(request, f"{count} application(s) approved.", messages.SUCCESS)

    @admin.action(description="Reject selected applications", permissions=["change"])
    def reject_applications(self, request, queryset):
        if "apply" in request.POST:
            form = RejectionForm(request.POST)
            if form.is_valid():
                count = queryset.update(
                    status=ChefProfile.Status.REJECTED,
                    rejection_reason=form.cleaned_data["reason"],
                )
                self.message_user(request, f"{count} application(s) rejected.", messages.SUCCESS)
                return None
        else:
            form = RejectionForm(initial={
                "_selected_action": request.POST.getlist(helpers.ACTION_CHECKBOX_NAME),
            })

        context = {
            **self.admin_site.each_context(request),
            "title": "Reject chef applications",
            "queryset": queryset,
            "form": form,
            "opts": self.model._meta,
        }
        return TemplateResponse(request, "admin/chefs/reject_applications.html", context)