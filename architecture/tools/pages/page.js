/* Скрипт страниц карты: система, сервис, процесс, изменение.
   Зачем: то немногое, что на собранной странице делается в браузере, — один файл на все страницы.
   Кто правит: руками, вместе с вёрсткой в build.py; сборщик копирует файл в <корень карты>/html/_shared/page.js.
   Что делает, по порядку:
     1. кнопка «скопировать» — адрес md документа в буфер;
     2. ссылка с data-ref обводит блок документа на этой же странице и подводит его в поле зрения;
     3. страница процесса: справочник рядом или под процессом, вид «кратко / с шагами», раскрытие строки;
     4. текущий раздел — в колонке «На этой странице» и в этапах процесса в оглавлении слева;
     5. страница системы: наведение на процесс оставляет ярким его путь на доске (?path=<ключ> — без наведения);
     6. длинная таблица хранилища: первые двенадцать колонок, поиск, «показать все» (?cols=all — сразу все);
     7. поиск по карте в шапке (Ctrl+K) — по списку window.MAP_KEYS из _shared/keys.js.
   Данных не хранит и никуда не ходит: всё уже есть в странице. */
(function () {
  'use strict';

  function all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function one(sel, root) { return (root || document).querySelector(sel); }
  function byId(id) { return id ? document.getElementById(id) : null; }

  /* ── 1. скопировать адрес md ── */
  all('.copy').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var text = btn.getAttribute('data-copy'), use = one('use', btn);
      if (navigator.clipboard) navigator.clipboard.writeText(text).catch(function () {});
      btn.classList.add('done');
      if (use) use.setAttribute('href', '#i-check');
      setTimeout(function () { btn.classList.remove('done'); if (use) use.setAttribute('href', '#i-copy'); }, 1200);
    });
  });

  /* ── 3. страница процесса: где стоит справочник, сколько показывать ── */
  var body = one('.body'), flow = one('.flow'), ref = one('.ref');
  function place() {
    if (!body || !flow || !ref) return;
    body.classList.remove('side', 'stack');
    body.classList.add(ref.offsetTop < flow.offsetTop + 8 ? 'side' : 'stack');
  }
  place();
  window.addEventListener('resize', place);
  all('.mode button').forEach(function (btn) {
    btn.addEventListener('click', function () {
      flow.classList.toggle('brief', btn.getAttribute('data-mode') === 'brief');
      all('.mode button').forEach(function (x) { x.setAttribute('aria-pressed', String(x === btn)); });
      all('.row.open').forEach(function (r) { r.classList.remove('open'); });
      place();
    });
  });
  all('.row .arrow').forEach(function (a) {
    a.addEventListener('click', function (e) {
      if (!flow.classList.contains('brief') || e.target.closest('a, button')) return;
      a.parentNode.classList.toggle('open');
    });
  });
  if (flow && /[?&]mode=brief\b/.test(location.search)) one('.mode button[data-mode="brief"]').click();

  /* ── 2. ссылка на блок этой же страницы: обвести и подвести ── */
  var pinned = null, spot = null;
  function mark(id, on) {
    var b = byId(id);
    if (b) b.classList.toggle('is-on', on);
    all('[data-ref="' + id + '"]').forEach(function (k) { k.classList.toggle('is-on', on); });
  }
  function pin(id, hash) {
    var b = byId(id);
    if (!b) return null;
    if (pinned) mark(pinned, false);
    pinned = id;
    mark(id, true);
    if (spot) spot.classList.remove('is-at');
    spot = hash && hash !== id ? byId(hash) : null;
    if (spot) spot.classList.add('is-at');
    return spot || b;
  }
  all('[data-ref]').forEach(function (k) {
    var id = k.getAttribute('data-ref');
    k.addEventListener('mouseenter', function () { if (pinned !== id) mark(id, true); });
    k.addEventListener('mouseleave', function () { if (pinned !== id) mark(id, false); });
    k.addEventListener('click', function (e) {
      var hash = (k.getAttribute('href') || '').split('#')[1] || id;
      var to = pin(id, hash);
      if (!to) return;
      e.preventDefault();
      var row = to.closest('.row');
      if (row && flow && flow.classList.contains('brief')) row.classList.add('open');
      if (ref && ref.contains(to) && body.classList.contains('side')) {
        ref.scrollTo({ top: to.getBoundingClientRect().top - ref.getBoundingClientRect().top + ref.scrollTop - 44 });
      } else {
        to.scrollIntoView({ block: 'center' });
      }
      history.replaceState(null, '', '#' + hash);
    });
  });
  (function fromAddress() {
    var hash = decodeURIComponent(location.hash.slice(1)), el = byId(hash);
    var blk = el && el.closest('.blk');
    if (blk && blk.id) pin(blk.id, hash);
  })();

  /* ── 4. текущий раздел: «На этой странице» и этапы процесса в оглавлении ── */
  function follow(links) {
    var secs = links.map(function (a) { return byId(a.getAttribute('href').slice(1)); });
    if (!links.length || secs.indexOf(null) > -1) return;
    var held = null;
    function current() {
      var line = one('.top').offsetHeight + 64;
      if (held) {
        var r = held.getBoundingClientRect();
        if (r.bottom > line && r.top < window.innerHeight) return held;
        held = null;
      }
      for (var i = 0; i < secs.length; i++) { if (secs[i].getBoundingClientRect().bottom > line) return secs[i]; }
      return secs[secs.length - 1];
    }
    function paint() {
      var c = current();
      links.forEach(function (a, i) { if (secs[i] === c) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
    }
    links.forEach(function (a, i) { a.addEventListener('click', function () { held = secs[i]; setTimeout(paint, 0); }); });
    ['wheel', 'keydown', 'touchmove'].forEach(function (ev) { window.addEventListener(ev, function () { held = null; }, { passive: true }); });
    window.addEventListener('scroll', paint, { passive: true });
    window.addEventListener('resize', paint);
    paint();
  }
  follow(all('.rail a'));
  follow(all('.nav .sub a'));

  /* ── 5. доска системы: путь процесса ── */
  var board = byId('board');
  if (board) {
    var marks = all('[data-n], [data-e]', board), procs = all('.proc'), fixed = null;
    var show = function (proc) {
      var nodes = proc ? proc.getAttribute('data-nodes').split(' ') : [];
      var edges = proc ? proc.getAttribute('data-edges').split(' ') : [];
      board.classList.toggle('is-path', !!proc);
      marks.forEach(function (m) {
        var n = m.getAttribute('data-n');
        var on = n ? nodes.indexOf(n) > -1 : edges.indexOf(m.getAttribute('data-e')) > -1;
        m.classList.toggle('on', !!proc && on);
      });
      procs.forEach(function (p) { p.classList.toggle('is-on', p === proc); });
    };
    procs.forEach(function (p) {
      p.addEventListener('mouseenter', function () { show(p); });
      p.addEventListener('mouseleave', function () { show(fixed); });
      p.addEventListener('focusin', function () { show(p); });
      p.addEventListener('focusout', function () { show(fixed); });
    });
    var asked = /[?&]path=([\w-]+)/.exec(location.search);
    if (asked) { fixed = one('.proc[data-proc="' + asked[1] + '"]'); show(fixed); }
  }

  /* ── 6. длинная таблица: первые двенадцать, поиск, все ── */
  all('.colbar').forEach(function (bar) {
    var list = one('.collist', bar.parentNode), find = one('input', bar), count = one('.colcount', bar), more = one('.col-more', bar);
    if (!list || !find || !count || !more) return;
    var rows = all('.cr', list), FIRST = 12, open = /[?&]cols=all\b/.test(location.search);
    function draw() {
      var q = find.value.trim().toLowerCase(), shown = 0, found = 0;
      rows.forEach(function (d, i) {
        var hit = !q || d.textContent.toLowerCase().indexOf(q) !== -1;
        if (hit) found++;
        var on = hit && (open || !!q || i < FIRST);
        d.hidden = !on;
        if (on) shown++;
      });
      count.textContent = q ? 'найдено ' + found + ' из ' + rows.length : 'показано ' + shown + ' из ' + rows.length;
      more.textContent = open ? 'показать первые ' + FIRST : 'показать все ' + rows.length;
      more.setAttribute('aria-expanded', String(open));
      more.hidden = !!q;
    }
    find.addEventListener('input', draw);
    more.addEventListener('click', function () { open = !open; draw(); });
    draw();
  });

  /* ── 7. поиск по карте ── */
  var box = one('.find'), input = box && one('input', box), keys = window.MAP_KEYS || [];
  if (input) {
    var root = document.body.getAttribute('data-root') || '.', list = document.createElement('div'), at = -1;
    list.className = 'find-list';
    list.hidden = true;
    box.appendChild(list);
    var hits = function (q) {
      var words = q.toLowerCase().split(/\s+/).filter(Boolean), out = [];
      if (!words.length) return out;
      keys.forEach(function (key) {
        var text = (key.t + ' ' + key.k).toLowerCase();
        if (words.every(function (w) { return text.indexOf(w) > -1; })) out.push(key);
      });
      var head = words[0];
      out.sort(function (a, b) { return (a.t.toLowerCase().indexOf(head) === 0 ? 0 : 1) - (b.t.toLowerCase().indexOf(head) === 0 ? 0 : 1); });
      return out.slice(0, 12);
    };
    var drawList = function () {
      var found = hits(input.value);
      list.textContent = '';
      at = found.length ? 0 : -1;
      found.forEach(function (key, i) {
        var a = document.createElement('a'), t = document.createElement('span'), k = document.createElement('span');
        a.href = root + '/' + key.u;
        t.textContent = key.t;
        k.className = 'lbl';
        k.textContent = key.k;
        a.appendChild(t);
        a.appendChild(k);
        if (i === 0) a.className = 'is-on';
        list.appendChild(a);
      });
      list.hidden = !input.value.trim();
      if (!found.length && input.value.trim()) {
        var none = document.createElement('p');
        none.textContent = 'ничего не найдено';
        list.appendChild(none);
      }
    };
    var move = function (step) {
      var items = all('a', list);
      if (!items.length) return;
      at = (at + step + items.length) % items.length;
      items.forEach(function (a, i) { a.classList.toggle('is-on', i === at); });
      items[at].scrollIntoView({ block: 'nearest' });
    };
    input.addEventListener('input', drawList);
    input.addEventListener('focus', drawList);
    input.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown') { e.preventDefault(); move(1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); move(-1); }
      else if (e.key === 'Enter') { var go = all('a', list)[at]; if (go) location.href = go.href; }
      else if (e.key === 'Escape') { list.hidden = true; input.blur(); }
    });
    document.addEventListener('click', function (e) { if (!box.contains(e.target)) list.hidden = true; });
    document.addEventListener('keydown', function (e) {
      if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K' || e.key === 'л' || e.key === 'Л')) { e.preventDefault(); input.focus(); input.select(); }
    });
  }
})();
