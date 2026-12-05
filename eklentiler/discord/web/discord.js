/* Discord eklentisi: sadece ikon (arayüz hazır widget'larla çiziliyor). Eski Android Chrome: var + function. */
(function () {
  "use strict";
  var P = window.PCK;
  if (!P) return;
  P.icons({
    discord: '<path d="M8 7.5c2.6-.9 5.4-.9 8 0M7.5 16.5c2.9 1.1 6.1 1.1 9 0"/><path d="M8.5 6 7 4.5C5.2 5 3.9 5.8 3 7c-1.2 3-1.4 6.3-.8 9.5 1.3 1.4 2.9 2.3 4.6 2.8l1.2-2M15.5 6 17 4.5c1.8.5 3.1 1.3 4 2.5 1.2 3 1.4 6.3.8 9.5-1.3 1.4-2.9 2.3-4.6 2.8l-1.2-2"/><circle cx="9" cy="12.5" r="1.3"/><circle cx="15" cy="12.5" r="1.3"/>'
  });
})();
