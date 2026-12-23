"""The vendor's synthetic market data: deterministic, built once into SQLite.

    python -m fakevendor.data            # writes data/vendor.db (about 1.7 M price rows, ~10 s)

Everything comes from fixed seeds, so every machine builds the same database. Companies, tickers and numbers
are fictional. What is realistic is the shape: a market factor, sector factors and company noise drive daily
returns; stocks split and pay dividends; some list after 2004, one is delisted, one changed ticker; some fiscal
years end in March, June or September; foreign filers report in other currencies; some quarters are restated.
"""
from __future__ import annotations

import calendar
import json
import math
import random
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

FIRST = date(2004, 1, 2)
LAST = date(2025, 12, 31)
DB = Path(__file__).resolve().parent.parent / "data" / "vendor.db"
SEED = 20261223

INDUSTRIES: List[Tuple[str, str, List[Tuple[str, str]]]] = [
    ("Consumer Cyclical", "Lodging", [("HRBR", "Harbor Lodging"), ("SKYL", "Skyline Hotels"), ("PNTH", "Pinnacle Hospitality"),
                                     ("WAVE", "Wavecrest Resorts"), ("ELMS", "Elm Street Inns"), ("CRST", "Crestview Suites"),
                                     ("BAYH", "Bayhouse Hotels"), ("ORCH", "Orchard Stays")]),
    ("Consumer Cyclical", "Home Improvement Retail", [("HMBL", "Homebuild Depot"), ("LUMB", "Lumberline"), ("FXIT", "Fixit Stores"),
                                                     ("TOOL", "Toolhouse"), ("PAVR", "Paver & Co"), ("GRDN", "Gardenway")]),
    ("Consumer Cyclical", "Footwear & Apparel", [("STRD", "Stride Athletic"), ("LACE", "Lacewing"), ("THRD", "Threadworks"),
                                                ("SOLE", "Solemate Brands"), ("KNIT", "Knitfield"), ("DENM", "Denim Row")]),
    ("Consumer Cyclical", "Auto Manufacturers", [("VOLT", "Voltaic Motors"), ("TRKR", "Trekker Auto"), ("MTRW", "Motorway Group"),
                                                ("AXLE", "Axle & Wheel"), ("SEDN", "Sedan Works")]),
    ("Consumer Defensive", "Beverages", [("FIZZ", "Fizzwell"), ("BRWD", "Brewed"), ("SPRG", "Springline Waters"),
                                        ("CASK", "Caskhouse"), ("CITR", "Citrus Grove Drinks")]),
    ("Consumer Defensive", "Grocery & Discount", [("CART", "Cartwheel Markets"), ("BULK", "Bulkbarn"), ("FRSH", "Freshfield"),
                                                 ("DIME", "Dime Stores"), ("PNTR", "Pantry Pride")]),
    ("Consumer Defensive", "Household Products", [("SUDS", "Suds & Co"), ("BRSH", "Brushwell"), ("TOWL", "Towelmark"),
                                                 ("PURE", "Purehome")]),
    ("Technology", "Software", [("NOVA", "Novasoft"), ("CODX", "Codex Systems"), ("CLDX", "Cloudex"), ("BYTE", "Bytewise"),
                               ("STAK", "Stackline"), ("QURY", "Query Labs"), ("LOOP", "Loopworks"), ("SYNC", "Syncly"),
                               ("PXLS", "Pixelsoft")]),
    ("Technology", "Semiconductors", [("WAFR", "Wafer Dynamics"), ("GATE", "Gatelogic"), ("SILC", "Silicore"),
                                     ("NANO", "Nanofab"), ("ETCH", "Etchpoint"), ("CHPS", "Chipstone")]),
    ("Technology", "Hardware", [("RACK", "Rackmount"), ("DSKT", "Desktop Corp"), ("PRNT", "Printwell"), ("SCRN", "Screenly"),
                               ("CABL", "Cablenet")]),
    ("Financial Services", "Banks", [("VALT", "Vault Bank"), ("LEDG", "Ledger Financial"), ("CNTR", "Counterpoint Bancorp"),
                                    ("TRST", "Trustmark Bank"), ("HRTH", "Hearth Savings"), ("MINT", "Mintline Bank"),
                                    ("BRDG", "Bridgewater Banc")]),
    ("Financial Services", "Insurance", [("SHLD", "Shield Mutual"), ("UMBR", "Umbrella Insurance"), ("ANCR", "Anchor Life"),
                                        ("GARD", "Guardpoint")]),
    ("Financial Services", "Asset Management", [("FOLI", "Folio Partners"), ("YLDR", "Yielder"), ("BLKS", "Blockstone Capital")]),
    ("Healthcare", "Pharmaceuticals", [("PILL", "Pillar Pharma"), ("DOSE", "Dosewell"), ("CURA", "Curative Labs"),
                                      ("MOLC", "Molecule Bio"), ("TABL", "Tablet Sciences"), ("RXLY", "Rxly")]),
    ("Healthcare", "Medical Devices", [("STNT", "Stentech"), ("PULS", "Pulse Medical"), ("SCAN", "Scanwell"),
                                      ("SUTR", "Suture Systems"), ("VITL", "Vitalis")]),
    ("Energy", "Oil & Gas Integrated", [("CRUD", "Crude Holdings"), ("RIGS", "Rigstar"), ("FLAR", "Flarepoint Energy"),
                                       ("BRRL", "Barrelhouse Oil"), ("DRLL", "Drillco")]),
    ("Energy", "Refining", [("REFN", "Refinex"), ("TANK", "Tankline"), ("CRCK", "Crackside Refining")]),
    ("Industrials", "Railroads", [("RAIL", "Railway National"), ("TRAK", "Trackline Freight"), ("SWCH", "Switchyard")]),
    ("Industrials", "Aerospace & Defense", [("JETS", "Jetstream Aero"), ("ORBT", "Orbital Systems"), ("RADR", "Radarworks"),
                                           ("WING", "Wingspan")]),
    ("Industrials", "Machinery", [("GEAR", "Gearhouse"), ("CRNK", "Crankshaft Co"), ("LIFT", "Liftmaster"),
                                 ("TRAC", "Tractorline"), ("BOLT", "Boltworks")]),
    ("Utilities", "Electric Utilities", [("GRID", "Gridline Power"), ("WATT", "Wattage Electric"), ("AMPS", "Ampere Utility"),
                                        ("VOLC", "Volcanic Power")]),
    ("Real Estate", "REITs", [("ROOF", "Rooftop REIT"), ("MALL", "Mallpoint Properties"), ("TOWR", "Towerline"),
                             ("DOCK", "Dockside Logistics REIT")]),
    ("Basic Materials", "Chemicals", [("MOLX", "Molex Chemical"), ("RESN", "Resinworks"), ("PNTS", "Paintsmith")]),
    ("Basic Materials", "Steel", [("FORG", "Forge Steel"), ("INGT", "Ingot Metals"), ("ALOY", "Alloyed")]),
    ("Communication Services", "Telecom", [("CALL", "Callwave"), ("SGNL", "Signal Telecom"), ("FIBR", "Fiberway")]),
    ("Communication Services", "Media", [("REEL", "Reelhouse"), ("STRM", "Streamly"), ("PAGE", "Pageturn Media")]),
]
FOREIGN: List[Tuple[str, str, str, str, str, str]] = [  # ticker, name, sector, industry, country, reporting currency
    ("NRDK", "Nordik Motors ADR", "Consumer Cyclical", "Auto Manufacturers", "SE", "SEK"),
    ("SAKR", "Sakura Electronics ADR", "Technology", "Hardware", "JP", "JPY"),
    ("TEUT", "Teuton Software ADR", "Technology", "Software", "DE", "EUR"),
    ("BRIT", "Britannia Pharma ADR", "Healthcare", "Pharmaceuticals", "GB", "GBP"),
    ("ALPN", "Alpine Foods ADR", "Consumer Defensive", "Grocery & Discount", "CH", "CHF"),
    ("MAPL", "Maple Rail ADR", "Industrials", "Railroads", "CA", "CAD"),
    ("KIWI", "Kiwi Dairy ADR", "Consumer Defensive", "Beverages", "NZ", "NZD"),
    ("RIOO", "Rio Mining ADR", "Basic Materials", "Steel", "BR", "BRL"),
]
ETFS: List[Tuple[str, str, str]] = [  # ticker, name, factor it tracks
    ("BRDM", "Broad Market Index Fund", "market"), ("LGCP", "Large Cap Index Fund", "market"),
    ("SMCP", "Small Cap Index Fund", "small"), ("TECF", "Technology Sector Fund", "Technology"),
    ("FINF", "Financials Sector Fund", "Financial Services"), ("HLTF", "Healthcare Sector Fund", "Healthcare"),
    ("ENRF", "Energy Sector Fund", "Energy"), ("INDF", "Industrials Sector Fund", "Industrials"),
    ("UTLF", "Utilities Sector Fund", "Utilities"), ("CYCF", "Consumer Cyclical Fund", "Consumer Cyclical"),
    ("DEFF", "Consumer Defensive Fund", "Consumer Defensive"), ("REIF", "Real Estate Fund", "Real Estate"),
    ("TBND", "Treasury Bond Fund", "bond"), ("CBND", "Corporate Bond Fund", "bond"), ("HYLD", "High Yield Bond Fund", "credit"),
    ("SHRT", "Short Treasury Fund", "cash"), ("GOLD", "Gold Trust", "gold"), ("SLVR", "Silver Trust", "gold"),
    ("INTL", "International Equity Fund", "intl"), ("EMKT", "Emerging Markets Fund", "em"),
]
FX = {"USD": 1.0, "EUR": 0.9, "GBP": 0.78, "JPY": 140.0, "SEK": 10.0, "CHF": 0.88, "CAD": 1.35, "NZD": 1.6, "BRL": 5.0}
SPLIT_RATIOS = (2.0, 3.0, 2.0, 4.0, 1.5)
SECTORS = sorted({s for s, _, _ in INDUSTRIES})
_WORDS = ["Apex", "Birch", "Cobalt", "Delta", "Ember", "Falcon", "Granite", "Hollow", "Iris", "Juniper", "Keystone",
          "Lantern", "Meridian", "Northgate", "Onyx", "Prairie", "Quarry", "Redwood", "Summit", "Tidal", "Upland",
          "Vantage", "Willow", "Yarrow", "Zenith", "Aspen", "Beacon", "Cedar", "Dune", "Everest"]
