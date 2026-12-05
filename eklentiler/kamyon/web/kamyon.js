/* Kamyon eklentisi: ETS2/ATS gösterge panosu (kamyon_pano widget'ı). Hız ve devir saati ibreli, ortada hız sınırı
   tabelası + vites + hız sabitleyici, altta uyarı lambaları. Değerler /kamyon/canli akışından ~10 Hz gelir, ibreler
   requestAnimationFrame ile yumuşak döner. Eski Android Chrome: var + function, ?. / ?? yok. */
(function () {
  "use strict";
  var P = window.PCK;
  if (!P) return;
  P.icons({
    truck: '<path d="M2 6h11v10H2zM13 9h4.5l3.5 3.5V16h-8z"/><circle cx="6" cy="17.5" r="1.8"/><circle cx="17" cy="17.5" r="1.8"/>'
  });

  var NS = "http://www.w3.org/2000/svg";
  var SOL_X = 135, SAG_X = 545, CY = 132, R = 126, ORTA = 340;
  var K = null;          // {kok, svg, ibreler, metinler...} — DOM bir kez kurulur
  var ES = null, sonAkis = 0, raf = 0;

  function s(etiket, ozellik, ebeveyn) {
    var e = document.createElementNS(NS, etiket);
    for (var k in ozellik) if (ozellik.hasOwnProperty(k)) e.setAttribute(k, ozellik[k]);
    if (ebeveyn) ebeveyn.appendChild(e);
    return e;
  }
  function yazi(x, y, sinif, metin, ebeveyn) {
    var t = s("text", { x: x, y: y, "class": sinif, "text-anchor": "middle" }, ebeveyn);
    t.textContent = metin;
    return t;
  }
  function nokta(cx, cy, r, aci) {
    var a = aci * Math.PI / 180;
    return [cx + r * Math.sin(a), cy - r * Math.cos(a)];
  }
  function yay(cx, cy, r, a1, a2) {
    var p1 = nokta(cx, cy, r, a1), p2 = nokta(cx, cy, r, a2);
    return "M" + p1[0].toFixed(1) + " " + p1[1].toFixed(1) + " A" + r + " " + r + " 0 " + (a2 - a1 > 180 ? 1 : 0) +
      " 1 " + p2[0].toFixed(1) + " " + p2[1].toFixed(1);
  }
  function aciOf(v, max) {
    var f = Math.max(0, Math.min(v / max, 1.02));
    return -120 + 240 * f;
  }

  /* Kadranın sabit kısmı (ölçek değişince yeniden çizilir). o = {max, kucuk, orta, buyuk, bol, kirmizi, yesil:[a,b], birim} */
  function kadranCiz(g, cx, o) {
    while (g.firstChild) g.removeChild(g.firstChild);
    s("circle", { cx: cx, cy: CY, r: R, "class": "kamyon-yuz" }, g);
    s("path", { d: yay(cx, CY, R - 3, -120, 120), "class": "kamyon-cerceve" }, g);
    if (o.yesil) s("path", { d: yay(cx, CY, R - 11, aciOf(o.yesil[0], o.max), aciOf(o.yesil[1], o.max)), "class": "kamyon-yesil" }, g);
    if (o.kirmizi < o.max) s("path", { d: yay(cx, CY, R - 11, aciOf(o.kirmizi, o.max), 120), "class": "kamyon-kirmizi" }, g);
    for (var v = 0; v <= o.max + 0.01; v += o.kucuk) {
      var a = aciOf(v, o.max), buyuk = v % o.buyuk === 0, orta = v % o.orta === 0;
      var ic = buyuk ? R - 26 : orta ? R - 20 : R - 15;
      var p1 = nokta(cx, CY, R - 6, a), p2 = nokta(cx, CY, ic, a);
      s("line", { x1: p1[0], y1: p1[1], x2: p2[0], y2: p2[1], "class": buyuk ? "kamyon-cizgi-b" : orta ? "kamyon-cizgi-o" : "kamyon-cizgi-k" }, g);
      if (buyuk) {
        var pl = nokta(cx, CY, R - 43, a);
        yazi(pl[0], pl[1] + 7, "kamyon-sayi", String(Math.round(v / o.bol)), g);
      }
    }
    if (o.birim) yazi(cx, CY + 108, "kamyon-birim", o.birim, g);   // ibrenin hiç geçmediği alt boşluk
  }

  function ibre(g, cx, sinif, uzun) {
    var dis = s("g", { transform: "translate(" + cx + "," + CY + ")" }, g);
    var ic = s("g", { transform: "rotate(-120)" }, dis);
    s("polygon", { points: "-5,18 5,18 1.6,-" + uzun + " -1.6,-" + uzun, "class": sinif }, ic);
    s("circle", { cx: 0, cy: 0, r: 11, "class": "kamyon-gobek" }, dis);
    return { el: ic, simdi: -120, hedef: -120 };
  }
  function isaret(g, cx, sinif) {
    var dis = s("g", { transform: "translate(" + cx + "," + CY + ")" }, g);
    var ic = s("g", { transform: "rotate(0)" }, dis);
    s("polygon", { points: "-7,-" + (R - 1) + " 7,-" + (R - 1) + " 0,-" + (R - 16), "class": sinif }, ic);
    return ic;
  }

  function lambaKur(g) {
    var L = {}, y = 236;
    function grup(x, ad) { var e = s("g", { transform: "translate(" + x + "," + y + ")", "class": "kamyon-lamba" }, g); L[ad] = e; return e; }
    s("path", { d: "M-13 0 L-1 -11 L-1 -5 L12 -5 L12 5 L-1 5 L-1 11Z" }, grup(ORTA - 72, "sol"));
    s("path", { d: "M13 0 L1 -11 L1 -5 L-12 -5 L-12 5 L1 5 L1 11Z" }, grup(ORTA + 72, "sag"));
    var p = grup(ORTA - 36, "park");
    s("circle", { cx: 0, cy: 0, r: 11, "class": "kamyon-lamba-cizgi" }, p);
    yazi(0, 5, "kamyon-lamba-yazi", "P", p);
    var f = grup(ORTA, "far");
    s("path", { d: "M1 -9 C12 -9 12 9 1 9 Z" }, f);
    s("path", { d: "M-3 -7 H-13 M-3 0 H-13 M-3 7 H-13", "class": "kamyon-lamba-cizgi" }, f);
    var y2 = grup(ORTA + 36, "yakit");
    s("path", { d: "M-8 -10 H3 V10 H-8 Z M-6 -8 V-2 H1 V-8 Z M3 -4 L8 -1 V7 A1.5 1.5 0 0 0 11 7 V-5 L7 -9", "class": "kamyon-pompa" }, y2);
    return L;
  }

  function kur() {
    var kok = P.el("div", "kamyon-pano");
    var sarma = P.el("div", "kamyon-svg");
    kok.appendChild(sarma);
    var svg = s("svg", { viewBox: "0 0 680 262", preserveAspectRatio: "xMidYMid meet" });
    sarma.appendChild(svg);
    var k = { kok: kok, svg: svg, olcek: "" };
    k.hizKadran = s("g", {}, svg);
    k.devKadran = s("g", {}, svg);
    k.cruise = isaret(svg, SOL_X, "kamyon-cruise-isaret");
    k.sinirIsaret = isaret(svg, SOL_X, "kamyon-sinir-isaret");
    k.hizIbre = ibre(svg, SOL_X, "kamyon-ibre", R - 22);
    k.devIbre = ibre(svg, SAG_X, "kamyon-ibre", R - 22);
    k.hiz = yazi(SOL_X, CY + 62, "kamyon-dijital", "0", svg);
    k.birim = yazi(SOL_X, CY + 84, "kamyon-birim", "km/h", svg);
    k.devir = yazi(SAG_X, CY + 58, "kamyon-dijital-k", "0", svg);
    // yakıt çubuğu (devir saatinin altında)
    yazi(SAG_X - 64, CY + 89, "kamyon-ek", "E", svg);
    yazi(SAG_X + 64, CY + 89, "kamyon-ek", "F", svg);
    s("rect", { x: SAG_X - 52, y: CY + 78, width: 104, height: 8, rx: 4, "class": "kamyon-yakit-zemin" }, svg);
    k.yakit = s("rect", { x: SAG_X - 52, y: CY + 78, width: 0, height: 8, rx: 4, "class": "kamyon-yakit" }, svg);
    // orta sütun: hız sınırı tabelası, vites, sabitleyici
    k.tabela = s("g", { "class": "kamyon-tabela" }, svg);
    s("circle", { cx: ORTA, cy: 58, r: 34, "class": "kamyon-tabela-zemin" }, k.tabela);
    k.tabelaYazi = yazi(ORTA, 68, "kamyon-tabela-yazi", "", k.tabela);
    yazi(ORTA, 118, "kamyon-ek", "Vites", svg);
    k.vites = yazi(ORTA, 172, "kamyon-vites", "N", svg);
    k.sabit = yazi(ORTA, 202, "kamyon-sabit", "", svg);
    k.lamba = lambaKur(svg);
    k.alt = P.el("div", "kamyon-alt");
    k.altSol = P.el("span", "kamyon-alt-sol");
    k.altOrta = P.el("span", "kamyon-alt-orta");
    k.altSag = P.el("span", "kamyon-alt-sag");
    k.alt.appendChild(k.altSol); k.alt.appendChild(k.altOrta); k.alt.appendChild(k.altSag);
    kok.appendChild(k.alt);
    k.durak = P.el("div", "kamyon-durak", "Duraklatıldı");
    kok.appendChild(k.durak);
    return k;
  }

  function olcekler(d) {
    var hiz = d.abd ? { max: 90, kucuk: 5, orta: 10, buyuk: 10, bol: 1 } : { max: 140, kucuk: 5, orta: 10, buyuk: 20, bol: 1 };
    hiz.kirmizi = hiz.max + 1; hiz.birim = "";      // birim dijital hızın altında yazıyor
    var lim = d.devir_siniri || 2500;
    var max = Math.max(2500, Math.ceil(lim * 1.12 / 500) * 500);
    var dev = { max: max, kucuk: 100, orta: 500, buyuk: 500, bol: 100, kirmizi: lim * 0.9,
                yesil: [Math.round(lim * 0.4 / 50) * 50, Math.round(lim * 0.62 / 50) * 50], birim: "×100 dev/dk" };
    return { hiz: hiz, dev: dev, anahtar: d.birim + "/" + max + "/" + lim };
  }

  function guncelle(d) {
    var k = K;
    var o = olcekler(d);
    if (o.anahtar !== k.olcek) {
      kadranCiz(k.hizKadran, SOL_X, o.hiz);
      kadranCiz(k.devKadran, SAG_X, o.dev);
      k.olcek = o.anahtar; k.hizMax = o.hiz.max; k.devMax = o.dev.max;
    }
    var hiz = Math.abs(d.hiz || 0);
    k.hizIbre.hedef = aciOf(hiz, k.hizMax);
    k.devIbre.hedef = aciOf(d.devir || 0, k.devMax);
    k.hiz.textContent = String(Math.round(hiz));
    k.birim.textContent = d.birim;
    var asim = d.sinir && hiz > d.sinir + 2;
    k.hiz.setAttribute("class", "kamyon-dijital" + (asim ? " kamyon-asim" : ""));
    k.devir.textContent = String(Math.round(d.devir || 0));
    k.devir.setAttribute("class", "kamyon-dijital-k" + (d.devir > d.devir_siniri * 0.9 ? " kamyon-asim" : ""));
    var y = Math.max(0, Math.min(d.yakit || 0, 100));
    k.yakit.setAttribute("width", (104 * y / 100).toFixed(1));
    k.yakit.setAttribute("class", "kamyon-yakit" + (y < 15 ? " kamyon-yakit-az" : ""));
    if (d.sinir) {
      k.tabela.style.display = "";
      k.tabelaYazi.textContent = String(d.sinir);
      k.tabelaYazi.setAttribute("class", "kamyon-tabela-yazi" + (d.sinir >= 100 ? " kamyon-tabela-dar" : ""));
      k.sinirIsaret.style.display = "";
      k.sinirIsaret.setAttribute("transform", "rotate(" + aciOf(d.sinir, k.hizMax).toFixed(1) + ")");
    } else {
      k.tabela.style.display = "none";
      k.sinirIsaret.style.display = "none";
    }
    if (d.cruise) {
      k.cruise.style.display = "";
      k.cruise.setAttribute("transform", "rotate(" + aciOf(d.cruise, k.hizMax).toFixed(1) + ")");
      k.sabit.textContent = "Sabitleyici " + d.cruise;
    } else {
      k.cruise.style.display = "none";
      k.sabit.textContent = "";
    }
    k.vites.textContent = d.vites;
    var lamba = {};
    (d.lamba || []).forEach(function (a) { lamba[a] = true; });
    var dortlu = lamba.dortlu;
    yak(k.lamba.sol, lamba.sol || dortlu, "kamyon-yanik-sinyal");
    yak(k.lamba.sag, lamba.sag || dortlu, "kamyon-yanik-sinyal");
    yak(k.lamba.park, lamba.park, "kamyon-yanik-uyari");
    yak(k.lamba.far, lamba.uzun || lamba.kisa, lamba.uzun ? "kamyon-yanik-uzun" : "kamyon-yanik-far");
    yak(k.lamba.yakit, lamba.yakit_uyari, "kamyon-yanik-uyari");
    k.altSol.textContent = "Menzil " + d.menzil;
    k.altOrta.textContent = d.is || "";
    k.altSag.textContent = d.km;
    k.kok.className = "kamyon-pano" + (d.duraklatildi ? " kamyon-duraklatildi" : "");
    oynat();
  }
  function yak(e, acik, sinif) {
    e.setAttribute("class", "kamyon-lamba" + (acik ? " " + sinif : ""));
  }

  var istek = window.requestAnimationFrame || function (f) { return setTimeout(f, 16); };
  function oynat() {
    if (raf) return;
    raf = istek(kare);
  }
  function kare() {
    raf = 0;
    if (!K) return;
    var devam = false;
    [K.hizIbre, K.devIbre].forEach(function (i) {
      var fark = i.hedef - i.simdi;
      if (Math.abs(fark) > 0.05) {
        i.simdi += fark * 0.22;
        devam = true;
      } else {
        i.simdi = i.hedef;
      }
      i.el.setAttribute("transform", "rotate(" + i.simdi.toFixed(2) + ")");
    });
    if (devam) oynat();
  }

  function akisAc() {
    if (ES || !window.EventSource) return;
    ES = new EventSource("/kamyon/canli");
    ES.onmessage = function (ev) {
      var d;
      try { d = JSON.parse(ev.data); } catch (e) { return; }
      if (!d || !K) return;
      sonAkis = Date.now();
      guncelle(d);
    };
  }
  function akisKapat() {
    if (ES) { ES.close(); ES = null; }
  }

  P.widget("kamyon_pano", function (sec) {
    if (!K) K = kur();
    // Yoklama 1 sn'de bir gelir; akış canlıysa onun değerleri daha yeni, yoklamayınkini kullanma.
    if (Date.now() - sonAkis > 1500) guncelle(sec.data || {});
    akisAc();
    return K.kok;
  });
  P.on("render", function (sekme) {
    if (sekme !== "kamyon") akisKapat();
  });
})();
