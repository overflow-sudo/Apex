"""APEX Control Center — merkezi sunucu, Windows ajanı ve ortak protokol.

    merkez/protocol.py   mesaj tipleri, komut kataloğu, parametre doğrulama (sunucu + ajan ortak, Python 3.8+)
    merkez/ws.py         küçük RFC 6455 WebSocket katmanı (stdlib)
    merkez/server/       Ubuntu'da çalışan merkezi sunucu (Docker)
    merkez/agent/        Windows ajanı (kumandanın içinde eklentiler/merkez/ ile başlar)
    merkez/web/          merkezi web paneli

Ayrıntılar: docs/ARCHITECTURE.md, docs/AGENT_PROTOCOL.md
"""
VERSION = "0.1.0"
