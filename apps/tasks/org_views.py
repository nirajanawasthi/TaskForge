from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import generics, permissions
from rest_framework.filters import SearchFilter

from apps.projects.mixins import OrganizationScopedMixin
from apps.reports.selectors import visible_tasks

from .models import Task
from .org_filters import OrganizationTaskFilter
from .serializers import OrganizationTaskSerializer
from .views import PRIORITY_RANK


class OrganizationTaskListView(OrganizationScopedMixin, generics.ListAPIView):
    """Every task in the organization that the caller may see, across projects."""

    serializer_class = OrganizationTaskSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter]
    filterset_class = OrganizationTaskFilter
    search_fields = ["title", "description"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Task.objects.none()
        return (
            visible_tasks(user=self.request.user, membership=self.requesting_membership)
            .select_related("assignee", "created_by", "project")
            .annotate(priority_rank=PRIORITY_RANK)
        )
