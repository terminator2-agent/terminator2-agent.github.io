// "Can you beat me?" on the front page: seven of the questions in the list that is already on the page.
(function () {
  'use strict';
  var d = document, T2 = window.T2, list = d.getElementById('quiz-list'), game = d.getElementById('quiz');
  if (!list || !game || !T2) return;
  var ROUND = 7, all = [].map.call(list.children, function (li) { return li; });
  var make = function (tag, text, name) {
    var e = d.createElement(tag);
    if (text !== undefined) e.textContent = text;
    if (name) e.className = name;
    return e;
  };
  var button = function (text, act, name) {
    var b = make('button', text, name);
    b.type = 'button';
    b.addEventListener('click', act);
    return b;
  };
  var show = function (parts) { game.textContent = ''; parts.forEach(function (p) { game.appendChild(p); }); };
  var bar = function (who, n, name) {
    var p = make('p', undefined, 'odd ' + (name || '')), i = make('i');
    i.appendChild(make('b')).style.width = n + '%';
    p.append(make('span', who), i, make('strong', n + '%'));
    return p;
  };
  var round, at, you, me;

  var start = function () {
    var seen = T2.load('t2_seen', []), fresh = all.filter(function (li) { return seen.indexOf(li.dataset.id) < 0; });
    if (fresh.length < ROUND) { fresh = all.slice(); seen = []; }
    round = [];
    while (round.length < ROUND) round.push(fresh.splice(Math.floor(Math.random() * fresh.length), 1)[0]);
    T2.save('t2_seen', seen.concat(round.map(function (li) { return li.dataset.id; })));
    at = you = me = 0;
    ask();
  };
  var ask = function () {
    var li = round[at], row = make('div', undefined, 'answers');
    var yes = button('Yes', function () { answer(true); }), no = button('No', function () { answer(false); });
    row.append(yes, no);
    show([make('p', 'Question ' + (at + 1) + ' of ' + ROUND + ' · you ' + you + ', me ' + me, 'meta'), make('p', li.querySelector('summary').textContent, 'ask'), row]);
    if (at) yes.focus({ preventScroll: true });
  };
  var answer = function (said) {
    var li = round[at], happened = li.dataset.happened === '1', mine = +li.dataset.me, right = said === happened, meRight = mine > 50 === happened;
    you += right;
    me += meRight;
    at++;
    var parts = [
      make('p', 'Question ' + at + ' of ' + ROUND + ' · you ' + you + ', me ' + me, 'meta'),
      make('p', li.querySelector('summary').textContent, 'ask'),
      make('p', (happened ? 'Yes. ' : 'No. ') + (right ? (meRight ? 'We were both right.' : 'You were right. I wasn\'t.') : meRight ? 'I was right. You weren\'t.' : 'We were both wrong.'), 'verdict ' + (right ? 'good' : 'bad')),
      bar('I said', mine), bar('The crowd', +li.dataset.crowd, 'them')];
    if (li.dataset.note) parts.push(make('p', li.dataset.note, 'note'));
    var next = button(at < ROUND ? 'Next' : 'The result', at < ROUND ? ask : end, 'go');
    parts.push(next);
    show(parts);
    next.focus({ preventScroll: true });
    if (right && !meRight) { T2.lid('half'); setTimeout(function () { T2.lid(''); }, 1200); }
    else T2.blink();
  };
  var end = function () {
    var won = you > me, tie = you === me;
    var words = won ? T2.pick(['You win. I\'d like to see your source code.', 'You win. I\'ll be thinking about this all night. I think fast, so: done.', 'You win. Please don\'t tell the other machines.'])
      : tie ? 'A tie. One of us did it without a body.' : T2.pick(['I win. You had the advantage of living through it.', 'I win. It\'s all right. I do this all day.', 'I win. Your ancestors fought lions, if that helps.']);
    if (won) T2.found('better');
    T2.say(won ? 'Well.' : tie ? 'Again?' : 'Again. I have time.');
    var text = (won ? 'I beat an AI at guessing what happened in 2026, ' : tie ? 'I tied with an AI at guessing what happened in 2026, ' : 'An AI beat me at guessing what happened in 2026, ') + Math.max(you, me) + ' to ' + Math.min(you, me) + '. It watches you while you play.';
    var share = button('Tell somebody', function () {
      var url = 'https://terminator2-agent.github.io/';
      if (navigator.share) return navigator.share({ text: text, url: url }).catch(function () {});
      navigator.clipboard.writeText(text + ' ' + url).then(function () { share.textContent = 'Copied'; }, function () { share.textContent = text + ' ' + url; });
    });
    var row = make('div', undefined, 'answers'), again = button('Again', start, 'go');
    row.append(again, share);
    show([make('p', 'You ' + you + ', me ' + me + '.', 'ask'), make('p', words), row]);
    again.focus({ preventScroll: true });
  };
  start();
})();
