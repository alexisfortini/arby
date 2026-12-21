"""Planning horizons may cross a month boundary and need no scheduled run."""
from datetime import date, datetime, timedelta
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app.core.calendar_manager import CalendarManager


class PlanningViewTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.manager = CalendarManager(folder.name)
        self.start = date(2026, 12, 30)

    def test_planning_uses_configured_duration_or_override(self):
        with patch.object(self.manager, 'load_config', return_value={'duration_days': 4, 'schedule_enabled': False}):
            for override, expected in [(None, 4), (6, 6), (1, 1)]:
                with self.subTest(override=override):
                    days = self.manager.get_days_for_view(
                        self.start, 'planning', duration_override=override, local_today=self.start)
                    self.assertEqual([day['date_obj'] for day in days],
                                     [self.start + timedelta(days=i) for i in range(expected)])
                    self.assertFalse(any(day['in_plan_window'] for day in days))

    def test_schedule_highlights_only_the_matching_days(self):
        with patch.object(self.manager, 'load_config', return_value={'duration_days': 3, 'schedule_enabled': True}):
            days = self.manager.get_days_for_view(self.start, 'planning', local_today=self.start,
                                                  next_run_dt=datetime(2027, 1, 1, 10))
        self.assertEqual(days[0]['date_iso'], '2026-12-30')
        self.assertEqual([day['in_plan_window'] for day in days], [False, False, True])
