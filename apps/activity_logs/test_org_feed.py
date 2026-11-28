from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.comments.services import add_comment
from apps.organizations.models import Membership
from apps.organizations.services import create_organization
from apps.projects.models import Project, ProjectMember
from apps.tasks.services import create_task

PASSWORD = "Tf-Demo-2026-x9"


def make_user(email):
    return User.objects.create_user(email=email, password=PASSWORD)


def make_project(org, name, is_private, creator, members):
    project = Project.objects.create(
        organization=org, name=name, is_private=is_private, created_by=creator
    )
    for user in members:
        ProjectMember.objects.create(project=project, user=user)
    return project


class OrganizationActivityFeedTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = make_user("admin@example.com")
        self.org = create_organization(user=self.admin, name="Acme")
        self.lead = make_user("lead@example.com")
        self.member = make_user("member@example.com")
        self.outsider = make_user("outsider@example.com")
        Membership.objects.create(
            user=self.lead, organization=self.org, role=Membership.Role.TEAM_LEAD
        )
        Membership.objects.create(
            user=self.member, organization=self.org, role=Membership.Role.MEMBER
        )
        self.alpha = make_project(
            self.org, "Alpha", False, self.admin, [self.admin, self.lead, self.member]
        )
        self.secret = make_project(
            self.org, "Secret", True, self.admin, [self.admin, self.lead]
        )
        self.public_task = create_task(project=self.alpha, user=self.admin, title="Public task")
        self.secret_task = create_task(
            project=self.secret, user=self.admin, title="Secret task",
            assignee_email=self.lead.email,
        )
        add_comment(task=self.public_task, author=self.member, body="Looks good")

        org_b = create_organization(user=self.outsider, name="Other Org")
        project_b = make_project(org_b, "Foreign", False, self.outsider, [self.outsider])
        create_task(project=project_b, user=self.outsider, title="Foreign task")
        self.url = reverse("org_activity:list", args=[self.org.pk])

    def feed(self, user, **params):
        self.client.force_authenticate(user)
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response.data["results"]

    def test_requires_authentication(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_non_organization_member_gets_404(self):
        self.client.force_authenticate(self.outsider)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_admin_sees_visible_activity_newest_first(self):
        items = self.feed(self.admin)
        self.assertEqual(
            [item["action"] for item in items],
            ["comment_added", "task_created", "task_created"],
        )
        self.assertEqual(
            [item["task_title"] for item in items],
            ["Public task", "Secret task", "Public task"],
        )

    def test_member_does_not_see_hidden_project_activity(self):
        items = self.feed(self.member)
        self.assertEqual(
            [item["action"] for item in items], ["comment_added", "task_created"]
        )
        self.assertEqual({item["task_title"] for item in items}, {"Public task"})

    def test_items_carry_task_project_and_actor_details(self):
        item = self.feed(self.admin)[0]
        self.assertEqual(item["task_id"], self.public_task.pk)
        self.assertEqual(item["project_id"], self.alpha.pk)
        self.assertEqual(item["project"], "Alpha")
        self.assertEqual(item["actor"], "member@example.com")

    def test_other_organization_activity_is_excluded(self):
        titles = {item["task_title"] for item in self.feed(self.admin)}
        self.assertNotIn("Foreign task", titles)
        self.assertEqual(len(self.feed(self.admin)), 3)

    def test_filter_by_action(self):
        items = self.feed(self.admin, action="task_created")
        self.assertEqual(len(items), 2)
        self.assertEqual({item["action"] for item in items}, {"task_created"})

    def test_feed_is_read_only(self):
        self.client.force_authenticate(self.admin)
        for method in ("post", "put", "patch", "delete"):
            response = getattr(self.client, method)(self.url, {}, format="json")
            self.assertEqual(
                response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED, method
            )
