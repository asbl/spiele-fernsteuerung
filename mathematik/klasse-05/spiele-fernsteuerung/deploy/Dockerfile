FROM python:3.14-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000
WORKDIR /app
RUN python3 -m pip install --no-cache-dir segno==1.6.6

COPY spiele-fernsteuerung/server.py \
     spiele-fernsteuerung/plugin.py \
     spiele-fernsteuerung/fragen.json \
     spiele-fernsteuerung/index.html \
     spiele-fernsteuerung/quiz.html \
     spiele-fernsteuerung/pad.html \
     spiele-fernsteuerung/fern-client.js \
     spiele-fernsteuerung/gipfel.py \
     spiele-fernsteuerung/antwortvergleich.py \
     spiele-fernsteuerung/gipfel.html \
     spiele-fernsteuerung/gipfel-pad.html \
     spiele-fernsteuerung/gipfel.css \
     spiele-fernsteuerung/classroom-test.js \
     spiele-fernsteuerung/classroom-test.css \
     ./spiele-fernsteuerung/
COPY potenzen/besondere-zahlen-spiele/bingo.html \
     potenzen/besondere-zahlen-spiele/wer-bin-ich.html \
     potenzen/besondere-zahlen-spiele/sortierspiel.html \
     potenzen/besondere-zahlen-spiele/mathe-memory.html \
     potenzen/besondere-zahlen-spiele/turnier-scoreboard.html \
     ./potenzen/besondere-zahlen-spiele/

RUN adduser -D -u 10001 fern && chown -R fern:fern /app
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=6 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/ping', timeout=2).read()" || exit 1
CMD ["python3", "-u", "spiele-fernsteuerung/server.py"]