EXTRA_PER_INDUSTRY = 6


def _extra_companies(rng: random.Random, taken: set) -> List[Tuple[str, str, str]]:
    """More companies per industry so the universe is large: (ticker, name, industry)."""
    out = []
    used = {n for _, _, cos in INDUSTRIES for _, n in cos}
    for _, industry, _ in INDUSTRIES:
        for _ in range(EXTRA_PER_INDUSTRY):
            while True:
                w = rng.choice(_WORDS)
                tk = (w[:2] + "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(2))).upper()
                if tk not in taken:
                    break
            taken.add(tk)
            name = f"{w} {industry.split()[0].rstrip('&,')}"
            base = name
            for suffix in ("Group", "Holdings", "Partners", "Industries", "Global", "International"):
                if name not in used:  # company names are unique
                    break
                name = f"{base} {suffix}"
            used.add(name)
            out.append((tk, name, industry))
    return out


def weekdays(a: date = FIRST, b: date = LAST) -> List[date]:
    out, d = [], a
    while d <= b:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def universe() -> List[Dict]:
    """Every symbol's profile, in a fixed order."""
    rng = random.Random(SEED)
    out: List[Dict] = []
    taken = {tk for _, _, cos in INDUSTRIES for tk, _ in cos} | {t[0] for t in FOREIGN} | {t[0] for t in ETFS}
    extra = _extra_companies(random.Random(SEED + 7), taken)
    for sector, industry, cos in INDUSTRIES:
        for tk, name in cos + [(t, n) for t, n, ind in extra if ind == industry]:
            late = rng.random() >= 0.8
            listed = date(rng.choice([2008, 2011, 2014, 2017, 2020]), rng.randint(1, 12), 1) if late else FIRST
            fye = 12 if rng.random() < 0.8 else rng.choice([6, 9])
            out.append({"symbol": tk, "name": f"{name} Inc", "kind": "stock", "sector": sector, "industry": industry,
                        "country": "US", "currency": "USD", "reportingCurrency": "USD", "listed": listed.isoformat(),
                        "delisted": None, "fiscalYearEnd": fye, "isAdr": False})
    for tk, name, sector, industry, country, ccy in FOREIGN:
        out.append({"symbol": tk, "name": name, "kind": "stock", "sector": sector, "industry": industry,
                    "country": country, "currency": "USD", "reportingCurrency": ccy, "listed": FIRST.isoformat(),
                    "delisted": None, "fiscalYearEnd": 3 if ccy == "JPY" else 12, "isAdr": True})
    for tk, name, track in ETFS:
        out.append({"symbol": tk, "name": name, "kind": "etf", "sector": None, "industry": None, "country": "US",
                    "currency": "USD", "reportingCurrency": "USD", "listed": FIRST.isoformat(), "delisted": None,
                    "fiscalYearEnd": None, "isAdr": False, "tracks": track})
    by = {p["symbol"]: p for p in out}
    by["DIME"]["delisted"] = "2019-06-28"  # bought out: its history stops there
    by["CLDX"]["formerSymbol"] = "CLDS"  # changed ticker on 2018-03-01; the vendor serves all history as CLDX
    by["CLDX"]["symbolChanged"] = "2018-03-01"
    by["CLDX"]["listed"] = FIRST.isoformat()
    by["HRBR"]["listed"] = FIRST.isoformat()  # the ticket's lodging peers all trade since 2004
    by["SKYL"]["listed"] = FIRST.isoformat()
    return out


def factor_returns(days: List[date]) -> Dict[str, List[float]]:
    """Daily returns of the common factors: market, size, bonds, credit, cash, gold, international, each sector."""
    rng = random.Random(SEED + 1)
    out = {k: [0.0] * len(days) for k in ["market", "small", "bond", "credit", "cash", "gold", "intl", "em"] + SECTORS}
    stress = [date(2008, 9, 15) <= d <= date(2009, 3, 9) or date(2020, 2, 20) <= d <= date(2020, 3, 23) for d in days]
    for i in range(len(days)):
        m = rng.gauss(0, 0.0105) - (0.006 if stress[i] else 0.0)
        out["market"][i] = 0.00035 + m
        out["small"][i] = 0.0003 + 1.2 * m + rng.gauss(0, 0.005)
        out["bond"][i] = 0.00012 - 0.15 * m + rng.gauss(0, 0.0035)
        out["credit"][i] = 0.0002 + 0.35 * m + rng.gauss(0, 0.003)
        out["cash"][i] = 0.00008 + rng.gauss(0, 0.0002)
        out["gold"][i] = 0.00028 - 0.1 * m + rng.gauss(0, 0.009)
        out["intl"][i] = 0.0002 + 0.85 * m + rng.gauss(0, 0.006)
        out["em"][i] = 0.00025 + 1.1 * m + rng.gauss(0, 0.009)
        for s in SECTORS:
            out[s][i] = 0.0003 + m + rng.gauss(0, 0.006)
    return out


def prices(p: Dict, days: List[date], f: Dict[str, List[float]], idx: int) -> List[Tuple]:
    """(symbol, date, close, adj_close, volume, dividend, split) rows, oldest first.

    close is the price as traded that day; adj_close is split- and dividend-adjusted to today's share basis."""
    rng = random.Random(SEED + 100 + idx)
    first = date.fromisoformat(p["listed"])
    last = date.fromisoformat(p["delisted"]) if p["delisted"] else LAST
    if p["kind"] == "etf":
        drivers, noise, px = [(p["tracks"], 1.0)], 0.0012, rng.uniform(40, 220)
        yld = rng.uniform(0.02, 0.05) if p["tracks"] in ("bond", "credit", "cash") else rng.uniform(0.008, 0.02)
        if p["tracks"] == "gold":
            yld = 0.0
    else:
        drivers = [("market", rng.uniform(0.3, 0.8)), (p["sector"], 0.6)]
        noise, px = rng.uniform(0.008, 0.022), rng.uniform(8, 160)
        yld = rng.uniform(0.008, 0.035) if rng.random() < 0.65 else 0.0
    split_on: Dict[date, float] = {}
    if p["kind"] == "stock" and rng.random() < 0.35:
        for _ in range(rng.choice([1, 1, 2])):
            d0 = date(rng.randint(2005, 2024), rng.randint(1, 12), 10)
            dd = next((d for d in days if d >= d0), None)
            if dd:
                split_on[dd] = rng.choice(SPLIT_RATIOS)
    rows, tr = [], 1.0  # tr: total-return index, unaffected by splits and dividends
    for i, d in enumerate(days):
        ret = sum(w * f[k][i] for k, w in drivers) + rng.gauss(0, noise)
        if d < first or d > last:
            continue
        px *= math.exp(ret)
        tr *= math.exp(ret)
        split = split_on.get(d)
        if split:
            px /= split
        div = 0.0
        if yld and d.month in (3, 6, 9, 12) and 15 <= d.day <= 21 and d.weekday() == 4:
            div = round(px * yld / 4, 4)
            px -= div  # ex-dividend: the traded price drops by the dividend, total return doesn't
        vol = int(abs(rng.gauss(1.5e6, 6e5)) * (3 if p["kind"] == "etf" else 1)) + 1000
        rows.append([p["symbol"], d.isoformat(), round(px, 4), tr, vol, div, split])
    if rows:
        k = rows[-1][2] / rows[-1][3]
        for r in rows:
            r[3] = round(r[3] * k, 4)
    return [tuple(r) for r in rows]


def _quarter_end(fiscal_year: int, quarter: int, fye: int) -> date:
    """Last day of fiscal quarter `quarter` of the fiscal year that ends in month `fye` of `fiscal_year`."""
    n = fiscal_year * 12 + (fye - 1) - 3 * (4 - quarter)
    y, m = divmod(n, 12)
    return date(y, m + 1, calendar.monthrange(y, m + 1)[1])


def statements(p: Dict, idx: int) -> List[Tuple]:
    """Quarterly income-statement rows: (symbol, period_end, fiscal_year, fiscal_quarter, revenue, net_income,
    eps, shares, currency, filed, revision). Amounts are in the reporting currency. A restated quarter appears
    twice: revision 0 as first filed, revision 1 filed about a year later."""
    if p["kind"] != "stock":
        return []
    rng = random.Random(SEED + 5000 + idx)
    fye, ccy = p["fiscalYearEnd"], p["reportingCurrency"]
    rev, margin, shares = rng.uniform(200e6, 9e9) * FX[ccy], rng.uniform(0.03, 0.25), rng.uniform(80e6, 2e9)
    listed = date.fromisoformat(p["listed"])
    stop = date.fromisoformat(p["delisted"]) if p["delisted"] else LAST
    out = []
    for fy in range(2003, 2027):
        for q in range(1, 5):
            end = _quarter_end(fy, q, fye)
            rev *= math.exp(rng.gauss(0.012, 0.05))
            ni = rev * (margin + rng.gauss(0, 0.03))
            filed = end + timedelta(days=rng.randint(25, 50))
            restate = rng.random() < 0.04
            k1, k2 = rng.uniform(0.93, 1.03), rng.uniform(0.8, 1.05)
            if end < listed - timedelta(days=730) or end > stop or filed > LAST:
                continue
            row = (p["symbol"], end.isoformat(), fy, q, round(rev), round(ni), round(ni / shares, 3), round(shares),
                   ccy, filed.isoformat(), 0)
            out.append(row)
            restated_on = filed + timedelta(days=365)
            if restate and restated_on <= LAST:
                r2, n2 = round(rev * k1), round(ni * k2)
                out.append((p["symbol"], end.isoformat(), fy, q, r2, n2, round(n2 / shares, 3), round(shares), ccy,
                            restated_on.isoformat(), 1))
    return out


SCHEMA = """
CREATE TABLE profiles (symbol TEXT PRIMARY KEY, json TEXT NOT NULL);
CREATE TABLE prices (symbol TEXT, date TEXT, close REAL, adj_close REAL, volume INTEGER, dividend REAL, split REAL,
                     PRIMARY KEY (symbol, date)) WITHOUT ROWID;
CREATE TABLE statements (symbol TEXT, period_end TEXT, fiscal_year INTEGER, fiscal_quarter INTEGER, revenue INTEGER,
                         net_income INTEGER, eps REAL, shares INTEGER, currency TEXT, filed TEXT, revision INTEGER);
CREATE INDEX statements_symbol ON statements (symbol, period_end, revision);
"""


def build(path: Path = DB) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)
    days = weekdays()
    f = factor_returns(days)
    for i, p in enumerate(universe()):
        con.execute("INSERT INTO profiles VALUES (?, ?)", (p["symbol"], json.dumps(p, sort_keys=True)))
        con.executemany("INSERT INTO prices VALUES (?, ?, ?, ?, ?, ?, ?)", prices(p, days, f, i))
        con.executemany("INSERT INTO statements VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", statements(p, i))
    con.commit()
    con.close()
    tmp.replace(path)
    return path


def ensure(path: Optional[Path] = None) -> Path:
    path = path or DB
    return path if path.exists() else build(path)


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{ensure(path)}?mode=ro", uri=True, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


if __name__ == "__main__":
    import time

    t0 = time.time()
    out = build(Path(sys.argv[1]) if len(sys.argv) > 1 else DB)
    con = sqlite3.connect(out)
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("profiles", "prices", "statements")}
    print(out, counts, f"{time.time() - t0:.0f}s")
