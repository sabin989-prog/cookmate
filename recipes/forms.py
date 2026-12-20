from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.forms import BaseInlineFormSet, inlineformset_factory

from .models import Recipe, RecipeIngredient, RecipeStep

MAX_IMAGE_SIZE = 2 * 1024 * 1024  # 2 MB
ALLOWED_IMAGE_FORMATS = {"JPEG": "JPG", "PNG": "PNG", "WEBP": "WebP"}


class RecipeForm(forms.ModelForm):
    """author and status are deliberately NOT fields: the view sets them."""

    class Meta:
        model = Recipe
        fields = ["title", "description", "cooking_time", "location", "season", "image"]
        labels = {"cooking_time": "Cooking time (minutes)"}
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def clean_cooking_time(self):
        cooking_time = self.cleaned_data["cooking_time"]
        if cooking_time <= 0:
            raise forms.ValidationError("Cooking time must be greater than 0 minutes.")
        return cooking_time

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if not image or not isinstance(image, UploadedFile):
            return image  # no image, or the existing image was left unchanged on edit

        if image.size > MAX_IMAGE_SIZE:
            raise forms.ValidationError("Image is too large. The maximum size is 2 MB.")

        # ImageField already ran Pillow on the file, so this is the real format,
        # not just the file extension the user typed.
        pil_image = getattr(image, "image", None)
        if pil_image is not None and pil_image.format not in ALLOWED_IMAGE_FORMATS:
            raise forms.ValidationError("Unsupported image type. Use JPG, PNG or WebP.")
        return image


class RequireOneRowFormSet(BaseInlineFormSet):
    """Inline formset that needs at least one filled-in, non-removed row."""

    empty_message = "Add at least one item."

    def clean(self):
        super().clean()
        if any(self.errors):
            return  # show the row errors first
        filled = [
            form
            for form in self.forms
            if form.cleaned_data and not form.cleaned_data.get("DELETE")
        ]
        if not filled:
            raise forms.ValidationError(self.empty_message)


class IngredientBaseFormSet(RequireOneRowFormSet):
    empty_message = "Add at least one ingredient."


class StepBaseFormSet(RequireOneRowFormSet):
    empty_message = "Add at least one step."


IngredientFormSet = inlineformset_factory(
    Recipe,
    RecipeIngredient,
    formset=IngredientBaseFormSet,
    fields=["name", "quantity"],
    extra=3,
    can_delete=True,
)

# step_number is not a form field: the view numbers steps 1, 2, 3 in row order.
StepFormSet = inlineformset_factory(
    Recipe,
    RecipeStep,
    formset=StepBaseFormSet,
    fields=["instruction"],
    extra=3,
    can_delete=True,
    labels={"instruction": "Instruction"},
    widgets={"instruction": forms.Textarea(attrs={"rows": 2})},
)
