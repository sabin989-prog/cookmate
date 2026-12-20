from accounts.permissions import is_premium, is_chef


def user_roles(request):
    user = request.user
    if not user.is_authenticated:
        return {"is_premium": False, "is_chef": False}
    return {"is_premium": is_premium(user), "is_chef": is_chef(user)}