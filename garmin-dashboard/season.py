"""Piano giornaliero dal 30/11/2026 a Ironman 70.3 Jesolo (24/04/2027).

Uso:  python season.py   -> crea season.html (pagina separata dalla dashboard)
Legge: data/calendar/season.json (impegni), data/coach/strength.json, data/coach/track.json
"""
import datetime as dt
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
D = dt.date
START, RACE = D(2026, 11, 30), D(2027, 4, 24)
HOLIDAYS = {D(2026, 12, 8), D(2026, 12, 25), D(2026, 12, 26), D(2027, 1, 1), D(2027, 1, 6),
            D(2027, 3, 29), D(2027, 4, 25)}
GG = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"]


def rj(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def P(s):
    s = int(round(s))
    return "%d:%02d" % (s // 60, s % 60)


def m2hm(m):
    return "%d:%02d" % (m // 60, m % 60)


# ------------------------------------------------------------------ riferimenti che crescono nel tempo
def lerp(a, b, t):
    return a + (b - a) * max(0.0, min(1.0, t))


def frac(d, d0, d1):
    return (d - d0).days / max(1, (d1 - d0).days)


PARAMS = rj(os.path.join(DATA, "coach", "season_params.json"), {}) or {}


def ftp(d):  # punti (data, watt) in data/coach/season_params.json, aggiornati dopo ogni test
    pts = PARAMS.get("ftp") or [["2026-11-01", 194]]
    val = pts[0][1]
    for ds, w in pts:
        if d >= D.fromisoformat(ds):
            val = w
    return val


def run_p(d):
    r = PARAMS.get("run") or {"from": "2026-12-01", "to": "2027-02-28", "E": [[308, 330], [300, 320]], "T": [268, 256],
                               "I": [236, 226], "K10": 240, "HM": 256, "R703": [300, 312]}
    t = frac(d, D.fromisoformat(r["from"]), D.fromisoformat(r["to"]))
    return {
        "E": (lerp(r["E"][0][0], r["E"][1][0], t), lerp(r["E"][0][1], r["E"][1][1], t)),  # facile
        "T": lerp(r["T"][0], r["T"][1], t),                                              # soglia
        "I": lerp(r["I"][0], r["I"][1], t),                                              # ripetute 800-1000
        "K10": r["K10"], "HM": r["HM"], "R703": tuple(r["R703"]),
    }


def css(d):
    pts = PARAMS.get("css") or [["2026-11-01", 105]]
    val = pts[0][1]
    for ds, c in pts:
        if d >= D.fromisoformat(ds):
            val = c
    return val


def sync_calendar():
    """Scarica gli impegni fino a fine aprile in data/calendar/season.json (link privati in data/calendars.json)."""
    import urllib.request
    import calendar_sync as cs
    links = rj(os.path.join(DATA, "calendars.json"), {}) or {}
    lo, hi = dt.datetime(2026, 11, 28), dt.datetime(2027, 4, 30)
    ev = []
    for name, url in links.items():
        try:
            req = urllib.request.Request(url.replace("webcal://", "https://"), headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
        except Exception as e:
            print("Calendario %s non raggiungibile (%s): tengo quello salvato" % (name, e.__class__.__name__))
            return
        ev += cs.parse_ics(text, name, lo, hi)
    ev.sort(key=lambda e: e["start"])
    os.makedirs(os.path.join(DATA, "calendar"), exist_ok=True)
    with open(os.path.join(DATA, "calendar", "season.json"), "w", encoding="utf-8") as f:
        json.dump(ev, f, ensure_ascii=False, indent=1)
    print("Calendario aggiornato: %d impegni fino ad aprile" % len(ev))


def sw(d, z):
    c = css(d)
    off = {"A1": (15, 20), "A2": (6, 12), "B1": (-2, 2), "B2": (-6, -3), "C1": (-12, -8), "RACE": (2, 6)}[z]
    return "%s–%s/100" % (P(c + off[0]), P(c + off[1]))


def W(d, lo, hi=None):
    f = ftp(d)
    return "%d–%d W" % (round(f * lo), round(f * (hi or lo))) if hi else "%d W" % round(f * lo)


def E(d):
    e = run_p(d)["E"]
    return "%s–%s/km (FC 135-145)" % (P(e[0]), P(e[1]))


# ------------------------------------------------------------------ sedute
def S(sport, title, start, dur, steps, km=None, fuel="", key=False, alts=None, note="", ok=False):
    return {"sport": sport, "title": title, "start": start, "dur": dur, "steps": steps, "km": km,
            "fuel": fuel, "key": key, "alts": alts or [], "note": note, "ok": ok}


F_SWIM = "Acqua a bordo vasca."
F_EASY = "Solo acqua."
F_Q_RUN = "1 Electrolytes Boost in borraccia. 1 gel Limone con sodio 10-15' prima della parte veloce."
F_BIKE_IN = "Borraccia con 1 Electrolytes Boost (sui rulli si suda tanto)."


def F_LONG(h, carbs="60-80"):
    return ("%s g di carboidrati l'ora (1 Carbo Bar + 1 gel l'ora le prime 2 ore, poi 2 gel l'ora; gel con caffeina "
            "nell'ultima ora se è mattina). 1 Electrolytes Boost per borraccia, circa 1 l'ora. Durata %s." % (carbs, h))


def swim_css(d, k, kind="base"):
    if kind == "base":
        main = ["10 x 100 in B1 %s, recupero 15''" % sw(d, "B1"), "12 x 100 in B1 %s, recupero 15''" % sw(d, "B1"),
                "4 x 300 in B1 %s, recupero 25''" % sw(d, "B1")][k % 3]
        tot = [2800, 3000, 3000][k % 3]
    elif kind == "build":
        main = ["6 x 200 in B1 %s, recupero 20''" % sw(d, "B1"), "4 x 300 in B1 %s, recupero 25''" % sw(d, "B1"),
                "3 x 400 in B1 %s, recupero 30''" % sw(d, "B1")][k % 3]
        tot = 3000
    else:  # specifico 70.3
        main = ["3 x 500 a ritmo gara %s, recupero 30''" % sw(d, "RACE"), "4 x 400 a ritmo gara %s, recupero 20''" % sw(d, "RACE"),
                "5 x 400: dispari ritmo gara %s, pari B1 %s, recupero 20''" % (sw(d, "RACE"), sw(d, "B1")),
                "2 x 900 a ritmo gara %s, recupero 1'" % sw(d, "RACE")][k % 4]
        tot = 3200
    return S("swim", "Nuoto · soglia", "06:00", 70, [
        "Riscaldamento: 300 sciolti A1 %s, 8 x 50 tecnica (25 esercizio + 25 nuotata)" % sw(d, "A1"),
        "Lavoro: " + main, "4 x 50 in B2 %s, recupero 20''" % sw(d, "B2"), "Defaticamento: 200 sciolti A1",
        "Totale circa %d m" % tot], fuel=F_SWIM, alts=["05:45", "08:00", "19:00"])


def swim_end(d, meters, extra=""):
    return S("swim", "Nuoto · fondo", "06:00", 75, [
        "Riscaldamento: 400 A1 %s" % sw(d, "A1"),
        "Lavoro: blocchi da 500 in A2 %s, recupero 20'', fino a %d m totali" % (sw(d, "A2"), meters - 600) + (". " + extra if extra else ""),
        "Defaticamento: 200 A1", "Totale circa %d m" % meters], fuel=F_SWIM, alts=["05:45", "08:00", "19:00"])


def swim_easy(d, start="17:00", meters=2000):
    main = max(400, meters - 1200)
    return S("swim", "Nuoto · facile e tecnica", start, 45, [
        "1) Riscaldamento: 400 sciolti in A1 %s (300 stile + 100 dorso o rana)" % sw(d, "A1"),
        "2) Tecnica: 8 x 50, 15'' di pausa. In ogni 50: prima vasca l'esercizio, seconda vasca nuotata normale. "
        "4 esercizi, 2 volte ciascuno: 1°-2° gomito alto, 3°-4° pugni chiusi, 5°-6° catch-up (un braccio aspetta l'altro davanti), "
        "7°-8° sguardo avanti (ogni 6 bracciate alza solo gli occhi sopra l'acqua, come in mare per vedere la boa, poi respira di lato)",
        "3) %d m continui in A2 %s: nuotata lunga e rilassata, conta le bracciate per vasca e prova a tenerle basse" % (main, sw(d, "A2")),
        "4) 8 x 25: dispari piano, pari forte in C1 %s, 20'' di pausa" % sw(d, "C1"),
        "5) 200 sciolti", "Totale circa %d m" % meters], fuel=F_SWIM, alts=["18:00", "09:00"])


def kg_step(d):
    """+2,5 kg per lato ogni 3 settimane da metà dicembre, al massimo +7,5 kg."""
    return max(0, min(3, (d - D(2026, 12, 14)).days // 21 + 1)) if d >= D(2026, 12, 14) else 0


def bump(line, step):
    if step == 0 or "manubri" in line or "elastico" in line.lower():
        return line
    line = re.sub(r"\((\d+(?:,\d)?)\+(\d+(?:,\d)?) kg\)", lambda m: "(%s+%s kg)" % ((("%g" % (float(m.group(1).replace(",", ".")) + 2.5 * step)).replace(".", ","),) * 2), line)
    line = re.sub(r"(?<![+\d])(\d+) kg(?!\))", lambda m: ("%g kg" % (int(m.group(1)) + 2.5 * step)).replace(".", ","), line)
    return line


RIENTRO_PESI = D(2027, 1, 18)  # dopo la 10 km di Miguel: Lower con pesi e propriocettivo nella stessa seduta


def gym(d, which, start="06:45", light=False):
    lib_all = rj(os.path.join(DATA, "coach", "strength.json"), {}) or {}
    misto = which == "Lower" and d >= RIENTRO_PESI and lib_all.get("Lower_misto")
    lib = lib_all.get("Lower_misto") if misto else lib_all.get(which, [])
    # dopo lo stop del ginocchio i pesi ripartono dal carico di prima: +2,5 kg ogni 3 settimane dal rientro
    st = 0 if light else (min(3, (d - RIENTRO_PESI).days // 21) if misto else kg_step(d))
    steps = [bump(x, st) for x in lib if x and not x.endswith(":")] if lib else []
    if st and any(" kg" in x for x in steps):
        steps = ["Carichi +%s kg per lato rispetto alla scheda del coach. Se le ultime 2 ripetute non sono pulite, resta al carico precedente" % ("%g" % (2.5 * st)).replace(".", ",")] + steps
    if light:
        steps = ["Versione leggera: 3 serie invece di 4, stessi esercizi, carichi -20%"] + steps
    return S("gym", "Preparazione " + which, start, 60 if not light else 45, steps or ["Seduta di forza del coach"],
             fuel="Solo acqua. Creatina dopo la seduta.", alts=["06:15", "07:00", "08:30", "09:30"])


def gym_maint(d, start="06:45"):
    st = 3
    return S("gym", "Forza di mantenimento", start, 40, [
        "Meno serie ma carichi alti: mantieni la forza costruita in inverno",
        bump("3 x 6 stacco a una gamba al Smith dx + sx (20+20 kg)", st + 1),
        bump("3 x 8 affondi al Smith dx + sx (15+15 kg)", st + 1), bump("3 x 12 calf raise al Smith (15+15 kg)", st + 1),
        "Core: plank 1', laterali 40'' dx e sx, x 2"],
        fuel="Solo acqua. Creatina dopo la seduta.", alts=["06:15", "07:00", "08:30", "09:30"])


def run_easy(d, mins, strides=0, start="19:00", title="Corsa · facile"):
    e = run_p(d)["E"]
    km = round(mins * 60 / ((e[0] + e[1]) / 2), 1)
    st = ["%d' facili a %s" % (mins, E(d))]
    if strides:
        st.append("%d allunghi da 20'' progressivi (ultimi metri a circa %s/km), recupero camminando" % (strides, P(run_p(d)["I"] - 10)))
    return S("run", title, start, mins + (5 if strides else 0), st, km=km, fuel=F_EASY, alts=["06:30", "20:30"])


def track(d, reps, dist, pace_lo, pace_hi, rec, title="Pista · ripetute", note=""):
    work = reps * dist / 1000 * (pace_lo + pace_hi) / 2 / 60 + (reps - 1) * rec / 60
    dur = int(round(10 + 5 + work + 5))
    km = round(2.5 + reps * dist / 1000 + 1, 1)
    main = "%d x %d m a %s–%s/km, recupero %s camminando o corsa lentissima (FC sotto 130)" % (
        reps, dist, P(pace_lo), P(pace_hi), "%d'%02d''" % (rec // 60, rec % 60))
    wed = d.weekday() == 2 and d not in HOLIDAYS
    if wed and dur <= 50:  # mercoledì esce alle 18:30: in pista dalle 18:40, chiude alle 19:30
        return S("run", title, "18:40", dur, [
            "Riscaldamento in pista: 10' a %s" % E(d), "5' tra slanci, andature e 3 allunghi", main,
            "Defaticamento: 5' facili, entro le 19:30 quando chiude la pista"] + ([note] if note else []),
            km=km, fuel=F_Q_RUN, key=True, alts=["19:00"], ok=True)
    if d in HOLIDAYS or d.weekday() >= 5:
        return S("run", title, "10:30", dur, [
            "Riscaldamento in pista: 10' a %s" % E(d), "5' tra slanci, andature e 3 allunghi", main, "Defaticamento: 5' facili"]
            + ([note] if note else []), km=km, fuel=F_Q_RUN, key=True, alts=["15:00"], ok=True)
    why = "la pista chiude alle 19:30 e la seduta dura %d'" % dur if wed else "la sera la pista è aperta solo fino alle 19:30"
    return S("run", title.replace("Pista", "Su strada"), "19:00", dur, [
        "Su strada da casa (%s): scegli un tratto piatto e misura i giri con il tasto giro o il giro automatico ogni %d m" % (why, dist),
        "Riscaldamento: 10' a %s" % E(d), "5' tra slanci, andature e 3 allunghi", main, "Defaticamento: 5' facili"]
        + ([note] if note else []), km=km, fuel=F_Q_RUN, key=True, alts=["20:30", "06:00"])



def FC(zone, sport="run"):
    """Fascia cardiaca dai dati (season_params "fc"), es. '158-164'."""
    z = ((PARAMS.get("fc") or {}).get(sport) or {}).get(zone)
    return "%d-%d" % tuple(z) if z else {"medio": "151-158", "mezza": "158-164", "soglia": "164-170"}.get(zone, "")


def fc_for(d, pace):
    """Fascia giusta per un passo: soglia se e' vicino al passo di soglia, altrimenti ritmo mezza."""
    return "soglia" if pace <= run_p(d)["T"] + 4 else "mezza"

def road_tempo(d, blocks, km_each, pace, rec, start="19:00", title="Corsa · soglia su strada"):
    work = blocks * km_each * pace / 60 + (blocks - 1) * rec / 60
    dur = int(round(15 + work + 8))
    km = round(2.5 + blocks * km_each + 1.5, 1)
    return S("run", title, start, dur, [
        "Riscaldamento: 15' a %s + 4 allunghi" % E(d),
        "%d x %s km a %s/km (FC %s), recupero %d'' corsa lenta" % (blocks, ("%g" % km_each).replace(".", ","), P(pace), FC(fc_for(d, pace)), rec),
        "Defaticamento: 8' facili"], km=km, fuel=F_Q_RUN, key=True, alts=["06:00", "20:30"])


def bike_z2(d, mins, start="06:15", drills=True):
    st = ["%d' in Z2 a %s (65-72%% FTP), cadenza 85-95" % (mins, W(d, .65, .72))]
    if drills:
        st = ["Minuti 0-10: riscaldamento progressivo da %s a %s, cadenza 85-95" % (W(d, .5), W(d, .65)),
              "Dal 10' al 20': fondo a %s, cadenza 85-95" % W(d, .65, .72),
              "Dal 20' al 35': blocco di agilità, 5 volte di fila [1' a 105-110 rpm + 2' a 90 rpm]. "
              "Alleggerisci il rapporto per restare sugli stessi watt del fondo: deve girare la gamba, non salire la fatica",
              "Dal 35' a %d': fondo a %s, cadenza 85-95" % (mins - 15, W(d, .65, .72)),
              "Dal %d' al %d': 6 ripartenze, ogni 2' [15'' forti da seduto: rapporto duro, parti da circa 70 rpm e spingi forte "
              "fino a 90-100 rpm, come all'uscita da una curva + 1'45'' facili]" % (mins - 15, mins - 3),
              "Ultimi 3': facili a %s" % W(d, .5)]
    return S("bike", "Bici · fondo sui rulli", start, mins, st, fuel=F_BIKE_IN, alts=["06:00", "19:00"])


def bike_q(d, sets, mins, lo, hi, rec, label, start="19:00"):
    dur = 15 + sets * mins + (sets - 1) * rec + 10
    return S("bike", "Bici · " + label, start, dur, [
        "Riscaldamento: 15' progressivi da %s a %s" % (W(d, .55), W(d, .75)),
        "%d x %d' a %s (%d-%d%% FTP), recupero %d' a %s" % (sets, mins, W(d, lo, hi), lo * 100, hi * 100, rec, W(d, .55)),
        "Defaticamento: 10' a %s" % W(d, .5)], fuel=F_BIKE_IN + " 1 gel Mango a metà seduta.", key=True,
        alts=["20:30", "06:00"])


def bike_long(d, mins, blocks=None, brick=0, brick_pace=None, start="08:30", outdoor=True):
    st = ["%s totali in Z2 a %s (65-75%% FTP), %s" % (m2hm(mins), W(d, .65, .75),
                                                    "su strada, percorso piatto se possibile" if outdoor else "sui rulli se piove")]
    if blocks:
        st.append("Dopo i primi 45' di fondo: %s, con 10' di fondo tra un blocco e l'altro. Poi fondo fino alla fine" % blocks)
    title = "Bici lunga"
    dur = mins
    if brick:
        bp = brick_pace or run_p(d)["R703"]
        st.append("Subito dopo (cambio in meno di 5'): corsa %d' a %s–%s/km" % (brick, P(bp[0]), P(bp[1])))
        title = "Bici lunga + corsa (brick)"
        dur += brick + 5
    return S("bike", title, start, dur, st, km=round(mins / 60 * 27, 0), fuel=F_LONG(m2hm(mins)), key=bool(blocks),
             alts=["10:00", "07:30"])


def long_run(d, km, tail=None, start="08:30"):
    e = run_p(d)["E"]
    mins = int(round(km * (e[0] + e[1]) / 2 / 60))
    st = ["%s km a %s" % (("%g" % km).replace(".", ","), E(d))]
    if tail:
        st.append(tail)
    fuel = F_EASY if km < 16 else "1 gel Mango ogni 40' dopo la prima ora. Acqua o 1 Electrolytes Boost se fa caldo."
    return S("run", "Corsa lunga", start, mins, st, km=km, fuel=fuel, key=bool(tail), alts=["07:30", "10:00"])


def ftp_test(d, start="06:15"):
    return S("bike", "Test FTP (20')", start, 60, [
        "Stessa bici e stesso protocollo del 20 ottobre", "Riscaldamento: 15' progressivi + 3 x 1' a 110% (recupero 1')",
        "5' a tutta, poi 10' facili", "20' a tutta, il più regolare possibile: FTP = 95% della media",
        "Defaticamento 10'", "Il giorno prima solo sedute facili. Mandami il risultato: ricalcolo tutti i watt."],
        fuel=F_BIKE_IN, key=True, alts=["06:00", "19:00"])


def rest(note="Riposo. Stretching o camminata se ti va."):
    return S("rest", "Riposo", "", 0, [note])


def away(note):
    return S("away", "Fuori casa", "", 0, [note])


# ------------------------------------------------------------------ versione "da coach" delle sedute (per l'export Excel)
# Righe brevi come nelle schede del coach: (testo, riferimento). Riferimento solo zona (nuoto), Watt (bici), FC (corsa).
def Wc(d, lo, hi=None):
    f = ftp(d)
    return "%d/%d Watt" % (round(f * lo), round(f * hi)) if hi else "%d Watt" % round(f * lo)


def with_coach(builder, rows_fn):
    def wrapped(*a, **k):
        x = builder(*a, **k)
        try:
            x["coach"] = rows_fn(*a, **k)
        except Exception:
            pass
        return x
    wrapped.__name__ = builder.__name__
    return wrapped


SEC = None  # segnaposto riga di sezione


def _swim_css(d, k, kind="base"):
    if kind == "base":
        main = [[("10 x 100 rec 15''", "B1")], [("12 x 100 rec 15''", "B1")], [("4 x 300 rec 25''", "B1")]][k % 3]
        tot = [2800, 3000, 3000][k % 3]
    elif kind == "build":
        main = [[("6 x 200 rec 20''", "B1")], [("4 x 300 rec 25''", "B1")], [("3 x 400 rec 30''", "B1")]][k % 3]
        tot = 3000
    else:
        main = [[("3 x 500 rec 30''", "B1")], [("4 x 400 rec 20''", "B1")], [("5 x 400 rec 20'' (dispari ritmo gara)", "B1")],
                [("2 x 900 rec 1'", "B1")]][k % 4]
        tot = 3200
    return [("Riscaldamento:", SEC), ("300 sciolti", "A1"), ("8 x 50 tecnica", ""), ("Lavoro:", SEC)] + main + [
        ("4 x 50 rec 20''", "B2"), ("200 sciolti", "A1"), ("Totale: %d m" % tot, "TOT")]


def _swim_end(d, meters, extra=""):
    rows = [("Riscaldamento:", SEC), ("400", "A1"), ("Lavoro:", SEC), ("%d x 500 rec 20''" % max(1, (meters - 600) // 500), "A2")]
    if extra:
        rows.append(("1900 continui ritmo gara" if "1.900" in extra else "1500 continui ritmo gara", "B1"))
    return rows + [("200", "A1"), ("Totale: %d m" % meters, "TOT")]


def _swim_easy(d, start="17:00", meters=2000):
    return [("%d facili" % (meters - 400), "A1"), ("8 x 25 1P 1F", "C1"), ("200 sciolti", "A1"), ("Totale: %d m" % meters, "TOT")]


def _run_easy(d, mins, strides=0, start="19:00", title=""):
    return [("%d' facili" % mins, "140 FC")] + ([("%d allunghi prog." % strides, "")] if strides else [])


def _track(d, reps, dist, pace_lo, pace_hi, rec, title="", note=""):
    r = "%d'%02d" % (rec // 60, rec % 60)
    return [("Riscaldamento:", SEC), ("10'", ""), ("Slanci", ""), ("Andature", ""), ("3 Allunghi", ""),
            ("%d x %d Rec. %s" % (reps, dist, r), ""), ("Defaticamento", SEC)]


def _road_tempo(d, blocks, km_each, pace, rec, start="19:00", title=""):
    return [("Riscaldamento:", SEC), ("15'", ""), ("4 Allunghi", ""),
            ("%d x %s Km Medio rec %d''" % (blocks, ("%g" % km_each).replace(".", ","), rec), FC(fc_for(d, pace)) + " FC"), ("Defaticamento", SEC)]


def _bike_z2(d, mins, start="06:15", drills=True):
    rows = [("Riscaldamento:", SEC), ("10' prog.", "da %d a %d Watt" % (round(ftp(d) * .45), round(ftp(d) * .6))),
            ("%d' Fondo Aerobico" % (mins - 15), Wc(d, .65, .72))]
    if drills:
        rows.append(("5 x 1' agilità 105-110 rpm", ""))
        rows.append(("6 x 15'' ripartenze da seduto rec 2'", ""))
    return rows + [("5' Defaticamento", "")]


def _bike_q(d, sets, mins, lo, hi, rec, label, start="19:00"):
    return [("Riscaldamento:", SEC), ("15' prog.", "da %d a %d Watt" % (round(ftp(d) * .55), round(ftp(d) * .75))),
            ("Lavoro:", SEC), ("%d x %d' rec %d'" % (sets, mins, rec), Wc(d, lo, hi)), ("10' Defaticamento", "")]


def _bike_long(d, mins, blocks=None, brick=0, brick_pace=None, start="08:30", outdoor=True):
    rows = [("Uscita %s" % m2hm(mins), Wc(d, .65, .75))]
    if blocks:
        import re as _re
        m = _re.match(r"^([^a]*?)\s+a\s", blocks)
        txt = (m.group(1) if m else blocks.split(" a ")[0]).replace("SIMULAZIONE: ", "Simulazione ")
        lo_hi = _re.search(r"\((\d+)(?:-(\d+))?%", blocks)
        if lo_hi:
            lo = int(lo_hi.group(1)) / 100
            hi = int(lo_hi.group(2) or lo_hi.group(1)) / 100
            rows.append(("di cui " + txt, Wc(d, lo, hi)))
        else:
            rows.append(("di cui " + txt, ""))
    if brick:
        rows.append(("Corsa %d' subito dopo" % brick, "145-155 FC"))
    return rows


def _long_run(d, km, tail=None, start="08:30"):
    rows = [("%s Km facili" % ("%g" % km).replace(".", ","), "140 FC")]
    if tail:
        import re as _re
        m = _re.search(r"(\d+) km", tail)
        if "1 km" in tail and "x" in tail:
            rows.append(("di cui " + tail.split(" a ")[0], FC("soglia") + " FC"))
        elif m:
            rows.append(("di cui %s Km Medio" % m.group(1), FC("medio") + " FC"))
    return rows


def _ftp_test(d, start="06:15"):
    return [("Riscaldamento:", SEC), ("15' prog.", ""), ("3 x 1' forte rec 1'", ""), ("5' a tutta", ""), ("10' facili", ""),
            ("Lavoro:", SEC), ("TEST 20' a tutta", ""), ("10' Defaticamento", "")]


swim_css = with_coach(swim_css, _swim_css)
swim_end = with_coach(swim_end, _swim_end)
swim_easy = with_coach(swim_easy, _swim_easy)
run_easy = with_coach(run_easy, _run_easy)
track = with_coach(track, _track)
road_tempo = with_coach(road_tempo, _road_tempo)
bike_z2 = with_coach(bike_z2, _bike_z2)
bike_q = with_coach(bike_q, _bike_q)
bike_long = with_coach(bike_long, _bike_long)
long_run = with_coach(long_run, _long_run)
ftp_test = with_coach(ftp_test, _ftp_test)


# ------------------------------------------------------------------ settimane
WEEKS = [
    ("2026-11-30", "rec1", "Recupero dopo Fiumicino"),
    ("2026-12-07", "base", "Base 1"), ("2026-12-14", "base", "Base 2"), ("2026-12-21", "base", "Base 3 · Natale"),
    ("2026-12-28", "base", "Base 4 · Capodanno"),
    ("2027-01-04", "b10", "Specifico 10 km"), ("2027-01-11", "t10", "Scarico e gara 10 km"),
    ("2027-01-18", "bhm", "Verso la mezza 1"), ("2027-01-25", "bhm", "Verso la mezza 2 · test FTP"),
    ("2027-02-01", "bhm", "Verso la mezza 3"), ("2027-02-08", "rec", "Scarico"),
    ("2027-02-15", "shm", "Specifico mezza"), ("2027-02-22", "thm", "Scarico e Roma-Ostia"),
    ("2027-03-01", "rechm", "Recupero dopo la mezza"),
    ("2027-03-08", "spec", "Specifico 70.3 · 1 · duathlon test"), ("2027-03-15", "spec", "Specifico 70.3 · 2"),
    ("2027-03-22", "spec", "Specifico 70.3 · 3 · simulazione gara"), ("2027-03-29", "recftp", "Scarico, test FTP e mezza di allenamento"),
    ("2027-04-05", "spec", "Specifico 70.3 · 4 · triathlon sprint test"), ("2027-04-12", "taper", "Scarico pre-gara"),
    ("2027-04-19", "race", "Settimana gara"),
]
PHASE = {"rec1": "Recupero", "base": "Base", "rec": "Scarico", "b10": "10 km", "t10": "10 km", "bhm": "Mezza",
         "shm": "Mezza", "thm": "Mezza", "rechm": "Recupero", "spec": "70.3", "recftp": "Scarico", "taper": "70.3",
         "race": "Gara"}


def week_days(ws, typ, k):
    out = []
    for i in range(7):
        d = ws + dt.timedelta(days=i)
        rp = run_p(d)
        s = []
        if typ == "rec1":
            s = [[swim_easy(d, "06:30", 2400), bike_z2(d, 45, "19:00", drills=False)],
                 [gym(d, "Upper", light=True), run_easy(d, 40, 6)],
                 [bike_z2(d, 60, "06:15"), run_easy(d, 35)],
                 [swim_end(d, 3000), bike_z2(d, 60, "19:00")],
                 [], [], []][i]
        elif typ == "base":
            s = [[swim_css(d, k), run_easy(d, [45, 45, 50, 50][k], 6)],
                 [gym(d, "Upper"), bike_q(d, [3, 3, 2, 3][k], [12, 15, 20, 15][k], .88, .92, 5, "sweet spot")],
                 [bike_z2(d, [60, 60, 75, 75][k]), track(d, *[(6, 800, rp["I"] - 2, rp["I"] + 4, 120), (5, 1000, rp["I"], rp["I"] + 6, 150),
                                             (8, 600, rp["I"] - 6, rp["I"], 90), (6, 1000, rp["I"], rp["I"] + 5, 120)][k])],
                 [swim_end(d, [3200, 3400, 3500, 3500][k]), run_easy(d, [30, 35, 40, 45][k])],
                 [gym(d, "Lower")] + ([bike_z2(d, [0, 45, 60, 75][k], "19:00", drills=False)] if k else []),
                 [bike_long(d, [135, 150, 180, 195][k], [None, "2 x 15' a %s (80-85%% FTP)" % W(d, .8, .85), "3 x 15' a %s (80-85%% FTP)" % W(d, .8, .85),
                                                       "3 x 20' a %s (80-85%% FTP)" % W(d, .8, .85)][k], brick=15)],
                 [long_run(d, [15, 16, 17, 18][k]), swim_easy(d, "17:00", 2500)]][i]
        elif typ == "rec":
            s = [[swim_easy(d, "06:30", 2400)], [bike_z2(d, 45, "19:00", drills=False)],
                 [bike_z2(d, 60, "06:15", drills=False), run_easy(d, 35, 6)], [swim_end(d, 2500)], [rest()],
                 [bike_long(d, 105, None)], [long_run(d, 10), swim_easy(d)]][i]
        elif typ == "b10":
            s = [[swim_css(d, 0, "build"), run_easy(d, 45, 6)],
                 [gym(d, "Upper"), bike_q(d, 4, 8, .98, 1.02, 4, "soglia")],
                 [bike_z2(d, 60, "08:00"), dict(track(d, 3, 2000, rp["K10"] + 2, rp["K10"] + 5, 150, note="Oggi è festivo: pista aperta 10:00-15:00"), start="10:30", ok=True)],
                 [swim_end(d, 3200)], [gym(d, "Lower"), bike_z2(d, 60, "19:00", drills=False)],
                 [bike_long(d, 150, "3 x 12' a %s (80-85%% FTP)" % W(d, .8, .85), brick=15, brick_pace=(290, 295))],
                 [long_run(d, 17, "Ultimi 3 km a %s/km (soglia)" % P(rp["T"])), swim_easy(d)]][i]
        elif typ == "t10":
            s = [[swim_css(d, 1, "build"), run_easy(d, 40, 6)],
                 [gym(d, "Upper", light=True), bike_q(d, 3, 3, 1.03, 1.06, 3, "attivazione")],
                 [track(d, 5, 1000, rp["K10"] - 3, rp["K10"], 120, title="Pista · rifinitura")],
                 [swim_easy(d, "06:30", 2500), run_easy(d, 30)], [rest("Riposo. Frullato di barbabietola a colazione.")],
                 [run_easy(d, 20, 4, "10:00", "Corsa · attivazione pre-gara")],
                 [S("run", "GARA · 10 km", "09:30", 45, [
                     "Obiettivo sotto i 40': %s/km" % P(rp["K10"]),
                     "Km 1-2 a 4:01-4:02 (non partire più forte), km 3-8 a 3:59-4:00, km 9-10 a tutta",
                     "Riscaldamento: 15' facili + 4 allunghi, finito 10' prima del via",
                     "Il ritmo lo decidiamo meglio dopo la gara di Fiumicino: lo aggiorno io"],
                     km=10, fuel="Colazione 3 ore prima. Gel con sodio 15' prima del via. Frullato venerdì e sabato.", key=True)]][i]
        elif typ == "bhm":
            tails = ["Ultimi 4 km a %s/km (ritmo mezza)", "Ultimi 6 km a %s/km (ritmo mezza)", "Ultimi 8 km a %s/km (ritmo mezza)"]
            wed = [track(d, 3, 2000, rp["T"] - 2, rp["T"] + 2, 90, title="Pista · soglia"),
                   track(d, 4, 1600, rp["T"] - 4, rp["T"], 60, title="Pista · soglia"),
                   track(d, 2, 3000, rp["HM"], rp["HM"] + 4, 120, title="Pista · ritmo mezza")][k]
            s = [[swim_css(d, k, "build"), rest("Riposo: ieri gara.") if k == 0 else run_easy(d, 45, 6)],
                 [gym(d, "Upper"), bike_q(d, [3, 3, 2][k], [10, 12, 20][k], [1.0, .98, .95][k], [1.03, 1.01, .98][k], [5, 5, 6][k], "soglia")],
                 [ftp_test(d)] if k == 1 else [bike_z2(d, 75), wed],
                 [swim_end(d, 3500), road_tempo(d, 4, 1.6, rp["T"], 60) if k == 1 else run_easy(d, 35)],
                 [gym(d, "Lower"), bike_z2(d, [60, 60, 75][k], "19:00", drills=False)],
                 [bike_long(d, [180, 195, 210][k], ["3 x 15'", "3 x 20'", "2 x 30'"][k] + " a %s (80-85%% FTP)" % W(d, .8, .85), brick=20, brick_pace=(295, 300))],
                 [long_run(d, [18, 20, 21][k], tails[k] % P(rp["HM"] + 3)), swim_easy(d)]][i]
        elif typ == "shm":
            s = [[swim_css(d, 0, "build"), run_easy(d, 45, 6)],
                 [gym(d, "Upper"), bike_q(d, 2, 20, .95, .98, 6, "soglia")],
                 [bike_z2(d, 60), track(d, 2, 3000, rp["HM"] - 2, rp["HM"] + 2, 120, title="Pista · ritmo mezza")],
                 [swim_end(d, 3500), run_easy(d, 40)], [gym(d, "Lower", light=True), bike_z2(d, 60, "19:00", drills=False)],
                 [bike_long(d, 180, "2 x 30' a %s (78-82%% FTP)" % W(d, .78, .82))],
                 [long_run(d, 18, "Dal km 6 al km 16: 10 km a %s/km (ritmo mezza)" % P(rp["HM"] + 2)), swim_easy(d)]][i]
        elif typ == "thm":
            s = [[swim_css(d, 1, "build"), run_easy(d, 40, 6)],
                 [bike_q(d, 3, 5, .95, .98, 3, "attivazione")],
                 [track(d, 4, 1600, rp["HM"] - 3, rp["HM"], 60, title="Pista · rifinitura")],
                 [swim_easy(d, "06:30", 2500), run_easy(d, 30)], [rest("Riposo. Frullato di barbabietola a colazione.")],
                 [run_easy(d, 20, 4, "10:00", "Corsa · attivazione pre-gara"), swim_easy(d, "17:00", 1500)],
                 [S("run", "GARA · Roma-Ostia", "09:00", 92, [
                     "Obiettivo sotto 1:30: %s/km" % P(rp["HM"]),
                     "Km 1-5 a 4:17-4:18, km 6-15 a 4:15-4:16, dal 16 spingi se stai bene",
                     "Riscaldamento: 10' facili + 3 allunghi"],
                     km=21.1, fuel="Colazione 3 ore prima. Gel con sodio 15' prima del via, poi gel al km 7 e al km 14 (quello con caffeina al 14). Frullato venerdì e sabato.", key=True)]][i]
        elif typ == "rechm":
            s = [[rest("Riposo: ieri mezza maratona.")], [bike_z2(d, 45, "19:00", drills=False)],
                 [swim_easy(d, "06:30", 2500), run_easy(d, 30)], [swim_end(d, 2500)], [bike_z2(d, 45, "19:00", drills=False)],
                 [bike_long(d, 120, None)], [long_run(d, 12), swim_easy(d)]][i]
        elif typ in ("spec",):
            sat = [bike_long(d, 225, "2 x 45' a %s (78-82%% FTP, ritmo gara)" % W(d, .78, .82), brick=20),
                   bike_long(d, 270, "3 x 30' a %s (80%% FTP)" % W(d, .78, .82), brick=30),
                   bike_long(d, 175, "SIMULAZIONE: 90 km a %s (75-80%% FTP) con alimentazione da gara" % W(d, .75, .8), brick=50),
                   bike_long(d, 285, "3 x 40' a %s (78-82%% FTP)" % W(d, .78, .82), brick=30)][k]
            if k == 2:
                sat["title"] = "Simulazione gara: bici 90 km + corsa 10 km"
                sat["fuel"] = "Come in gara: 80-90 g di carboidrati l'ora in bici (2 gel l'ora + 1 Carbo Bar nella prima ora), 1 Electrolytes Boost l'ora; in corsa 1 gel ogni 25'. Frullato a colazione."
            sun = [long_run(d, 16, "4 x 1 km a %s/km dentro la seconda metà" % P(rp["HM"] + 4)),
                   long_run(d, 19), long_run(d, 12, None), long_run(d, 20, "Ultimi 6 km a %s/km" % P(rp["HM"] + 14))][k]
            s = [[swim_css(d, k, "spec"), run_easy(d, 45, 6) if k != 3 else run_easy(d, 40, 6)],
                 [gym_maint(d), bike_q(d, [3, 2, 3, 2][k], [20, 30, 25, 40][k], .8, .85, 5, "ritmo gara")],
                 [bike_z2(d, [90, 105, 90, 105][k]), track(d, *[(6, 1000, rp["K10"] - 5, rp["K10"], 90), (5, 1200, rp["K10"] - 2, rp["K10"] + 2, 90),
                                             (7, 800, rp["I"] - 2, rp["I"] + 3, 90), (6, 1000, rp["K10"] - 5, rp["K10"], 90)][k], title="Pista · velocità")],
                 [swim_end(d, [3500, 3800, 3800, 4000][k], "Ultimi 1.900 m continui a ritmo gara %s" % sw(d, "RACE") if k in (2, 3) else ""), run_easy(d, [40, 45, 50, 50][k])],
                 [swim_easy(d, "06:00", 2200), bike_z2(d, [60, 75, 45, 90][k], "19:00", drills=False)],
                 [sat], [sun]][i]
        elif typ == "recftp":
            s = [[swim_easy(d, "08:00", 2500), run_easy(d, 35, 6, "10:30")],  # Pasquetta
                 [bike_z2(d, 45, "19:00", drills=False)],
                 [ftp_test(d)], [swim_end(d, 3000), run_easy(d, 35)], [rest()],
                 [bike_long(d, 120, None, brick=15)], [long_run(d, 12), swim_easy(d)]][i]
        elif typ == "taper":
            s = [[swim_css(d, 3, "spec"), run_easy(d, 40, 6)],
                 [gym_maint(d), bike_q(d, 2, 20, .8, .82, 5, "ritmo gara")],
                 [track(d, 5, 1000, rp["K10"] - 5, rp["K10"], 90, title="Pista · brillantezza")],
                 [swim_end(d, 3000, "1.500 m continui a ritmo gara %s" % sw(d, "RACE")), run_easy(d, 30)],
                 [swim_easy(d, "06:30", 2000)],
                 [bike_long(d, 135, "2 x 20' a %s (ritmo gara)" % W(d, .78, .8), brick=15)],
                 [long_run(d, 12)]][i]
        elif typ == "race":
            rp7 = rp["R703"]
            s = [[S("swim", "Nuoto · richiamo", "06:30", 45, ["400 A1", "4 x 200 a ritmo gara %s, recupero 20''" % sw(d, "RACE"), "4 x 50 B2", "200 sciolti", "Totale circa 2.000 m"], fuel=F_SWIM),
                  run_easy(d, 30, 6)],
                 [bike_q(d, 3, 8, .78, .82, 4, "richiamo ritmo gara")],
                 [swim_easy(d, "06:30", 1500), S("run", "Corsa · richiamo", "19:00", 30, ["20' facili a %s" % E(d), "4 x 2' a %s/km, recupero 1'" % P(rp7[0] - 20)], km=5, fuel=F_EASY)],
                 [S("run", "Viaggio a Jesolo", "", 25, ["20' di corsa facile appena arrivi, più 4 allunghi", "Cena con pasta o riso, niente cibi nuovi"], km=4, fuel="Frullato di barbabietola a colazione e a cena.")],
                 [S("swim", "Nuoto in mare + bici di prova", "09:00", 50, [
                     "15-20' di nuoto in mare con la muta: avvistamenti ogni 6-8 bracciate, 4 x 1' a ritmo gara",
                     "20' di bici facile con 3 x 1' a %s per controllare cambi e freni" % W(d, .8),
                     "Check-in bici e borse nel pomeriggio, poi gambe su"], fuel="Frullato a colazione. Pranzo e cena ricchi di carboidrati (8-10 g per kg nei 2 giorni: chiedi le quantità alla nutrizionista).")],
                 [S("race", "IRONMAN 70.3 JESOLO", "08:00", 330, [
                     "Sveglia 4:45. Colazione alle 5:00: 120-150 g di carboidrati (fette biscottate, miele, banana), frullato di barbabietola",
                     "NUOTO 1,9 km: partenza controllata i primi 200 m, poi %s. Obiettivo 34-36'" % sw(d, "RACE"),
                     "T1: entro 4'",
                     "BICI 90 km: %s (75-80%% FTP), mai sopra %s in salita o in ripartenza. Obiettivo 2:48-2:52" % (W(d, .75, .8), W(d, .9)),
                     "T2: entro 3'",
                     "CORSA 21,1 km: km 1-5 a %s/km anche se ti senti fresco, poi %s–%s/km, dal km 16 quello che hai. Obiettivo 1:38-1:42" % (P(rp7[1] + 5), P(rp7[0]), P(rp7[1])),
                     "Totale stimato: 5:15-5:20 (obiettivo: sotto 5:30)"],
                     fuel="Bici: 80-90 g di carboidrati l'ora (2 gel l'ora + 1 Carbo Bar nella prima ora), gel con caffeina a 2h e a 2h40, 1 Electrolytes Boost per borraccia. Corsa: 1 gel ogni 25-30' (caffeina al km 10), acqua a ogni ristoro.", key=True)],
                 [rest("Recupero. Camminata, viaggio di ritorno. Festa!")]][i]
        s = special(d, s or [], rp)
        out.append((d, s))
    # regola: niente Preparazione Lower nelle 48 ore prima dell'uscita del sabato.
    # La Lower va il lunedì mattina (pesi sempre di mattina); il nuoto del lunedì passa al venerdì mattina
    # (lavora da casa: nuoto preferibilmente di mattina), la corsa facile resta il lunedì sera.
    fri = out[4][1]
    low = [x for x in fri if x["sport"] == "gym" and "Lower" in x["title"]]
    if low:
        mon = out[0][1]
        mswim = [x for x in mon if x["sport"] == "swim" and not x.get("ok")]  # un nuoto messo apposta il lunedì resta lì
        out[4] = (out[4][0], [x for x in fri if x not in low] + [dict(x, start="07:00", alts=["06:30", "18:45"]) for x in mswim])
        exm = PARAMS.get("eccezioni", {}).get(out[0][0].isoformat(), {})
        out[0] = (out[0][0], [x for x in mon if x not in mswim] + ([] if "gym" in exm.get("togli", []) else
                                                                     [dict(x, start="06:45", alts=["06:15", "07:00"]) for x in low]))
        tg = PARAMS.get("eccezioni", {}).get(out[0][0].isoformat(), {}).get("testi", {}).get("gym")
        if tg:  # testi della palestra scritti per il lunedì valgono anche per la Lower spostata
            out[0] = (out[0][0], [dict(x, steps=tg, coach=None) if x["sport"] == "gym" and "Lower" in x["title"] else x for x in out[0][1]])
    # nuoto facile della domenica: di mattina dopo la corsa lunga, se c'è spazio
    sun = out[6][1]
    out[6] = (out[6][0], [dict(x, start="11:00", alts=["17:00", "18:00"]) if x["sport"] == "swim" and "facile" in x["title"] and not x.get("ok") else x for x in sun])
    return [(d, palestra(d, ss)) for d, ss in out]


def palestra(d, ss):
    """Orari speciali della palestra (festività), dal file privato: nuoto e pesi solo quando è aperta."""
    orari = PARAMS.get("palestra_orari", {}).get(d.isoformat(), "normale")
    if orari == "normale":
        return ss
    res = []
    for x in ss:
        if x.get("sport") not in ("swim", "gym") or "Acque libere" in x.get("title", ""):
            res.append(x)
            continue
        if orari is None:  # chiusa
            continue
        a, b = hm(orari[0]), hm(orari[1])
        dur = x.get("dur") or 60
        cands = [c for c in [x.get("start")] + list(x.get("alts", [])) if c and a <= hm(c) and hm(c) + dur <= b]
        slots = cands or [m2hm(t) for t in range(a, b - dur + 1, 30)]
        res.append(dict(x, start=slots[0], alts=slots[1:4]))
    if not any(x.get("sport") not in ("rest",) for x in res) and ss:
        res = res or [rest("Palestra chiusa per festività: riposo.")]
    return res


# ------------------------------------------------------------------ gare del Lazio e acque libere (date 2027 stimate dal calendario 2026)
def race_ev(title, start, dur, kind, steps, fuel, km=None, sport="race"):
    x = S(sport, title, start, dur, steps, km=km, fuel=fuel, key=True, ok=True)
    x["kind"] = kind  # "test" o "allenamento"
    return x


def ow(d, start, mins, extra=""):
    return S("swim", "Acque libere", start, mins, [
        "%d' in mare con la muta e la cuffia in neoprene: l'acqua ad aprile è sui 14-16 °C" % mins,
        "I primi 5' piano per abituarti al freddo, poi tratti da 3-4' a ritmo gara %s" % sw(d, "RACE"),
        "Avvistamenti ogni 6-8 bracciate, prova a nuotare dritto verso un punto a terra",
        "Mai da solo: in compagnia o con la boa di sicurezza"] + ([extra] if extra else []), fuel="Una bevanda calda dopo.",
        alts=["16:00", "11:00"], ok=True)


def special(d, s, rp):
    iso = d.isoformat()
    if iso in PARAMS.get("giorni_liberi", []):
        return [rest("Giornata piena di impegni: riposo.")]
    if iso == "2026-12-04":  # si lavora e la sera c'è l'aereo: solo il nuoto di fondo prima del lavoro
        return [dict(swim_end(d, 3000), alts=["05:45"])]
    ex = PARAMS.get("eccezioni", {}).get(iso)
    if ex:  # eccezioni per gli impegni personali, scritte solo nel file privato dei parametri
        out = [x for x in s if x["sport"] not in ex.get("togli", [])]
        if ex.get("corsa_facile"):
            c = ex["corsa_facile"]
            out = [x for x in out if x["sport"] != "run"] + [dict(run_easy(d, c.get("min", 40), c.get("allunghi", 0), c.get("ora", "19:00")),
                                                                  steps=["%d' facili a %s" % (c.get("min", 40), E(d))]
                                                                  + (["più %d allunghi" % c["allunghi"]] if c.get("allunghi") else [])
                                                                  + ([c["nota"]] if c.get("nota") else []))]
        if ex.get("nuoto_facile"):
            c = ex["nuoto_facile"]
            out = out + [dict(swim_easy(d, c.get("ora", "17:00"), c.get("m", 2500)), alts=[], ok=True)]
        if ex.get("bici_facile"):
            c = ex["bici_facile"]
            out = out + [dict(bike_z2(d, c.get("min", 30), c.get("ora", "19:00"), drills=False), alts=[], ok=True,
                              steps=[c.get("testo", "%d' facili" % c.get("min", 30))])]
        for a in ex.get("aggiungi", []):  # sedute spostate da un altro giorno
            out = out + [S(a["sport"], a["titolo"], a["ora"], a["min"], a["passi"], fuel=a.get("fuel", ""), ok=True)]
        if ex.get("gara"):  # gara aggiunta: prende il posto della corsa del giorno
            g = ex["gara"]
            out = [x for x in out if x["sport"] != g.get("sport", "run")] + [
                race_ev(g["titolo"], g["ora"], g["min"], g.get("tipo", "allenamento"), g["passi"], g.get("fuel", ""),
                        km=g.get("km"), sport=g.get("sport", "run"))]
        if ex.get("testi"):  # sostituisce del tutto le indicazioni di uno sport (anche delle sedute aggiunte qui sopra)
            out = [dict(x, steps=ex["testi"][x["sport"]], coach=None) if x["sport"] in ex["testi"] else x for x in out]
        if ex.get("nota"):
            out = [dict(x, steps=[ex["nota"]] + list(x.get("steps", []))) for x in out]
        if not out and ex.get("riposo"):
            out = [rest(ex["riposo"])]
        orari = ex.get("orari", {})
        return [dict(x, start=orari[x["sport"]], alts=[], ok=True) if x["sport"] in orari else x for x in out]
    if iso == "2027-02-18":  # il ritmo mezza della settimana va al giovedì sera
        return [x for x in s if x["sport"] != "run"] + [road_tempo(d, 2, 4, rp["HM"] + 2, 120, title="Corsa · ritmo mezza su strada")]
    if iso == "2027-02-20":  # sabato: bici lunga, domenica duathlon
        return [bike_long(d, 150, "2 x 20' a %s (80%% FTP)" % W(d, .78, .82), start="08:30")]
    if iso == "2027-02-21":
        return [race_ev("Duathlon di Carnevale · Sabaudia", "09:30", 80, "allenamento", [
            "Duathlon sprint: circa 5 km corsa, 20 km bici, 2,5 km corsa",
            "SOLO ALLENAMENTO: tra 7 giorni c'è la Roma-Ostia. Corsa a %s/km (ritmo mezza, non di più), bici a %s" % (P(rp["HM"]), W(d, .8, .88)),
            "Usalo per provare i cambi e la bici dopo la corsa",
            "Data stimata dal 2026 (22 febbraio): verifica sul calendario FITRI 2027"],
            "1 gel con sodio 15' prima del via. Acqua in bici.", km=7.5)]
    if iso == "2027-03-13":  # sabato prima del duathlon test: niente brick lungo
        return [bike_long(d, 120, None, start="09:00")]
    if iso == "2027-03-14":
        return [race_ev("Duathlon Sprint di Ostia", "09:30", 80, "test", [
            "Duathlon sprint: circa 5 km corsa, 20 km bici, 2,5 km corsa",
            "TEST A TUTTA: corsa 1 a %s/km, bici a %s (95-100%% FTP), corsa 2 quello che resta" % (P(rp["K10"] + 5), W(d, .95, 1.0)),
            "Cosa misura: quanto tieni in bici a tutta e come corri dopo. Segna i tempi dei cambi",
            "Data stimata dal 2026 (15 marzo): verifica sul calendario FITRI 2027"],
            "Colazione 3 ore prima, frullato di barbabietola. 1 gel con sodio 15' prima del via.", km=7.5)]
    if iso == "2027-03-21":
        return s + [ow(d, "15:00", 25)]
    if iso == "2027-03-28":
        return s + [ow(d, "15:00", 30, "Domenica di Pasqua: se la spiaggia non è raggiungibile, sposta a lunedì 29 (festivo)")]
    if iso == "2027-04-03":
        return [S("swim", "Test nuoto in mare · Ibiza", "10:00", 45, [
                    "Riscaldamento: 10' sciolti con la muta",
                    "TEST: 1.900 m continui a ritmo gara %s, come a Jesolo: partenza controllata, avvistamenti ogni 6-8 bracciate" % sw(d, "RACE"),
                    "Obiettivo 34-36'. Avvia il Garmin in modalità acque libere e segna il tempo: mi serve per Jesolo",
                    "Non a tutta: stasera c'è la mezza",
                    "Acqua a Ibiza ad aprile circa 16 °C: muta e cuffia in neoprene, mai da solo"],
                    fuel="Colazione normale 2 ore prima. Dopo: pranzo ricco di carboidrati entro le 14:00.", key=False, ok=True),
                race_ev("Ibiza Media Maratón (di allenamento)", "18:00", 100, "allenamento", [
                    "ALLENAMENTO, non gara: km 1-10 a %s/km, km 11-21 a %s/km" % (P(rp["HM"] + 25), P(rp["HM"] + 12)),
                    "Arrivi con il nuoto della mattina nelle gambe, come a Jesolo arrivi con nuoto e bici: chiudi con la sensazione di averne ancora",
                    "Prova l'alimentazione della gara: 1 gel ogni 25-30'",
                    "Partenza alle 18:00 nel 2026 (Sant Josep): l'orario 2027 non è ancora confermato, e alcuni siti indicano il 10 aprile invece del 3"],
                    "Pranzo entro le 14:00, uno spuntino leggero alle 16:00. Frullato: a Ibiza usa uno shot di barbabietola da 70 ml alle 15:00. 1 gel ogni 25-30', acqua ai ristori.",
                    km=21.1, sport="run")]
    if iso == "2027-04-04":
        return [rest("Rientro da Ibiza. Se te la senti, 30' di bici o corsa sciolta, altrimenti riposo.")]
    if iso == "2027-04-10":
        return [bike_long(d, 180, "2 x 30' a %s (ritmo gara)" % W(d, .78, .82), start="08:30")]
    if iso == "2027-04-11":
        return [race_ev("Triathlon Sprint · Santa Marinella", "10:00", 80, "test", [
            "Triathlon sprint: 750 m nuoto, 20 km bici, 5 km corsa",
            "TEST GENERALE PER JESOLO a 13 giorni: muta, partenza in mare, avvistamenti, cambi, alimentazione",
            "Nuoto a %s, bici a %s (90-95%% FTP), corsa a %s/km" % (sw(d, "B1"), W(d, .9, .95), P(rp["K10"] + 5)),
            "Dopo la gara: 1h30 di bici facile a %s per completare il volume della settimana" % W(d, .6, .7),
            "Data stimata dal 2026 (12 aprile): verifica sul calendario FITRI 2027"],
            "Colazione 3 ore prima, frullato di barbabietola. 1 gel con sodio 15' prima del via.", km=5)]
    if iso == "2027-04-18":
        return s + [ow(d, "15:00", 30, "Ultima uscita in mare prima di Jesolo: usa la muta della gara")]
    return s


# ------------------------------------------------------------------ calendario, lavoro, conflitti
def hm(x):
    h, m = x.split(":")
    return int(h) * 60 + int(m)



# ------------------------------------------------------------------ il Piano segue il coach e, per i giorni passati, mostra solo quello che è stato fatto
def _acts():
    def sp(t):
        t = t or ""
        return ("swim" if "swim" in t else "bike" if ("cycl" in t or "bik" in t) else "run" if "run" in t else
                "gym" if "strength" in t or "fitness" in t else "ski" if "ski" in t else "multi" if "multi" in t else "other")
    out = {}
    for a in rj(os.path.join(DATA, "activities.json"), []) or []:
        t = a.get("startTimeLocal") or ""
        if len(t) < 16:
            continue
        out.setdefault(t[:10], []).append({"sport": sp((a.get("activityType") or {}).get("typeKey")), "start": t[11:16],
                                           "sec": a.get("duration") or 0, "km": (a.get("distance") or 0) / 1000,
                                           "hr": a.get("averageHR"), "pw": a.get("avgPower"), "name": a.get("activityName") or ""})
    for m in rj(os.path.join(DATA, "coach", "manual.json"), []) or []:
        out.setdefault(m["date"], []).append({"sport": m["sport"], "start": m.get("start", ""), "sec": m.get("sec", 0),
                                              "km": m.get("km", 0), "hr": m.get("hr"), "pw": m.get("pw"), "name": "registrata a mano"})
    for v in out.values():
        v.sort(key=lambda a: a["start"])
    return out


ACTS = _acts()
COACH = rj(os.path.join(DATA, "coach", "diario_export.json"), {}) or {}
NAMES = {"swim": "Nuoto", "bike": "Bici", "run": "Corsa", "gym": "Palestra", "ski": "Sci", "multi": "Multisport", "other": "Attività"}


def _did(a):
    p = ["%d'" % round(a["sec"] / 60)]
    if a["km"]:
        p.append(("%d m" % round(a["km"] * 1000)) if a["sport"] == "swim" else ("%.1f km" % a["km"]).replace(".", ","))
    if a["sport"] == "run" and a["km"] > 0.5:
        p.append("%s/km" % P(a["sec"] / a["km"]))
    if a.get("pw") and a["sport"] == "bike":
        p.append("%d W" % round(a["pw"]))
    if a.get("hr"):
        p.append("%d bpm" % round(a["hr"]))
    return "Fatto: " + " · ".join(p)


def actual(d, sess):
    iso = d.isoformat()
    if iso in COACH:
        sess = []
        for x in COACH[iso]:
            a, b = (x["slot"].split("–") + [""])[:2]
            dur = (hm(b) - hm(a)) if b else 60
            steps = x["detail"] or ["Seduta del coach: dettagli nel Diario"]
            if not x["detail"] and dur > 240:  # il coach ha dato solo la fascia oraria, non la durata
                dur, steps = 150, ["Durata non indicata dal coach: circa 2h30 in Z2 a %s, cadenza 85-95" % W(d, .67, .75)]
            sess.append(S(x["sport"] if x["sport"] != "other" else "bike", x["text"], a, max(dur, 15),
                          steps, key=bool(x["key"]), ok=True))
            sess[-1]["coach_src"] = True
    if d >= dt.date.today():
        return sess
    done = list(ACTS.get(iso, []))
    out = []
    for x in sess:
        if x["sport"] in ("rest", "away"):
            continue
        m = next((a for a in done if a["sport"] == x["sport"] or (x["sport"] in ("bike", "race") and a["sport"] == "multi")
                  or (x["sport"] == "race" and a["sport"] == "run")), None)
        if m:
            done.remove(m)
            out.append(dict(x, start=m["start"] or x["start"], dur=max(round(m["sec"] / 60), 1), alts=[], ok=True,
                            km=round(m["km"], 1) if m["km"] else x.get("km"), steps=[_did(m)] + list(x["steps"])))
    for m in done:
        out.append(S(m["sport"] if m["sport"] in NAMES and m["sport"] not in ("ski", "multi", "other") else "rest",
                     "%s (non in programma)" % NAMES.get(m["sport"], "Attività"), m["start"], max(round(m["sec"] / 60), 1),
                     [_did(m), m["name"]], km=round(m["km"], 1) if m["km"] else None, ok=True))
    return out or [rest("Nessun allenamento registrato.")]


def main():
    cal = rj(os.path.join(DATA, "calendar", "season.json"), []) or []
    track_open = (rj(os.path.join(DATA, "coach", "track.json"), {}) or {}).get("open", [[]] * 7)
    weeks_out, conflicts = [], []
    counters = {}
    for ws_s, typ, label in WEEKS:
        ws = D.fromisoformat(ws_s)
        k = counters.get(typ, 0)
        counters[typ] = k + 1
        days = []
        tot = {"h": 0, "run": 0.0, "bike": 0.0, "swim": 0, "hs": {"swim": 0, "bike": 0, "run": 0, "gym": 0}}
        for d, sess in week_days(ws, typ, k):
            iso = d.isoformat()
            evs, away_t = [], None
            for e in cal:
                tbc = "tbc" in e["title"].lower()
                title = e["title"].replace("⚽", "").replace(" (time TBC)", "").strip()
                if e["allday"]:
                    if e["start"][:10] <= iso < e["end"][:10]:
                        away_t = title.replace("Stay at ", "").replace("Soggiorno: ", "")
                    continue
                if e["start"][:10] != iso:
                    continue
                home = e["source"] == "roma" and "olimpico" in e["location"].lower()
                s0, e0 = hm(e["start"][11:16]), hm(e["end"][11:16]) or 24 * 60
                if e["source"] == "roma":
                    title += " (allo stadio)" if home else " (in TV)"
                    if tbc:
                        title += " · orario da definire"
                    elif home:
                        s0, e0 = s0 - 120, min(24 * 60, e0 + 60)
                evs.append({"title": title, "s": s0, "e": e0, "tbc": tbc,
                            "time": "" if tbc else "%s–%s" % (m2hm(s0), m2hm(e0))})
            work = d.weekday() < 5 and d not in HOLIDAYS and not away_t
            blocks = [x for x in evs if not x["tbc"]] + ([{"title": "Lavoro", "s": 8 * 60 + 40, "e": 18 * 60 + 45}] if work else [])
            if away_t and d < RACE - dt.timedelta(days=3) and iso != "2026-12-04":
                note = "Sei fuori casa (%s). Se scii, conta come allenamento aerobico: niente altro. Se non scii: 30-40' di corsa facile a %s." % (away_t, E(d))
                sess = [away(note)]
            sess = actual(d, sess)
            # giorno leggero quando l'agenda è piena (impegni per 2 ore o più, oltre al lavoro): restano solo
            # le sedute chiave. Il recupero va nei giorni stressanti, non in quelli con più tempo libero.
            busy = sum(max(0, x["e"] - x["s"]) for x in evs if not x["tbc"] and "(in TV)" not in x["title"])
            if busy >= 120 and d >= dt.date.today() and not PARAMS.get("eccezioni", {}).get(iso) \
                    and not any(x.get("coach_src") for x in sess):
                keep = [x for x in sess if x.get("key") or x["sport"] in ("rest", "away", "gym")]
                sess = keep or [rest("Giornata piena di impegni: recupero, così non ti stressi.")]
            # sedute dure la sera: spuntino e acqua nel pomeriggio, non arrivarci digiuno dal pranzo
            sess = [dict(x, fuel="Spuntino alle 17:00-17:30 (yogurt greco e banana, o pane e marmellata) e 500 ml d'acqua nel pomeriggio. " + x.get("fuel", ""))
                    if x.get("key") and x["sport"] in ("bike", "run") and (x.get("start") or "") >= "18:00" else x for x in sess]
            out_s, taken = [], []
            for x in sess:
                x = dict(x)
                if x["sport"] in ("rest", "away") or not x["start"]:
                    out_s.append(x)
                    continue
                if iso == "2027-01-05" and x["title"] == "Bici · soglia":
                    x["ok"] = True
                    x["steps"] = x["steps"] + ["Venezia-Roma è alle 18:30: fai i rulli guardando la partita"]
                if x["sport"] == "race":
                    x["ok"] = True
                cands = [x["start"]] + x["alts"]
                if d in HOLIDAYS and d.weekday() < 5 and hm(x["start"]) < 8 * 60:
                    cands = ["08:30"] + cands
                chosen = None
                for c in cands:
                    a, b = hm(c), hm(c) + x["dur"]
                    if a < 5 * 60 + 45 or ((d.weekday() >= 5 or d in HOLIDAYS) and a < 7 * 60):
                        continue
                    clash = [y for y in blocks if not (b + 30 <= y["s"] or a >= y["e"] + 15)]
                    if x.get("ok"):
                        clash = [y for y in clash if y["title"] != "Lavoro" and "TV" not in y["title"] and "ironman" not in y["title"].lower()]
                    if not clash and all(b <= ta or a >= tb for ta, tb in taken):
                        chosen = c
                        break
                if chosen is None:
                    conflicts.append((iso, x["title"], [y["title"] for y in blocks]))
                    x["clash"] = True
                    chosen = x["start"]
                elif chosen != x["start"]:
                    x["moved"] = "spostata dalle %s per %s" % (x["start"], ", ".join(y["title"] for y in blocks if not (hm(x["start"]) + x["dur"] + 30 <= y["s"] or hm(x["start"]) >= y["e"] + 15)) or "orario")
                a = hm(chosen)
                taken.append((a, a + x["dur"]))
                x["slot"] = "%s–%s" % (chosen, m2hm(a + x["dur"]))
                if x["sport"] == "run" and x["title"].startswith("Pista"):
                    x["track"] = ", ".join("%s–%s" % tuple(r) for r in track_open[d.weekday()]) or "chiusa agli amatori: falle su strada"
                out_s.append(x)
                tot["h"] += x["dur"] / 60
                if x["sport"] in tot["hs"]:
                    tot["hs"][x["sport"]] += x["dur"] / 60
                if x["sport"] == "run" and x.get("km"): tot["run"] += x["km"]
                if x["sport"] == "bike" and x.get("km"): tot["bike"] += x["km"]
                if x["sport"] == "swim":
                    for st in x["steps"]:
                        if st.startswith("Totale"):
                            tot["swim"] += int("".join(ch for ch in st if ch.isdigit()) or 0)
            out_s.sort(key=lambda x: x.get("slot", "99"))
            # frullato di barbabietola per le sedute chiave
            beet = None
            key = [x for x in out_s if x.get("key") and x.get("slot")]
            if key:
                x0 = key[0]
                a = hm(x0["slot"].split("–")[0])
                wake = 6 * 60 if d.weekday() < 5 else 7 * 60
                if "IRONMAN" in x0["title"] or "GARA" in x0["title"]:
                    beet = "Frullato di barbabietola: a colazione e a cena il giorno prima" + (", e alle 5:00 con la colazione." if "IRONMAN" in x0["title"] else ".")
                elif a - 180 < wake:
                    beet = "Frullato di barbabietola la sera prima, a cena verso le 20."
                elif work and 8 * 60 + 10 < a - 180 < 19 * 60:
                    beet = "Frullato di barbabietola a colazione (e anche ieri a colazione)."
                else:
                    beet = "Frullato di barbabietola alle %s." % m2hm(a - 180)
            days.append({"date": iso, "dow": d.weekday(), "away": away_t, "holiday": d in HOLIDAYS,
                         "events": [{"title": y["title"], "time": y["time"]} for y in evs], "sessions": out_s, "beet": beet})
        weeks_out.append({"start": ws_s, "label": label, "phase": PHASE[typ], "typ": typ, "days": days,
                          "tot": {"h": round(tot["h"], 1), "run": round(tot["run"]), "bike": round(tot["bike"]), "swim": tot["swim"],
                                  "hs": {k2: round(v, 1) for k2, v in tot["hs"].items()}},
                          "ftp": ftp(ws + dt.timedelta(days=3)), "css": P(css(ws))})
    for c in conflicts:
        print("CONFLITTO", c)
    payload = {"weeks": weeks_out, "built": dt.datetime.now().strftime("%d/%m/%Y"), "race": RACE.isoformat(),
               "history": PARAMS.get("storico", [])}
    with open(os.path.join(HERE, "season_template.html"), encoding="utf-8") as f:
        html = f.read()
    html = html.replace("/*__DATA__*/null", json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    with open(os.path.join(HERE, "season.html"), "w", encoding="utf-8") as f:
        f.write(html)
    print("Piano creato: %d settimane, %d KB" % (len(weeks_out), os.path.getsize(os.path.join(HERE, "season.html")) // 1024))
    for w in weeks_out:
        hs = w["tot"]["hs"]
        print(w["start"], w["label"][:24].ljust(24), "ore %4.1f | nuoto %.1fh %5dm | bici %.1fh | corsa %.1fh %3dkm | forza %.1fh" % (w["tot"]["h"], hs["swim"], w["tot"]["swim"], hs["bike"], hs["run"], w["tot"]["run"], hs["gym"]))


if __name__ == "__main__":
    import sys
    if "--sync" in sys.argv:
        sync_calendar()
    main()
