// An icon setting (schema_form.html "icon"): a readonly box showing the chosen icon and its name. A click opens
// one dialog, made on the first click, with every icon of the page's Lucide in a grid: ready groups first, then all of
// them, or those a search finds. Lucide's names are PascalCase; the box and the mirror's data-lucide kebab-case.

const ICON_GROUPS = {
    'Home': 'house sofa bed bath lamp lightbulb door-open key',
    'Weather': 'sun moon cloud cloud-rain snowflake wind umbrella thermometer',
    'Time': 'calendar clock alarm-clock timer hourglass bell cake gift',
    'Energy and water': 'zap plug battery fuel flame droplets leaf recycle',
    'Travel': 'car bus train-front bike plane ship map-pin luggage',
    'Food and shopping': 'utensils coffee pizza apple wine chef-hat shopping-cart shopping-bag',
    'People and animals': 'user users baby heart smile dog cat paw-print',
    'Work and school': 'briefcase graduation-cap book-open pencil laptop mail phone folder',
    'Free time': 'music tv film gamepad-2 dumbbell volleyball camera palette',
};
const ICONS_AT_A_TIME = 120;  // more are drawn while scrolling: all at once is slow on a phone

const pascalIcon = (name) => name.trim().replace(/(^|-)([a-z0-9])/g, (_, __, c) => c.toUpperCase());
const kebabIcon = (name) => name.replace(/([A-Z])([A-Z][a-z])/g, '$1-$2').replace(/([a-z0-9])([A-Z])/g, '$1-$2')
    .replace(/([a-z])([0-9])/g, '$1-$2').toLowerCase();

function drawIcon(input) {
    const icon = window.lucide && input.value.trim() && lucide.icons[pascalIcon(input.value)];
    const preview = input.parentElement.querySelector('.icon-preview');
    preview.classList.toggle('unknown', Boolean(input.value.trim()) && !icon);
    preview.replaceChildren(...(icon ? [lucide.createElement(icon)] : []));
}
const drawIcons = () => document.querySelectorAll('[data-icon-input]').forEach(drawIcon);

let iconDialog, iconInput;  // the one dialog, and the box it was opened from
let iconsLeft = [];  // names of the last section not drawn yet

// The names, one for each icon: Lucide keeps an icon's old names too, all for the same drawing
function oneNameEach(names) {
    const seen = new Set();
    return names.filter((name) => {
        const icon = lucide.icons[pascalIcon(name)];
        return !seen.has(icon) && seen.add(icon);
    });
}

// Those with the text in their name: the name itself first, then those that start with it
function searchIcons(names, text) {
    const rank = (name) => (name === text ? 0 : name.startsWith(text) ? 1 : 2);
    return oneNameEach(names.filter((name) => name.includes(text)).sort((a, b) => rank(a) - rank(b) || a.localeCompare(b)));
}

function iconCell(name) {
    const cell = Object.assign(document.createElement('button'), { type: 'button', className: 'icon-cell', title: name });
    cell.dataset.icon = name;
    cell.setAttribute('aria-pressed', String(pascalIcon(name) === pascalIcon(iconInput.value)));
    cell.append(lucide.createElement(lucide.icons[pascalIcon(name)]), Object.assign(document.createElement('span'), { textContent: name }));
    return cell;
}

function drawMoreIcons() {
    iconDialog.querySelector('.icon-grid:last-child')?.append(...iconsLeft.splice(0, ICONS_AT_A_TIME).map(iconCell));
}

function addIconSection(title, names) {
    iconDialog.querySelector('.icon-picker-body').append(
        Object.assign(document.createElement('h3'), { textContent: title }),
        Object.assign(document.createElement('div'), { className: 'icon-grid' }));
    iconsLeft = [...names];
    drawMoreIcons();
}

