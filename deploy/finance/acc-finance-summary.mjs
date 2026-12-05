// APEX Control Center — Finance özeti (SALT OKUNUR). apex-finance konteynerinin İÇİNDE stdin'den çalışır.
// Bellekte kısa ömürlü bir jeton üretir, Finance'in kendi API'sini loopback üzerinden okur ve sadece özet JSON'u yazar.
// Jeton yazdırılmaz ve saklanmaz. Finance veritabanına dokunmaz. Çıktı biçimi eklentiler/apex (_portfoy) ile aynıdır.
import { readFileSync } from 'node:fs';
const { signToken } = await import('/app/server/auth.ts');
const cfg = JSON.parse(readFileSync('/data/config.json', 'utf8')).auth;
const H = { Authorization: `Bearer ${signToken(cfg).token}` };
const get = async (p, ms = 20000) => {
  const r = await fetch('http://127.0.0.1:8787' + p, { headers: H, signal: AbortSignal.timeout(ms) });
  if (!r.ok) throw new Error(`HTTP ${r.status} ${p.split('/').slice(0, 3).join('/')}`);
  return r.json();
};
const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const thin = (pts, n = 60) => {
  if (pts.length <= n) return pts;
  const step = (pts.length - 1) / (n - 1);
  return Array.from({ length: n }, (_, i) => pts[Math.round(i * step)]);
};
try {
  const ps = await get('/api/portfolios');
  const list = [...(ps.portfolios ?? ps)].sort((a, b) => (a.id === ps.activePortfolioId ? -1 : b.id === ps.activePortfolioId ? 1 : 0));
  const out = [];
  for (const p of list) {
    const s = await get(`/api/portfolios/${p.id}/summary`);
    let names = {};
    try { names = (await get(`/api/portfolios/${p.id}/transactions`)).instruments ?? {}; } catch { /* semboller isteğe bağlı */ }
    let hist = [];
    try { hist = ((await get(`/api/portfolios/${p.id}/history`, 60000)).points ?? []).filter((x) => num(x.valueBase) !== null && num(x.investedBase) !== null); } catch { /* geçmiş isteğe bağlı */ }
    const g = thin(hist);
    const varliklar = (s.positions ?? []).map((x) => {
      const ins = names[x.instrumentId] ?? {};
      return { sembol: ins.symbol ?? String(x.instrumentId).split(':').pop(), ad: ins.name ?? '', deger: num(x.valueBase),
        kz: num(x.unrealizedBase), kz_yuzde: num(x.unrealizedPct), gun: num(x.dayChangeBase), agirlik: num(x.weight),
        fiyat: num(x.price), para: x.priceCurrency ?? null };
    });
    const nakit = num(s.cashBase) ?? 0;
    if (nakit > 0.005) varliklar.push({ sembol: 'Nakit', ad: '', deger: nakit, kz: null, kz_yuzde: null, gun: null, agirlik: null, fiyat: null, para: null });
    out.push({
      id: p.id, ad: p.name, para: s.baseCurrency, toplam: num(s.totalValueBase), fiyatli: num(s.pricedValueBase),
      yatirilan: num(s.investedBase), kz: num(s.totalPnlBase), kz_yuzde: num(s.totalReturnPct), gun: num(s.dayChangeBase),
      gun_yuzde: num(s.dayChangePct), gerceklesen: num(s.realizedBase), gerceklesmeyen: num(s.unrealizedBase),
      fiyatsiz: (s.unpricedInstrumentIds ?? []).length, fiyat_hatasi: (s.quoteErrors ?? []).length,
      varliklar, dagilim: ((s.allocation ?? {}).type ?? []).slice(0, 6).map((a) => ({ ad: a.label, oran: a.weight })),
      grafik: g.map((x) => x.valueBase), grafik_yatirilan: g.map((x) => x.investedBase),
      grafik_ilk: hist[0]?.date ?? null, grafik_son: hist.at(-1)?.date ?? null, zaman: s.generatedAt ?? null,
    });
  }
  console.log(JSON.stringify({ ok: true, hata: '', ts: Date.now() / 1000, kaynak: 'apex-finance-api', portfoyler: out }));
} catch (e) {
  console.log(JSON.stringify({ ok: false, hata: String(e.message ?? e).slice(0, 120), ts: Date.now() / 1000, portfoyler: [] }));
}
