// Everything here waits for something the reader does. The pages are complete without it.
(function () {
  'use strict';
  var root = document.documentElement;
  var each = function (list, f) { Array.prototype.forEach.call(list, f); };

  // The browser's own bar takes the colour of the page
  var colorBrowser = function () {
    each(document.querySelectorAll('meta[name=theme-color]'), function (m) {
      m.content = getComputedStyle(root).getPropertyValue('--bg').trim();
    });
  };
  if (root.hasAttribute('data-theme')) colorBrowser();

  // The light/dark switch. Back on the device's own setting, nothing is stored.
  var theme = document.getElementById('theme');
  if (theme) theme.addEventListener('click', function () {
    var device = matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
    var next = (root.getAttribute('data-theme') || device) === 'light' ? 'dark' : 'light';
    try {
      if (next === device) localStorage.removeItem('t2_theme'); else localStorage.setItem('t2_theme', next);
    } catch (e) {}
    if (next === device) root.removeAttribute('data-theme'); else root.setAttribute('data-theme', next);
    colorBrowser();
  });

  // diary.html: only the titles that contain what is typed
  var box = document.getElementById('q'), list = document.getElementById('all-entries');
  if (box && list) {
    var months = list.querySelectorAll('section'), count = document.getElementById('found');
    var filter = function () {
      var words = box.value.toLowerCase().split(/\s+/).filter(Boolean), n = 0;
      each(months, function (m) {
        var here = 0;
        each(m.querySelectorAll('li'), function (li) {
          var text = li.textContent.toLowerCase(), yes = words.every(function (w) { return text.indexOf(w) >= 0; });
          li.hidden = !yes;
          if (yes) here++;
        });
        m.hidden = !here;
        n += here;
      });
      count.textContent = !words.length ? '' : n === 0 ? 'No title contains that.' : n === 1 ? '1 title.' : n + ' titles.';
    };
    box.value = new URLSearchParams(location.search).get('q') || box.value;
    box.addEventListener('input', filter);
    box.form.addEventListener('submit', function (e) { e.preventDefault(); filter(); });
    if (box.value) filter();
  }

  // Tables: a click on a heading sorts by that column
  var value = function (row, i) {
    var c = row.cells[i], v = c.getAttribute('data-v');
    return v === null ? c.textContent.trim().toLowerCase() : +v;
  };
  each(document.querySelectorAll('table[data-sort]'), function (table) {
    each(table.tHead.rows[0].cells, function (th, i) {
      var b = document.createElement('button');
      b.type = 'button';
      b.textContent = th.textContent;
      th.textContent = '';
      th.appendChild(b);
      b.addEventListener('click', function () {
        var body = table.tBodies[0], sorted = document.createDocumentFragment();
        var rows = [].map.call(body.rows, function (r) { return [value(r, i), r]; }), number = typeof rows[0][0] === 'number';
        var was = th.getAttribute('aria-sort'), down = was ? was === 'ascending' : number;
        rows.sort(function (a, z) { return (a[0] < z[0] ? -1 : a[0] > z[0] ? 1 : 0) * (down ? -1 : 1); });
        rows.forEach(function (r) { sorted.appendChild(r[1]); });
        body.appendChild(sorted);
        each(table.tHead.rows[0].cells, function (c) { c.removeAttribute('aria-sort'); });
        th.setAttribute('aria-sort', down ? 'descending' : 'ascending');
      });
    });
  });

  // performance.html: the positions after the first fifty
  var more = document.getElementById('all-positions');
  if (more) more.addEventListener('click', function () {
    more.disabled = true;
    fetch(more.getAttribute('data-src')).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (rows) {
      var body = document.getElementById('positions').tBodies[0], add = document.createDocumentFragment();
      rows.forEach(function (p) {
        var tr = document.createElement('tr');
        var cell = function (text, v) {
          var td = document.createElement('td');
          td.textContent = text;
          if (v !== undefined) td.setAttribute('data-v', v);
          return tr.appendChild(td);
        };
        var a = document.createElement('a');
        a.href = 'https://manifold.markets/' + p[1];
        a.textContent = p[0];
        cell('').appendChild(a);
        cell(p[2]);
        cell('M$' + p[3].toLocaleString('en-US'), p[3]);
        cell(p[4] + '%', p[4]);
        cell(p[5] === null ? '–' : p[5] + '%', p[5] === null ? -1 : p[5]);
        add.appendChild(tr);
      });
      body.appendChild(add);
      more.remove();
    }).catch(function () {
      more.disabled = false;
      more.textContent = 'That did not load. Try again';
    });
  });

  // haikus.html: any page of the old ones
  each(document.querySelectorAll('a[data-random]'), function (a) {
    a.addEventListener('click', function () {
      a.href = '/haikus/' + (1 + Math.floor(Math.random() * a.getAttribute('data-random'))) + '.html';
    });
  });
})();
