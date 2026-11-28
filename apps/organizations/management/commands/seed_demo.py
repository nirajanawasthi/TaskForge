from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.activity_logs.models import ActivityLog
from apps.comments.models import Comment
from apps.comments.services import add_comment
from apps.notifications.models import Notification
from apps.organizations.models import Membership, Organization
from apps.organizations.services import add_member, create_organization
from apps.projects.services import add_project_member, create_project
from apps.tasks.models import Task
from apps.tasks.services import create_task
from apps.workflows.services import apply_transition

P = Task.Priority

# key, email, first name, last name, organization role
DEMO_USERS = [
    ("sujan", "sujan@example.com", "Sujan", "Maharjan", Membership.Role.MANAGER),
    ("aisha", "aisha@example.com", "Aisha", "Khan", Membership.Role.TEAM_LEAD),
    ("ramesh", "ramesh@example.com", "Ramesh", "Shrestha", Membership.Role.MEMBER),
    ("priya", "priya@example.com", "Priya", "Thapa", Membership.Role.MEMBER),
]

# name, description, status, due date offset in days
PROJECTS = [
    ("TaskForge Web App", "Development: the team task platform itself.", "in_progress", 38),
    ("Mobile App (Beta)", "Development: companion mobile app.", "planning", 53),
    ("Marketing Website", "Design: public website and landing pages.", "in_progress", 18),
    ("API Documentation", "Documentation: guides and endpoint reference.", "review", 3),
]

# project index, title, target status, priority, assignee key (or None), due offset in days (or None)
TASKS = [
    (0, "Design login page UI", "in_progress", P.HIGH, "aisha", 0),
    (0, "Implement JWT authentication", "in_review", P.MEDIUM, "ramesh", 1),
    (0, "Create project schema", "done", P.MEDIUM, "sujan", -9),
    (0, "Build dashboard widgets", "in_progress", P.HIGH, "owner", 3),
    (0, "Set up CI pipeline", "todo", P.LOW, "ramesh", 8),
    (0, "Write unit tests for workflow", "todo", P.MEDIUM, "aisha", 6),
    (1, "Fix authentication bug", "in_progress", P.URGENT, "sujan", 0),
    (1, "Design onboarding screens", "in_review", P.MEDIUM, "aisha", 2),
    (1, "Set up push notifications", "todo", P.MEDIUM, "priya", 14),
    (1, "Prototype task list screen", "done", P.LOW, "aisha", -4),
    (1, "Offline sync spike", "todo", P.LOW, None, None),
    (2, "Fix mobile responsive issue", "in_progress", P.HIGH, "ramesh", -2),
    (2, "Write landing page copy", "in_review", P.MEDIUM, "sujan", 1),
    (2, "Optimize images", "done", P.LOW, "aisha", -12),
    (2, "Add pricing section", "todo", P.MEDIUM, "owner", 5),
    (2, "SEO audit", "in_progress", P.LOW, "sujan", -1),
    (3, "Write API documentation draft", "todo", P.HIGH, "aisha", 0),
    (3, "Document authentication endpoints", "in_progress", P.MEDIUM, "ramesh", -3),
]

# task index, author key, body
COMMENTS = [
    (0, "sujan", "Please add a dark variant of the login card."),
    (0, "aisha", "Done, pushing the update today."),
    (1, "ramesh", "Token refresh is wired up. Ready for review."),
    (6, "sujan", "Reproduced on Android 14, looking into it."),
    (7, "priya", "Onboarding copy is ready for these screens."),
    (11, "ramesh", "Breakpoints fixed on the pricing page, checking tablet next."),
    (16, "aisha", "Drafting the endpoint list now."),
]

FLOW = {
    "todo": (),
    "in_progress": ("start",),
    "in_review": ("start", "submit_for_review"),
    "done": ("start", "submit_for_review", "approve"),
}


