"""N6: draait alle testcases door de DMN-implementatie en de Python-referentie en vergelijkt.

Schrijft checks/vergelijking.csv met per case: verwacht, DMN, referentie en oordeel.
Exitcode 0 = 0 verschillen.
"""
import csv
import importlib.util
import json
import sys
import traceback
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def laad(pad, naam):
    spec = importlib.util.spec_from_file_location(naam, ROOT / pad)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str((ROOT / pad).parent))
    spec.loader.exec_module(mod)
    return mod.evalueer


def veilig(fn, beslissing, invoer):
    try:
        return fn(beslissing, dict(invoer))
    except Exception as exc:  # een exceptie telt als fout, niet als crash van de vergelijking
        return {"exceptie": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc(limit=2)}


def norm(d):
    return json.dumps({k: d[k] for k in sorted(d) if k != "trace"}, ensure_ascii=False)


def main():
    dmn = laad("regels/dmn_engine.py", "dmn_engine")
    ref = laad("referentie/annex1.py", "annex1_ref")
    cases = yaml.safe_load((ROOT / "tests/cases.yaml").read_text(encoding="utf-8"))["cases"]

    rijen, fouten = [], 0
    for c in cases:
        v = norm(c["verwacht"])
        d = norm(veilig(dmn, c["beslissing"], c["invoer"]))
        r = norm(veilig(ref, c["beslissing"], c["invoer"]))
        oordeel = "pass" if v == d == r else "fail"
        fouten += oordeel == "fail"
        rijen.append({"case": c["id"], "eis": c["eis"], "omschrijving": c["omschrijving"],
                      "invoer": json.dumps(c["invoer"], ensure_ascii=False),
                      "verwacht": v, "dmn": d, "referentie": r, "oordeel": oordeel})

    out = ROOT / "checks/vergelijking.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rijen[0]))
        w.writeheader()
        w.writerows(rijen)

    print(f"{len(rijen)} cases vergeleken: {len(rijen) - fouten} pass, {fouten} fail -> {out.relative_to(ROOT)}")
    for r in rijen:
        if r["oordeel"] == "fail":
            print(f"  FAIL {r['case']} ({r['omschrijving']}): verwacht={r['verwacht']} dmn={r['dmn']} ref={r['referentie']}")
    sys.exit(1 if fouten else 0)


if __name__ == "__main__":
    main()