function showIcons() {
    const typed = iconDialog.querySelector('input').value.trim();
    const text = typed.toLowerCase().replace(/\s+/g, '-');
    const names = Object.keys(lucide.icons).map(kebabIcon).sort();
    const body = iconDialog.querySelector('.icon-picker-body');
    body.replaceChildren();
    body.scrollTop = 0;
    iconsLeft = [];
    if (!text) {
        for (const [title, group] of Object.entries(ICON_GROUPS)) addIconSection(title, group.split(' '));
        addIconSection('All icons', oneNameEach(names));
        return;
    }
    const found = searchIcons(names, text);
    if (found.length) addIconSection(found.length === 1 ? '1 icon' : `${found.length} icons`, found);
    else body.append(Object.assign(document.createElement('p'), { className: 'icon-none',
        textContent: `No icon has “${typed}” in its name. Try another English word.` }));
}

function pickIcon(name) {
    iconInput.value = name;
    iconDialog.close();
    // As if typed: the drawing, the preview, "Reset to" and the question about unsaved changes follow
    for (const type of ['input', 'change']) iconInput.dispatchEvent(new Event(type, { bubbles: true }));
}

function makeIconDialog() {
    iconDialog = document.createElement('dialog');
    iconDialog.className = 'icon-picker';
    iconDialog.setAttribute('aria-labelledby', 'icon-picker-title');
    iconDialog.innerHTML = `
        <div class="icon-picker-head"><h2 id="icon-picker-title">Choose an icon</h2>
            <button type="button" class="btn-text icon-remove">Remove icon</button>
            <button type="button" class="icon-picker-close" aria-label="Close"><i class="fas fa-xmark" aria-hidden="true"></i></button></div>
        <div class="icon-picker-search"><input type="search" class="form-control" placeholder="Search, for example sun"
            aria-label="Search icons" autocomplete="off" autocapitalize="off" spellcheck="false"></div>
        <div class="icon-picker-body" tabindex="-1"></div>`;
    document.body.append(iconDialog);
    const body = iconDialog.querySelector('.icon-picker-body');
    iconDialog.querySelector('input').addEventListener('input', showIcons);
    iconDialog.querySelector('.icon-remove').addEventListener('click', () => pickIcon(''));
    iconDialog.querySelector('.icon-picker-close').addEventListener('click', () => iconDialog.close());
    iconDialog.addEventListener('click', (event) => {
        const cell = event.target.closest('.icon-cell');
        if (cell) pickIcon(cell.dataset.icon);
        else if (event.target === iconDialog) iconDialog.close();  // outside it
    });
    iconDialog.addEventListener('close', () => iconInput.setAttribute('aria-expanded', 'false'));
    // Escape closes this dialog only, not the module's settings behind it (admin.js)
    iconDialog.addEventListener('keydown', (event) => { if (event.key === 'Escape') event.stopPropagation(); });
    body.addEventListener('scroll', () => {
        if (iconsLeft.length && body.scrollTop + body.clientHeight > body.scrollHeight - 600) drawMoreIcons();
    });
}

function openIconPicker(input) {
    if (!window.lucide) return;
    if (!iconDialog) makeIconDialog();
    iconInput = input;
    const search = iconDialog.querySelector('input');
    search.value = '';
    iconDialog.querySelector('.icon-remove').hidden = !input.value || input.required;
    input.setAttribute('aria-expanded', 'true');
    iconDialog.showModal();
    showIcons();
    // With a finger the search waits for a tap: the keyboard would cover the icons
    (matchMedia('(hover: hover)').matches ? search : iconDialog.querySelector('.icon-picker-body')).focus();
}

document.addEventListener('click', (event) => { if (event.target.matches?.('[data-icon-input]')) openIconPicker(event.target); });
document.addEventListener('keydown', (event) => {
    if (!event.target.matches?.('[data-icon-input]') || !['Enter', ' ', 'ArrowDown'].includes(event.key)) return;
    event.preventDefault();  // Enter would save the form
    openIconPicker(event.target);
});
document.addEventListener('input', (event) => { if (event.target.matches?.('[data-icon-input]')) drawIcon(event.target); });
// The sheet, a new list item and a module's own boxes (fields.js) are swapped in; on /design they are there from the start
document.addEventListener('htmx:afterSwap', drawIcons);
window.addEventListener('load', drawIcons);
