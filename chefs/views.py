from django.shortcuts import render

# Create your views here.

def chef_list(request):
    return render(request, "chefs/chef_list.html", {"chefs": []})