from datetime import datetime, timedelta
from unittest.mock import patch
from urllib.parse import urlsplit

from django.core import mail
from django.test import override_settings
from rest_framework.test import APITestCase

from accounts.models import User
from companies.models import Company
from crm.models import Event


class CalendarEventTests(APITestCase):
    events_url = "/api/v1/crm/events/"
    start = datetime.fromisoformat("2026-12-01T00:00:00+05:30")
    end = datetime.fromisoformat("2027-01-01T00:00:00+05:30")
    range_params = {
        "start_from": start.isoformat(),
        "start_before": end.isoformat(),
        "ordering": "start_time,id",
    }

    @classmethod
    def setUpTestData(cls):
        cls.company = Company.objects.create(name="Calendar company")
        cls.other_company = Company.objects.create(name="Other calendar company")
        cls.owner = User.objects.create_user(
            username="calendar-owner", email="owner@example.com",
            role=User.Role.OWNER, company=cls.company,
        )
        cls.staff = User.objects.create_user(
            username="calendar-staff", email="staff@example.com",
            role=User.Role.STAFF, company=cls.company,
        )
        cls.other_owner = User.objects.create_user(
            username="other-calendar-owner", email="other@example.com",
            role=User.Role.OWNER, company=cls.other_company,
        )

    def create_event(self, title, start):
        response = self.client.post(self.events_url, {
            "title": title,
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(hours=1)).isoformat(),
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]

    def list_month(self):
        response = self.client.get(self.events_url, self.range_params)
        events = []
        while True:
            self.assertEqual(response.status_code, 200, response.data)
            events.extend(response.data["results"])
            if not response.data["next"]:
                return events
            next_page = urlsplit(response.data["next"])
            response = self.client.get(f"{next_page.path}?{next_page.query}")

    @patch("rest_framework.pagination.PageNumberPagination.page_size", 20)
    def test_calendar_can_load_new_events_beyond_the_first_page(self):
        self.client.force_authenticate(self.owner)
        old = self.create_event("Old event", self.start - timedelta(seconds=1))
        Event.objects.bulk_create([
            Event(company=self.company, title=f"Historical event {i}",
                  start_time=self.start - timedelta(days=i + 1), end_time=self.start)
            for i in range(250)
        ])
        Event.objects.bulk_create([
            Event(company=self.company, title=f"Same-time event {i}",
                  start_time=self.start, end_time=self.start + timedelta(hours=1))
            for i in range(45)
        ])
        same_day = [self.create_event(f"New event {i}", self.start) for i in range(6)]
        later = self.create_event("Later event", self.start + timedelta(days=7))
        self.create_event("Next month", self.end)

        self.client.force_authenticate(self.other_owner)
        foreign = self.create_event("Other company's event", self.start)
        self.assertEqual([event["id"] for event in self.list_month()], [foreign])
        self.assertEqual(self.client.get(f"{self.events_url}{later}/").status_code, 404)

        self.client.force_authenticate(self.owner)
        first_page = self.client.get(self.events_url)
        self.assertEqual(len(first_page.data["results"]), 20)
        self.assertNotIn(later, [event["id"] for event in first_page.data["results"]])
        monthly_ids = [event["id"] for event in self.list_month()]
        self.assertEqual(len(monthly_ids), 52)
        self.assertEqual(len(set(monthly_ids)), 52)
        self.assertEqual(monthly_ids[-7:], [*same_day, later])
        self.assertNotIn(foreign, monthly_ids)
        previous_month = self.client.get(self.events_url, {
            "start_from": (self.start - timedelta(hours=1)).isoformat(),
            "start_before": self.start.isoformat(),
        })
        self.assertEqual([event["id"] for event in previous_month.data["results"]], [old])
        self.assertEqual(Event.objects.get(pk=later).company, self.company)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_edit_delete_and_schedule_permissions_are_preserved(self):
        self.assertIn(self.client.get(self.events_url, self.range_params).status_code, (401, 403))
        self.client.force_authenticate(self.staff)
        event_id = self.create_event("Staff event", self.start)
        detail_url = f"{self.events_url}{event_id}/"
        schedule_url = f"{self.events_url}send-daily-schedule/"
        self.assertEqual(self.client.patch(detail_url, {"title": "Edit"}).status_code, 403)
        self.assertEqual(self.client.delete(detail_url).status_code, 403)
        self.assertEqual(self.client.post(schedule_url).status_code, 403)

        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.patch(detail_url, {"title": "Updated"}).status_code, 200)
        self.assertEqual(Event.objects.get(pk=event_id).title, "Updated")
        with patch("django.utils.timezone.now", return_value=self.start - timedelta(days=1)):
            schedule = self.client.post(schedule_url)
        self.assertEqual(schedule.status_code, 200, schedule.data)
        self.assertEqual(schedule.data["events_count"], 1)
        self.assertEqual(schedule.data["emails_sent"], 2)
        self.assertEqual({message.to[0] for message in mail.outbox},
                         {self.owner.email, self.staff.email})
        self.assertEqual(self.client.delete(detail_url).status_code, 204)
        self.assertFalse(Event.objects.filter(pk=event_id).exists())

    def test_invalid_month_boundary_returns_validation_error(self):
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.events_url, {"start_from": "invalid"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("start_from", response.data)

    def test_agency_deliverable_event_types_can_be_created_and_updated(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post(self.events_url, {
            "title": "BL LIVE - POSTER",
            "event_type": "poster",
            "color": "green",
            "start_time": self.start.isoformat(),
            "end_time": (self.start + timedelta(hours=1)).isoformat(),
        }, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["event_type"], "poster")

        patch_res = self.client.patch(
            f"{self.events_url}{res.data['id']}/",
            {"event_type": "video", "title": "BL LIVE - REEL"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, 200, patch_res.data)
        self.assertEqual(patch_res.data["event_type"], "video")
        self.assertEqual(patch_res.data["title"], "BL LIVE - REEL")
