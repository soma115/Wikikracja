from datetime import datetime

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from events.dashboard import get_context as get_events_dashboard_context
from events.models import Event


class CalendarPartialEmptyDayTest(TestCase):
    """Puste dni w _calendar_partial.html powinny być klikalne (data-day + link do events:list)."""

    def setUp(self):
        self.user = User.objects.create_user(username='testowy', password='pass')
        self.client.login(username='testowy', password='pass')
        # Czerwiec 2026: dzień 10 na pewno nie ma eventów w domyślnej konfiguracji
        self.cal_url = reverse('events:calendar') + '?month=2026-06'

    def test_day_with_events_has_data_day_attribute(self):
        """Baseline: dzień z eventem ma data-day."""
        Event.objects.create(title='Wydarzenie', start_date=timezone.make_aware(datetime(2026, 6, 15, 10, 0)), frequency='once')
        response = self.client.get(self.cal_url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-day="2026-06-15"')

    def test_empty_day_has_data_day_attribute(self):
        """Dzień bez eventów ma atrybut data-day."""
        response = self.client.get(self.cal_url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-day="2026-06-10"')

    def test_empty_day_is_link_to_events_list(self):
        """Dzień bez eventów jest linkiem do strony eventów z kotwicą dnia."""
        response = self.client.get(self.cal_url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        events_url = reverse('events:list')
        self.assertContains(response, f'href="{events_url}?month=2026-06#day-2026-06-10"')

    def test_previous_and_next_months_cross_year_boundary(self):
        response = self.client.get(reverse('events:calendar') + '?month=2026-01', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertContains(response, 'data-month="2025-12"')
        self.assertContains(response, 'data-month="2026-02"')

    def test_events_list_month_navigation_uses_list_links(self):
        response = self.client.get(reverse('events:list'), {'month': '2026-01'})
        events_url = reverse('events:list')
        self.assertContains(response, f'href="{events_url}?month=2025-12"')
        self.assertContains(response, f'href="{events_url}?month=2026-02"')
        self.assertNotContains(response, 'data-month="2025-12"')

    def test_year_picker_selects_requested_year(self):
        response = self.client.get(reverse('events:list'), {'month': '2026-06'})
        self.assertContains(response, '<select class="tw-cal-year-select"')
        self.assertContains(response, 'name="month"')
        self.assertContains(response, '<option value="2026-06" selected>')
        self.assertContains(response, '<option value="2027-06">')

    def test_dashboard_event_list_and_calendar_partial_share_month_context(self):
        month = '2026-06'
        Event.objects.create(title='Shared calendar event', start_date=timezone.make_aware(datetime(2026, 6, 15, 10)), frequency='once')

        list_response = self.client.get(reverse('events:list'), {'month': month})
        partial_response = self.client.get(reverse('events:calendar'), {'month': month}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        dashboard_context = get_events_dashboard_context(self.user, month)

        for key in ('cal_weeks', 'cal_year', 'cal_month', 'cal_first_day', 'prev_month', 'next_month'):
            with self.subTest(key=key):
                self.assertEqual(list_response.context[key], partial_response.context[key])
                self.assertEqual(list_response.context[key], dashboard_context[key])

    def test_recurring_event_is_not_shown_before_its_start_month(self):
        Event.objects.create(title='Future recurring event', start_date=timezone.make_aware(datetime(2026, 7, 15, 10)), frequency='monthly')
        response = self.client.get(self.cal_url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertNotContains(response, 'Future recurring event')
