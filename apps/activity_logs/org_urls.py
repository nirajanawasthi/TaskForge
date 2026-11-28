from django.urls import path

from .org_views import OrganizationActivityView

app_name = "org_activity"

urlpatterns = [path("", OrganizationActivityView.as_view(), name="list")]
