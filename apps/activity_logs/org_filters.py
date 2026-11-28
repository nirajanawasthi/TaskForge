from django_filters import rest_framework as filters

from .models import ActivityLog


class OrganizationActivityFilter(filters.FilterSet):
    action = filters.MultipleChoiceFilter(choices=ActivityLog.Action.choices)
    project = filters.NumberFilter(field_name="task__project_id")

    class Meta:
        model = ActivityLog
        fields = []
