// Keeps a wide card from lying over the cards beside it (ARCHITECTURE #10). The regions are placed one by one
// (style.css), so a full-width card at the bottom center would cover the bottom corners. In the top and the
// bottom band the cards are laid out from the edge inward, the first card of each column, then the second, and
// so on, the widest first. A card that would lie over one already there gets a margin that moves it past it.
// The cards are measured, not judged by their Width setting: nothing moves while no card reaches another's.
// The admin page's screen map draws the same order (features/modules/screen_map.py band_rows).
// ponytail: the middle band grows from the screen's middle both ways, so it is left as it is.
function layoutBand(edge, margin) {
    const columns = ['left', 'center', 'right'].map(column => document.getElementById(`${edge}_${column}`));
    const gap = parseFloat(getComputedStyle(columns[0]).rowGap) || 0;
    const scale = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--screen-scale')) || 1;
    const cards = columns.flatMap((column, i) => [...column.children].filter(el => el.getClientRects().length)
        .map((el, place) => ({ el, column: i, place, box: el.getBoundingClientRect() })));
    cards.sort((a, b) => a.place - b.place || b.box.width - a.box.width);

    const beside = (a, b) => a.left < b.right - 1 && b.left < a.right - 1;  // a pixel's overlap is rounding
    const next = [0, 0, 0];  // where each column's next card starts by itself, from the edge
    const placed = [];
    for (const { el, column, box } of cards) {
        const start = Math.max(next[column], ...placed.filter(other => beside(box, other.box)).map(other => other.end));
        if (start > next[column]) el.style[margin] = `${(start - next[column]) / scale}px`;  // the card's lengths are zoomed
        next[column] = start + box.height + gap;
        placed.push({ box, end: next[column] });
    }
}

let bandFrame = 0;
function layoutBands() {
    cancelAnimationFrame(bandFrame);
    bandFrame = requestAnimationFrame(() => {
        // Every card, also one that has left its band since
        document.querySelectorAll('[data-module], .carousel-group-container').forEach(el => { el.style.marginTop = el.style.marginBottom = ''; });
        layoutBand('top', 'marginTop');
        layoutBand('bottom', 'marginBottom');
    });
}

// Again when a card changes size (its content, its settings, hidden by a schedule or privacy mode), comes, goes
// or changes places. A margin changes no card's own size, so this does not loop.
const bandSizes = new ResizeObserver(layoutBands);
const bandCards = new MutationObserver(records => {
    records.forEach(record => record.addedNodes.forEach(node => node.nodeType === 1 && bandSizes.observe(node)));
    layoutBands();
});
document.querySelectorAll('.region.top, .region.bottom').forEach(region => bandCards.observe(region, { childList: true }));
