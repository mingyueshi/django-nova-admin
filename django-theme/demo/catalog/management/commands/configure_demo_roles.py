"""Create bounded demo roles without changing an existing user's authorization."""
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from catalog.demo_roles import ROLE_LABELS, ROLE_PERMISSIONS


class Command(BaseCommand):
    help = "Create three local demo roles with unusable passwords; refuse existing-account or permission conflicts."

    def add_arguments(self, parser):
        parser.add_argument("--prefix", default="nova-demo", help="New account/group namespace (default: nova-demo).")

    def handle(self, *args, **options):
        if not settings.DEBUG or connection.vendor != "sqlite":
            raise CommandError("configure_demo_roles is restricted to the local DEBUG=True SQLite demo.")
        prefix = options["prefix"]
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", prefix):
            raise CommandError("--prefix must contain 1–40 lowercase ASCII letters, digits or hyphens, starting with a letter.")
        user_model = get_user_model()
        permissions = {
            f"{app}.{code}": pk for pk, app, code in Permission.objects.filter(
                content_type__app_label__in=("catalog", "operations")
            ).values_list("pk", "content_type__app_label", "codename")
        }
        missing = set().union(*ROLE_PERMISSIONS.values()) - permissions.keys()
        if missing:
            raise CommandError("Run migrate before configuring roles; missing permissions: " + ", ".join(sorted(missing)))

        results = []
        with transaction.atomic():
            for role, required in ROLE_PERMISSIONS.items():
                username = f"{prefix}-{role}"
                group_name = f"{prefix} / {role}"
                expected = {permissions[name] for name in required}
                group, group_created = Group.objects.get_or_create(name=group_name)
                if group_created:
                    group.permissions.set(expected)
                elif set(group.permissions.values_list("pk", flat=True)) != expected:
                    raise CommandError(f"Role group {group_name!r} already has different permissions; nothing was changed. Use a new --prefix.")

                user = user_model.objects.filter(**{user_model.USERNAME_FIELD: username}).first()
                if user is None:
                    user = user_model(**{user_model.USERNAME_FIELD: username}, is_staff=True, is_active=True, is_superuser=False)
                    user.set_unusable_password()
                    user.save()
                    user.groups.add(group)
                    state = "created; password disabled"
                else:
                    if (not user.is_staff or not user.is_active or user.is_superuser
                            or user.user_permissions.exists()
                            or set(user.groups.values_list("pk", flat=True)) != {group.pk}):
                        raise CommandError(f"Account {username!r} already exists with different access; nothing was changed. Use a new --prefix.")
                    # No save, permission assignment, or password reset for existing users.
                    state = "unchanged"
                results.append(f"{ROLE_LABELS[role]}: {username} [{state}]")
        for result in results:
            self.stdout.write(result)
        self.stdout.write("No password was generated or reset. Use changepassword separately for each new account.")
        self.stdout.write("Shared chain: /admin/catalog/product/ → /admin/operations/topup/ → /admin/operations/saleorder/ → /admin/operations/businessreport/")