class Command(BaseCommand):
    help = "Create realistic demo data for local development (DEBUG only)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True, help="Existing user who becomes the organization admin.")
        parser.add_argument("--org", default="TechSolutions", help="Organization name.")
        parser.add_argument("--password", default="Demo-Pass-2026!", help="Password for the demo users.")
        parser.add_argument("--reset", action="store_true", help="Delete the existing demo organization first.")

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo only runs when DEBUG is True.")
        owner = User.objects.filter(email__iexact=options["email"]).first()
        if owner is None:
            raise CommandError(f"No user with email {options['email']}.")
        with transaction.atomic():
            existing = Organization.objects.filter(name=options["org"], created_by=owner)
            if existing.exists():
                if not options["reset"]:
                    raise CommandError(
                        f"Organization '{options['org']}' already exists. Use --reset to delete and recreate it."
                    )
                existing.delete()
            org, users = self.seed(owner, options)
        self.report(org, users, options)

    def seed(self, owner, options):
        org = create_organization(user=owner, name=options["org"])
        users = {"owner": owner}
        roles = {owner.pk: Membership.Role.ADMIN}
        for key, email, first, last, role in DEMO_USERS:
            user = User.objects.filter(email__iexact=email).first() or User.objects.create_user(
                email=email, password=options["password"], first_name=first, last_name=last
            )
            add_member(organization=org, email=user.email, role=role)
            users[key] = user
            roles[user.pk] = role

        projects = []
        for name, description, project_status, due_in in PROJECTS:
            project = create_project(
                organization=org,
                user=owner,
                name=name,
                description=description,
                is_private=False,
                status=project_status,
                due_date=timezone.localdate() + timedelta(days=due_in),
            )
            for key, *_ in DEMO_USERS:
                add_project_member(project=project, email=users[key].email)
            projects.append(project)

        today = timezone.localdate()
        tasks = []
        for p_index, title, target, priority, who, offset in TASKS:
            assignee = users[who] if who else None
            task = create_task(
                project=projects[p_index],
                user=owner,
                title=title,
                priority=priority,
                assignee_email=assignee.email if assignee else None,
                due_date=None if offset is None else today + timedelta(days=offset),
            )
            tasks.append(self.advance(task, target, users, roles))

        for t_index, key, body in COMMENTS:
            add_comment(task=tasks[t_index], author=users[key], body=body)

        self.spread_timestamps(org, owner)
        return org, users

    def advance(self, task, target, users, roles):
        """Move a task through the real workflow so history and notifications exist."""
        owner = users["owner"]
        for action in FLOW[target]:
            if action == "approve":
                # Nobody approves their own task.
                actor = owner if task.assignee_id != owner.pk else users["sujan"]
            else:
                actor = task.assignee
            task = apply_transition(task=task, user=actor, role=roles[actor.pk], action=action)
        return task

    def spread_timestamps(self, org, owner):
        now = timezone.now()
        for model, minutes in (
            (Task, 180),
            (ActivityLog, 20),
            (Comment, 45),
            (Notification, 20),
        ):
            rows = list(model.objects.filter(task__project__organization=org).order_by("pk")) if model is not Task else list(
                Task.objects.filter(project__organization=org).order_by("pk")
            )
            total = len(rows)
            for i, row in enumerate(rows):
                row.created_at = now - timedelta(minutes=minutes * (total - i))
            model.objects.bulk_update(rows, ["created_at"])
        # Keep only the newest three of the owner's notifications unread.
        mine = list(
            Notification.objects.filter(recipient=owner, task__project__organization=org)
            .order_by("-created_at", "-id")
            .values_list("pk", flat=True)
        )
        Notification.objects.filter(pk__in=mine[3:]).update(is_read=True, read_at=now)

    def report(self, org, users, options):
        tasks = Task.objects.filter(project__organization=org)
        counts = {
            status: tasks.filter(status=status).count()
            for status in ("todo", "in_progress", "in_review", "done")
        }
        overdue = tasks.filter(due_date__lt=timezone.localdate()).exclude(status="done").count()
        self.stdout.write(self.style.SUCCESS(f"Seeded '{org.name}' (organization id {org.pk})"))
        self.stdout.write(f"  projects: {org.projects.count()}   tasks: {tasks.count()}   overdue: {overdue}")
        self.stdout.write(f"  by status: {counts}")
        self.stdout.write(f"  comments: {Comment.objects.filter(task__project__organization=org).count()}")
        unread = Notification.objects.filter(recipient=users["owner"], is_read=False).count()
        self.stdout.write(f"  unread notifications for {users['owner'].email}: {unread}")
        demo = ", ".join(u.email for key, u in users.items() if key != "owner")
        self.stdout.write(f"  demo users ({options['password']}): {demo}")
