#!/usr/bin/env python3
"""Homepage (gethomepage) customapi kartı için Control Center özeti yazar.

Veritabanını SALT OKUNUR açar; hiçbir şey yazmaz, komut göndermez. Çıktıda
anahtar, token, IP veya MAC yoktur: yalnızca durum, kullanım yüzdeleri, mod ve çalan.

Kullanım: acc-homepage-summary.py <control-center.db> <çıktı.json> [cihaz-adı]
"""
import json, os, sqlite3, sys, tempfile, time



def ago(sec):
    sec = int(max(0, sec))
    if sec < 3600: return "%d dk önce" % max(1, sec // 60)
    if sec < 86400: return "%d sa önce" % (sec // 3600)
    return "%d gün önce" % (sec // 86400)


def pct(v, temp=None):
    if not isinstance(v, (int, float)): return "—"
    s = "%%%d" % round(v)
    return s + (" · %d °C" % round(temp) if isinstance(temp, (int, float)) else "")


def summary(db, want=None):
    c = sqlite3.connect("file:%s?mode=ro" % db, uri=True, timeout=5)
    # Bağlıyken sunucu geçmişe history_every sn'de bir satır yazar; canlılığı ona göre ölçeriz
    # (last_heartbeat sütunu yalnızca bağlanınca güncellenir).
    try: every = float(json.loads(c.execute("SELECT v FROM settings WHERE k = 'history_every'").fetchone()[0]))
    except Exception: every = 30
    online_sec = max(90, 3 * every)
    rows = c.execute("SELECT d.id, d.name, MAX(COALESCE(d.last_seen, 0), COALESCE((SELECT MAX(ts) FROM telemetry t WHERE t.device_id = d.id), 0)), d.state "
                     "FROM devices d WHERE d.revoked = 0 AND d.mock = 0").fetchall()
    rows.sort(key=lambda r: -r[2])
    if want: rows = [r for r in rows if r[1] == want] or rows
    if not rows: return {"ok": False, "status": "Cihaz yok", "cpu": "—", "gpu": "—", "ram": "—", "mode": "—", "media": "—"}
    dev_id, name, hb, state = rows[0]
    st = json.loads(state or "{}")
    now = time.time()
    t = c.execute("SELECT ts, data FROM telemetry WHERE device_id = ? ORDER BY ts DESC LIMIT 1", (dev_id,)).fetchone()
    online = bool(t) and now - t[0] < online_sec
    p = json.loads(t[1]) if online else {}
    mode = st.get("mode") or {}
    titles = {x.get("key"): x.get("title") for x in mode.get("profiles") or []}
    if mode.get("current"): mode_s = titles.get(mode["current"], mode["current"])
    elif mode.get("last"): mode_s = "Özel (son: %s)" % titles.get(mode["last"], mode["last"])
    else: mode_s = "—"
    m = st.get("media") if online else None
    media = "—"
    if m and m.get("title"):
        media = m["title"] + (" · " + m["artist"] if m.get("artist") else "") + ("" if m.get("playing", True) else " (duraklatıldı)")
        if len(media) > 34: media = media[:32].rstrip() + "…"
    return {
        "ok": True, "device": name,
        "status": "Çevrimiçi" if online else ("Çevrimdışı · " + ago(now - hb) if hb else "Hiç bağlanmadı"),
        "cpu": pct(p.get("cpu"), p.get("cpu_t")), "gpu": pct(p.get("gpu"), p.get("gpu_t")), "ram": pct(p.get("ram")),
        "mode": mode_s if online else "—", "media": media,
        "updated": time.strftime("%H:%M", time.localtime(now)),
    }


def main():
    if len(sys.argv) < 3: sys.exit(__doc__)
    db, out = sys.argv[1], sys.argv[2]
    try:
        d = summary(db, sys.argv[3] if len(sys.argv) > 3 else None)
    except Exception as e:  # kart "Hata" göstersin, ayrıntı journal'a
        print("özet üretilemedi: %s" % type(e).__name__, file=sys.stderr)
        d = {"ok": False, "status": "Hata", "cpu": "—", "gpu": "—", "ram": "—", "mode": "—", "media": "—", "updated": time.strftime("%H:%M")}
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(out)), prefix=".acc-")
    with os.fdopen(fd, "w") as f: json.dump(d, f, ensure_ascii=False)
    os.chmod(tmp, 0o644)
    os.replace(tmp, out)


if __name__ == "__main__":
    main()
