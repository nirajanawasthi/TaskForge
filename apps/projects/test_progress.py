from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.organizations.models import Membership
from apps.organizations.services import create_organization
from apps.tasks.models import Task

from .models import Project, ProjectMember

PASSWORD = "Tf-Demo-2026-x9"


class ProjectProgressTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(email="admin@example.com", password=PASSWORD)
        self.org = create_organization(user=self.admin, name="Acme")
        self.manager = User.objects.create_user(email="manager@example.com", password=PASSWORD)
        Membership.objects.create(
            user=self.manager, organization=self.org, role=Membership.Role.MANAGER
        )
        self.list_url = reverse("projects:project-list", args=[self.org.pk])
        self.alpha = self.make_project("Alpha", ["todo", "in_progress", "done"])
        self.beta = self.make_project("Beta", ["done"])
        self.gamma = self.make_project("Gamma", [])

    def make_project(self, name, task_statuses):
        project = Project.objects.create(
            organization=self.org, name=name, created_by=self.admin
        )
        ProjectMember.objects.create(project=project, user=self.admin)
        for index, task_status in enumerate(task_statuses):
            Task.objects.create(
                project=project,
                title=f"{name} task {index}",
                status=task_status,
                created_by=self.admin,
            )
        return project

    def detail_url(self, project):
        return reverse("projects:project-detail", args=[self.org.pk, project.pk])

    def test_list_includes_task_counts_for_each_project(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.list_url)
        counts = {
            item["name"]: (item["task_count"], item["done_count"])
            for item in response.data["results"]
        }
        self.assertEqual(counts, {"Alpha": (3, 1), "Beta": (1, 1), "Gamma": (0, 0)})

    def test_retrieve_includes_task_counts(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.detail_url(self.alpha))
        self.assertEqual(response.data["task_count"], 3)
        self.assertEqual(response.data["done_count"], 1)

    def test_created_project_has_zero_counts_and_default_status(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(self.list_url, {"name": "Delta"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["task_count"], 0)
        self.assertEqual(response.data["done_count"], 0)
        self.assertEqual(response.data["status"], "planning")

    def test_manager_can_set_status_and_due_date(self):
        self.client.force_authenticate(self.manager)
        due = (timezone.localdate() + timedelta(days=10)).isoformat()
        response = self.client.patch(
            self.detail_url(self.beta), {"status": "review", "due_date": due}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.beta.refresh_from_db()
        self.assertEqual(self.beta.status, "review")
        self.assertEqual(self.beta.due_date.isoformat(), due)

    def test_invalid_status_is_rejected(self):
        self.client.force_authenticate(self.manager)
        response = self.client.patch(
            self.detail_url(self.beta), {"status": "finished"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data)

    def test_filter_by_status(self):
        Project.objects.filter(pk=self.beta.pk).update(status="review")
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.list_url, {"status": "review"})
        self.assertEqual([p["name"] for p in response.data["results"]], ["Beta"])

    def test_counts_cannot_be_set_through_the_api(self):
        self.client.force_authenticate(self.manager)
        response = self.client.patch(
            self.detail_url(self.gamma),
            {"task_count": 99, "done_count": 99},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["task_count"], 0)
        self.assertEqual(response.data["done_count"], 0)

    def test_list_is_ordered_by_name_even_when_counts_are_annotated(self):
        self.make_project("Zulu", ["done"])
        self.make_project("Aardvark", [])
        self.client.force_authenticate(self.admin)
        names = [p["name"] for p in self.client.get(self.list_url).data["results"]]
        self.assertEqual(names, sorted(names))
