// On a phone (up to 600 px) an open list item is a page of its own (admin.css "A list item as a page"): the card
// gets .item-page and its form (or /design's card) .has-item-page, the CSS hides the rest, the list's back
// button closes the item. Only the CSS hides; every field stays in the form and is still sent.

const phone = matchMedia('(max-width: 600px)');
const rootOf = (card) => card.closest('form, .component-card');

function enterItemPage(card) {
    const root = rootOf(card);
    if (!phone.matches || !root || !card.open || card.parentElement.closest('.array-item-card') || root.querySelector('.item-page')) return;
    card.classList.add('item-page');
    root.classList.add('has-item-page');
    const active = document.activeElement;  // a field the sheet's error check focused stays the focus
    if (card.contains(active)) active.scrollIntoView({ block: 'center' });
    else {
        card.closest('.form-group')?.querySelector('.item-page-back')?.scrollIntoView({ block: 'start' });
        card.querySelector(':scope > summary').focus({ preventScroll: true });
    }
}

function leaveItemPage(card) {
    const root = rootOf(card);
    card.classList.remove('item-page');
    root?.classList.toggle('has-item-page', !!root.querySelector('.item-page'));
    card.querySelector(':scope > summary').focus({ preventScroll: true });
    card.scrollIntoView({ block: 'nearest' });
}

// toggle doesn't bubble
document.addEventListener('toggle', (event) => {
    const card = event.target;
    if (!card.classList?.contains('array-item-card')) return;
    if (card.open) enterItemPage(card);
    else if (card.classList.contains('item-page')) leaveItemPage(card);
}, true);

// A new item arrives open (Add …); a toggle may not fire for one that is inserted open
document.body.addEventListener('htmx:afterSwap', (event) => {
    event.target.closest?.('.array-items-container')?.querySelectorAll(':scope > .array-item-card[open]').forEach(enterItemPage);
});

document.addEventListener('click', (event) => {
    const back = event.target.closest?.('.item-page-back');
    if (back) back.closest('.form-group').querySelector('.item-page').open = false;
    else if (event.target.closest?.('.item-page > summary')) event.preventDefault();  // only the back button closes the page
});
