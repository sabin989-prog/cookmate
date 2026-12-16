from django.contrib import admin

from .models import Recipe, RecipeIngredient, RecipeStep


class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 1


class RecipeStepInline(admin.TabularInline):
    model = RecipeStep
    extra = 1


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "location", "season", "status", "view_count", "created_at")
    list_filter = ("status", "location", "season")
    search_fields = ("title", "description", "ingredients__name")
    readonly_fields = ("slug", "view_count", "created_at", "updated_at")
    inlines = [RecipeIngredientInline, RecipeStepInline]


admin.site.register(RecipeIngredient)
admin.site.register(RecipeStep)
