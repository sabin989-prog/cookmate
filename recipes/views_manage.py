"""Edit and delete views for recipes (Member 2, Week 2 Day 1).

Kept in its own file so it can be replaced without touching views.py.
Only the recipe's author can edit or delete it (Member 1's owner_required):
anonymous -> login page, logged-in non-owner -> 403, unknown slug -> 404.
"""
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from accounts import permissions
from accounts.permissions import owner_required

from .choices import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from .forms import IngredientFormSet, RecipeForm, StepFormSet
from .models import Recipe

OWNER_ONLY = owner_required(Recipe, owner_field="author", url_kwarg="slug", lookup_field="slug")


def _save_steps(step_formset, recipe):
    """Delete removed steps, then number the remaining ones 1, 2, 3 in row order."""
    for form in step_formset.deleted_forms:
        if form.instance.pk:
            form.instance.delete()

    kept = [f for f in step_formset.forms if f.cleaned_data and not f.cleaned_data.get("DELETE")]
    for number, form in enumerate(kept, start=1):
        step = form.save(commit=False)
        step.recipe = recipe
        step.step_number = number
        step.save()


@OWNER_ONLY
def recipe_edit(request, slug):
    """Edit a recipe with its ingredients and steps.

    Any edit sends the recipe back to pending review (approved recipes are hidden
    until approved again; rejected recipes are resubmitted and lose their reason).
    The slug never changes, so existing links keep working.
    """
    recipe = get_object_or_404(Recipe, slug=slug)
    previous_status = recipe.status
    old_image_name = recipe.image.name
    old_video_name = recipe.video.name

    if request.method == "POST":
        form = RecipeForm(request.POST, request.FILES, instance=recipe, user=request.user)
        ingredient_formset = IngredientFormSet(request.POST, instance=recipe, prefix="ingredients")
        step_formset = StepFormSet(request.POST, instance=recipe, prefix="steps")

        valid = all([form.is_valid(), ingredient_formset.is_valid(), step_formset.is_valid()])
        if valid:
            with transaction.atomic():
                recipe = form.save(commit=False)
                recipe.status = STATUS_PENDING
                recipe.rejection_reason = ""
                if not permissions.can_upload_video(request.user):
                    recipe.video = old_video_name  # safeguard: keep the existing video, accept no new one
                recipe.save()
                ingredient_formset.save()
                _save_steps(step_formset, recipe)

            # Remove the old image file if it was replaced or cleared.
            if old_image_name and old_image_name != recipe.image.name:
                recipe.image.storage.delete(old_image_name)
            # Same for the video: remove the old file if it was replaced or cleared.
            if old_video_name and old_video_name != recipe.video.name:
                recipe.video.storage.delete(old_video_name)

            if previous_status == STATUS_APPROVED:
                messages.success(request, "Changes saved. The recipe is hidden until an admin approves it again.")
            elif previous_status == STATUS_REJECTED:
                messages.success(request, "Recipe resubmitted for review.")
            else:
                messages.success(request, "Changes saved.")
            return redirect("recipes:detail", slug=recipe.slug)
    else:
        form = RecipeForm(instance=recipe, user=request.user)
        ingredient_formset = IngredientFormSet(instance=recipe, prefix="ingredients")
        step_formset = StepFormSet(instance=recipe, prefix="steps")

    context = {
        "form": form,
        "ingredient_formset": ingredient_formset,
        "step_formset": step_formset,
        "recipe": recipe,
        "page_title": "Edit recipe",
        "intro": "Saving your changes sends the recipe back for admin review.",
        "submit_label": "Save changes",
        "cancel_url": reverse("recipes:detail", args=[recipe.slug]),
        "can_upload_video": form.can_video,
    }
    return render(request, "recipes/recipe_form.html", context)


@OWNER_ONLY
def recipe_delete(request, slug):
    """Ask for confirmation (GET), then delete the recipe and its image (POST)."""
    recipe = get_object_or_404(Recipe, slug=slug)

    if request.method == "POST":
        title = recipe.title
        image, video = recipe.image, recipe.video
        recipe.delete()  # ingredients and steps are removed with it (CASCADE)
        if image:
            image.delete(save=False)
        if video:
            video.delete(save=False)
        messages.success(request, f'"{title}" was deleted.')
        return redirect("recipes:list")

    return render(request, "recipes/recipe_confirm_delete.html", {"recipe": recipe})
