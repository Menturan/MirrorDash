// A colour setting (schema_form.html "color"): the swatches, the browser's own colour picker and the text box
// say the same colour. Only the text box has a name, so only it is posted, and only the owner's pick writes
// to it: a saved var(), #fff or colour name stays as it is. The picker takes nothing but #rrggbb, so it shows
// what the text works out to, and stripes when the browser can't tell (empty, or a var() of the mirror's).

const colorPen = document.createElement('canvas').getContext('2d', { willReadFrequently: true });

function colorAsHex(text) {
    // A canvas ignores a colour it can't read, so an unreadable one leaves both starting colours as they were
    const [onBlack, onWhite] = ['#000000', '#ffffff'].map((start) => {
        colorPen.fillStyle = start;
        colorPen.fillStyle = text;
        return colorPen.fillStyle;
    });
    if (onBlack !== onWhite) return null;
    colorPen.clearRect(0, 0, 1, 1);
    colorPen.fillRect(0, 0, 1, 1);
    const [r, g, b] = colorPen.getImageData(0, 0, 1, 1).data;
    return '#' + [r, g, b].map((part) => part.toString(16).padStart(2, '0')).join('');
}

function followColorText(row) {
    const text = row.querySelector('.swatch-value').value.trim();
    const picker = row.querySelector('.color-picker');
    let shown = null;
    row.querySelectorAll('.color-swatch-btn').forEach((swatch) => {
        const active = swatch.dataset.value.toLowerCase() === text.toLowerCase();
        swatch.classList.toggle('active', active);
        if (active) shown = swatch.dataset.shown;  // a var() of the mirror's, which this page doesn't have
    });
    shown ??= colorAsHex(text);
    picker.classList.toggle('unknown', !shown);
    picker.value = shown || '#ffffff';
}

// As if typed: the preview, "Reset to", the question about unsaved changes and show_if follow
function writeColorText(row, value, types) {
    const box = row.querySelector('.swatch-value');
    box.value = value;
    for (const type of types) box.dispatchEvent(new Event(type, { bubbles: true }));
}

document.addEventListener('click', (event) => {
    const swatch = event.target.closest?.('.color-swatch-btn');
    if (swatch) writeColorText(swatch.closest('.swatch-row'), swatch.dataset.value, ['input', 'change']);
});
for (const type of ['input', 'change']) {
    document.addEventListener(type, (event) => {
        const row = event.target.closest?.('.swatch-row');
        if (!row) return;
        if (event.target.matches('.color-picker')) writeColorText(row, event.target.value, [type]);
        else followColorText(row);
    });
}

// The sheet, a new list item and a module's own boxes (fields.js) are swapped in
const followColorTexts = () => document.querySelectorAll('.swatch-row').forEach(followColorText);
document.addEventListener('htmx:afterSwap', followColorTexts);
followColorTexts();
