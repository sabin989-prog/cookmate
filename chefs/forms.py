from django import forms

from .models import ChefProfile


class ChefApplicationForm(forms.ModelForm):
    class Meta:
        model = ChefProfile
        fields = ["bio", "specialties", "experience_years", "service_area"]
        labels = {
            "bio": "About you",
            "specialties": "Specialties",
            "experience_years": "Years of experience",
            "service_area": "Service area",
        }
        widgets = {"bio": forms.Textarea(attrs={"rows": 5})}

    def clean_bio(self):
        bio = self.cleaned_data["bio"].strip()
        if len(bio) < 30:
            raise forms.ValidationError("Tell us a little more about your cooking: at least 30 characters.")
        return bio

    def clean_specialties(self):
        return self.cleaned_data["specialties"].strip()

    def clean_service_area(self):
        return self.cleaned_data["service_area"].strip()

    def clean_experience_years(self):
        years = self.cleaned_data["experience_years"]
        if years > 60:
            raise forms.ValidationError("Please enter a realistic number of years.")
        return years