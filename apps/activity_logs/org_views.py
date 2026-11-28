from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import generics, permissions

from apps.projects.mixins import OrganizationScopedMixin
from apps.reports.selectors import visible_tasks

from .models import ActivityLog
from .org_filters import OrganizationActivityFilter
from .serializers import OrganizationActivitySerializer


class OrganizationActivityView(OrganizationScopedMixin, generics.ListAPIView):
    """Activity on every task the caller may see, newest first."""

    serializer_class = OrganizationActivitySerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_class = OrganizationActivityFilter

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ActivityLog.objects.none()
        tasks = visible_tasks(
            user=self.request.user, membership=self.requesting_membership
        )
        return ActivityLog.objects.filter(task__in=tasks.values("pk")).select_related(
            "actor", "task__project"
        )
