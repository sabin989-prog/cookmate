from django import forms
from django.contrib import admin, messages
from django.template.response import TemplateResponse
from django.utils import timezone

from .choices import STATUS_APPROVED, STATUS_REJECTED
from .models import Recipe, RecipeIngredient, RecipeStep


class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 1


class RecipeStepInline(admin.TabularInline):
    model = RecipeStep
    extra = 1


class RejectRecipesForm(forms.Form):
    """Second screen of the reject action. The reason is optional (decision log)."""

    reason = forms.CharField(
        label="Reason shown to the author (optional)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 4, "cols": 60}),
    )


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "location", "season", "status", "view_count", "created_at")
    list_filter = ("status", "location", "season")
    list_select_related = ("author",)
    search_fields = ("title", "description", "ingredients__name")
    readonly_fields = ("slug", "view_count", "created_at", "updated_at")
    inlines = [RecipeIngredientInline, RecipeStepInline]
    actions = ["approve_recipes", "reject_recipes"]

    # --- Moderation actions (Member 2, Week 2 Day 3) -------------------------
    # Both need the "change recipe" permission, so staff with view-only access cannot use them.

    @admin.action(description="Approve selected recipes", permissions=["change"])
    def approve_recipes(self, request, queryset):
        total = queryset.count()
        approved = queryset.exclude(status=STATUS_APPROVED).update(
            status=STATUS_APPROVED, rejection_reason="", updated_at=timezone.now()
        )
        message = f"{approved} recipe(s) approved."
        if total != approved:
            message += f" {total - approved} already approved."
        self.message_user(request, message, messages.SUCCESS)

    @admin.action(description="Reject selected recipes (with a reason)", permissions=["change"])
    def reject_recipes(self, request, queryset):
        # Step 1 shows a page asking for the reason; step 2 ("apply") saves it.
        if "apply" in request.POST:
            form = RejectRecipesForm(request.POST)
            if form.is_valid():
                rejected = queryset.update(
                    status=STATUS_REJECTED,
                    rejection_reason=form.cleaned_data["reason"].strip(),
                    updated_at=timezone.now(),
                )
                self.message_user(request, f"{rejected} recipe(s) rejected.", messages.SUCCESS)
                return None  # back to the list
        else:
            form = RejectRecipesForm()

        context = {
            **self.admin_site.each_context(request),
            "title": "Reject recipes",
            "opts": self.model._meta,
            "recipes": queryset.select_related("author"),
            "selected": list(queryset.values_list("pk", flat=True)),
            "form": form,
        }
        return TemplateResponse(request, "recipes/admin/reject_recipes.html", context)

    def save_model(self, request, obj, form, change):
        # An approved recipe should never keep an old rejection reason.
        if obj.status == STATUS_APPROVED:
            obj.rejection_reason = ""
        super().save_model(request, obj, form, change)


admin.site.register(RecipeIngredient)
admin.site.register(RecipeStep)
