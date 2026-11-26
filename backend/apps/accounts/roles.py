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
