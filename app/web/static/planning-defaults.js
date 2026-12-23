(() => {
  const form = document.getElementById('weeklyDefaults');
  const status = document.getElementById('draftWeekStatus');
  form.addEventListener('input', () => { status.textContent = ''; });
  document.getElementById('draftWeek').addEventListener('click', () => {
    if (!form.reportValidity()) return;
    const start = form.dataset.start;
    const days = form.elements.duration_days.valueAsNumber;
    const week = form.querySelectorAll('fieldset[data-day]');
    // The calendar uses local date strings and a Monday-first week.
    const first = (new Date(start + 'T00:00:00Z').getUTCDay() + 6) % 7;
    const schedule = [];
    for (let i = 0; i < Math.min(days, 7); i++) {
      const day = week[(first + i) % 7];
      const meals = Array.from(day.querySelectorAll('[data-slot]:checked'), input => input.dataset.slot);
      if (meals.length) schedule.push({day: day.dataset.day, meals: meals.join(', ')});
    }
    if (!schedule.length) {
      status.textContent = 'Select a meal within the date range or increase the number of days.';
      return;
    }
    const range = `${days} ${days === 1 ? 'day' : 'days'} starting ${start}`;
    // Uniform days use the built-in planner's wording. A multi-line list
    // would be interpreted as a pasted recipe or existing plan.
    if (schedule.length === Math.min(days, 7) && schedule.every(row => row.meals === schedule[0].meals)) {
      window.sendAssistantPrompt(`Plan ${schedule[0].meals} for ${range}.`);
    } else {
      const pattern = schedule.map(row => `${row.day} (${row.meals})`).join(', ');
      window.sendAssistantPrompt(`Help me plan ${range}. Keep existing entries and add meals only on these days each week — ${pattern}.`);
    }
  });
})();
