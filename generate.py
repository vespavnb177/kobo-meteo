#!/usr/bin/env python3
"""Genera meteo.png (600x800, scala di grigi) per Kobo Touch con dati Open-Meteo."""
import json, math, os, sys, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont

CITTA = "SACILE"
LAT, LON = 45.95, 12.50
TZ = "Europe/Rome"
URL = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
       "&current=is_day,temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,precipitation"
       "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset"
       "&timezone=%s&forecast_days=6" % (LAT, LON, TZ))

GIORNI = ["LUN", "MAR", "MER", "GIO", "VEN", "SAB", "DOM"]
MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]

def codice(c):
    """weather_code -> (icona, testo)"""
    if c == 0: return "sole", "Sereno"
    if c == 1: return "sole", "Prevalentemente sereno"
    if c == 2: return "parz", "Parz. nuvoloso"
    if c == 3: return "nuvo", "Nuvoloso"
    if c in (45, 48): return "nebbia", "Nebbia"
    if c in (51, 53, 55, 56, 57): return "pioggia", "Pioggerella"
    if c in (61, 63, 65, 66, 67, 80, 81, 82): return "pioggia", "Pioggia"
    if c in (71, 73, 75, 77, 85, 86): return "neve", "Neve"
    if c in (95, 96, 99): return "temporale", "Temporale"
    return "nuvo", "Variabile"

def segno(v):
    n = int(round(v))
    return ("+%d°" % n) if n > 0 else ("%d°" % n)

# ---------- disegno ----------
S = 2
CW, CH = 620, 720
img = Image.new("L", (CW * S, CH * S), 255)
d = ImageDraw.Draw(img)
FD = "/usr/share/fonts/truetype/dejavu/"

def F(size, bold=False, cond=False):
    base = "DejaVuSansCondensed" if cond else "DejaVuSans"
    return ImageFont.truetype(FD + base + ("-Bold" if bold else "") + ".ttf", size * S)

def T(x, y, s, f, anchor="la", fill=0):
    d.text((x * S, y * S), s, font=f, fill=fill, anchor=anchor)

def cloud(cx, cy, w, fill=215, line=0, lw=5):
    u = w / 100.0
    parts = [(cx - 20*u, cy, 22*u), (cx + 4*u, cy - 13*u, 28*u), (cx + 28*u, cy + 2*u, 20*u)]
    rect = (cx - 30*u, cy, cx + 40*u, cy + 22*u)
    for grow, col in ((lw, line), (0, fill)):
        for x, y, r in parts:
            d.ellipse((x - r - grow, y - r - grow, x + r + grow, y + r + grow), fill=col)
        d.rounded_rectangle((rect[0] - grow, rect[1], rect[2] + grow, rect[3] + grow), radius=11*u, fill=col)
    d.rectangle((rect[0] + 2, rect[1] - 6*u, rect[2] - 2, rect[3] - 3), fill=fill)

def sun(cx, cy, r, rays=True, lw=7):
    if rays:
        for i in range(8):
            a = i * math.pi / 4
            d.line((cx + math.cos(a)*r*1.35, cy + math.sin(a)*r*1.35,
                    cx + math.cos(a)*r*1.85, cy + math.sin(a)*r*1.85), fill=0, width=lw)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255, outline=0, width=lw)

def rain(cx, cy, w):
    cloud(cx, cy - w*0.12, w)
    u = w / 100.0
    for i in range(3):
        x = cx - 28*u + i * 28*u
        d.line((x, cy + 28*u, x - 9*u, cy + 50*u), fill=0, width=max(4, int(6*u)))

def snow(cx, cy, w):
    cloud(cx, cy - w*0.12, w)
    u = w / 100.0
    for i in range(3):
        x = cx - 25*u + i * 25*u
        for dy in (36*u, 52*u):
            if (i % 2 == 0) == (dy == 36*u):
                d.ellipse((x - 4*u, cy + dy - 4*u, x + 4*u, cy + dy + 4*u), fill=0)

