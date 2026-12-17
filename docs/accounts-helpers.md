# Accounts: how other apps check the current user

Owner: Member 1. Everything lives in `accounts/permissions.py`.

```python
from accounts.permissions import (
    login_required, staff_required, owner_required,
    StaffRequiredMixin, OwnerRequiredMixin,
    is_owner, is_premium, is_chef, can_upload_video,
)
```

## What happens when access is denied

| Visitor | Result |
|---|---|
| Not logged in | Redirected to the login page (`?next=` brings them back) |
| Logged in but not allowed | 403 Forbidden |
| Object does not exist | 404 |

## Function-based views

```python
@login_required
def recipe_create(request): ...

@staff_required
def review_list(request): ...

@owner_required(Recipe, owner_field="author", url_kwarg="slug", lookup_field="slug")
def recipe_edit(request, slug): ...      # add allow_staff=True to let staff in too
```

## Class-based views

```python
class RecipeUpdateView(OwnerRequiredMixin, UpdateView):
    owner_field = "author"

class ReviewListView(StaffRequiredMixin, ListView): ...
```

## Checking inside code or templates

```python
is_owner(request.user, recipe, "author")
```
In templates use `user.is_authenticated`, `user.is_staff`, or values you pass from the view (`is_owner`, `is_premium`, `is_chef`).

## Role helpers (stubs until Week 3)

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
