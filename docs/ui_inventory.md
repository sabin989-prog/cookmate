# CookMate UI Inventory (Day 1, Member 3)

## Pages
| # | Page | App | Template | URL name | Week 1 scope |
|---|------|-----|----------|----------|--------------|
| 1 | Homepage | discovery | discovery/home.html | discovery:home | Prototype with real fields |
| 2 | Recipe list | recipes | recipes/recipe_list.html | recipes:list | Working (approved only, 12 per page) |
| 3 | Recipe detail | recipes | recipes/recipe_detail.html | recipes:detail (slug) | Working |
| 4 | Recipe create | recipes | recipes/recipe_form.html | recipes:create | Working with image upload |
| 5 | Register | accounts | accounts/register.html | accounts:register | Working |
| 6 | Login | accounts | accounts/login.html | accounts:login | Working |
| 7 | Logout | accounts | no page (POST action) | accounts:logout | Working |
| 8 | Profile | accounts | accounts/profile.html | accounts:profile | Low priority |
| 9 | Search results | discovery | discovery/search.html | discovery:search | Layout only |
| 10 | Saved recipes | discovery | discovery/saved.html | discovery:saved | Layout only |
| 11 | My uploads | discovery | discovery/uploads.html | discovery:uploads | Layout only |
| 12 | Premium upgrade | payments | payments/upgrade.html | payments:upgrade | Layout only |
| 13 | Chef list | chefs | chefs/chef_list.html | chefs:list | Layout only |
| 14 | 404 / 403 | project root | 404.html, 403.html | none | Simple |

Not in Week 1: forgot password, chef application, chef booking, video upload, moderation screens, payment flow.

## Reusable components
| Component | Used in | Notes |
|-----------|---------|-------|
| base.html | Every page | Blocks: title, content, extra_css, extra_js |
| Navbar | base | Links change with login state |
| Footer | base | Links and copyright |
| Messages | base | Django messages (success, error, info) |
| Recipe card | Home, list, search, saved, uploads | title, image, cooking_time, location, season, author; placeholder if no image; links to recipes:detail |
| Recipe grid | Same pages as card | 1 column phone, 2 tablet, 3-4 desktop |
| Pagination | List, search | 12 per page |
| Search bar | Navbar, home, search | Title, description, ingredient |
| Status badge | Uploads, detail | Pending, approved, rejected |
| Role badge | Chef list, profile | Premium, chef |
| Form field wrapper | All forms | Label, input, help text, error |
| Image upload field | Recipe create | JPG, PNG, WebP, max 2 MB |
| Ingredient/step formset layout | Recipe create | Must also work as one textarea per list (Day 5 fallback) |
| Ingredient and step lists | Recipe detail | From RecipeIngredient and RecipeStep |
| Buttons | Everywhere | Primary, secondary, danger, disabled |
| Empty state | List, search, saved, uploads | e.g. "No recipes found" |
| Chef card | Chef list | Name, bio |
| Premium plan card | Upgrade | 30-day plan, price, benefits |

## Decisions to share with the team
- Block names: title, content, extra_css, extra_js
- Context keys: recipes (list), recipe (detail), page_obj (pagination), query (search)
- One static/css/main.css, no inline styles