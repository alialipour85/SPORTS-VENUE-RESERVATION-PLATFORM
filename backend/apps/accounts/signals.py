from django.contrib.auth.signals import user_logged_out
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import User
from .roles import sync_role_group
from .services import revoke_mobile_token


@receiver(post_save, sender=User)
def sync_saved_user_role(sender, instance, created, raw=False, update_fields=None, **kwargs):
    if not raw and (created or update_fields is None or "role" in update_fields):
        sync_role_group(instance)


@receiver(user_logged_out)
def revoke_token_on_session_logout(sender, user, **kwargs):
    if user is not None and user.is_authenticated:
        revoke_mobile_token(user)
