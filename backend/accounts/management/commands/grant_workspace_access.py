from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from accounts.models import WorkspaceMembership
from companies.models import Company

User = get_user_model()


class Command(BaseCommand):
    help = "Grant a user multi-workspace access (e.g. Owner across group companies)."

    def add_arguments(self, parser):
        parser.add_argument("email", type=str, help="User email address")
        parser.add_argument(
            "--companies",
            nargs="+",
            required=True,
            help="Company names, slugs, or UUIDs to link",
        )
        parser.add_argument(
            "--role",
            default=User.Role.OWNER,
            choices=[User.Role.OWNER, User.Role.ADMIN, User.Role.MANAGER, User.Role.STAFF],
            help="Role to assign inside each workspace (default: owner)",
        )

    def handle(self, *args, **options):
        email = options["email"].strip()
        role = options["role"]
        queries = options["companies"]

        user = User.objects.filter(email__iexact=email).first()
        if not user:
            raise CommandError(f"No user found with email: {email}")

        matched_companies = []
        for q in queries:
            q_clean = q.strip()
            company = (
                Company.objects.filter(slug__iexact=q_clean).first()
                or Company.objects.filter(name__icontains=q_clean).first()
            )
            if not company:
                try:
                    company = Company.objects.filter(pk=q_clean).first()
                except Exception:
                    company = None
            if not company:
                raise CommandError(f"Company not found matching '{q_clean}'")
            matched_companies.append(company)

        for company in matched_companies:
            if user.company_id == company.id:
                self.stdout.write(self.style.NOTICE(f"Already primary workspace: {company.name}"))
                continue
            membership, created = WorkspaceMembership.objects.update_or_create(
                user=user,
                company=company,
                defaults={"role": role, "is_active": True},
            )
            verb = "Linked" if created else "Updated"
            self.stdout.write(self.style.SUCCESS(f"{verb} {user.email} -> {company.name} ({membership.role})"))
