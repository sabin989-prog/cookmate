# Accounts: how other apps check the current user

Owner: Member 1. Everything lives in `accounts/permissions.py`.

```python
from accounts.permissions import (
    login_required, staff_required, owner_required, premium_required, chef_required,
    StaffRequiredMixin, OwnerRequiredMixin, PremiumRequiredMixin, ChefRequiredMixin,
    is_owner, is_premium, is_chef, can_upload_video,
)
```

## What happens when access is denied

| Visitor | Result |
|---|---|
| Not logged in | Redirected to the login page (`?next=` brings them back) |
| Logged in but not allowed | 403 Forbidden |
| Logged in but **not premium** (`premium_required`) | Sent to the upgrade page (`payments:upgrade`) with a message, because they can fix it by upgrading |
| Object does not exist | 404 |

## Function-based views

```python
@login_required
def recipe_create(request): ...

@staff_required
def review_list(request): ...

@owner_required(Recipe, owner_field="author", url_kwarg="slug", lookup_field="slug")
def recipe_edit(request, slug): ...      # add allow_staff=True to let staff in too

@premium_required                         # e.g. booking a chef
def chef_book(request, chef_id): ...

@chef_required                            # e.g. the chef's booking dashboard
def chef_dashboard(request): ...
```

## Class-based views

```python
class RecipeUpdateView(OwnerRequiredMixin, UpdateView):
    owner_field = "author"

class ReviewListView(StaffRequiredMixin, ListView): ...

class BookChefView(PremiumRequiredMixin, CreateView): ...
class ChefDashboardView(ChefRequiredMixin, ListView): ...
```

Both gates ask `is_premium(user)` / `is_chef(user)` on **every request**, so when a premium subscription
expires or a chef is suspended, the next request is refused. Staff are **not** let in automatically.

## Checking inside code or templates

```python
is_owner(request.user, recipe, "author")
```
In templates use `user.is_authenticated`, `user.is_staff`, or values you pass from the view (`is_owner`, `is_premium`, `is_chef`).

## Role helpers (stubs until Week 3)

Until then `premium_required` sends everyone to the upgrade page and `chef_required` returns 403 for everyone.

`is_premium(user)`, `is_chef(user)` and `can_upload_video(user)` always return `False` for now.
Always call them. Never write your own premium or chef checks, so the real logic can be switched on in one place.

## Logging out

Logout must be a POST request (Django 5). In the navbar use a form, not a link:

```html
<form method="post" action="{% url 'accounts:logout' %}">
  {% csrf_token %}
  <button type="submit">Log out</button>
</form>
```

## URL names

`accounts:register`, `accounts:login`, `accounts:logout`, `accounts:profile`

## Templates

Account templates extend `base.html` and use the blocks `title` and `content`.
