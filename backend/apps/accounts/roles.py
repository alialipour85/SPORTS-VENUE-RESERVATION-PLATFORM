from django.contrib.auth.models import Group

from .models import User

ROLE_GROUPS = {
    User.Role.CUSTOMER: "Customers",
    User.Role.MANAGER: "Complex Managers",
}


def sync_role_group(user):
    groups = {group.name: group for group in Group.objects.filter(name__in=ROLE_GROUPS.values())}
    expected = groups.get(ROLE_GROUPS.get(user.role))
    obsolete = user.groups.filter(name__in=groups).exclude(pk=expected.pk if expected else None)
    if obsolete:
        user.groups.remove(*obsolete)
    if expected:
        user.groups.add(expected)


ROLE_SESSION_KEY = "active_website_role"


def owns_complex(user):
    if not hasattr(user, "_owns_complex"):
        user._owns_complex = user.complexes.exists()
    return user._owns_complex


def switchable_roles(user):
    if not user.is_authenticated or not user.is_active:
        return ()
    role = User.Role
    if user.role == role.ADMINISTRATOR:
        return (role.ADMINISTRATOR, role.MANAGER, role.CUSTOMER) if user.is_staff and user.is_superuser else ()
    if (user.role == role.MANAGER and user.has_perm("accounts.access_manager_dashboard")) or owns_complex(user):
        return (role.MANAGER, role.CUSTOMER)
    return ()


def session_role_middleware(get_response):
    def middleware(request):
        selected = request.session.get(ROLE_SESSION_KEY)
        if selected:
            if selected in switchable_roles(request.user):
                request.user.website_role = selected
            else:
                request.session.pop(ROLE_SESSION_KEY, None)
        return get_response(request)

    return middleware
