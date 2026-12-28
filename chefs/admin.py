from django.contrib import admin
from .models import ChefProfile

# Register your models here.

@admin.register(ChefProfile)
class ChefProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "service_area", "experience_years", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("user__username", "specialties", "service_area")