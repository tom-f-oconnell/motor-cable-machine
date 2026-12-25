"""Check a bill of materials against live stock.

For every bought part: does the C-number exist, is it in stock, is it still in
the library class we assumed (basic / extended), and does its description
mention the value we think it has?  Also totals the parts cost.

Two sources, same C-numbers:
  jlc    JLCPCB's assembly library: what they can put on a board (cmdrive, clamp-smd)
  lcsc   LCSC's shop: what you can buy loose and solder yourself (clamp-tht)

usage: python -m cmdrive.jlc [boards] [cmdrive | clamp-smd | clamp-tht]      (network access needed)
"""

import json
import re
import sys
import time
import urllib.request

URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
LCSC_URL = "https://wmsc.lcsc.com/ftps/wm/product/detail?productCode="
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


def lookup_lcsc(code, retries=3):
    """The same part in LCSC's shop, reshaped to the fields ``check`` reads from a JLCPCB record."""
    req = urllib.request.Request(LCSC_URL + code, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    err = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.load(resp)
            return lcsc_record(data.get("result"), code)
        except Exception as e:  # network hiccup: retry
            err = e
            time.sleep(1.5 * (attempt + 1))
    raise err


def lcsc_record(r, code):
    if not r or r.get("productCode") != code:
        return None
    ladder = sorted((int(t["ladder"]), float(t.get("usdPrice") or t.get("productPrice") or 0))
                    for t in r.get("productPriceList") or [])
    prices = [{"startNumber": q, "endNumber": (ladder[i + 1][0] - 1 if i + 1 < len(ladder) else -1),
               "productPrice": pr} for i, (q, pr) in enumerate(ladder)]
    return {"componentCode": code, "stockCount": r.get("stockNumber") or 0, "componentPrices": prices,
            "componentModelEn": r.get("productModel") or "",
            "describe": " ".join(str(r.get(k) or "") for k in ("brandNameEn", "productIntroEn", "productDescEn",
                                                               "encapStandard")),
            "minBuy": ladder[0][0] if ladder else 1}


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


def check(circuit, boards=5, out=sys.stdout, source="jlc"):
    rows, problems = [], []
    find = lookup if source == "jlc" else lookup_lcsc
    shop = "JLCPCB" if source == "jlc" else "LCSC"
    for ptype, refs in circuit.bom().items():
        lcsc, cls, mpn = ptype.lcsc, ptype.jlc, ptype.mpn
        value = ptype.value or ptype.mpn or ptype.key
        if not lcsc:
            continue
        p = find(lcsc)
        time.sleep(0.25)
        need = len(refs) * boards
        if p is None:
            problems.append("%s (%s): not found at %s" % (lcsc, value, shop))
            continue
        lib = {"base": "basic", "expand": "ext"}.get(p.get("componentLibraryType"), "?")
        if p.get("preferredComponentFlag") and lib == "ext":
            lib = "pref"
        stock = p.get("stockCount") or 0
        price = unit_price(p, need)
        text = "%s %s %s" % (p.get("describe") or "", p.get("componentModelEn") or "",
                             p.get("componentSpecificationEn") or "")
        if source == "jlc" and cls != "hand" and lib != cls:
            problems.append("%s %s: assumed %s, library says %s" % (lcsc, value, cls, lib))
        if stock < need:
            problems.append("%s %s: need %d, %s has %d" % (lcsc, value, need, shop, stock))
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


def main(argv):
    boards = int(argv[0]) if argv else 5
    which = argv[1] if len(argv) > 1 else "cmdrive"
    if which == "cmdrive":
        from . import circuit as _c
        circuit, source = _c.build(), "jlc"
    elif which in ("clamp-smd", "clamp-tht"):
        from . import clamp as _k
        circuit, source = _k.build(which[6:]), ("jlc" if which == "clamp-smd" else "lcsc")
    else:
        raise SystemExit("unknown design %r: cmdrive, clamp-smd or clamp-tht" % which)
    print("%s, %d off, stock and prices from %s\n" % (circuit.name, boards, "JLCPCB" if source == "jlc" else "LCSC"))
    _, probs = check(circuit, boards, source=source)
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
