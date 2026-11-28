from rest_framework import serializers

from .models import ActivityLog


class ActivitySerializer(serializers.ModelSerializer):
    actor = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)

    class Meta:
        model = ActivityLog
        fields = ("id", "actor", "action", "details", "created_at")
        read_only_fields = fields


class OrganizationActivitySerializer(ActivitySerializer):
    task_id = serializers.IntegerField(read_only=True)
    task_title = serializers.CharField(source="task.title", read_only=True)
    project_id = serializers.IntegerField(source="task.project_id", read_only=True)
    project = serializers.CharField(source="task.project.name", read_only=True)

    class Meta(ActivitySerializer.Meta):
        fields = ActivitySerializer.Meta.fields + (
            "task_id",
            "task_title",
            "project_id",
            "project",
        )


class OrganizationActivitySerializer(ActivitySerializer):
    task_id = serializers.IntegerField(read_only=True)
    task_title = serializers.CharField(source="task.title", read_only=True)
    project_id = serializers.IntegerField(source="task.project_id", read_only=True)
    project = serializers.CharField(source="task.project.name", read_only=True)

    class Meta(ActivitySerializer.Meta):
        fields = ActivitySerializer.Meta.fields + (
            "task_id",
            "task_title",
            "project_id",
            "project",
        )