def fog(cx, cy, w):
    u = w / 100.0
    for i, (dx, ww) in enumerate(((0, 70), (8, 60), (-6, 64), (4, 50))):
        y = cy - 22*u + i * 15*u
        d.line((cx - ww*u/2 + dx*u, y, cx + ww*u/2 + dx*u, y), fill=0, width=max(5, int(8*u)))

def storm(cx, cy, w):
    cloud(cx, cy - w*0.12, w, fill=170)
    u = w / 100.0
    pts = [(cx + 2*u, cy + 18*u), (cx - 12*u, cy + 42*u), (cx - 1*u, cy + 42*u),
           (cx - 8*u, cy + 62*u), (cx + 16*u, cy + 34*u), (cx + 4*u, cy + 34*u), (cx + 14*u, cy + 18*u)]
    d.polygon(pts, fill=255, outline=0)

def partly(cx, cy, w):
    sun(cx - w*0.16, cy - w*0.16, w*0.19, rays=True, lw=max(5, int(w*0.035)))
    cloud(cx + w*0.08, cy + w*0.10, w*0.82)

def fase_luna(now):
    """ritorna (eta_giorni, nome_fase)"""
    P = 29.530588853
    rif = datetime(2000, 1, 6, 18, 14, tzinfo=ZoneInfo("UTC"))
    eta = ((now - rif).total_seconds() / 86400.0) % P
    nomi = [(1.85, "Luna nuova"), (5.54, "Luna crescente"), (9.23, "Primo quarto"),
            (12.92, "Gibbosa crescente"), (16.61, "Luna piena"), (20.30, "Gibbosa calante"),
            (23.99, "Ultimo quarto"), (27.68, "Luna calante"), (99, "Luna nuova")]
    for lim, nome in nomi:
        if eta < lim:
            return eta, nome

def moon(cx, cy, r, eta, lw=6):
    P = 29.530588853
    k = math.cos(2 * math.pi * eta / P)
    crescente = eta < P / 2
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    sx, dx = [], []
    N = 60
    for i in range(N + 1):
        y = -r + 2 * r * i / N
        sq = math.sqrt(max(0.0, 1 - (y / r) ** 2))
        bordo = r * sq
        term = r * k * sq
        if crescente:   # parte buia a sinistra (emisfero nord)
            sx.append((cx - bordo, cy + y)); dx.append((cx + term, cy + y))
        else:           # parte buia a destra
            sx.append((cx - term, cy + y)); dx.append((cx + bordo, cy + y))
    d.polygon(sx + dx[::-1], fill=110)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=0, width=lw)

NOTTE = {"on": False, "eta": 0.0}

def icon(kind, cx, cy, w):
    if NOTTE["on"] and kind in ("sole", "parz"):
        if kind == "sole":
            moon(cx, cy, w * 0.36, NOTTE["eta"], lw=max(5, int(w * 0.035)))
        else:
            moon(cx - w * 0.16, cy - w * 0.16, w * 0.21, NOTTE["eta"], lw=max(5, int(w * 0.035)))
            cloud(cx + w * 0.08, cy + w * 0.10, w * 0.82)
        return
    _icon(kind, cx, cy, w)

def _icon(kind, cx, cy, w):
    {"sole": lambda: sun(cx, cy, w*0.27, lw=max(5, int(w*0.04))),
     "parz": lambda: partly(cx, cy, w),
     "nuvo": lambda: cloud(cx, cy, w*0.95),
     "nebbia": lambda: fog(cx, cy, w),
     "pioggia": lambda: rain(cx, cy, w*0.95),
     "temporale": lambda: storm(cx, cy, w*0.95),
     "neve": lambda: snow(cx, cy, w*0.95)}[kind]()

def hm(iso):
    return iso[11:16]

