// A schema slider's number box (schema_form.html "slider"): typing moves the range, moving the range fills the box.
// Only the range has a name, so only it is posted, and reset.js and the preview see only its input events.
// The browser clamps and snaps a range's value to min, max and step, so the box just hands its text over. At the
// minimum a min_label ("Auto") shows as the box's placeholder: the box is empty, and emptied it means the minimum.

function sliderBoxText(range, box) {
    return box.dataset.minLabel && Number(range.value) === Number(range.min) ? '' : range.value;
}

document.addEventListener('input', (event) => {
    const target = event.target;
    const row = target.closest?.('.range-row');
    if (!row) return;
    const range = row.querySelector('input[type=range]');
    const box = row.querySelector('.range-number');
    if (target === range) {
        if (!box.typing) box.value = sliderBoxText(range, box);  // not under the fingers of someone typing
    } else if (target === box && !box.validity.badInput) {
        range.value = box.value === '' ? range.min : box.value;
        box.typing = true;
        range.dispatchEvent(new Event('input', {bubbles: true}));
        box.typing = false;
    }
});

// Leaving the box shows what the range took: a clamped or snapped number, or the placeholder
document.addEventListener('change', (event) => {
    const box = event.target;
    if (box.matches?.('.range-number')) box.value = sliderBoxText(box.closest('.range-row').querySelector('input[type=range]'), box);
});
