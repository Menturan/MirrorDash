// A day of the year's two drop-downs (schema_form.html "month_day", "format": "month-day"). Only the hidden input
// beside them has a name: "MM-DD" once both are chosen, else "". Its input and change events are what the preview,
// show_if, reset and the row summaries follow, and an input event from elsewhere (reset.js) moves the drop-downs.
// Rows are renumbered when they move, so the parts are found by where they sit, never by an id.

let writingMonthDay = false;

const monthDayParts = (box) => ['[data-month-day]', '[data-day]', '[data-month]'].map((part) => box.querySelector(part));

// Days the month doesn't have are left out (2000 is a leap year: 29 February stays); half a date asks for the rest
function tidyMonthDay(box) {
    const [, day, month] = monthDayParts(box);
    const last = month.value ? new Date(2000, Number(month.value), 0).getDate() : 31;
    for (const option of day.options) option.disabled = option.hidden = Number(option.value) > last;
    if (Number(day.value) > last) day.value = String(last);
    const required = 'required' in box.dataset;
    day.required = required || Boolean(month.value);
    month.required = required || Boolean(day.value);
}

document.addEventListener('change', (event) => {
    if (!event.target.matches?.('.month-day select')) return;
    const box = event.target.closest('.month-day');
    const [value, day, month] = monthDayParts(box);
    if (value.value && !(day.value && month.value)) day.value = month.value = '';  // one move clears a whole date
    tidyMonthDay(box);
    value.value = day.value && month.value ? `${month.value}-${day.value}` : '';
    writingMonthDay = true;  // half a date writes "": not to be read back into the drop-downs
    for (const type of ['input', 'change']) value.dispatchEvent(new Event(type, {bubbles: true}));
    writingMonthDay = false;
});

document.addEventListener('input', (event) => {
    if (writingMonthDay || !event.target.matches?.('[data-month-day]')) return;
    const box = event.target.closest('.month-day');
    const [value, day, month] = monthDayParts(box);
    const [monthNumber = '', dayNumber = ''] = value.value.split('-');
    month.value = monthNumber;
    day.value = dayNumber;
    tidyMonthDay(box);
});

// The module sheet's form is novalidate, so half a date is stopped here and shown as the server's errors are
document.addEventListener('htmx:beforeRequest', (event) => {
    const form = event.detail.elt;
    if (!form.matches?.('form.module-config-form')) return;
    const half = [...form.querySelectorAll('.month-day')].map(monthDayParts)
        .filter(([, day, month]) => !day.matches(':disabled') && Boolean(day.value) !== Boolean(month.value));
    if (!half.length) return;
    event.preventDefault();
    showFieldErrors(form, Object.fromEntries(half.map(([value]) => [value.name, 'Choose both a day and a month.'])));
});
