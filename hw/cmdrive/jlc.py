"""Check the bill of materials against the live JLCPCB assembly library.

For every bought part: does the C-number exist, is it in stock, is it still in
the library class we assumed (basic / extended), and does its description
mention the value we think it has?  Also totals the parts cost.

usage: python -m cmdrive.jlc [boards]      (network access needed)
"""

import json
import re
import sys
import time
import urllib.request

URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
EXT_FEE = 3.0   # USD per distinct extended part, per order


def lookup(code, retries=3):
    body = json.dumps({"keyword": code, "currentPage": 1, "pageSize": 10}).encode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json",
                                                           "User-Agent": "Mozilla/5.0"})
    err = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.load(resp)
            for p in ((data.get("data") or {}).get("componentPageInfo") or {}).get("list") or []:
                if p.get("componentCode") == code:
                    return p
            return None
        except Exception as e:  # network hiccup: retry
            err = e
            time.sleep(1.5 * (attempt + 1))
    raise err


def unit_price(p, qty):
    price = None
    for t in p.get("componentPrices") or []:
        if qty >= t["startNumber"] and (t["endNumber"] == -1 or qty <= t["endNumber"]):
            price = t["productPrice"]
    if price is None and p.get("componentPrices"):
        price = p["componentPrices"][0]["productPrice"]
    return price or 0.0


_SI = {"p": "pF", "n": "nF", "u": "uF"}


def value_tokens(value, key):
    """Strings one of which must appear in the supplier description."""
    if key.startswith("R_"):
        v = value
        return [v + "Ω", v.replace("k", "kΩ").replace("M", "MΩ")] if v[-1] in "kM" else [v + "Ω"]
    if key.startswith("C_"):
        m = re.match(r"([\d.]+)([pnu])/(\d+)V", value)
        return ["%s%s" % (m.group(1), _SI[m.group(2)])] if m else []
    return []


def check(circuit, boards=5, out=sys.stdout):
    rows, problems = [], []
    for ptype, refs in circuit.bom().items():
        lcsc, cls, mpn = ptype.lcsc, ptype.jlc, ptype.mpn
        value = ptype.value or ptype.mpn or ptype.key
        if not lcsc:
            continue
        p = lookup(lcsc)
        time.sleep(0.25)
        need = len(refs) * boards
        if p is None:
            problems.append("%s (%s): not found in the JLCPCB library" % (lcsc, value))
            continue
        lib = {"base": "basic", "expand": "ext"}.get(p.get("componentLibraryType"), "?")
        if p.get("preferredComponentFlag") and lib == "ext":
            lib = "pref"
        stock = p.get("stockCount") or 0
        price = unit_price(p, need)
        text = "%s %s %s" % (p.get("describe") or "", p.get("componentModelEn") or "",
                             p.get("componentSpecificationEn") or "")
        if cls != "hand" and lib != cls:
            problems.append("%s %s: assumed %s, library says %s" % (lcsc, value, cls, lib))
        if stock < need:
            problems.append("%s %s: need %d, JLCPCB has %d" % (lcsc, value, need, stock))
        elif stock < 20 * need:
            problems.append("%s %s: thin stock (%d for %d needed)" % (lcsc, value, stock, need))
        toks = value_tokens(value, ptype.key)
        if toks and not any(t in text for t in toks):
            problems.append("%s: expected %s in description, got: %s" % (lcsc, " or ".join(toks), text[:80]))
        if mpn and len(mpn) > 6 and mpn.split("(")[0].lower()[:8] not in text.lower():
            problems.append("%s: expected part %s, library has %s" % (lcsc, mpn, p.get("componentModelEn")))
        rows.append((lcsc, cls, lib, len(refs), stock, price, value, ptype.desc))
    per_board = sum(r[3] * r[5] for r in rows if r[1] != "hand")
    hand = sum(r[3] * r[5] for r in rows if r[1] == "hand")
    n_ext = sum(1 for r in rows if r[1] == "ext")
    print("%-10s %-5s %4s %9s %8s  %s" % ("LCSC", "class", "qty", "stock", "each", "part"), file=out)
    for r in sorted(rows, key=lambda r: -r[3] * r[5]):
        print("%-10s %-5s %4d %9d %8.4f  %s  (%s)" % (r[0], r[1], r[3], r[4], r[5], r[6], r[7][:60]), file=out)
    print("\nassembled parts per board: $%.2f   hand-soldered parts per board: $%.2f" % (per_board, hand), file=out)
    print("distinct extended parts: %d  -> one-off setup about $%.0f per order" % (n_ext, n_ext * EXT_FEE), file=out)
    print("problems: %d" % len(problems), file=out)
    for pr in problems:
        print("  - " + pr, file=out)
    return rows, problems


if __name__ == "__main__":
    from . import circuit as _c

    _, probs = check(_c.build(), int(sys.argv[1]) if len(sys.argv) > 1 else 5)
    sys.exit(1 if probs else 0)
