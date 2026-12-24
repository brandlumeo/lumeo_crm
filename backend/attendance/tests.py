from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from companies.models import Company
from .models import TimeLog, BreakLog, LeaveRequest, ExpenseClaim, OfficeAsset

User = get_user_model()


class AttendanceAPITests(APITestCase):
    def setUp(self):
        # 1. Set up standard testing company
        self.company = Company.objects.create(
            name="Test Workspace",
            slug="test-workspace",
            status="active",
            allow_clock_in_outside_shift=True,
        )

        # 2. Set up testing user
        self.user = User.objects.create_user(
            username="testuser",
            email="testuser@lumeo.local",
            password="SecurePassword123#",
            company=self.company,
            role="staff",
        )

        # 3. Authenticate client
        self.client.force_authenticate(user=self.user)

        # 4. Map API urls
        self.status_url = reverse("attendance:status")
        self.punch_in_url = reverse("attendance:punch_in")
        self.punch_out_url = reverse("attendance:punch_out")
        self.break_start_url = reverse("attendance:break_start")
        self.break_end_url = reverse("attendance:break_end")
        self.history_url = reverse("attendance:history")
        self.leave_list_create_url = reverse("attendance:leave_list_create")
        self.expense_list_create_url = reverse("attendance:expense_list_create")
        self.asset_list_create_url = reverse("attendance:asset_list_create")

    def test_current_status_offline(self):
        """Verify status reporting when not clocked in."""
        response = self.client.get(self.status_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["is_clocked_in"])
        self.assertFalse(response.data["is_on_break"])
        self.assertIsNone(response.data["active_log"])
        self.assertIsNone(response.data["active_break"])

    def test_punch_in_out_success(self):
        """Test full clock-in / clock-out flow with custom WFH location mode."""
        # 1. Punch In
        payload = {
            "work_location": "wfh",
            "latitude": 40.7128,
            "longitude": -74.0060,
            "notes": "Remote session started.",
        }
        response = self.client.post(self.punch_in_url, data=payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["work_location"], "wfh")
        self.assertEqual(float(response.data["latitude"]), 40.7128)
        self.assertEqual(float(response.data["longitude"]), -74.0060)
        self.assertEqual(response.data["notes"], "Remote session started.")

        # Verify active state
        status_res = self.client.get(self.status_url)
        self.assertTrue(status_res.data["is_clocked_in"])

        # 2. Punch Out
        out_payload = {"notes": "Completed and logging off."}
        out_response = self.client.post(self.punch_out_url, data=out_payload)
        self.assertEqual(out_response.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(out_response.data["clock_out"])
        self.assertEqual(out_response.data["notes"], "Completed and logging off.")

        # Verify inactive state
        status_res_2 = self.client.get(self.status_url)
        self.assertFalse(status_res_2.data["is_clocked_in"])

    def test_geofence_allows_for_gps_accuracy(self):
        """An indoor reading with a wide error margin isn't rejected; a far, precise one is."""
        self.company.clock_in_location_radius_check = True
        self.company.office_latitude = 11.0
        self.company.office_longitude = 75.0
        self.company.office_radius_meters = 100
        self.company.save()
        lat_244m = 11.0 + 244 / 111_195  # ~244m north of the office
        far = self.client.post(self.punch_in_url, data={"work_location": "office", "latitude": lat_244m, "longitude": 75.0, "accuracy": 8})
        self.assertEqual(far.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("244m away", far.data["detail"])
        rough = self.client.post(self.punch_in_url, data={"work_location": "office", "latitude": 11.0 + 400 / 111_195, "longitude": 75.0, "accuracy": 300})
        self.assertEqual(rough.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("accurate to about 300m", rough.data["detail"])
        # 180m away but only accurate to ±120m: could well be inside the 100m radius
        ok = self.client.post(self.punch_in_url, data={"work_location": "office", "latitude": 11.0 + 180 / 111_195, "longitude": 75.0, "accuracy": 120})
        self.assertIn(ok.status_code, (status.HTTP_200_OK, status.HTTP_201_CREATED))

    def test_punch_in_double_guard(self):
        """Verify that double punch-in is blocked by active session validation."""
        # First punch-in succeeds
        self.client.post(self.punch_in_url, data={"work_location": "office"})

        # Second punch-in fails
        response = self.client.post(self.punch_in_url, data={"work_location": "wfh"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "You are already clocked in.")

    def test_punch_in_blocked_before_shift_start(self):
        """Verify that clocking in before shift start time is blocked when allow_clock_in_outside_shift is False."""
        self.company.allow_clock_in_outside_shift = False
        self.company.office_start_time = "23:59:00"  # Shift starts late tonight
        self.company.save()

        response = self.client.post(self.punch_in_url, data={"work_location": "office"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Clock-in is not permitted before", response.data["detail"])

    def test_punch_out_offline_guard(self):
        """Verify punching out without active shift is blocked."""
        response = self.client.post(self.punch_out_url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["detail"], "You are not currently clocked in."
        )

    def test_break_lifecycle_success(self):
        """Test breaking lifecycle and transitions."""
        # 1. Clock in
        self.client.post(self.punch_in_url)

        # 2. Start Break
        response = self.client.post(
            self.break_start_url, data={"reason": "Lunch break"}
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["reason"], "Lunch break")

        # Verify status
        status_res = self.client.get(self.status_url)
        self.assertTrue(status_res.data["is_on_break"])

        # 3. End Break
        response_end = self.client.post(self.break_end_url)
        self.assertEqual(response_end.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(response_end.data["end_time"])

        # Verify status
        status_res_2 = self.client.get(self.status_url)
        self.assertFalse(status_res_2.data["is_on_break"])

    def test_break_overlapping_guard(self):
        """Ensure overlapping breaks within same shift are blocked."""
        self.client.post(self.punch_in_url)
        self.client.post(self.break_start_url)

        # Try to double-break
        response = self.client.post(self.break_start_url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "You are already on a break.")

    def test_break_offline_guards(self):
        """Ensure breaks are blocked when user is clocked out."""
        response = self.client.post(self.break_start_url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["detail"], "You must be clocked in to start a break."
        )

    def test_break_auto_heal_on_clock_out(self):
        """Verify that punch-out auto-ends ongoing active breaks cleanly."""
        self.client.post(self.punch_in_url)
        self.client.post(self.break_start_url, data={"reason": "Lunch"})

        # Punch out directly while on break
        self.client.post(self.punch_out_url)

        # Verify shift is closed
        status_res = self.client.get(self.status_url)
        self.assertFalse(status_res.data["is_clocked_in"])
        self.assertFalse(status_res.data["is_on_break"])

        # Verify BreakLog was closed in database
        active_log = TimeLog.objects.filter(user=self.user).order_by("-clock_in").first()
        active_break = active_log.breaks.first()
        self.assertIsNotNone(active_break.end_time)

    def test_leave_request_create_success(self):
        """Test successful leave request creation."""
        payload = {
            "leave_type": "sick",
            "start_date": "2026-06-01",
            "end_date": "2026-06-05",
            "reason": "Medical checkup.",
        }
        response = self.client.post(self.leave_list_create_url, data=payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["leave_type"], "sick")
        self.assertEqual(response.data["status"], "pending")
        self.assertEqual(response.data["start_date"], "2026-06-01")
        self.assertEqual(response.data["end_date"], "2026-06-05")

    def test_leave_date_validation_error(self):
        """Verify that end_date earlier than start_date is blocked."""
        payload = {
            "leave_type": "paid",
            "start_date": "2026-06-05",
            "end_date": "2026-06-01",  # earlier!
            "reason": "Family trip.",
        }
        response = self.client.post(self.leave_list_create_url, data=payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("end_date", response.data)

    def test_leave_approval_by_manager(self):
        """Verify manager (owner/admin) can approve pending leaves."""
        # 1. Create a pending leave request in DB
        leave = LeaveRequest.objects.create(
            user=self.user,
            company=self.company,
            leave_type="paid",
            start_date="2026-06-10",
            end_date="2026-06-12",
            reason="Vacation.",
        )

        # 2. Create a manager user (role: owner)
        manager = User.objects.create_user(
            username="manageruser",
            email="manager@lumeo.local",
            password="SecurePassword123#",
            company=self.company,
            role="owner",
        )

        # 3. Authenticate as manager
        self.client.force_authenticate(user=manager)

        # 4. Patch approval with pay_status
        approve_url = reverse("attendance:leave_approve", kwargs={"pk": leave.pk})
        payload = {
            "status": "approved",
            "pay_status": "unpaid",
            "manager_notes": "Approved as Unpaid (LOP). Have a good trip!",
        }
        response = self.client.patch(approve_url, data=payload)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "approved")
        self.assertEqual(response.data["pay_status"], "unpaid")
        self.assertEqual(response.data["manager_notes"], "Approved as Unpaid (LOP). Have a good trip!")
        self.assertEqual(response.data["approved_by"], manager.pk)

    def test_leave_approval_permission_denied(self):
        """Verify that standard employees (role: staff) are blocked from approving leaves."""
        leave = LeaveRequest.objects.create(
            user=self.user,
            company=self.company,
            leave_type="paid",
            start_date="2026-06-10",
            end_date="2026-06-12",
            reason="Vacation.",
        )

        # Try to patch approval as self (role: staff)
        approve_url = reverse("attendance:leave_approve", kwargs={"pk": leave.pk})
        payload = {"status": "approved", "manager_notes": "Self approved."}
        response = self.client.patch(approve_url, data=payload)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            response.data["detail"], "Permission denied. Only owners/admins can review leaves."
        )

    def test_expense_claim_create_success(self):
        """Verify successful expense claim logging."""
        payload = {
            "title": "Client dinner at Georgia Grill",
            "amount": 2500.50,
            "description": "Hosted executive team from Northwind Trading.",
        }
        response = self.client.post(self.expense_list_create_url, data=payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["title"], "Client dinner at Georgia Grill")
        self.assertEqual(float(response.data["amount"]), 2500.50)
        self.assertEqual(response.data["status"], "pending")

    def test_expense_claim_amount_validation_error(self):
        """Verify that zero/negative expense amounts are blocked."""
        payload = {
            "title": "Invalid expense",
            "amount": -50.00,  # invalid amount!
            "description": "Negative expense claim attempt.",
        }
        response = self.client.post(self.expense_list_create_url, data=payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("amount", response.data)

    def test_expense_claim_approval_by_manager(self):
        """Verify manager can review and approve expense claims."""
        # 1. Create a pending expense claim in DB
        expense = ExpenseClaim.objects.create(
            user=self.user,
            company=self.company,
            title="Office stationary",
            amount=350.00,
        )

        # 2. Authenticate as manager (role: owner)
        manager = User.objects.create_user(
            username="manageruser2",
            email="manager2@lumeo.local",
            password="SecurePassword123#",
            company=self.company,
            role="owner",
        )
        self.client.force_authenticate(user=manager)

        # 3. Patch approval
        approve_url = reverse("attendance:expense_approve", kwargs={"pk": expense.pk})
        payload = {"status": "approved", "manager_notes": "Approved. Receipts look good."}
        response = self.client.patch(approve_url, data=payload)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "approved")
        self.assertEqual(response.data["manager_notes"], "Approved. Receipts look good.")
        self.assertEqual(response.data["approved_by"], manager.pk)

    def test_expense_claim_approval_permission_denied(self):
        """Verify standard employees cannot approve expense claims."""
        expense = ExpenseClaim.objects.create(
            user=self.user,
            company=self.company,
            title="Flight tickets",
            amount=1200.00,
        )

        # Try to patch approval as staff member
        approve_url = reverse("attendance:expense_approve", kwargs={"pk": expense.pk})
        payload = {"status": "approved", "manager_notes": "Self approved."}
        response = self.client.patch(approve_url, data=payload)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            response.data["detail"], "Permission denied. Only owners/admins can review expenses."
        )

    def test_expense_claim_settlement_workflow(self):
        """Verify manager can mark an approved claim as settled with settlement metadata."""
        manager = User.objects.create_user(
            username="manager_settle",
            email="manager_settle@lumeo.local",
            password="SecurePassword123#",
            company=self.company,
            role="owner",
        )
        expense = ExpenseClaim.objects.create(
            user=self.user,
            company=self.company,
            title="Kochi Client Meeting Hotel",
            merchant="Marriott Kochi",
            category="travel",
            amount=8500.00,
            status=ExpenseClaim.Status.APPROVED,
        )

        self.client.force_authenticate(user=manager)
        approve_url = reverse("attendance:expense_approve", kwargs={"pk": expense.pk})
        payload = {
            "status": "settled",
            "settled_at": "2026-11-17",
            "settlement_reference": "HDFC-IMPS-9382104",
            "manager_notes": "Disbursed via bank transfer.",
        }
        res = self.client.patch(approve_url, data=payload)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["status"], "settled")
        self.assertEqual(res.data["settlement_reference"], "HDFC-IMPS-9382104")
        self.assertEqual(str(res.data["settled_at"]), "2026-11-17")

    def test_expense_claim_direct_company_paid_auto_settle(self):
        """Verify manager logging direct company expenditure is automatically settled."""
        manager = User.objects.create_user(
            username="manager_corp",
            email="manager_corp@lumeo.local",
            password="SecurePassword123#",
            company=self.company,
            role="admin",
        )
        self.client.force_authenticate(user=manager)
        payload = {
            "title": "Figma Enterprise Renewal",
            "merchant": "Figma Inc",
            "category": "software",
            "expense_type": "company_paid",
            "payment_method": "company_card",
            "amount": 14500.00,
            "tax_amount": 2610.00,
            "expense_date": "2026-11-15",
            "is_billable": False,
        }
        res = self.client.post(self.expense_list_create_url, data=payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["status"], "settled")
        self.assertEqual(res.data["expense_type"], "company_paid")
        self.assertEqual(res.data["category"], "software")
        self.assertEqual(float(res.data["tax_amount"]), 2610.00)

    def test_expense_claim_filters_and_search(self):
        """Verify querying expense claims with category, status, and search filters."""
        ExpenseClaim.objects.create(
            user=self.user,
            company=self.company,
            title="Indigo Flight tickets",
            merchant="Indigo Airlines",
            category="travel",
            amount=5400.00,
            status=ExpenseClaim.Status.PENDING,
        )
        ExpenseClaim.objects.create(
            user=self.user,
            company=self.company,
            title="Team Lunch at Taj",
            merchant="Taj Gateway",
            category="meals",
            amount=3200.00,
            status=ExpenseClaim.Status.APPROVED,
        )

        # 1. Filter by category=travel
        res = self.client.get(f"{self.expense_list_create_url}?category=travel")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]["category"], "travel")

        # 2. Filter by search=Taj
        res_search = self.client.get(f"{self.expense_list_create_url}?search=Taj")
        self.assertEqual(res_search.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res_search.data), 1)
        self.assertEqual(res_search.data[0]["merchant"], "Taj Gateway")

    def test_asset_create_by_manager(self):
        """Verify manager can successfully log new company assets."""
        # 1. Create a manager user (role: admin)
        manager = User.objects.create_user(
            username="adminmanager",
            email="adminmgr@lumeo.local",
            password="SecurePassword123#",
            company=self.company,
            role="admin",
        )
        self.client.force_authenticate(user=manager)

        # 2. Post asset
        payload = {
            "name": "MacBook Pro M3 Max",
            "serial_number": "C02XYZ12345",
            "condition": "new",
            "purchase_date": "2026-05-01",
        }
        response = self.client.post(self.asset_list_create_url, data=payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "MacBook Pro M3 Max")
        self.assertEqual(response.data["serial_number"], "C02XYZ12345")
        self.assertEqual(response.data["condition"], "new")

    def test_asset_create_permission_denied(self):
        """Verify standard staff are blocked from adding assets to inventory."""
        payload = {
            "name": "Unauthorized Tablet",
            "serial_number": "TAB987",
            "condition": "good",
        }
        response = self.client.post(self.asset_list_create_url, data=payload)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            response.data["detail"], "Permission denied. Only owners/admins can create company assets."
        )

    def test_asset_update_by_manager(self):
        """Verify manager can assign asset and update its condition."""
        asset = OfficeAsset.objects.create(
            company=self.company,
            name="Testing Monitor",
            serial_number="MON456",
            condition="good",
        )

        manager = User.objects.create_user(
            username="adminmanager2",
            email="adminmgr2@lumeo.local",
            password="SecurePassword123#",
            company=self.company,
            role="admin",
        )
        self.client.force_authenticate(user=manager)

        detail_url = reverse("attendance:asset_detail", kwargs={"pk": asset.pk})
        payload = {
            "assigned_to": self.user.pk,
            "condition": "fair",
        }
        response = self.client.put(detail_url, data=payload)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["assigned_to"], self.user.pk)
        self.assertEqual(response.data["condition"], "fair")

    def test_asset_delete_by_manager(self):
        """Verify manager can remove an asset from company inventory."""
        asset = OfficeAsset.objects.create(
            company=self.company,
            name="Old Keyboard",
            condition="damaged",
        )

        manager = User.objects.create_user(
            username="owneruser",
            email="owneruser@lumeo.local",
            password="SecurePassword123#",
            company=self.company,
            role="owner",
        )
        self.client.force_authenticate(user=manager)

        detail_url = reverse("attendance:asset_detail", kwargs={"pk": asset.pk})
        response = self.client.delete(detail_url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(OfficeAsset.objects.filter(pk=asset.pk).exists())



    def test_daily_report_matrix_leave_exemption(self):
        """Verify approved leaves exempt employees from daily reports without penalizing compliance."""
        from datetime import date
        from attendance.models import DailyReport, LeaveRequest

        # Submit 1 report on 2026-10-01
        DailyReport.objects.create(
            user=self.user,
            company=self.company,
            date=date(2026, 10, 1),
            content="Worked on feature X"
        )

        # Approved leave from 2026-10-02 to 2026-10-05
        LeaveRequest.objects.create(
            user=self.user,
            company=self.company,
            leave_type="annual",
            start_date=date(2026, 10, 2),
            end_date=date(2026, 10, 5),
            status=LeaveRequest.Status.APPROVED,
            reason="Family trip"
        )

        url = reverse("attendance:report_monthly_matrix") + "?month=10&year=2026"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        matrix = response.data["matrix"]
        user_row = next((u for u in matrix if u["id"] == str(self.user.id)), None)
        self.assertIsNotNone(user_row)

        days = user_row["days"]
        # Oct 1 is submitted
        self.assertEqual(days["1"]["status"], "submitted")
        # Oct 2, 3, 4, 5 are leave
        self.assertEqual(days["2"]["status"], "leave")
        self.assertEqual(days["3"]["status"], "leave")
        self.assertEqual(days["4"]["status"], "leave")
        self.assertEqual(days["5"]["status"], "leave")

    def test_ai_monthly_performance_access_control(self):
        """Verify only owner (Shamil) can access AI monthly leaderboard."""
        url = reverse("attendance:report_ai_monthly_analysis") + "?month=10&year=2026"

        # Regular staff should be forbidden (403)
        self.client.force_authenticate(user=self.user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        # Manager should also be forbidden (403)
        manager = User.objects.create_user(
            username="mgr_evaluator",
            email="mgr_eval@lumeo.local",
            password="SecurePassword123#",
            company=self.company,
            role="manager"
        )
        self.client.force_authenticate(user=manager)
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        # Owner should have access (200)
        owner = User.objects.create_user(
            username="owner_user",
            email="brandlumeollp@gmail.com",
            password="SecurePassword123#",
            company=self.company,
            role="owner"
        )
        self.client.force_authenticate(user=owner)
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["has_analysis"])

    def test_daily_report_matrix_catchup_crediting(self):
        """Verify report on Oct 29 mentioning Oct 28 credits Oct 28 as covered instead of missed."""
        from datetime import date
        from attendance.models import DailyReport

        # Submit multi-day consolidated report on 2026-10-29
        content = (
            "October 28\n"
            "- Coordinated influencer marketing\n"
            "- Completed video edit\n\n"
            "October 29\n"
            "- Client onboarding and team check-in\n"
        )
        DailyReport.objects.create(
            user=self.user,
            company=self.company,
            date=date(2026, 10, 29),
            content=content
        )

        url = reverse("attendance:report_monthly_matrix") + "?month=10&year=2026"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        matrix = response.data["matrix"]
        user_row = next((u for u in matrix if u["id"] == str(self.user.id)), None)
        self.assertIsNotNone(user_row)

        days = user_row["days"]
        # Oct 29 is submitted
        self.assertEqual(days["29"]["status"], "submitted")
        # Oct 28 was credited as covered!
        self.assertEqual(days["28"]["status"], "covered")
        self.assertIn("Covered in", days["28"]["label"])

    def test_daily_report_matrix_yesterday_only_crediting(self):
        """Verify report on Nov 3 credits Nov 2 (yesterday) but strictly ignores dates before yesterday (Nov 1)."""
        from datetime import date
        from attendance.models import DailyReport

        # Submit report on Nov 3 referencing Nov 2 and Nov 1 (spaced format like Shamir ek's report)
        content = (
            "01 -11- 2026\n"
            "- Old task from 2 days ago\n\n"
            "02 -11- 2026\n"
            "Created a funny and engaging video for social media\n\n"
            "3-11-26\n"
            "1. Script Planning for production project\n"
        )
        DailyReport.objects.create(
            user=self.user,
            company=self.company,
            date=date(2026, 11, 3),
            content=content
        )

        url = reverse("attendance:report_monthly_matrix") + "?month=11&year=2026"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        matrix = response.data["matrix"]
        user_row = next((u for u in matrix if u["id"] == str(self.user.id)), None)
        self.assertIsNotNone(user_row)

        days = user_row["days"]
        # Nov 3 is submitted
        self.assertEqual(days["3"]["status"], "submitted")
        # Nov 2 (yesterday) was credited as covered with tickmark!
        self.assertEqual(days["2"]["status"], "covered")
        # Nov 1 (day before yesterday) must NOT be credited (remains missed or holiday/day_off)
        self.assertNotEqual(days["1"]["status"], "covered")
        self.assertNotEqual(days["1"]["status"], "submitted")

    def test_auto_close_stale_shifts_with_configured_time(self):
        """Verify stale unclosed shifts are auto-closed at the company's configured auto_clock_out_time."""
        import zoneinfo, datetime
        from django.utils import timezone
        from attendance.models import TimeLog
        from attendance.views import _auto_close_stale_shifts

        company_tz = zoneinfo.ZoneInfo(self.company.timezone or "UTC")
        self.company.auto_clock_out_time = "18:30:00"
        self.company.save()

        # Shift started 2 days ago at 09:00 AM local time
        past_date = timezone.now().astimezone(company_tz).date() - datetime.timedelta(days=2)
        clock_in_dt = timezone.make_aware(datetime.datetime.combine(past_date, datetime.time(9, 0, 0)), company_tz)

        stale_log = TimeLog.objects.create(
            user=self.user,
            company=self.company,
            clock_in=clock_in_dt,
            clock_out=None
        )

        _auto_close_stale_shifts()

        stale_log.refresh_from_db()
        self.assertIsNotNone(stale_log.clock_out)
        self.assertTrue(stale_log.is_auto_closed)

        # Expected clock-out should be past_date at 18:30:00 local time
        expected_out = timezone.make_aware(datetime.datetime.combine(past_date, datetime.time(18, 30, 0)), company_tz)
        self.assertEqual(stale_log.clock_out, expected_out)

    def test_payroll_board_recipients_and_notify(self):
        """Verify payroll board recipients endpoint and notification email dispatch."""
        from attendance.models import Payroll
        from django.core import mail

        # Make user owner
        self.user.role = "owner"
        self.user.save()

        # Add a board admin
        admin_user = User.objects.create_user(
            username="coo_midhun",
            email="midhun@brandlumeo.com",
            password="SecurePassword123#",
            company=self.company,
            role="admin",
            designation="COO / Founder",
        )

        recipients_url = reverse("attendance:payroll_board_recipients")
        response = self.client.get(recipients_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        recipients = response.data
        self.assertTrue(any(r["email"] == "midhun@brandlumeo.com" for r in recipients))
        self.assertTrue(any(r["email"] == self.user.email for r in recipients))

        # Create sample payroll
        Payroll.objects.create(
            company=self.company,
            user=admin_user,
            month=10,
            year=2026,
            basic_salary=50000.00,
            net_salary=50000.00,
            paid_days=22,
            status="published"
        )

        notify_url = reverse("attendance:payroll_notify_board")
        payload = {
            "month": 10,
            "year": 2026,
            "recipient_emails": ["midhun@brandlumeo.com", "board@brandlumeo.com"],
            "custom_message": "Please review October 2026 payroll."
        }
        res = self.client.post(notify_url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data["success"])
        self.assertEqual(res.data["staff_count"], 1)
        self.assertEqual(len(res.data["sent_recipients"]), 2)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("October 2026 Payroll", mail.outbox[0].subject)


class LeaveEditDeleteTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Brandlumeo", slug="brandlumeo-test", status="active")
        self.staff = User.objects.create_user(
            username="shaheema",
            email="shaheema@example.com",
            password="StrongPass123!",
            company=self.company,
            role="employee",
        )
        self.admin = User.objects.create_user(
            username="admin",
            email="admin@example.com",
            password="StrongPass123!",
            company=self.company,
            role="admin",
        )
        self.leave = LeaveRequest.objects.create(
            user=self.staff,
            company=self.company,
            leave_type=LeaveRequest.LeaveType.ANNUAL,
            start_date="2026-12-23",
            end_date="2026-12-23",
            reason="Headache",
        )

    def test_edit_pending_leave_type_and_block_once_approved(self):
        self.client.force_authenticate(user=self.admin)
        url = reverse("attendance:leave_detail", args=[self.leave.id])

        # Pending leave type can be edited
        res = self.client.patch(url, {"leave_type": "sick"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["leave_type"], "sick")

        # Approve it
        approve_url = reverse("attendance:leave_approve", args=[self.leave.id])
        app_res = self.client.patch(approve_url, {"status": "approved", "pay_status": "paid"}, format="json")
        self.assertEqual(app_res.status_code, status.HTTP_200_OK)

        # Editing after approval must be blocked for everyone (even admin)
        edit_after = self.client.patch(url, {"leave_type": "casual"}, format="json")
        self.assertEqual(edit_after.status_code, status.HTTP_400_BAD_REQUEST)

    def test_staff_cannot_delete_approved_leave_but_owner_admin_can(self):
        url = reverse("attendance:leave_detail", args=[self.leave.id])

        # Staff can delete own pending leave
        self.client.force_authenticate(user=self.staff)
        res_del_pending = self.client.delete(url)
        self.assertEqual(res_del_pending.status_code, status.HTTP_204_NO_CONTENT)

        # Recreate and approve
        leave2 = LeaveRequest.objects.create(
            user=self.staff,
            company=self.company,
            leave_type=LeaveRequest.LeaveType.ANNUAL,
            start_date="2026-12-23",
            end_date="2026-12-23",
            reason="Headache",
            status=LeaveRequest.Status.APPROVED,
            approved_by=self.admin,
        )
        url2 = reverse("attendance:leave_detail", args=[leave2.id])

        # Staff blocked from deleting approved leave
        res_staff_del = self.client.delete(url2)
        self.assertEqual(res_staff_del.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(LeaveRequest.objects.filter(pk=leave2.id).exists())

        # Admin/Owner CAN delete mistakenly approved leave
        self.client.force_authenticate(user=self.admin)
        res_admin_del = self.client.delete(url2)
        self.assertEqual(res_admin_del.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(LeaveRequest.objects.filter(pk=leave2.id).exists())


class TeamAttendanceLocationMatrixTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Brandlumeo", slug="brandlumeo-loc", status="active")
        self.admin = User.objects.create_user(
            username="admin_loc",
            email="admin_loc@example.com",
            password="StrongPass123!",
            first_name="Shamil",
            company=self.company,
            role="admin",
        )
        self.member = User.objects.create_user(
            username="ahalya_loc",
            email="ahalya_loc@example.com",
            password="StrongPass123!",
            first_name="Ahalya",
            company=self.company,
            role="employee",
        )
        self.client.force_authenticate(user=self.admin)

    def test_matrix_and_csv_include_work_location_and_today_summary(self):
        now = timezone.now()
        TimeLog.objects.create(
            user=self.member,
            company=self.company,
            clock_in=now,
            work_location=TimeLog.WorkLocation.WFH,
            ip_address="203.0.113.10",
            latitude="11.258753",
            longitude="75.780411",
            notes="Working remotely today",
        )
        TimeLog.objects.create(
            user=self.admin,
            company=self.company,
            clock_in=now,
            work_location=TimeLog.WorkLocation.OFFICE,
        )

        url = reverse("attendance:matrix")
        res = self.client.get(url, {"month": now.month, "year": now.year})
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        today_counts = res.data["today_summary"]["counts"]
        self.assertEqual(today_counts["wfh"], 1)
        self.assertEqual(today_counts["office"], 1)

        member_row = next(r for r in res.data["matrix"] if r["id"] == self.member.id)
        self.assertEqual(member_row["location_counts"]["wfh"], 1)
        detail = member_row["day_details"][str(now.day)]
        self.assertEqual(detail["work_location"], "wfh")
        self.assertEqual(detail["work_location_label"], "Work From Home")
        self.assertEqual(detail["ip_address"], "203.0.113.10")
        self.assertEqual(detail["notes"], "Working remotely today")

        csv_res = self.client.get(url, {"month": now.month, "year": now.year, "export": "csv"})
        self.assertEqual(csv_res.status_code, status.HTTP_200_OK)
        csv_text = csv_res.content.decode("utf-8")
        self.assertIn("Work From Home", csv_text)
        self.assertIn(",Office,WFH,On-Site,Field", csv_text)
