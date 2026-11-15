/* Sağlık eklentisi: ikonlar + "saglik_antrenman" widget'ı (takvim + ağırlık). Sağlık sekmesi hazır widget'larla çizilir.
   Eski Android Chrome: ?. ?? replaceAll, sınıf alanları, ok fonksiyonu, async/await, flex gap yok; var + function kullan.
   Bütün metinler ve sayılar Python'da biçimlenir (eklenti.py → antrenman_view); burada sadece çizilir. */
(function () {
  "use strict";
  var P = window.PCK;
  if (!P) return;

  P.icons({
    saglik: '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/><path d="M7 12h3l1-2 2 4 1-2h3"/>',
    saglik_agirlik: '<path d="M6 7v10M18 7v10M3 9.5v5M21 9.5v5M6 12h12"/>',
    saglik_geri: '<path d="M15 6l-6 6 6 6"/>',      // çekirdeğin prev/next ikonları medya "parça atla" simgesi
    saglik_ileri: '<path d="M9 6l6 6-6 6"/>'
  });

  function el(tag, cls, txt) { return P.el(tag, cls, txt === undefined ? undefined : txt); }

  function ayGit(fark) {
    P.api("/api/action", { name: "saglik.ay", params: { fark: fark } }).then(function () {
      P.refresh();
      setTimeout(P.refresh, 1500);    // veri arka planda çekilir; kısa süre sonra bir kez daha yenile
    });
  }

  function takvim(d) {
    var box = el("div", "saglik-tk");

    var bas = el("div", "saglik-tk-bas");
    var geri = el("button", "saglik-tk-ok");
    geri.appendChild(P.iconEl("saglik_geri"));
    geri.onclick = function () { ayGit(-1); };
    var baslik = el("button", "saglik-tk-ay", d.ay_adi + (d.yukleniyor ? " …" : ""));
    baslik.onclick = function () { ayGit(0); };     // ay adına dokun: bu aya dön
    var ileri = el("button", "saglik-tk-ok");
    ileri.appendChild(P.iconEl("saglik_ileri"));
    ileri.onclick = function () { ayGit(1); };
    bas.appendChild(geri);
    bas.appendChild(baslik);
    bas.appendChild(ileri);
    box.appendChild(bas);

    var adlar = el("div", "saglik-tk-adlar");
    (d.gunler || []).forEach(function (g) { adlar.appendChild(el("span", "", g)); });
    box.appendChild(adlar);

    var izgara = el("div", "saglik-tk-izgara");
    (d.takvim || []).forEach(function (g) {
      var c = el("button", "saglik-tk-g" + (g.ay ? "" : " saglik-dis") + (g.bugun ? " saglik-bugun" : "") +
        (g.renk ? " saglik-r-" + g.renk : ""));
      c.appendChild(el("span", "", String(g.g)));
      if (g.bilgi) c.onclick = function () { P.toast(g.bilgi, 3000); };
      izgara.appendChild(c);
    });
    box.appendChild(izgara);

    var alt = el("div", "saglik-tk-alt");
    var sayilar = d.sayilar || {};
    [["guc", "Ağırlık"], ["kardiyo", "Kardiyo"], ["diger", "Diğer"]].forEach(function (x) {
      var i = el("span", "saglik-lj");
      i.appendChild(el("i", "saglik-r-" + x[0]));
      i.appendChild(document.createTextNode(x[1]));
      if (sayilar[x[0]] !== undefined) i.appendChild(el("b", "", String(sayilar[x[0]])));   // bu ay kaç gün
      alt.appendChild(i);
    });
    box.appendChild(alt);
    return box;
  }

  function agirlik(a, baglanti) {
    var box = el("div", "saglik-ag");

    var ust = el("div", "saglik-ag-ust");
    (a.hafta || []).forEach(function (h) {
      var k = el("div", "saglik-ag-k");
      k.appendChild(el("div", "saglik-ag-l", h.l));
      k.appendChild(el("div", "saglik-ag-v", h.v));
      k.appendChild(el("div", "saglik-ag-s", h.s));
      ust.appendChild(k);
    });
    box.appendChild(ust);

    var kart = el("div", "saglik-ag-kart");
    if (a.son) {
      var h = el("div", "saglik-ag-h");
      h.appendChild(el("div", "saglik-ag-t", a.son.baslik));
      h.appendChild(el("div", "saglik-ag-a", a.son.alt));
      kart.appendChild(h);
      var liste = el("div", "saglik-ag-liste");
      (a.son.hareketler || []).forEach(function (x) {
        var r = el("div", "saglik-ag-r");
        var sol = el("div", "saglik-ag-rs");
        sol.appendChild(el("div", "saglik-ag-ad", x.ad));
        if (x.kas) sol.appendChild(el("div", "saglik-ag-kas", x.kas));
        r.appendChild(sol);
        var sag = el("div", "saglik-ag-rd");
        sag.appendChild(el("div", "", x.en_iyi));
        sag.appendChild(el("div", "saglik-ag-kas", x.set + " set"));
        r.appendChild(sag);
        liste.appendChild(r);
      });
      kart.appendChild(liste);
    } else {
      var bos = el("div", "saglik-ag-bos");
      bos.appendChild(P.iconEl("saglik_agirlik"));
      bos.appendChild(el("div", "", "Henüz ağırlık antrenmanı yok"));
      kart.appendChild(bos);
    }
    var dip = el("div", "saglik-ag-dip");
    dip.appendChild(el("span", "saglik-ag-kaslar", a.kaslar ? "30 gün: " + a.kaslar : ""));
    dip.appendChild(el("span", baglanti ? "saglik-uyari" : "", baglanti || a.durum));
    kart.appendChild(dip);
    box.appendChild(kart);
    return box;
  }

  P.widget("saglik_antrenman", function (s) {
    var d = s.data || {};
    var root = el("div", "saglik-ant");
    root.appendChild(takvim(d));
    root.appendChild(agirlik(d.agirlik || {}, d.baglanti));
    return root;
  });
})();
