"""Quadro per il coach: stato di oggi, ultimi giorni e piano dei prossimi giorni.

Uso:  python3 coach_brief.py [giorni]      (default 7)
Legge solo i file in data/ (scaricati da pull.py) e il piano Jesolo (season.html,
rigenerato con season.py se manca o e' di un altro giorno). Non scrive nulla in data/.
"""
import datetime as dt
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
RACE = dt.date(2027, 4, 24)
TARGET = "sotto 5h30"
SPORT = {"running": "corsa", "track_running": "corsa", "trail_running": "corsa", "treadmill_running": "corsa",
         "cycling": "bici", "road_biking": "bici", "indoor_cycling": "bici", "virtual_ride": "bici",
         "lap_swimming": "nuoto", "open_water_swimming": "nuoto", "strength_training": "forza",
         "multi_sport": "triathlon", "resort_skiing": "sci", "walking": "camminata", "hiking": "camminata"}


def rj(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def series(folder, key):
    out = {}
    for f in sorted(glob.glob(os.path.join(DATA, folder, "*.json"))):
        j = rj(f, [])
        for x in (j if isinstance(j, list) else [j]):
            if isinstance(x, dict) and x.get(key):
                out[x[key]] = x
    return out


def avg(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def f0(x, unit=""):
    return "n.d." if x is None else "%.0f%s" % (x, unit)


def hm(sec):
    m = int(round((sec or 0) / 60))
    return "%dh%02d" % (m // 60, m % 60)


def plan_days():
    path = os.path.join(HERE, "season.html")
    today = dt.date.today()
    fresh = os.path.exists(path) and dt.date.fromtimestamp(os.path.getmtime(path)) == today
    if not fresh:
        subprocess.run([sys.executable, os.path.join(HERE, "season.py")], cwd=HERE,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        h = open(path, encoding="utf-8").read()
        k = h.index("const D=") + len("const D=")
        D, _ = json.JSONDecoder().raw_decode(h[k:])
    except (OSError, ValueError):
        return {}
    return {d["date"]: d for w in D.get("weeks", []) for d in w.get("days", [])}


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    today = dt.date.today()
    since = (today - dt.timedelta(days=n - 1)).isoformat()
    base_from = (today - dt.timedelta(days=28)).isoformat()

    sleep, hrv, daily, weight = (series("sleep", "calendarDate"), series("hrv", "calendarDate"),
                                 series("daily", "calendarDate"), series("weight", "summaryDate"))
    acts = rj(os.path.join(DATA, "activities.json"), []) or []
    fa = rj(os.path.join(DATA, "fitnessage.json"), {}) or {}

    print("# Quadro coach — %s" % today.strftime("%d/%m/%Y"))
    print("Gara: Ironman 70.3 Jesolo, %s — mancano %d giorni (%d settimane). Obiettivo %s."
          % (RACE.strftime("%d/%m/%Y"), (RACE - today).days, (RACE - today).days // 7, TARGET))

    # profilo
    w = [weight[k] for k in sorted(weight)]
    last_w = w[-1]["latestWeight"]["weight"] / 1000 if w else None
    w14 = avg([x["latestWeight"]["weight"] / 1000 for x in w
               if x["summaryDate"] >= (today - dt.timedelta(days=14)).isoformat()])
    print("\n## Profilo (Garmin)")
    print("- Età: %s anni; età fitness %s" % (fa.get("chronologicalAge", "n.d."), f0(fa.get("fitnessAge"))))
    print("- Peso: ultimo %s kg (%s); media 14 giorni %s kg"
          % ("%.1f" % last_w if last_w else "n.d.", w[-1]["summaryDate"] if w else "-",
             "%.1f" % w14 if w14 else "n.d."))

    # recupero
    def base(d, f):
        return avg([f(d[k]) for k in d if base_from <= k < today.isoformat()])
    rhr_b = base(daily, lambda x: (x.get("heartRate") or {}).get("restingValue"))
    slp_b = base(sleep, lambda x: (x.get("sleepTimeSeconds") or 0) / 3600 or None)
    print("\n## Recupero, ultime %d notti (base 28 gg: FC riposo %s, sonno %.1f h)" % (n, f0(rhr_b), slp_b or 0))
    print("| Data | Sonno | Punteggio | HRV notte | HRV 7gg | Stato HRV | FC riposo | Stress | Body Battery max |")
    print("|---|---|---|---|---|---|---|---|---|")
    for d in sorted(k for k in sleep if k >= since):
        s, h, y = sleep[d], hrv.get(d, {}), daily.get(d, {})
        print("| %s | %.1f h | %s | %s | %s | %s | %s | %s | %s |" % (
            d[5:], (s.get("sleepTimeSeconds") or 0) / 3600,
            ((s.get("sleepScores") or {}).get("overall") or {}).get("value", "-"),
            h.get("lastNightAvg", "-"), h.get("weeklyAvg", "-"), h.get("status", "-"),
            (y.get("heartRate") or {}).get("restingValue", "-"), (y.get("stress") or {}).get("avgLevel", "-"),
            (y.get("bodyBattery") or {}).get("maxValue", "-")))
    t = today.isoformat()
    h, s, y = hrv.get(t, {}), sleep.get(t, {}), daily.get(t, {})
    flags = []
    if h.get("status") in ("LOW", "POOR"):
        flags.append("HRV %s" % h["status"])
    if (s.get("sleepTimeSeconds") or 1e9) < 6 * 3600:
        flags.append("sonno sotto 6 h")
    rhr = (y.get("heartRate") or {}).get("restingValue")
    if rhr and rhr_b and rhr >= rhr_b + 5:
        flags.append("FC riposo +%d sulla base" % (rhr - rhr_b))
    light = "ROSSO" if len(flags) >= 2 else "GIALLO" if flags else "VERDE"
    print("\nSemaforo di oggi: %s%s" % (light, " (" + ", ".join(flags) + ")" if flags else ""))

    # allenamenti
    print("\n## Allenamenti dal %s" % since)
    tot = {}
    for a in sorted(acts, key=lambda a: a.get("startTimeLocal", "")):
        if a.get("startTimeLocal", "") < since:
            continue
        sp = SPORT.get((a.get("activityType") or {}).get("typeKey"), (a.get("activityType") or {}).get("typeKey"))
        km = (a.get("distance") or 0) / 1000
        r = tot.setdefault(sp, [0, 0, 0])
        r[0] += a.get("duration") or 0
        r[1] += km
        r[2] += a.get("activityTrainingLoad") or 0
        extra = ""
        if a.get("averagePower"):
            extra = ", %s W medi" % f0(a.get("averagePower"))
        if sp == "corsa" and km:
            p = (a.get("duration") or 0) / km
            extra = ", %d:%02d/km" % (p // 60, p % 60)
        print("- %s %s: %s, %.1f km, FC %s%s, carico %s" % (
            a["startTimeLocal"][5:16], sp, hm(a.get("duration")), km, f0(a.get("averageHR")), extra,
            f0(a.get("activityTrainingLoad"))))
    for sp, (sec, km, tl) in sorted(tot.items(), key=lambda x: -x[1][0]):
        print("  Totale %s: %s, %.1f km, carico %.0f" % (sp, hm(sec), km, tl))

    # piano
    days = plan_days()
    print("\n## Piano Jesolo (indicativo, non certo), oggi e prossimi 3 giorni")
    for i in range(4):
        d = (today + dt.timedelta(days=i)).isoformat()
        x = days.get(d)
        if not x:
            continue
        ss = ["%s %s (%s')" % (q.get("start", ""), q.get("title", ""), q.get("dur", "")) for q in x.get("sessions", [])]
        print("- %s: %s" % (d, "; ".join(ss) or "riposo"))
        for q in x.get("sessions", []) if i == 0 else []:
            for st in q.get("steps", []):
                print("    · %s" % st)

    cal = (rj(os.path.join(DATA, "calendar", "events.json"), {}) or {}).get("events", [])
    end = (today + dt.timedelta(days=7)).isoformat()
    cal = sorted((e for e in cal if today.isoformat() <= e.get("start", "")[:10] <= end), key=lambda e: e["start"])
    if cal:
        print("\n## Impegni in calendario, prossimi 7 giorni")
        for e in cal:
            when = e["start"][5:10] + (" tutto il giorno" if e.get("allday") else " %s-%s" % (e["start"][11:16], e["end"][11:16]))
            print("- %s: %s" % (when, e.get("title", "")))

    params = rj(os.path.join(DATA, "coach", "season_params.json"), {}) or {}
    st = params.get("storico", [])[-3:]
    if st:
        print("\n## Ultime decisioni nel piano")
        for x in st:
            print("- %s" % x)


if __name__ == "__main__":
    main()
