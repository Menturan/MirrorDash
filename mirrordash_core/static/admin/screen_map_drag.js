// Drag and drop on the screen map (features/modules/templates/screen_map.html): a module lands where the line
// shows, above or below the tile it is dropped on, or in the empty place of a row. A wide one, which has a row of
// its own, lands above or below a whole row. The "Move to" menu and the arrows are the keyboard's way. A mouse
// drags the whole tile (HTML5 drag and drop); a finger drags it by its grip (pointer events), as a touch on the
// rest of the tile scrolls the page. Delegated on the document: htmx redraws the map after every move.
let dragged = null;  // the tile
const wide = element => Number(element.closest('.mirror-pane').dataset.wide);  // screen_map.py WIDE

// The element whose box is nearest to the point, so a gap between two belongs to one of them
function nearest(elements, x, y) {
    const away = el => {
        const box = el.getBoundingClientRect();
        return Math.hypot(Math.max(box.left - x, x - box.right, 0), Math.max(box.top - y, y - box.bottom, 0));
    };
    return [...elements].sort((a, b) => away(a) - away(b))[0];
}

// Where a drop at this point would go: {values: the move request's, mark: the element to mark, edge: the line's};
// null outside the map or on itself. The order runs from the screen's edge inward: at the bottom, above is after.
function dropPlace(element, x, y) {
    const band = dragged && element?.closest?.('.mirror-band');
    if (!band) return null;
    const row = nearest(band.querySelectorAll('.mirror-row'), x, y);
    const slot = row.matches('.mirror-slot') ? row : nearest(row.children, x, y);
    const [edge, column] = slot.dataset.position.split('_');
    const isWide = column && Number(dragged.dataset.width) >= wide(band);
    const tile = isWide ? null : element.closest('.mirror-tile[data-instance]');
    const mark = isWide ? row : tile || slot;
    if (tile === dragged || (row === slot && row.contains(dragged))) return null;

    let position = slot.dataset.position;
    if (isWide) {
        position = `${edge}_${dragged.dataset.position.split('_')[1] || column}`;  // only past rows: "Move to" changes its column
    } else if (row === slot && column) {  // beside a wide card: the column under the pointer
        const box = band.getBoundingClientRect();
        position = `${edge}_${['left', 'center', 'right'][Math.min(Math.floor((x - box.left) / box.width * 3), 2)]}`;
    }
    if (!row.dataset.last) return { values: { position }, mark };  // nothing in the band
    if (!isWide && !tile && row !== slot) return { values: { position, after: row.dataset.last }, mark };

    const box = mark.getBoundingClientRect();
    const above = y < box.top + box.height / 2;
    const after = above === (edge === 'bottom');
    const beside = tile ? tile.dataset.instance : after ? row.dataset.last : row.dataset.first;
    return { values: { position, [after ? 'after' : 'before']: beside }, mark, edge: above ? 'drop-above' : 'drop-below' };
}

function markDropPlace(place) {
    document.querySelectorAll('.drop-target, .drop-above, .drop-below').forEach(el => el.classList.remove('drop-target', 'drop-above', 'drop-below'));
    place?.mark.classList.add(place.edge || 'drop-target');
}

function startDrag(tile) {
    dragged = tile;
    tile.classList.add('dragging');
}

function drop(place) {
    const url = `/admin/panels/modules/move?instance_id=${encodeURIComponent(dragged.dataset.instance)}`;
    htmx.ajax('POST', url, { values: place.values, swap: 'none' });
}

function endDrag() {
    dragged = null;
    document.querySelectorAll('.mirror-tile.dragging').forEach(el => el.classList.remove('dragging'));
    markDropPlace(null);
}

// The mouse
document.addEventListener('dragstart', event => {
    const tile = event.target.closest?.('.mirror-tile[data-instance]');
    if (!tile) return;
    if (!matchMedia('(pointer: fine)').matches) return event.preventDefault();  // iOS starts a drag of the whole tile on a long press; a finger drags by the grip
    startDrag(tile);
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', tile.dataset.instance);  // Firefox starts no drag without data
});

document.addEventListener('dragover', event => {
    const place = dropPlace(event.target, event.clientX, event.clientY);
    if (place) event.preventDefault();  // allows the drop
    markDropPlace(place);
});

document.addEventListener('drop', event => {
    const place = dropPlace(event.target, event.clientX, event.clientY);
    if (!place) return;
    event.preventDefault();
    drop(place);
    endDrag();  // the move redraws the map, and a tile that is gone can't tell the document that its drag ended
});

document.addEventListener('dragend', endDrag);

// The finger
let finger = null;  // { id, startY, x, y } while it drags
const SCROLL_EDGE = 150;  // px from the top or bottom of the window, where the page scrolls along: more than a phone's tab bar

const underFinger = () => dropPlace(document.elementFromPoint(finger.x, finger.y), finger.x, finger.y);

function followFinger() {
    if (!finger) return;
    const over = Math.min(finger.y - SCROLL_EDGE, 0) || Math.max(finger.y - (window.innerHeight - SCROLL_EDGE), 0);
    // Only the way it has moved: a tile picked up near an edge doesn't start scrolling away from it
    if (over * (finger.y - finger.startY) > 0) window.scrollBy(0, over / 10);
    markDropPlace(underFinger());
    requestAnimationFrame(followFinger);
}

// Safari would otherwise start its own long press and drag of the tile
document.addEventListener('touchstart', event => {
    if (event.target.closest?.('.mirror-tile-grip')) event.preventDefault();
}, { passive: false });

document.addEventListener('pointerdown', event => {
    const grip = event.pointerType !== 'mouse' && !finger && event.target.closest?.('.mirror-tile-grip');
    if (!grip) return;
    startDrag(grip.closest('.mirror-tile'));
    finger = { id: event.pointerId, startY: event.clientY, x: event.clientX, y: event.clientY };
    followFinger();
});

document.addEventListener('pointermove', event => {
    if (event.pointerId === finger?.id) Object.assign(finger, { x: event.clientX, y: event.clientY });
});

document.addEventListener('pointerup', event => {
    if (event.pointerId !== finger?.id) return;
    Object.assign(finger, { x: event.clientX, y: event.clientY });
    const place = underFinger();
    finger = null;
    if (place) drop(place);
    endDrag();
});

document.addEventListener('pointercancel', event => {
    if (event.pointerId !== finger?.id) return;
    finger = null;
    endDrag();
});

// A move from the tile's own controls redraws the map: the keyboard goes on from the module's name
let moved = null;
document.addEventListener('htmx:beforeRequest', event => {  // not the redraw's own request, which comes after it
    const controls = event.target.closest?.('.mirror-tile-move');
    if (controls) moved = controls.closest('.mirror-tile').dataset.instance;
});
document.addEventListener('htmx:afterSettle', event => {
    if (!moved || event.target.id !== 'modules-live') return;  // the redraw, not the move's own answer
    document.querySelector(`.mirror-tile[data-instance="${CSS.escape(moved)}"] .mirror-tile-name`)?.focus();
    moved = null;
});
