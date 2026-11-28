from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.organizations.models import Membership
from apps.organizations.services import create_organization
from apps.projects.models import Project, ProjectMember

from .models import Task

PASSWORD = "Tf-Demo-2026-x9"
S = Task.Status
P = Task.Priority


def make_user(email):
    return User.objects.create_user(email=email, password=PASSWORD)


def make_project(org, name, is_private, creator, members):
    project = Project.objects.create(
        organization=org, name=name, is_private=is_private, created_by=creator
    )
    for user in members:
        ProjectMember.objects.create(project=project, user=user)
    return project


class OrganizationTaskListTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.today = timezone.localdate()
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
        org_b = create_organization(user=self.outsider, name="Other Org")
        project_b = make_project(org_b, "Foreign", False, self.outsider, [self.outsider])

        def day(n):
            return self.today + timedelta(days=n)

        self.a1 = self.task(self.alpha, "Write docs", S.TODO, P.MEDIUM, self.member, day(1))
        self.a3 = self.task(self.alpha, "Ship release", S.DONE, P.LOW, self.member, day(-3))
        self.a2 = self.task(self.alpha, "Fix login bug", S.IN_PROGRESS, P.HIGH, self.lead, day(0))
        self.s1 = self.task(self.secret, "Secret plan", S.TODO, P.URGENT, self.lead, day(0))
        self.b1 = self.task(
            project_b, "Foreign task", S.TODO, P.HIGH, self.outsider, day(0),
            creator=self.outsider,
        )
        self.url = reverse("org_tasks:list", args=[self.org.pk])

    def task(self, project, title, task_status, priority, assignee, due, creator=None):
        return Task.objects.create(
            project=project,
            title=title,
            status=task_status,
            priority=priority,
            assignee=assignee,
            due_date=due,
            created_by=creator or self.admin,
        )

    def ids(self, user, **params):
        self.client.force_authenticate(user)
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [item["id"] for item in response.data["results"]]

    def pks(self, *tasks):
        return [task.pk for task in tasks]

    def test_requires_authentication(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_non_organization_member_gets_404(self):
        self.client.force_authenticate(self.outsider)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_admin_sees_tasks_from_all_visible_projects_with_project_names(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.url)
        results = response.data["results"]
        self.assertEqual(
            {item["id"] for item in results},
            set(self.pks(self.a1, self.a2, self.a3, self.s1)),
        )
        names = {item["id"]: item["project"] for item in results}
        self.assertEqual(names[self.s1.pk], "Secret")
        self.assertEqual(names[self.a1.pk], "Alpha")
        self.assertEqual(results[0]["project_id"], Task.objects.get(pk=results[0]["id"]).project_id)

    def test_member_does_not_see_hidden_project_tasks(self):
        found = self.ids(self.member)
        self.assertEqual(set(found), set(self.pks(self.a1, self.a2, self.a3)))

    def test_other_organization_tasks_are_excluded(self):
        self.assertNotIn(self.b1.pk, self.ids(self.admin))

    def test_due_on_finds_todays_deadlines(self):
        today = self.today.isoformat()
        self.assertEqual(
            set(self.ids(self.admin, due_on=today)), set(self.pks(self.a2, self.s1))
        )
        self.assertEqual(self.ids(self.member, due_on=today), self.pks(self.a2))

    def test_assigned_to_me_and_status_filters(self):
        mine = self.ids(self.member, assigned_to_me="true")
        todo = self.ids(self.admin, status="todo")
        self.assertEqual(set(mine), set(self.pks(self.a1, self.a3)))
        self.assertEqual(set(todo), set(self.pks(self.a1, self.s1)))

    def test_search_matches_title(self):
        self.assertEqual(self.ids(self.admin, search="docs"), self.pks(self.a1))

    def test_filter_by_project_does_not_reveal_hidden_projects(self):
        self.assertEqual(
            set(self.ids(self.admin, project=self.alpha.pk)),
            set(self.pks(self.a1, self.a2, self.a3)),
        )
        hidden = self.ids(self.member, project=self.secret.pk)
        missing = self.ids(self.member, project=999999)
        self.assertEqual(hidden, [])
        self.assertEqual(hidden, missing)

    def test_ordering_by_due_date_breaks_ties_by_id(self):
        found = self.ids(self.admin, ordering="due_date")
        self.assertEqual(found, self.pks(self.a3, self.s1, self.a2, self.a1))

    def test_response_is_paginated(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.url)
        self.assertEqual(
            set(response.data), {"count", "next", "previous", "results"}
        )
        self.assertEqual(response.data["count"], 4)

    def test_post_is_not_allowed(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(self.url, {"title": "X"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
