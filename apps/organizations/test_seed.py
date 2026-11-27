from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.activity_logs.models import ActivityLog
from apps.notifications.models import Notification
from apps.projects.models import Project
from apps.tasks.models import Task

from .models import Membership, Organization

OWNER = "owner@example.com"


@override_settings(DEBUG=True)
class SeedDemoTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email=OWNER, password="Tf-Demo-2026-x9")

    def seed(self, **options):
        call_command("seed_demo", email=OWNER, stdout=StringIO(), **options)

    def test_seed_creates_the_expected_demo_data(self):
        self.seed()
        org = Organization.objects.get(name="TechSolutions")
        tasks = Task.objects.filter(project__organization=org)
        counts = {
            status: tasks.filter(status=status).count()
            for status in ("todo", "in_progress", "in_review", "done")
        }
        self.assertEqual(counts, {"todo": 6, "in_progress": 6, "in_review": 3, "done": 3})
        self.assertEqual(Project.objects.filter(organization=org).count(), 4)
        self.assertEqual(Membership.objects.filter(organization=org).count(), 5)
        overdue = (
            tasks.filter(due_date__lt=timezone.localdate()).exclude(status="done").count()
        )
        self.assertEqual(overdue, 3)
        self.assertTrue(ActivityLog.objects.filter(task__project__organization=org).exists())
        unread = Notification.objects.filter(recipient=self.owner, is_read=False).count()
        self.assertEqual(unread, 3)

    def test_second_run_needs_reset(self):
        self.seed()
        with self.assertRaises(CommandError):
            self.seed()
        self.seed(reset=True)
        self.assertEqual(Project.objects.count(), 4)
        self.assertEqual(Organization.objects.count(), 1)

    @override_settings(DEBUG=False)
    def test_refuses_to_run_when_debug_is_off(self):
        with self.assertRaises(CommandError):
            self.seed()
        self.assertFalse(Organization.objects.exists())

    def test_unknown_owner_email_is_rejected(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo", email="nobody@example.com", stdout=StringIO())
