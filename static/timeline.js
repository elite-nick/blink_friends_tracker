const timelineView = (() => {
    const el = id => document.getElementById(id);
    const panel = el('timeline-panel'), toggle = el('timeline-toggle');
    const scroll = el('timeline-scroll'), track = el('timeline-track');
    const status = el('timeline-status'), remove = el('timeline-delete');
    const checked = new Set();
    const width = 124;
    let rows = [], active = null, epoch = 0, requestId = 0, opening = false;
    let pending = [];
    const stamp = ms => new Date(ms).toLocaleString('en-GB');

    function paint() {
        const start = Math.max(0, Math.floor(scroll.scrollLeft / width) - 2);
        const end = Math.min(rows.length, start + Math.ceil(scroll.clientWidth / width) + 5);
        track.style.width = rows.length * width + 'px';
        track.replaceChildren();
        for (let i = start; i < end; i++) {
            const [id, ms] = rows[i], date = new Date(ms);
            const box = document.createElement('div');
            box.className = 'timeline-point';
            box.style.left = i * width + 'px';
            const btn = document.createElement('button');
            btn.innerHTML = '<time></time><small></small>';
            btn.firstChild.textContent = date.toLocaleTimeString('en-GB');
            btn.lastChild.textContent = date.toLocaleDateString('en-GB');
            btn.setAttribute('aria-pressed', String(id === active));
            btn.onclick = () => select(i);
            const label = document.createElement('label'), check = document.createElement('input');
            check.type = 'checkbox';
            check.checked = checked.has(id);
            check.setAttribute('aria-label', 'Select ' + stamp(ms));
            check.onchange = () => {
                if (check.checked) checked.add(id); else checked.delete(id);
                updateDelete();
            };
            label.append(check);
            box.append(btn, label);
            track.append(box);
        }
        updateDelete();
    }
    function updateDelete() {
        remove.disabled = !checked.size && active === null;
        remove.textContent = checked.size ? 'Delete selected (' + checked.size + ')' : 'Delete snapshot';
    }
    async function api(url, options) {
        const response = await appFetch(url, options);
        if (!response.ok) throw new Error('Timeline error (HTTP ' + response.status + ')');
        return response.json();
    }
    function nearest(ms) {
        let lo = 0, hi = rows.length;
        while (lo < hi) {
            const mid = Math.floor((hi + lo) / 2);
            if (rows[mid][1] < ms) lo = mid + 1; else hi = mid;
        }
        if (lo && (lo === rows.length || ms - rows[lo - 1][1] <= rows[lo][1] - ms)) return lo - 1;
        return lo;
    }
    async function select(index, cached) {
        if (!rows[index]) return;
        const [id, ms] = rows[index], token = ++requestId;
        active = id;
        track.style.width = rows.length * width + 'px';
        scroll.scrollLeft = index * width - (scroll.clientWidth - width) / 2;
        paint();
        status.textContent = 'Loading…';
        try {
            const data = cached || await api('/timeline/' + id);
            if (token !== requestId || panel.hidden) return;
            renderMap(data);
            status.textContent = stamp(ms) + ' · ' + (index + 1) + ' of ' + rows.length;
        } catch (err) { if (token === requestId) status.textContent = err.message; }
    }
    function empty() {
        active = null;
        requestId++;
        paint();
        if (latestMap) renderMap(latestMap);
        status.textContent = 'No snapshots yet. Showing the live map.';
    }
    async function open() {
        const session = ++epoch;
        panel.hidden = false;
        toggle.setAttribute('aria-expanded','true');
        opening = true;
        pending = [];
        status.textContent = 'Loading…';
        map.invalidateSize();
        panel.scrollIntoView({block:'nearest'});
        try {
            const index = await api('/timeline');
            if (session !== epoch) return;
            const known = new Set(index.map(row => row[0]));
            rows = index.concat(pending.filter(row => !known.has(row[0])))
                .sort((a,b) => a[1]-b[1] || a[0]-b[0]);
            opening = false;
            if (rows.length) await select(rows.length - 1); else empty();
        } catch (err) { if (session === epoch) status.textContent = err.message; }
        finally { if (epoch === session) opening = false; }
    }
    function close() {
        epoch++; requestId++;
        panel.hidden = true;
        toggle.setAttribute('aria-expanded','false');
        opening = false;
        active = null;
        rows = []; checked.clear(); paint();
        if (latestMap) renderMap(latestMap);
        map.invalidateSize();
    }
    toggle.onclick = () => panel.hidden ? open() : close();
    el('timeline-close').onclick = close;
    scroll.onscroll = paint;
    new ResizeObserver(paint).observe(scroll);
    scroll.addEventListener('wheel', e => {
        if (Math.abs(e.deltaY) > Math.abs(e.deltaX) && scroll.scrollWidth > scroll.clientWidth) {
            e.preventDefault(); scroll.scrollLeft += e.deltaY * (e.deltaMode === 1 ? 16 : 1);
        }
    }, {passive:false});
    el('timeline-jump').onsubmit = e => {
        e.preventDefault();
        const ms = new Date(e.target.querySelector('input').value).getTime();
        if (Number.isFinite(ms) && rows.length) select(nearest(ms));
    };
    remove.onclick = async () => {
        const ids = checked.size ? [...checked] : [active];
        if (!window.confirm('Delete selected snapshots (' + ids.length + ')?')) return;
        const session = epoch;
        try {
            await api('/timeline/delete', {method:'POST', headers:{'Content-Type':'application/json'},
                body:JSON.stringify({ids})});
            if (session !== epoch) return;
            const removed = new Set(ids), old = rows.find(row => row[0] === active);
            rows = rows.filter(row => !removed.has(row[0]));
            ids.forEach(id => checked.delete(id));
            if (!rows.length) empty();
            else select(removed.has(active) ? nearest(old[1]) : rows.findIndex(row => row[0] === active));
        } catch (err) { if (session === epoch) status.textContent = err.message; }
    };
    function onRefresh(resp) {
        if (panel.hidden) { renderMap(resp); return; }
        const row = [resp.snapshot, resp.captured];
        if (opening) { if (resp.snapshot) pending.push(row); return; }
        if (!resp.snapshot) { if (active === null) renderMap(resp); return; }
        const follow = active === null || active === rows.at(-1)?.[0];
        rows.push(row);
        if (follow) select(rows.length - 1, resp);
        else {
            paint();
            const i = rows.findIndex(item => item[0] === active);
            status.textContent = stamp(rows[i][1]) + ' · ' + (i + 1) + ' of ' + rows.length;
        }
    }
    return {onRefresh};
})();
