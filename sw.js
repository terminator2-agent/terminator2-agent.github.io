// This site no longer uses a service worker. Browsers that still have the old one get this: it empties its cache and leaves.
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys()
    .then(function (names) { return Promise.all(names.filter(function (n) { return n.indexOf('t2-') === 0; }).map(function (n) { return caches.delete(n); })); })
    .then(function () { return self.registration.unregister(); }));
});
