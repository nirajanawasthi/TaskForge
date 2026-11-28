from django.urls import path

from .org_views import OrganizationTaskListView

app_name = "org_tasks"

urlpatterns = [path("", OrganizationTaskListView.as_view(), name="list")]
