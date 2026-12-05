# APEX Control Center sunucusu. Sadece Python stdlib; dış bağımlılık yok.
# Derleme bağlamı depo kökü:  docker compose -f deploy/compose.yaml build
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ACC_DATA=/data
RUN groupadd -g 1000 acc && useradd -u 1000 -g 1000 -M -d /nonexistent -s /usr/sbin/nologin acc
WORKDIR /app
COPY merkez/__init__.py merkez/protocol.py merkez/ws.py /app/merkez/
COPY merkez/server /app/merkez/server
COPY merkez/web /app/merkez/web
USER 1000:1000
EXPOSE 8771
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import ssl,urllib.request,json,os;p=os.environ.get('ACC_PORT','8771');c=ssl.create_default_context(cafile=os.environ.get('ACC_CA_CERT','/tls/ca.crt'));r=urllib.request.urlopen('https://127.0.0.1:%s/api/health'%p,context=c,timeout=4);assert json.load(r)['ok']"
CMD ["python", "-m", "merkez.server"]
