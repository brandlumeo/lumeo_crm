from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from companies.models import Company


User = get_user_model()


class UserModelTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="ABC Company")

    def test_user_belongs_to_company_with_default_staff_role(self):
        user = User.objects.create_user(
            username="staffuser",
            password="StrongPass123!",
            company=self.company,
        )

        self.assertEqual(user.company, self.company)
        self.assertEqual(user.role, User.Role.STAFF)

    def test_non_superuser_requires_company(self):
        with self.assertRaises(ValidationError):
            User.objects.create_user(
                username="orphanuser",
                password="StrongPass123!",
            )

    def test_superuser_can_exist_without_company(self):
        user = User.objects.create_superuser(
            username="platformadmin",
            password="StrongPass123!",
            email="admin@example.com",
        )

        self.assertIsNone(user.company)
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_staff)


class MeApiTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name="ABC Company")
        self.user = User.objects.create_user(
            username="staffuser",
            password="StrongPass123!",
            email="staff@example.com",
            first_name="Staff",
            last_name="User",
            company=self.company,
            role=User.Role.MANAGER,
        )

    def test_me_endpoint_requires_authentication(self):
        response = self.client.get(reverse("accounts:me"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_token_obtain_pair_returns_access_and_refresh_tokens(self):
        response = self.client.post(
            reverse("accounts:token_obtain_pair"),
            {
                "username": self.user.username,
                "password": "StrongPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("lumeo_refresh", response.cookies)

    def test_me_endpoint_returns_authenticated_user_profile(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(reverse("accounts:me"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], self.user.username)
        self.assertEqual(response.data["role"], self.user.role)
        self.assertEqual(response.data["company"]["slug"], self.company.slug)

class RegisterApiTests(APITestCase):
    def test_register_creates_company_and_owner_user(self):
        payload = {
            "first_name": "Test",
            "last_name": "User",
            "email": "test@newcompany.com",
            "password": "StrongPassword123!",
            "company_name": "New Tech Corp",
        }
        response = self.client.post(reverse("accounts:register"), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("access", response.data)
        self.assertIn("lumeo_refresh", response.cookies)
        
        from companies.models import Company
        company = Company.objects.get(name="New Tech Corp")
        self.assertEqual(company.status, Company.Status.TRIAL)
        
        user = User.objects.get(email="test@newcompany.com")
        self.assertEqual(user.company, company)
        self.assertEqual(user.role, User.Role.ADMIN)

    def test_register_fails_with_weak_password(self):
        payload = {
            "first_name": "Test",
            "last_name": "User",
            "email": "test2@newcompany.com",
            "password": "123",
            "company_name": "New Tech Corp 2",
        }
        response = self.client.post(reverse("accounts:register"), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        
        from companies.models import Company
        self.assertFalse(Company.objects.filter(name="New Tech Corp 2").exists())


class MultiWorkspaceTests(APITestCase):
    def setUp(self):
        self.brandlumeo = Company.objects.create(name="Brandlumeo")
        self.eyetrack = Company.objects.create(name="Eyetrack")
        self.unlinked = Company.objects.create(name="Unlinked Co")
        self.owner = User.objects.create_user(
            username="afthab",
            email="afthab@estgrp.in",
            password="StrongPass123!",
            first_name="Afthab",
            company=self.brandlumeo,
            role=User.Role.OWNER,
        )
        from accounts.models import WorkspaceMembership
        WorkspaceMembership.objects.create(
            user=self.owner,
            company=self.eyetrack,
            role=User.Role.OWNER,
        )
        self.superuser = User.objects.create_superuser(
            username="platformadmin",
            email="platform@example.com",
            password="StrongPass123!",
        )

    def test_me_returns_accessible_workspaces_and_never_exposes_saas_admin(self):
        login_res = self.client.post(
            reverse("accounts:token_obtain_pair"),
            {"username": "afthab@estgrp.in", "password": "StrongPass123!"},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        access = login_res.data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        me_res = self.client.get(reverse("accounts:me"))
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertFalse(me_res.data["is_superuser"])
        workspace_names = [w["name"] for w in me_res.data["workspaces"]]
        self.assertEqual(workspace_names, ["Brandlumeo", "Eyetrack"])

    def test_switch_workspace_scopes_data_and_preserves_home_company_on_save(self):
        from crm.models import Lead

        lead_a = Lead.objects.create(company=self.brandlumeo, name="Lead A", email="leada@example.com", assigned_to=self.owner)
        lead_b = Lead.objects.create(company=self.eyetrack, name="Lead B", email="leadb@example.com")

        login_res = self.client.post(
            reverse("accounts:token_obtain_pair"),
            {"username": "afthab@estgrp.in", "password": "StrongPass123!"},
            format="json",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_res.data['access']}")

        switch_res = self.client.post(
            reverse("accounts:switch_workspace"),
            {"company_id": str(self.eyetrack.id)},
            format="json",
        )
        self.assertEqual(switch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(switch_res.data["user"]["company"]["id"], str(self.eyetrack.id))

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {switch_res.data['access']}")

        # Leads endpoint must return only Eyetrack leads
        leads_res = self.client.get("/api/v1/crm/leads/")
        self.assertEqual(leads_res.status_code, status.HTTP_200_OK)
        names = [item["name"] for item in (leads_res.data.get("results") or leads_res.data)]
        self.assertEqual(names, ["Lead B"])
        self.assertNotIn(lead_a.name, names)

        # Creating a Lead assigned to self inside Eyetrack should succeed cleanly
        create_res = self.client.post(
            "/api/v1/crm/leads/",
            {"name": "Lead Eyetrack Self", "email": "leadself@example.com", "assigned_to_id": self.owner.id},
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Lead.objects.filter(name="Lead Eyetrack Self", company=self.eyetrack).exists())

        # Updating profile (User.save()) while switched must NOT overwrite primary home company in DB
        me_put = self.client.put(reverse("accounts:me"), {"first_name": "AfthabUpdated"}, format="json")
        self.assertEqual(me_put.status_code, status.HTTP_200_OK)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.company_id, self.brandlumeo.id)
        self.assertEqual(self.owner.first_name, "AfthabUpdated")

        # Unlinked company must be rejected with 403
        bad_switch = self.client.post(
            reverse("accounts:switch_workspace"),
            {"company_id": str(self.unlinked.id)},
            format="json",
        )
        self.assertEqual(bad_switch.status_code, status.HTTP_403_FORBIDDEN)

    def test_saas_admin_can_assign_and_revoke_workspaces(self):
        self.client.force_authenticate(user=self.superuser)
        url = f"/api/v1/saas/users/{self.owner.id}/workspaces/"
        get_res = self.client.get(url)
        self.assertEqual(get_res.status_code, status.HTTP_200_OK)

        put_res = self.client.put(
            url,
            {
                "memberships": [
                    {"company_id": str(self.eyetrack.id), "role": "owner"},
                    {"company_id": str(self.unlinked.id), "role": "owner"},
                ]
            },
            format="json",
        )
        self.assertEqual(put_res.status_code, status.HTTP_200_OK)
        names = [w["name"] for w in put_res.data["workspaces"]]
        self.assertEqual(names, ["Brandlumeo", "Eyetrack", "Unlinked Co"])

    def test_switch_workspace_works_during_admin_impersonation(self):
        self.client.force_authenticate(user=self.superuser)
        imp_res = self.client.post(f"/api/v1/saas/users/{self.owner.id}/impersonate/")
        self.assertEqual(imp_res.status_code, status.HTTP_200_OK)

        self.client.force_authenticate(user=None)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {imp_res.data['access']}")
        switch_res = self.client.post(
            reverse("accounts:switch_workspace"),
            {"company_id": str(self.eyetrack.id)},
            format="json",
        )
        self.assertEqual(switch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(switch_res.data["user"]["company"]["id"], str(self.eyetrack.id))
        self.assertNotIn("lumeo_refresh", switch_res.cookies)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {switch_res.data['access']}")
        me_res = self.client.get(reverse("accounts:me"))
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data["company"]["id"], str(self.eyetrack.id))
