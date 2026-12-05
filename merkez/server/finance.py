"""
Apex Finance entegrasyonu — SALT OKUNUR.

Control Center Finance'in veritabanına ve gizli anahtarlarına hiç dokunmaz. Sunucudaki ayrı bir zamanlayıcı
(deploy/finance/acc-finance-summary.*) Finance'in kendi API'sini okuyup özeti bir JSON dosyasına yazar; burada sadece
o dosya okunur. Finance kapalıysa ya da dosya eskiyse panel bunu açıkça gösterir, Control Center çalışmaya devam eder.
"""
import json, os, time

STALE_AFTER = 10 * 60


class Finance:
    def __init__(self, path):
        self.path = path
        self._cache = (None, None)       # (mtime, data)

    def read(self):
        if not self.path:
            return {"ok": False, "error": "Finance entegrasyonu yapılandırılmamış"}
        try:
            st = os.stat(self.path)
        except OSError:
            return {"ok": False, "error": "Finance özeti henüz üretilmedi"}
        if self._cache[0] != st.st_mtime:
            try:
                with open(self.path, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                return {"ok": False, "error": "Finance özeti okunamadı"}
            self._cache = (st.st_mtime, data)
        data = self._cache[1]
        age = time.time() - st.st_mtime
        if not isinstance(data, dict) or not data.get("ok"):
            return {"ok": False, "error": (data or {}).get("hata") or "Finance hata bildirdi", "mtime": st.st_mtime,
                    "age": age, "stale": age > STALE_AFTER}
        return {"ok": True, "data": data, "mtime": st.st_mtime, "age": age, "stale": age > STALE_AFTER}
