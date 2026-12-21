from app.core.storage import path_exists
import os
import json
import calendar
import re
import uuid
from datetime import datetime, timedelta, date, time as dt_time
from app.core.storage import read_json, write_json, transaction, delete_file

class CalendarManager:
    def __init__(self, state_dir):
        self.state_dir = state_dir
        self.calendar_file = os.path.join(state_dir, 'calendar.json')
        self.config_file = os.path.join(state_dir, 'schedule_config.json')

    def load_calendar(self):
        data = read_json(self.calendar_file, {})
        if not isinstance(data, dict):
            raise ValueError('Calendar data needs repair. The saved file has been preserved.')
        return data
        
    def save_calendar(self, data):
        # Merge with existing? For now, we assume we load -> modify -> save
        write_json(self.calendar_file, data)
            
    @transaction('calendar_file')
    def update_calendar(self, new_plan_json):
        """
        Updates the calendar with a new generated plan.
        new_plan_json: dict { "YYYY-MM-DD": { "breakfast": "...", ... } }
        """
        calendar = self.load_calendar()
        for day, meals in new_plan_json.items():
            for meal_type, meal in meals.items():
                self.validate_slot(day, meal_type)
                calendar.setdefault(day, {})[meal_type] = meal
        self.save_calendar(calendar)

    @transaction('calendar_file')
    def remove_meal(self, date_str, meal_type):
        """
        Removes a specific meal from a date in the calendar.
        """
        self.validate_slot(date_str, meal_type)
        calendar = self.load_calendar()
        if date_str in calendar and meal_type in calendar[date_str]:
            del calendar[date_str][meal_type]
            # If date is now empty, remove it entirely
            if not calendar[date_str]:
                del calendar[date_str]
            self.save_calendar(calendar)

    @transaction('calendar_file')
    def remove_day(self, date_str):
        """Removes an entire day's entries from the calendar."""
        calendar = self.load_calendar()
        if date_str in calendar:
            del calendar[date_str]
            self.save_calendar(calendar)

    @transaction('calendar_file')
    def migrate_active_plan_if_needed(self):
        """
        Migrates legacy active_plan.json into calendar.json if present,
        ensuring all existing meals are preserved in the single source of truth.
        """
        active_plan_path = os.path.join(self.state_dir, 'active_plan.json')
        if path_exists(active_plan_path):
            try:
                plan = read_json(active_plan_path, None)
                calendar = self.load_calendar()
                changed = False
                for day in plan.get('days', []):
                    date_str = day.get('date')
                    if not date_str:
                        continue
                    if date_str not in calendar:
                        calendar[date_str] = {}
                    for mt in self.meal_slots():
                        meal = day.get(mt)
                        if meal and isinstance(meal, dict) and meal.get('name'):
                            if mt not in calendar[date_str]:
                                calendar[date_str][mt] = {
                                    "name": meal.get('name'),
                                    "recipe_id": meal.get('recipe_id'),
                                    "source": meal.get('source', 'chef'),
                                    "ingredients": meal.get('ingredients', []),
                                    "instructions": meal.get('instructions', []),
                                    "image_url": meal.get('image_url'),
                                    "completed": meal.get('completed', False),
                                    "rating": meal.get('rating', 0)
                                }
                                changed = True
                if changed:
                    self.save_calendar(calendar)
                archived_path = os.path.join(self.state_dir, 'active_plan_archive.json')
                write_json(archived_path,plan)
                delete_file(active_plan_path)
                print("Legacy meal plan imported.")
            except Exception as e:
                print(f"Error migrating active_plan.json: {type(e).__name__}")

    def meal_slots(self):
        return read_json(self.config_file, {}).get('meal_slots', ['breakfast','lunch','dinner','snack'])

    @classmethod
    def validate_shortcuts(cls, slots):
        # A shortcut is an optional label. Entries never depend on this list.
        if not isinstance(slots, list) or any(
                not isinstance(s, str) or not re.fullmatch(r'[a-z][a-z0-9 _-]{0,59}', s)
                or s in ('date', 'constructor') or cls.is_entry(s) for s in slots
        ) or len(set(slots)) != len(slots):
            raise ValueError('Use distinct shortcut names up to 60 characters.')

    def save_slots(self, slots):
        self.validate_shortcuts(slots)
        self.save_config({**self.load_config(), 'meal_slots': slots})

    @staticmethod
    def entry_id():
        return 'entry_' + uuid.uuid4().hex

    @staticmethod
    def is_entry(key):
        return bool(isinstance(key, str) and re.fullmatch(r'entry_[0-9a-f]{32}', key))

    @staticmethod
    def validate_date(day):
        try:
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError()
        except (ValueError, TypeError):
            raise ValueError('Choose a valid calendar date.')
        return day

    @classmethod
    def validate_slot(cls, date_str, meal_type):
        cls.validate_date(date_str)
        if not isinstance(meal_type, str) or not re.fullmatch(r'[a-z][a-z0-9 _-]{0,59}', meal_type):
            raise ValueError('Choose an existing entry or add a new one.')
        if meal_type in ('date', 'constructor'):
            raise ValueError('Choose another name for this entry.')

    @staticmethod
    def check_timing(meal):
        for key in ('time', 'label'):
            if key in meal and meal[key] is None:
                meal.pop(key)
            if key in meal and not isinstance(meal[key], str):
                raise ValueError('Use text for the label and time.')
        if meal.get('time') and not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', meal['time']):
            raise ValueError('Choose a time between 00:00 and 23:59 or leave it blank.')
        if len(meal.get('label', '')) > 80:
            raise ValueError('Use up to 80 characters for the label.')
        if 'position' in meal and type(meal['position']) is not int:
            raise ValueError('Use a whole number for the position.')

    @classmethod
    def label_for(cls, key, meal):
        return meal.get('label', '' if cls.is_entry(key) else key.capitalize())

    @staticmethod
    def ordered(day):
        # Preserve insertion order on ties. A user-selected sequence takes
        # precedence over the initial chronological ordering.
        times = {'breakfast': '08:00', 'lunch': '12:00', 'snack': '15:00', 'dinner': '18:00'}
        def order(row):
            key, meal = row
            position = meal.get('position')
            return (position if type(position) is int else 10**9, meal.get('time') or times.get(key, '25:00'))
        rows = [(key, {'name': value} if isinstance(value, str) else value)
                for key, value in day.items() if isinstance(value, (dict, str)) and value]
        return sorted(rows, key=order)

    @transaction('calendar_file')
    def append(self, day, meal_data):
        key = self.entry_id()
        self.set_meal(day, key, meal_data)
        return key

    @transaction('calendar_file')
    def set_meal(self, date_str, meal_type, meal_data):
        """
        Sets or updates an individual meal slot.
        meal_data can be a dict or string name.
        """
        self.validate_slot(date_str, meal_type)
        if not isinstance(meal_data, (str, dict)):
            raise ValueError('Enter a meal name or recipe.')
        if not (meal_data if isinstance(meal_data, str) else meal_data.get('name', '')).strip():
            raise ValueError('Enter a meal name.')
        calendar = self.load_calendar()
        if date_str not in calendar:
            calendar[date_str] = {}
        if isinstance(meal_data, str):
            meal_data = {"name": meal_data, "source": "chef", "completed": False}
        elif isinstance(meal_data, dict):
            if "completed" not in meal_data:
                meal_data["completed"] = False
        if not isinstance(meal_data['completed'], bool):
            raise ValueError('Completed must be true or false.')
        self.check_timing(meal_data)
        calendar[date_str][meal_type] = meal_data
        self.save_calendar(calendar)
        return True

    @staticmethod
    def swap_entries(first, second):
        """Exchange dish content while retaining each position, time and label."""
        def in_place(content, place):
            result = dict(content)
            for field in ('time', 'label', 'position'):
                result.pop(field, None)
                if field in place:
                    result[field] = place[field]
            return result
        return in_place(second, first), in_place(first, second)

    @transaction('calendar_file')
    def swap_meals(self, date1, meal_type1, date2, meal_type2):
        """Swaps two meal slots between dates/types."""
        self.validate_slot(date1, meal_type1)
        self.validate_slot(date2, meal_type2)
        calendar = self.load_calendar()
        meal1 = calendar.get(date1, {}).get(meal_type1)
        meal2 = calendar.get(date2, {}).get(meal_type2)

        if meal1 and meal2:
            one = meal1 if isinstance(meal1, dict) else {'name': meal1}
            two = meal2 if isinstance(meal2, dict) else {'name': meal2}
            calendar[date1][meal_type1], calendar[date2][meal_type2] = self.swap_entries(one, two)
            self.save_calendar(calendar)
            return True

        if date1 not in calendar:
            calendar[date1] = {}
        if meal2:
            calendar[date1][meal_type1] = meal2
        elif meal_type1 in calendar[date1]:
            del calendar[date1][meal_type1]

        if date2 not in calendar:
            calendar[date2] = {}
        if meal1:
            calendar[date2][meal_type2] = meal1
        elif meal_type2 in calendar[date2]:
            del calendar[date2][meal_type2]

        for d in [date1, date2]:
            if d in calendar and not calendar[d]:
                del calendar[d]

        self.save_calendar(calendar)
        return True

    @transaction('calendar_file')
    def mark_meal_completed(self, date_str, meal_type, completed=True):
        """Marks a meal slot as completed (cooked) and logs to history."""
        self.validate_slot(date_str, meal_type)
        if not isinstance(completed, bool):
            raise ValueError('Completed must be true or false.')
        calendar = self.load_calendar()
        if date_str in calendar and meal_type in calendar[date_str]:
            meal = calendar[date_str][meal_type]
            if isinstance(meal, dict):
                was_completed = meal.get('completed', False)
                meal['completed'] = completed
                self.save_calendar(calendar)
                if completed and not was_completed:
                    self._log_meal_to_history(date_str, meal_type, meal)
                return True
        return False

    def _log_meal_to_history(self, date_str, meal_type, meal):
        history_path = os.path.join(self.state_dir, 'history.json')
        history = read_json(history_path, [])
        if not isinstance(history, list): raise ValueError('Meal history needs repair. The saved file has been preserved.')

        entry = {
            "date": date_str,
            "summary": f"Cooked {meal.get('name', 'Meal')}",
            "meals": [{
                "name": meal.get('name'),
                "rating": meal.get('rating', 0),
                "source": meal.get('source', 'chef'),
                "scheduled_date": date_str,
                "meal_type": meal_type,
                "label": self.label_for(meal_type, meal), "time": meal.get('time'),
                "recipe_id": meal.get('recipe_id'),
                "ingredients": meal.get('ingredients', []),
                "instructions": meal.get('instructions', [])
            }]
        }
        already_logged = any(m.get('scheduled_date') == date_str and m.get('meal_type') == meal_type and m.get('name') == meal.get('name') for h in history for m in h.get('meals', []))
        if already_logged:
            return
        history.append(entry)
        write_json(history_path, history)

    def get_upcoming_meals(self, start_date=None, days_ahead=30):
        """
        Returns a sorted list of upcoming meals from start_date (default today)
        up to days_ahead into the future.
        """
        self.migrate_active_plan_if_needed()
        calendar = self.load_calendar()
        today = datetime.now().date()
        if not start_date:
            start_date = today
        elif isinstance(start_date, str):
            try:
                start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
            except:
                start_date = today
        elif isinstance(start_date, datetime):
            start_date = start_date.date()

        end_date = start_date + timedelta(days=days_ahead) if days_ahead is not None else None

        upcoming = []
        sorted_dates = sorted(calendar.keys())
        for d_str in sorted_dates:
            try:
                d_obj = datetime.strptime(d_str, "%Y-%m-%d").date()
            except:
                continue
            if d_obj < start_date or (end_date is not None and d_obj > end_date):
                continue

            day_data = calendar[d_str]
            if not isinstance(day_data, dict):
                continue

            for mt, meal in self.ordered(day_data):
                if meal and isinstance(meal, dict) and meal.get('name'):
                    upcoming.append({
                        "date": d_str,
                        "date_obj": d_obj,
                        "day_name": d_obj.strftime("%A"),
                        "date_formatted": d_obj.strftime("%a, %b %d"),
                        "meal_type": mt,
                        "meal_title": self.label_for(mt, meal) or 'Anytime',
                        "label": self.label_for(mt, meal),
                        "time": meal.get('time') or '',
                        "name": meal.get('name'),
                        "recipe_id": meal.get('recipe_id'),
                        "source": meal.get('source', 'chef'),
                        "ingredients": meal.get('ingredients', []),
                        "instructions": meal.get('instructions', []),
                        "image_url": meal.get('image_url'),
                        "completed": meal.get('completed', False),
                        "rating": meal.get('rating', 0),
                        "is_today": (d_obj == today),
                        "meal": meal
                    })
        return upcoming

    def load_config(self):
        if path_exists(self.config_file):
            try:
                data = read_json(self.config_file, None)
                if isinstance(data, dict):
                    data['schedule_enabled'] = False
                    return data
            except Exception as e:
                print(f"Schedule settings could not be loaded ({type(e).__name__}).")
        # Default fallback
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        today_name = datetime.now().strftime("%A")
        return {
            "duration_days": 3,
            "schedule_enabled": False,
            "schedule": {d: {"breakfast": True, "lunch": True, "dinner": True} for d in days},
            "view_mode": "work_week",
            "run_day": today_name,
            "run_time": "10:00"
        }
    
    def save_config(self, config):
        write_json(self.config_file, config)

    def get_next_run_dt(self):
        """Calculates the next run datetime based on current config."""
        try:
            config = self.load_config()
            run_day = config.get('run_day', 'Sunday').strip()
            run_time = config.get('run_time', '10:00')
            
            # --- DATE PARSING LOGIC ---
            # 1. Try to parse as ISO Date (YYYY-MM-DD)
            try:
                next_run_date = datetime.strptime(run_day, "%Y-%m-%d").date()
                h, m = map(int, run_time.split(':'))
                next_run_dt = datetime.combine(next_run_date, dt_time(h, m))
                
                # If the ISO date is strictly in the past (more than 24h old), 
                # fall back to recurring logic based on that day's name.
                if next_run_dt < datetime.now() - timedelta(hours=24):
                    raise ValueError("Date is in the past")
                return next_run_dt
            except ValueError:
                # 2. Fallback to Day Name Logic
                # If run_day was an ISO date, try to get its day name
                try:
                    passed_date = datetime.strptime(run_day, "%Y-%m-%d")
                    run_day = passed_date.strftime("%A")
                except:
                    run_day = run_day.title()

                days_map = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
                if run_day not in days_map:
                    run_day = "Monday"
                    
                target_day_idx = days_map.index(run_day)
                
                now = datetime.now()
                current_day_idx = now.weekday()
                
                days_ahead = target_day_idx - current_day_idx
                if days_ahead < 0:
                    days_ahead += 7
                elif days_ahead == 0:
                    # Keep today as the run day even if the time has passed
                    # This ensures Today stays in the planning window (green) for the whole day
                    days_ahead = 0
                         
                next_run_date = now.date() + timedelta(days=days_ahead)
                h, m = map(int, run_time.split(':'))
                next_run_dt = datetime.combine(next_run_date, dt_time(h, m))
                return next_run_dt
            
            # For the purpose of the planning horizon, if today is the Run Day, we start today.
            # We only jump to next week if the target day is strictly in the past of the current week.
            # (days_ahead < 0 already handled this by adding 7)
            # This ensures that on Friday (Run Day), Friday stays green all day.
            
            return next_run_dt
        except Exception as e:
            print(f"CalendarManager Error: Failed to calculate next run: {type(e).__name__}")
            return None

    def get_days_for_view(self, ref_date, view_mode, next_run_dt=None, duration_override=None, local_today=None):
        """
        Generates a list of day objects for the requested view mode.
        Past dates (< today) sourced from history.json.
        Future dates (>= today) sourced from calendar.json.
        """
        import calendar
        
        # Ensure date object
        if isinstance(ref_date, datetime):
            ref_date = ref_date.date()
            
        today = local_today or datetime.now().date()
        year = ref_date.year
        month = ref_date.month
        
        # 1. Load Calendar (Future Source)
        calendar_events = self.load_calendar()
        
        # 2. Load History (Past Source)
        history_events = {}
        history_path = os.path.join(self.state_dir, 'history.json')
        if path_exists(history_path):
            try:
                hist_data = read_json(history_path, None)
                for entry in hist_data:
                    for m in entry.get('meals', []):
                        d = m.get('scheduled_date')
                        mt = m.get('meal_type')
                        if d and mt:
                            if d not in history_events:
                                history_events[d] = {}
                            history_events[d][mt] = {'name': m.get('name'), 'recipe_id': m.get('recipe_id'), 'source': m.get('source'), 'rating': m.get('rating'), 'completed': True, 'history_only': True, 'label': self.label_for(mt, m), 'time': m.get('time')}
            except Exception as e:
                print(f"Error loading history for calendar: {type(e).__name__}")
        
        # Determine Plan Window (Visual only)
        config = self.load_config()
        duration = duration_override if duration_override is not None else config.get('duration_days', 3)
        schedule_enabled = config.get('schedule_enabled', True)
        
        if not next_run_dt:
            next_run_dt = self.get_next_run_dt()
            
        if next_run_dt:
            start_plan = next_run_dt.date()
        else:
            start_plan = today + timedelta(days=1)
            
        if schedule_enabled and next_run_dt:
            plan_window_dates = set(
                (start_plan + timedelta(days=i)).strftime("%Y-%m-%d") 
                for i in range(duration)
            )
        else:
            plan_window_dates = set()

        cal = calendar.Calendar(firstweekday=0)
        dates_to_show = []

        if view_mode == 'month':
            dates_to_show = list(cal.itermonthdates(year, month))
        elif view_mode == 'week':
            dates_to_show = [ref_date + timedelta(days=i) for i in range(7)]
        elif view_mode == 'work_week':
            dates_to_show = [ref_date + timedelta(days=i) for i in range(5)]
        elif view_mode == '3day':
            dates_to_show = [ref_date + timedelta(days=i) for i in range(3)]
        elif view_mode == 'day':
            dates_to_show = [ref_date]
        elif view_mode == 'planning':
            # SPECIAL MODE: Show ONLY the days in the planning horizon based on START DATE
            # If start_plan is today/future, show from start_plan.
            # If we are viewing a past date, this mode behaves like 'week' unless specified.
            # But typically 'planning' implies looking at the upcoming partial horizon.
            dates_to_show = [ref_date + timedelta(days=i) for i in range(duration)]
        else:
            dates_to_show = list(cal.itermonthdates(year, month))

        calendar_days = []
        for date_obj in dates_to_show:
            date_str = date_obj.strftime("%Y-%m-%d")
            day_name = date_obj.strftime("%A")
            
            in_month = (date_obj.month == month)
            
            # SOURCE SELECTION
            if date_obj < today:
                # Past -> History
                raw_content = {**history_events.get(date_str, {}), **calendar_events.get(date_str, {})}
            else:
                # Future/Today -> Calendar
                raw_content = calendar_events.get(date_str, {})
            
            content = {key: {**meal, 'label': self.label_for(key, meal)}
                       for key, meal in self.ordered(raw_content) if meal.get('name')}

            day_data = {
                "date_obj": date_obj,
                "date_iso": date_str,
                "date_num": date_obj.day,
                "date_str": date_str,
                "day_name": day_name,
                "is_today": (date_str == today.strftime("%Y-%m-%d")),
                "in_month": in_month,
                "in_plan_window": (date_str in plan_window_dates),
                "content": content
            }
            calendar_days.append(day_data)
            
        return calendar_days

    def get_navigation_info(self, ref_date, view_mode, duration=4):
        """
        Calculates prev_date, next_date, and formatted date_range_label
        according to the active view distance:
        1D (day) -> 1 day
        3D (3day) -> 3 days
        5D (work_week) -> 5 days
        1W (week) -> 7 days
        1M (month) -> 1 calendar month
        planning -> duration days
        """
        from datetime import date
        if isinstance(ref_date, datetime):
            ref_date = ref_date.date()
        elif isinstance(ref_date, str):
            try:
                ref_date = datetime.strptime(ref_date, "%Y-%m-%d").date()
            except:
                ref_date = datetime.now().date()
                
        today = datetime.now().date()
        year = ref_date.year
        month = ref_date.month

        if view_mode == 'day':
            prev_date = ref_date - timedelta(days=1)
            next_date = ref_date + timedelta(days=1)
            date_range_label = ref_date.strftime("%A, %b %d, %Y")
        elif view_mode == '3day':
            prev_date = ref_date - timedelta(days=3)
            next_date = ref_date + timedelta(days=3)
            end_date = ref_date + timedelta(days=2)
            date_range_label = f"{ref_date.strftime('%b %d')} – {end_date.strftime('%b %d, %Y')}"
        elif view_mode == 'work_week':
            prev_date = ref_date - timedelta(days=5)
            next_date = ref_date + timedelta(days=5)
            end_date = ref_date + timedelta(days=4)
            date_range_label = f"{ref_date.strftime('%b %d')} – {end_date.strftime('%b %d, %Y')}"
        elif view_mode == 'week':
            prev_date = ref_date - timedelta(days=7)
            next_date = ref_date + timedelta(days=7)
            end_date = ref_date + timedelta(days=6)
            date_range_label = f"{ref_date.strftime('%b %d')} – {end_date.strftime('%b %d, %Y')}"
        elif view_mode == 'month':
            if month == 1:
                prev_date = date(year - 1, 12, 1)
            else:
                prev_date = date(year, month - 1, 1)
            if month == 12:
                next_date = date(year + 1, 1, 1)
            else:
                next_date = date(year, month + 1, 1)
            date_range_label = ref_date.strftime("%B %Y")
        elif view_mode == 'planning':
            prev_date = ref_date - timedelta(days=duration)
            next_date = ref_date + timedelta(days=duration)
            end_date = ref_date + timedelta(days=max(0, duration - 1))
            date_range_label = f"{ref_date.strftime('%b %d')} – {end_date.strftime('%b %d, %Y')}"
        else:
            prev_date = ref_date - timedelta(days=7)
            next_date = ref_date + timedelta(days=7)
            date_range_label = ref_date.strftime("%B %Y")

        return {
            "prev_date": prev_date.strftime("%Y-%m-%d"),
            "next_date": next_date.strftime("%Y-%m-%d"),
            "ref_date": ref_date.strftime("%Y-%m-%d"),
            "date_range_label": date_range_label,
            "month_name": ref_date.strftime("%B"),
            "year": year,
            "today_date": today.strftime("%Y-%m-%d")
        }

    def active_plan_exists(self):
        """Checks if there are upcoming meals scheduled in calendar.json or legacy active_plan."""
        if path_exists(os.path.join(self.state_dir, 'active_plan.json')):
            return True
        return len(self.get_upcoming_meals(date.today(), days_ahead=30)) > 0

    def get_default_start_date(self, scheduled_run_dt=None):
        """
        Logic for default start date:
        1. If scheduled_run_dt exists and enabled -> use that date (normalized to date only)
        2. Else, find the last meal in calendar.json and use last_date + 1 day
        3. Else, use today + 1 day (Tomorrow)
        """
        config = self.load_config()
        today = datetime.now().date()
        
        # 1. Check Scheduled Run
        if scheduled_run_dt and config.get('schedule_enabled', True):
            return scheduled_run_dt.date()
            
        # 2. Check Last Meal
        calendar = self.load_calendar()
        if calendar:
            try:
                # Find the latest date string "YYYY-MM-DD"
                dates = [datetime.strptime(d, "%Y-%m-%d").date() for d in calendar.keys()]
                if dates:
                    last_date = max(dates)
                    return max(today + timedelta(days=1), last_date + timedelta(days=1))
            except Exception as e:
                print(f"Error finding last meal: {type(e).__name__}")
                
        # 3. Fallback
        return today + timedelta(days=1)
