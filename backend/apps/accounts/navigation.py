from .models import User
from .permissions import is_complex_manager, is_customer, is_platform_administrator
from .roles import switchable_roles


ROLE_ICONS = {
    User.Role.ADMINISTRATOR: "shield",
    User.Role.MANAGER: "venue",
    User.Role.CUSTOMER: "account",
}


def account_navigation(request):
    user = request.user
    selected = getattr(user, "website_role", getattr(user, "role", None))
    choices = switchable_roles(user)
    return {
        "account_navigation": {
            "customer": is_customer(user),
            "manager": is_complex_manager(user),
            "administrator": is_platform_administrator(user),
            "active_label": User.Role(selected).label if selected in User.Role.values else "",
            "active_icon": ROLE_ICONS.get(selected, "account"),
            "choices": [(role.value, role.label, role == selected, ROLE_ICONS[role]) for role in choices],
        },
    }
