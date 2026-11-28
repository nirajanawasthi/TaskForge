from django_filters import rest_framework as filters

from .filters import TaskFilter


class OrganizationTaskFilter(TaskFilter):
    project = filters.NumberFilter(field_name="project_id")
    due_on = filters.DateFilter(field_name="due_date")

    class Meta(TaskFilter.Meta):
        pass
