"""Scarica il file FIT delle sedute recenti (bici, corsa, nuoto) e ne estrae i lap in data/laps.json.

Solo lettura: usa la stessa chiave della Personal API. I file restano in data/fit (fuori dal repository).
"""
import io
import json
import os
import sys
import urllib.error
import urllib.request
import zipfile

import pull

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
FIT_DIR = os.path.join(DATA, "fit")
OUT = os.path.join(DATA, "laps.json")
SPORTS = ("cycling", "biking", "running", "swimming", "track")
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 10


def fit_bytes(aid):
    path = os.path.join(FIT_DIR, "%s.fit" % aid)
    if os.path.exists(path):
        return open(path, "rb").read()
    req = urllib.request.Request(pull.BASE + "/download-service/files/activity/%s" % aid,
                                 headers={"Authorization": "Bearer " + pull.get_token()})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        print("   FIT non disponibile per %s (%s)" % (aid, e.code))
        return None
    if raw[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(raw))
        name = next((n for n in z.namelist() if n.lower().endswith(".fit")), None)
        if not name:
            return None
        raw = z.read(name)
    os.makedirs(FIT_DIR, exist_ok=True)
    open(path, "wb").write(raw)
    return raw


def parse_laps(raw):
    import fitdecode
    keys = {"total_timer_time": "sec", "total_distance": "m", "avg_power": "w", "normalized_power": "np",
            "max_power": "wmax", "avg_heart_rate": "hr", "max_heart_rate": "hrmax", "avg_cadence": "cad",
            "avg_speed": "speed", "enhanced_avg_speed": "speed", "total_strokes": "strokes", "num_lengths": "lengths"}
    laps = []
    with fitdecode.FitReader(io.BytesIO(raw)) as f:
        for fr in f:
            if isinstance(fr, fitdecode.FitDataMessage) and fr.name == "lap":
                lap = {}
                for k, out in keys.items():
                    if fr.has_field(k):
                        v = fr.get_value(k)
                        if isinstance(v, (int, float)) and v is not None:
                            lap[out] = round(v, 2) if isinstance(v, float) else v
                laps.append(lap)
    return laps


def main():
    try:
        import fitdecode  # noqa: F401
    except ImportError:
        os.system("pip install -q fitdecode >/dev/null 2>&1")
    import datetime as dt
    acts = json.load(open(os.path.join(DATA, "activities.json")))
    since = (dt.date.today() - dt.timedelta(days=DAYS)).isoformat()
    out = json.load(open(OUT)) if os.path.exists(OUT) else {}
    for a in acts:
        t = a.get("activityType", {}).get("typeKey", "")
        if a["startTimeLocal"][:10] < since or not any(s in t for s in SPORTS):
            continue
        aid = str(a["activityId"])
        if aid in out:
            continue
        raw = fit_bytes(aid)
        if raw:
            out[aid] = {"date": a["startTimeLocal"][:16], "type": t, "laps": parse_laps(raw)}
            print("   lap %s %s: %d" % (out[aid]["date"], t, len(out[aid]["laps"])))
    json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
