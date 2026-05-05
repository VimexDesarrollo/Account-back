from rest_framework.permissions import BasePermission


class IsAdminOrSuperadmin(BasePermission):
    """Grants access only to users with role 'admin' or 'superadmin'."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.role in ('admin', 'superadmin')
