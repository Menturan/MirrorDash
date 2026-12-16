// Drag and drop on the screen map (features/modules/templates/screen_map.html): a module's tile dropped on
// another tile goes just before it, dropped elsewhere in a position goes last there. The same request as the
// tile's "Move to" menu, which stays the way for a keyboard or a phone (HTML5 drag and drop is the mouse's).
// Delegated on the document: htmx redraws the map after every move.
let draggedInstance = null;

// Where a drop here would go: a position, and the tile it would go before; null outside the map or on itself
function dropPlace(event) {
    const slot = draggedInstance && event.target.closest?.('.mirror-slot');
    const tile = event.target.closest?.('.mirror-tile[data-instance]');
    return slot && tile?.dataset.instance !== draggedInstance ? { slot, tile } : null;
}

function markDropPlace(place) {
    document.querySelectorAll('.drop-target, .drop-before').forEach(el => el.classList.remove('drop-target', 'drop-before'));
    place?.slot.classList.add('drop-target');
    place?.tile?.classList.add('drop-before');
}

document.addEventListener('dragstart', event => {
    const tile = event.target.closest?.('.mirror-tile[data-instance]');
    if (!tile) return;
    draggedInstance = tile.dataset.instance;
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', draggedInstance);  // Firefox starts no drag without data
    tile.classList.add('dragging');
});

document.addEventListener('dragover', event => {
    const place = dropPlace(event);
    if (place) event.preventDefault();  // allows the drop
    markDropPlace(place);
});

document.addEventListener('drop', event => {
    const place = dropPlace(event);
    if (!place) return;
    event.preventDefault();
    const values = { position: place.slot.dataset.position };
    if (place.tile) values.before = place.tile.dataset.instance;
    htmx.ajax('POST', `/admin/panels/modules/move?instance_id=${encodeURIComponent(draggedInstance)}`, { values, swap: 'none' });
    // The move redraws the map, and a tile that is gone can't tell the document that its drag ended (dragend)
    draggedInstance = null;
    markDropPlace(null);
});

document.addEventListener('dragend', event => {
    event.target.closest?.('.mirror-tile')?.classList.remove('dragging');
    draggedInstance = null;
    markDropPlace(null);
});
