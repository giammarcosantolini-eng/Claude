"""Indicatori avanzati per il Diario: forma (CTL/ATL/TSB), semaforo del recupero,
curva di potenza, disaccoppiamento cardiaco, dinamica di corsa, SWOLF, brick,
previsione del tempo a Jesolo e alimentazione in gara.

Solo numeri aggregati: niente GPS. I file FIT si leggono con fitdecode se c'e'.
"""
import datetime as dt
import glob
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
CACHE = os.path.join(DATA, "fitstats.json")
DUR = [5, 15, 30, 60, 120, 300, 600, 1200, 1800, 3600, 5400]


def _read(p, d=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return d


def _point(pts, day):
    v = None
    for d, x in sorted(pts or []):
        if d <= day:
            v = x
    return v if v is not None else (sorted(pts)[0][1] if pts else None)


# ------------------------------------------------------------ FIT
def _fit_stats(path, bike=True):
    """Potenza massima media per durata, disaccoppiamento e primi 2 km di corsa."""
    import fitdecode
    t0, recs = None, []
    with fitdecode.FitReader(path) as fr:
        for fm in fr:
            if not isinstance(fm, fitdecode.FitDataMessage) or fm.name != "record":
                continue
            ts = fm.get_value("timestamp", fallback=None)
            if ts is None:
                continue
            if t0 is None:
                t0 = ts
            g = lambda k: fm.get_value(k, fallback=None)
            spd = g("enhanced_speed")
            if spd is None:
                spd = g("speed")
            recs.append(((ts - t0).total_seconds(), g("power"), g("heart_rate"), spd, g("distance")))
    if len(recs) < 60:
        return None
    # serie al secondo (riempio i buchi con l'ultimo valore, pause brevi)
    n = int(recs[-1][0]) + 1
    pw, hr, sp = [None] * n, [None] * n, [None] * n
    for t, p, h, s, _ in recs:
        i = int(t)
        pw[i], hr[i], sp[i] = p, h, s
    # riempio solo i buchi brevi (fino a 5"): nelle pause la potenza e' zero, non l'ultimo valore
    last, age = [None, None, None], [99, 99, 99]
    for i in range(n):
        for arr, k in ((pw, 0), (hr, 1), (sp, 2)):
            if arr[i] is None:
                age[k] += 1
                arr[i] = last[k] if age[k] <= 5 else None
            else:
                last[k], age[k] = arr[i], 0
    out = {}
    if bike and sum(1 for p in pw if p) > 300:
        P = [p or 0 for p in pw]
        cs = [0]
        for p in P:
            cs.append(cs[-1] + p)
        out["mmp"] = {str(d): round(max(cs[i + d] - cs[i] for i in range(0, n - d + 1, 1 if d <= 600 else 5)) / d)
                      for d in DUR if d <= n}
    # disaccoppiamento: salto i primi 10', confronto prima e seconda meta'
    a0 = 600
    if n - a0 >= 1800:
        mid = a0 + (n - a0) // 2

        def ef(lo, hi, arr):
            ok = [i for i in range(lo, hi) if arr[i] and hr[i] and (arr is not pw or arr[i] > 40)]
            x = [arr[i] for i in ok]
            h = [hr[i] for i in ok]
            return (sum(x) / len(x)) / (sum(h) / len(h)) if len(x) > 300 else None
        src = pw if out.get("mmp") else sp
        e1, e2 = ef(a0, mid, src), ef(mid, n, src)
        if e1 and e2 and abs((e1 - e2) / e1) < .25:
            out["dec"] = round((e1 - e2) / e1 * 100, 1)
    # primi 2 km (per i brick)
    d2 = next((r for r in recs if (r[4] or 0) >= 2000), None)
    if d2:
        h = [r[2] for r in recs if r[0] <= d2[0] and r[2]]
        out["k2"] = [round(d2[0]), round(sum(h) / len(h)) if h else None]
    # tempo in 3 zone (test CONI + dati Garmin): facile fino al fondo, medio, forte (soglia e sopra)
    f1, f2 = (135, 145) if bike else (140, 158)
    z = [0, 0, 0]
    for h in hr:
        if h:
            z[0 if h <= f1 else 1 if h <= f2 else 2] += 1
    if sum(z) > 120:
        out["z3"] = z
    out["v"] = 3
    return out


def _flat_cda(path, mass):
    """[CdA mediano, watt medi, km/h medi] nei tratti piani di 60", o None."""
    if not os.path.exists(path):
        return None
    try:
        import fitdecode
    except ImportError:
        return None
    R = []
    with fitdecode.FitReader(path) as fr:
        for m in fr:
            if isinstance(m, fitdecode.FitDataMessage) and m.name == "record":
                g = lambda k: m.get_value(k, fallback=None)
                R.append((g("power"), g("enhanced_speed") or g("speed"), g("enhanced_altitude") or g("altitude"), g("distance")))
    cd = []
    for i in range(0, len(R) - 60, 30):
        w = R[i:i + 60]
        if any(None in x for x in w) or min(x[1] for x in w) < 4:
            continue
        d = w[-1][3] - w[0][3]
        if d < 200 or abs((w[-1][2] - w[0][2]) / d) >= .005:
            continue
        P, v = sum(x[0] for x in w) / 60, d / 59
        if P < 80:
            continue
        cd.append(((0.97 * P / v - 0.0045 * mass * 9.81) / (0.5 * 1.2 * v * v), P, v * 3.6))
    if len(cd) < 15:
        return None
    cd.sort()
    mid = cd[len(cd) // 2]
    return [round(mid[0], 2), round(sum(c[1] for c in cd) / len(cd)), round(sum(c[2] for c in cd) / len(cd), 1)]


def fit_cache(types):
    cache = _read(CACHE, {}) or {}
    try:
        import fitdecode  # noqa: F401
    except ImportError:
        return cache
    changed = False
    for f in glob.glob(os.path.join(DATA, "fit", "*.fit")):
        aid = os.path.basename(f)[:-4]
        if aid in cache and cache[aid].get("v") == 3:
            continue
        t = (types.get(aid) or "")
        try:
            cache[aid] = _fit_stats(f, any(k in t for k in ("cycl", "bik", "ride"))) or {}
        except Exception as e:  # file rovinato: lo salto
            cache[aid] = {"err": str(e)[:80]}
        changed = True
    if changed:
        with open(CACHE, "w", encoding="utf-8") as fh:
            json.dump(cache, fh, separators=(",", ":"))
    return cache


# ------------------------------------------------------------ calcolo
def compute(raw, A, today, rp=None, compliance=None):
    params = _read(os.path.join(DATA, "coach", "season_params.json"), {}) or {}
    sz = _read(os.path.join(DATA, "coach", "swimzones.json"), {}) or {}
    tday = today.isoformat()
    ftp = _point(params.get("ftp"), tday) or 200
    css = _point(params.get("css"), tday) or sz.get("css") or 105
    out = {"ftp": ftp, "css": css, "fc": params.get("fc")}

    # --- forma: CTL 42 giorni, ATL 7 giorni sul carico Garmin
    if A:
        d0 = min(a["day"] for a in A)
        nd = (today - d0).days + 1
        per = [0.0] * nd
        sport_day = {s: [0.0] * nd for s in ("swim", "bike", "run", "gym", "other")}
        for a in A:
            i = (a["day"] - d0).days
            if 0 <= i < nd:
                per[i] += a["load"]
                sport_day[a["sport"] if a["sport"] in sport_day else ("bike" if a["sport"] == "multi" else "other")][i] += a["load"]
        ctl = atl = 0.0
        L, C, Aa, T = [], [], [], []
        for i in range(nd):
            T.append(round(ctl - atl, 1))  # forma di stamattina = ieri
            ctl += (per[i] - ctl) / 42
            atl += (per[i] - atl) / 7
            L.append((d0 + dt.timedelta(days=i)).isoformat())
            C.append(round(ctl, 1)); Aa.append(round(atl, 1))
        k = max(0, nd - 180)
        out["pmc"] = {"labels": L[k:], "ctl": C[k:], "atl": Aa[k:], "tsb": T[k:]}
        ramp = round(C[-1] - C[-8], 1) if nd > 8 else None
        out["pmc_now"] = {"ctl": C[-1], "atl": Aa[-1], "tsb": T[-1], "ramp": ramp}
        # carico settimanale per sport
        wk = {}
        for i in range(nd):
            d = d0 + dt.timedelta(days=i)
            m = (d - dt.timedelta(days=d.weekday())).isoformat()
            w = wk.setdefault(m, {s: 0.0 for s in sport_day})
            for s in sport_day:
                w[s] += sport_day[s][i]
        out["loadsport"] = {"labels": sorted(wk), **{s: [round(wk[m][s]) for m in sorted(wk)] for s in sport_day}}

    # --- dati per seduta dal file attivita'
    cache = fit_cache({str(a.get("activityId")): a["activityType"]["typeKey"] for a in raw})
    by_id = {str(a.get("activityId")): a for a in raw}
    six = (today - dt.timedelta(days=42)).isoformat()

    # curva di potenza (bici, ultime 6 settimane contro prima)
    new, old = {}, {}
    for aid, st in cache.items():
        a = by_id.get(aid)
        if not a or not st.get("mmp"):
            continue
        tgt = new if a["startTimeLocal"][:10] >= six else old
        for d, v in st["mmp"].items():
            if v > tgt.get(d, 0):
                tgt[d] = v
    out["mmp"] = {"dur": DUR, "new": [new.get(str(d)) for d in DUR], "old": [old.get(str(d)) for d in DUR]}

    # disaccoppiamento cardiaco nelle sedute lunghe
    dec = []
    for aid, st in cache.items():
        a = by_id.get(aid)
        if a and "dec" in st:
            t = a["activityType"]["typeKey"]
            sp = "run" if "run" in t else "bike" if ("cycl" in t or "bik" in t or "ride" in t) else None
            if sp:
                dec.append([a["startTimeLocal"][:10], st["dec"], sp, round(a["duration"] / 60), (a.get("activityName") or "")[:40]])
    out["dec"] = sorted(dec)

    # tempo nelle 3 zone sulla soglia, per settimana (dove manca il file uso le zone Garmin)
    zw = {}
    for a in raw:
        d = dt.date.fromisoformat(a["startTimeLocal"][:10])
        m = (d - dt.timedelta(days=d.weekday())).isoformat()
        st = cache.get(str(a.get("activityId")), {})
        if st.get("z3"):
            z = [x / 3600 for x in st["z3"]]
        else:
            g = [(a.get("hrTimeInZone_%d" % i) or 0) / 3600 for i in range(1, 6)]
            z = [g[0] + g[1] + g[2] * .6, g[2] * .4 + g[3] * .7, g[3] * .3 + g[4]]  # Z3 Garmin e' quasi tutta sotto l'87% della soglia
        w = zw.setdefault(m, [0.0, 0.0, 0.0])
        for i in range(3):
            w[i] += z[i]
    lab = sorted(zw)[-20:]
    out["zones3"] = {"labels": lab, "easy": [round(zw[m][0], 2) for m in lab], "mid": [round(zw[m][1], 2) for m in lab], "hard": [round(zw[m][2], 2) for m in lab]}

    # dinamica di corsa e nuoto, settimanali
    def wavg(keys, cond):
        acc = {}
        for a in raw:
            if not cond(a):
                continue
            d = dt.date.fromisoformat(a["startTimeLocal"][:10])
            m = (d - dt.timedelta(days=d.weekday())).isoformat()
            w = acc.setdefault(m, {k: [0.0, 0.0] for k in keys})
            for k in keys:
                v = a.get(k)
                if v:
                    w[k][0] += v * a["duration"]; w[k][1] += a["duration"]
        lab = sorted(acc)[-26:]
        return {"labels": lab, **{k: [round(acc[m][k][0] / acc[m][k][1], 1) if acc[m][k][1] else None for m in lab] for k in keys}}
    out["rundyn"] = wavg(["averageRunningCadenceInStepsPerMinute", "avgGroundContactTime", "avgVerticalOscillation", "avgStrideLength"],
                         lambda a: "run" in a["activityType"]["typeKey"] and (a.get("distance") or 0) > 2000)
    out["swimdyn"] = wavg(["averageSwolf", "avgStrokes"], lambda a: a["activityType"]["typeKey"] == "lap_swimming" and (a.get("distance") or 0) > 500)
    out["css_hist"] = [p for p in (params.get("css") or []) if p[0] <= tday]
    out["ftp_hist"] = [p for p in (params.get("ftp") or []) if p[0] <= tday]

    # --- brick: corsa iniziata entro 20' dalla fine di una bici
    bikes = [a for a in raw if any(k in a["activityType"]["typeKey"] for k in ("cycl", "bik", "ride"))]
    bricks = []
    for r in raw:
        if "run" not in r["activityType"]["typeKey"] or (r.get("distance") or 0) < 1500:
            continue
        rs = dt.datetime.fromisoformat(r["startTimeLocal"].replace(" ", "T")[:19])
        for b in bikes:
            be = dt.datetime.fromisoformat(b["startTimeLocal"].replace(" ", "T")[:19]) + dt.timedelta(seconds=b.get("elapsedDuration") or b["duration"])
            gap = (rs - be).total_seconds()
            if -60 <= gap <= 1200:
                st = cache.get(str(r.get("activityId")), {})
                k2 = st.get("k2")
                pace = k2[0] / 2 if k2 else r["duration"] / (r["distance"] / 1000)
                bricks.append({"date": r["startTimeLocal"][:10], "bike_min": round(b["duration"] / 60), "bike_np": b.get("normPower"),
                               "run_km": round(r["distance"] / 1000, 1), "pace": round(pace), "hr": (k2 or [0, None])[1] or r.get("averageHR"),
                               "t2": round(max(0, gap))})
                break
    # passo da fresco a battito simile, per confronto
    fresh = [a for a in raw if a["activityType"]["typeKey"] == "running" and (a.get("distance") or 0) > 4000 and a.get("averageHR")
             and a["startTimeLocal"][:10] >= (today - dt.timedelta(days=90)).isoformat()]
    for b in bricks:
        sim = [a["duration"] / (a["distance"] / 1000) for a in fresh if b["hr"] and abs(a["averageHR"] - b["hr"]) <= 6]
        b["fresh"] = round(sum(sim) / len(sim)) if sim else None
    out["bricks"] = sorted(bricks, key=lambda b: b["date"])[-8:]

    # --- semaforo del recupero
    out["ready"] = None

    # --- previsione Jesolo
    kg = None
    for f in sorted(glob.glob(os.path.join(DATA, "weight", "*.json"))):
        for x in _read(f, []) or []:
            w = (x.get("latestWeight") or {}).get("weight") if isinstance(x, dict) else None
            if w:
                kg = w / 1000
    kg = kg or 75
    swim = 19 * (css + 4)  # 1900 m a CSS + 4", muta e scia compensano mare e orientamento
    p_bike = round(0.78 * ftp)

    def speed(P, cda, crr=0.0045, m=kg + 9, rho=1.2):
        v = 8.0
        for _ in range(60):  # P = v * (crr*m*g + 0.5*rho*cda*v^2) / 0.97
            f = 0.97 * P - v * (crr * m * 9.81 + 0.5 * rho * cda * v * v)
            df = -(crr * m * 9.81 + 1.5 * rho * cda * v * v)
            v -= f / df
        return v
    # CdA reale: tratti in piano di 60" (pendenza sotto 0,5%) dai file delle uscite su strada
    cdas = []
    for a in raw:
        if a["activityType"]["typeKey"] not in ("road_biking", "cycling", "gravel_cycling") or (a.get("distance") or 0) < 15000:
            continue
        aid = str(a.get("activityId"))
        st = cache.get(aid, {})
        if "cda" not in st:
            st["cda"] = _flat_cda(os.path.join(DATA, "fit", aid + ".fit"), kg + 9)
            cache[aid] = st
            with open(CACHE, "w", encoding="utf-8") as fh:
                json.dump(cache, fh, separators=(",", ":"))
        if st.get("cda"):
            cdas.append([a["startTimeLocal"][:10]] + st["cda"])
    cdas.sort()
    recent = [c for c in cdas if c[0] >= (today - dt.timedelta(days=120)).isoformat()]
    cda_best = min((c[1] for c in recent), default=None)  # la bici e la posizione di oggi quando tutto funziona
    cda_last = cdas[-1] if cdas else None
    AERO = 0.32  # con le appendici e una posizione da crono
    cda_now = cda_best if cda_best and 0.25 < cda_best < 0.8 else 0.43
    bike_ok = 90000 / speed(p_bike, AERO)
    bike_now = 90000 / speed(p_bike, cda_now)
    out["cdas"] = cdas[-8:]
    hm = (rp or {}).get("hm") or params.get("run", {}).get("HM") or 255
    run = 21.0975 * hm * 1.06  # corsa dopo 90 km: circa il 6% piu' lenta della mezza
    t = 6 * 60 + 4 * 60
    out["pred"] = {"swim": round(swim), "t": t, "bike": round(bike_ok), "bike_now": round(bike_now) if bike_now else None,
                   "run": round(run), "p_bike": p_bike, "cda": cda_now, "kg": round(kg, 1), "hm": hm,
                   "tot": round(swim + t + bike_ok + run), "tot_now": round(swim + t + bike_now + run) if bike_now else None,
                   "kmh": round(speed(p_bike, AERO) * 3.6, 1), "kmh_now": round(speed(p_bike, cda_now) * 3.6, 1), "aero": AERO,
                   "cda_last": cda_last, "p_250": round(0.5 * 1.2 * cda_now * (90000 / 10200) ** 3 / 0.97 + 0.0045 * (kg + 9) * 9.81 * 90000 / 10200 / 0.97)}

    # --- alimentazione in gara (dalla previsione)
    bh, rh = bike_ok / 3600, run / 3600
    out["fuel"] = {"bike_h": round(bh, 2), "run_h": round(rh, 2), "bike_g": round(80 * bh), "run_g": round(50 * rh),
                   "gels_bike": math.ceil(80 * bh / 25), "gels_run": math.ceil(50 * rh / 25),
                   "fluid_l": round(0.7 * bh + 0.5 * rh, 1), "sodium": round(600 * (bh + rh))}
    out["compliance"] = compliance or []
    return out


def readiness(daily):
    """Semaforo di oggi da HRV, sonno e battito a riposo."""
    L = daily.get("labels") or []
    if not L:
        return None
    i = len(L) - 1
    hrv, hrv7, sl, rhr = daily["hrv"][i], daily["hrv7"][i], daily["sleep"][i], daily["rhr"][i]
    base = [x for x in daily["rhr"][-31:-1] if x]
    rb = sum(base) / len(base) if base else None
    pts, why = 0, []
    if hrv and hrv7:
        r = hrv / hrv7
        pts += 2 if r >= .9 else 1 if r >= .8 else 0
        why.append("HRV %d (%d%% della media)" % (hrv, round(r * 100)))
    if sl:
        pts += 2 if sl >= 7 else 1 if sl >= 6 else 0
        why.append("sonno %dh%02d" % (int(sl), round(sl % 1 * 60)))
    if rhr and rb:
        dd = rhr - rb
        pts += 2 if dd <= 2 else 1 if dd <= 5 else 0
        why.append("battito a riposo %d (%+d sulla media)" % (rhr, round(dd)))
    n = len(why)
    if not n:
        return None
    sc = pts / (2 * n)
    lvl = "good" if sc >= .8 else "warn" if sc >= .5 else "bad"
    txt = {"good": "Verde: via libera alle sedute dure", "warn": "Giallo: allenati, ma tieni i target bassi della fascia",
           "bad": "Rosso: oggi seduta facile o riposo"}[lvl]
    return {"date": L[i], "lvl": lvl, "txt": txt, "why": why}