def disegna(j):
    now = datetime.now(ZoneInfo(TZ))
    cur, day = j["current"], j["daily"]
    ic, testo = codice(cur["weather_code"])
    temp = segno(cur["temperature_2m"])
    eta, nome_fase = fase_luna(now)
    NOTTE["eta"] = eta
    NOTTE["on"] = (cur.get("is_day", 1) == 0)
    if NOTTE["on"] and testo == "Sereno":
        testo = "Notte serena"

    # intestazione
    T(20, 8, CITTA, F(30, True))
    T(600, 14, "%s %d %s" % (GIORNI[now.weekday()].lower(), now.day, MESI[now.month - 1]), F(22), "ra")
    T(318, 18, nome_fase, F(17), "ma")
    d.line((20*S, 52*S, 600*S, 52*S), fill=0, width=4*S)

    # ---- colonna sinistra: adesso ----
    icon(ic, 178*S, 154*S, 158*S)
    T(178, 296, temp, F(92 if len(temp) <= 3 else 80, True), "mm")
    T(178, 362, testo, F(28 if len(testo) <= 12 else 22, True), "mm")

    stat = [("PERCEPITA", segno(cur["apparent_temperature"])),
            ("UMIDITÀ", "%d%%" % round(cur["relative_humidity_2m"])),
            ("VENTO", "%d km/h" % round(cur["wind_speed_10m"])),
            ("PIOGGIA", "%.1f mm" % cur.get("precipitation", 0)),
            ("ALBA", hm(day["sunrise"][0])),
            ("TRAMONTO", hm(day["sunset"][0]))]
    bw, bh, gx, gy = 148, 74, 14, 12
    for i, (lab, val) in enumerate(stat):
        x0 = 20 + (i % 2) * (bw + gx)
        y0 = 402 + (i // 2) * (bh + gy)
        d.rounded_rectangle((x0*S, y0*S, (x0 + bw)*S, (y0 + bh)*S), radius=12*S, outline=0, width=3*S)
        T(x0 + bw/2, y0 + 17, lab, F(14), "mm")
        T(x0 + bw/2, y0 + 49, val, F(28 if len(val) < 6 else 23, True), "mm")


    # ---- separatore ----
    d.line((345*S, 66*S, 345*S, 680*S), fill=170, width=2*S)

    # ---- colonna destra: prossimi giorni ----
    T(362, 64, "PROSSIMI GIORNI", F(15, True))
    for i in range(5):
        k = i + 1
        data = datetime.fromisoformat(day["time"][k])
        ic2, _ = codice(day["weather_code"][k])
        y0 = 92 + i * 118
        if i:
            d.line((362*S, (y0 - 4)*S, 600*S, (y0 - 4)*S), fill=200, width=2*S)
        T(362, y0 + 54, GIORNI[data.weekday()], F(22, True), "lm")
        _sv = NOTTE["on"]; NOTTE["on"] = False
        icon(ic2, 456*S, (y0 + 54)*S, 66*S)
        NOTTE["on"] = _sv
        T(600, y0 + 38, "%d° / %d°" % (round(day["temperature_2m_max"][k]), round(day["temperature_2m_min"][k])),
          F(20, True, True), "rm")
        T(600, y0 + 74, "☂ %s%%" % day["precipitation_probability_max"][k], F(18), "rm")

    T(310, 704, "Aggiornato %s" % now.strftime("%H:%M"), F(14), "mm", fill=110)

def main():
    if len(sys.argv) > 1:                       # prova con un file JSON locale
        j = json.load(open(sys.argv[1]))
    else:
        req = urllib.request.Request(URL, headers={"User-Agent": "kobo-meteo"})
        j = json.load(urllib.request.urlopen(req, timeout=30))
    disegna(j)
    out = img.resize((CW, CH), Image.LANCZOS)
    out.save(os.path.join(os.path.dirname(os.path.abspath(__file__)), "meteo.png"))
    print("meteo.png creato")

if __name__ == "__main__":
    main()
