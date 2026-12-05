"""Ajan ile kumanda eklentileri arasında paylaşılan son durum (aynı süreç). Örn. Finance özeti → eklentiler/apex."""
import threading

lock = threading.Lock()
finance = {"data": None, "generated_at": None, "stale": None, "received": None}
