/* OBS eklentisi: sadece ikonlar (arayüz hazır widget'larla çiziliyor). Eski Android Chrome: var + function. */
(function () {
  "use strict";
  var P = window.PCK;
  if (!P) return;
  P.icons({
    obs: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="7.5" r="2.5"/><circle cx="8" cy="14.5" r="2.5"/><circle cx="16" cy="14.5" r="2.5"/>',
    obsrec: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4" fill="currentColor"/>',
    obslive: '<circle cx="12" cy="12" r="2"/><path d="M7.8 7.8a6 6 0 0 0 0 8.4M16.2 7.8a6 6 0 0 1 0 8.4M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14"/>'
  });
})();
