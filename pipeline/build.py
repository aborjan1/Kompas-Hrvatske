"""Obrada pravih podataka: iz data/raw/ napravi datoteke za kartu u web/public/data/.

Koraci (issues: spajanje po šifri, izvedeni pokazatelji, izvoz + provjere):
  1. šifrarnik područja (sifrarnik.py) → data/areas.csv
  2. čitanje svakog izvora (citaci.py) i spajanje po šifri županije / grada
  3. izvedeni pokazatelji: po stanovniku, rang, slična područja (izvoz.py) i tipologija
     gradova i općina strojnim učenjem (tipologija.py)
  4. izvoz: meta.json, drzava.json, zupanije.json, jls.json, tocke/eu-projekti.geojson,
     proracuni.json, nizovi.json (vremenski nizovi, nizovi.py), nabava.json (dobavljači),
     eu-pozivi.json, uvidi.json („Što je neobično ovdje”, uvidi.py) i en.json (engleski
     tekstovi, prijevodi.py)
  5. provjere: 21 županija, 556 JLS, zbroj županija = država

Uredne tablice za ručnu provjeru (otvaraju se u Excelu) spremaju se u data/obrada/.

Pokretanje (iz korijena repozitorija):
    python pipeline/build.py
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

import geopandas as gpd
import pandas as pd

from pipeline import (
    citaci,
    eu_pozivi,
    gradovi,
    granice,
    nabava,
    nizovi,
    postavke,
    prijevodi,
    proracuni,
    sifrarnik,
    tipologija,
    uvidi,
)
from pipeline.izvoz import IZLAZ, dodaj_rang, dodaj_slicne, spremi_json, zapis_podrucja
from pipeline.nazivi import kljuc, uskladi
from pipeline.pokazatelji import POKAZATELJI, TEME
from pipeline.zupanije import ZUPANIJE

KORIJEN = Path(__file__).resolve().parent.parent
OBRADA = KORIJEN / "data" / "obrada"
SVE = list(ZUPANIJE) + ["HR"]

# Izvori koji se sastoje od više skupova iz sources.csv
ZBIRNI_IZVORI = {
    "hbor-esif": {
        "naziv": "HBOR – korisnici ESIF kredita (5 skupova)",
        "izdavatelj": "HBOR",
        "dijelovi": [
            "hbor-rast-razvoj",
            "hbor-energetska",
            "hbor-rasvjeta",
            "hbor-ruralni-investicijski",
            "hbor-ruralni-obrtna",
        ],
    },
    "eu-pozivi": {
        "naziv": f"Indikativni planovi objave EU poziva za {postavke.EU_POZIVI_GODINA}. "
        f"({', '.join(postavke.EU_POZIVI)})",
        "izdavatelj": "Ministarstvo regionalnoga razvoja i fondova Europske unije",
        "dijelovi": list(postavke.EU_POZIVI.values()),
    },
    "eu-2021-2027": {
        "naziv": "Popisi operacija EU programa 2021.–2027. (PKK, ITP, ULJP)",
        "izdavatelj": "Ministarstvo regionalnoga razvoja i fondova Europske unije",
        "dijelovi": ["eu-pkk-2021-2027", "eu-itp-2021-2027", "eu-uljp-2021-2027"],
    },
}

NABAVA_POKAZATELJI = ["javna_nabava", "nabava_najveci_dobavljac", "nabava_bez_objave"]

PRORACUN_POKAZATELJI = [
    "lokalni_prihodi",
    "lokalni_rashodi",
    "lokalna_ulaganja",
    "saldo_lokalnog_proracuna",
    "udio_pomoci_u_prihodima",
    "porez_na_promet_nekretnina",
    "prihodi_od_imovine",
]

# Granica Hrvatske (za odbacivanje očito pogrešnih koordinata)
BBOX = (13.2, 42.2, 19.5, 46.6)


def korak(tekst: str) -> None:
    print(f"\n== {tekst}")


# --------------------------------------------------------------------------- županije i država


def zupanije_i_drzava(godine: dict) -> pd.DataFrame:
    """Jedna tablica: redak po županiji + redak 'HR', stupac po pokazatelju."""
    t = pd.DataFrame(index=pd.Index(SVE, name="zupanija"))

    pop = citaci.popis_kontingenti()
    pz = pop[pop.razina.isin(["zupanija", "drzava"])].set_index("zupanija")
    t["stanovnistvo"] = pz["stanovnistvo"]
    t["prosjecna_starost"] = pz["prosjecna_starost"]
    t["gustoca_naseljenosti"] = (
        t["stanovnistvo"] / citaci.popis_povrsina().set_index("zupanija")["povrsina_km2"]
    )
    for p in ("stanovnistvo", "prosjecna_starost", "gustoca_naseljenosti"):
        godine[p] = "2021"
    print("  stanovništvo i dob (Popis 2021.)")

    pr, prva, zadnja = citaci.procjena_stanovnistva()
    t["stanovnistvo_procjena"] = pr[zadnja]
    t["promjena_stanovnistva"] = (pr[zadnja] / pr[prva] - 1) * 100
    godine["stanovnistvo_procjena"] = f"sredina {zadnja}."
    godine["promjena_stanovnistva"] = f"{prva}.→{zadnja}."
    print(f"  procjena stanovništva ({prva}.–{zadnja}., DZS)")

    pk, god = citaci.prirodno_kretanje()
    t["prirodni_prirast"] = pk[pk.razina.isin(["zupanija", "drzava"])].set_index("zupanija")[
        "prirodni_prirast"
    ]
    godine["prirodni_prirast"] = god
    print(f"  prirodni prirast ({god}, DZS)")

    for citac, opis in [
        (citaci.place_zupanije, "neto plaće"),
        (citaci.zaposleni_zupanije, "zaposleni"),
        (citaci.nezaposlenost_zupanije, "nezaposlenost"),
        (citaci.kupoprodaje_zupanije, "kupoprodaje nekretnina"),
    ]:
        df, god = citac()
        stupac = [c for c in df.columns if c != "zupanija"][0]
        t[stupac] = df.set_index("zupanija")[stupac]
        godine[stupac] = god
        print(f"  {opis} ({god})")

    _, dz, god = citaci.dohodak_jls()
    dz = dz.set_index("zupanija")
    t["neto_dohodak"] = dz["neto"]
    t["porez_na_dohodak"] = dz["porez"]
    godine["neto_dohodak"] = godine["porez_na_dohodak"] = god
    print(f"  neto dohodak i porez na dohodak ({god})")

    eu, presjek = citaci.eu_opkk()
    po_z = eu.groupby("zupanija")["esif_eur"].agg(["sum", "count"])
    t["eu_ugovoreno"] = po_z["sum"]
    t["eu_projekti"] = po_z["count"]
    t.loc["HR", "eu_ugovoreno"] = eu["esif_eur"].sum()
    t.loc["HR", "eu_projekti"] = len(eu)
    godine["eu_ugovoreno"] = godine["eu_projekti"] = f"stanje {presjek}"
    bez = eu[eu.zupanija.isna()]
    print(
        f"  EU projekti OPKK ({len(eu)} operacija, presjek {presjek}); "
        f"{len(bez)} bez županije ({bez.esif_eur.sum() / 1e6:,.0f} mil. EUR) "
        "ulazi samo u zbroj države"
    )

    eu2, presjek2 = citaci.eu_2021_2027()
    t["eu_2127_ugovoreno"] = 0.0
    t["eu_2127_projekti"] = 0.0
    for _, r in eu2.iterrows():
        for z, udio in r["lokacija"].items():
            t.loc[z, "eu_2127_ugovoreno"] += r["eu_eur"] * udio
            t.loc[z, "eu_2127_projekti"] += 1
    t.loc["HR", "eu_2127_ugovoreno"] = eu2["eu_eur"].sum()
    t.loc["HR", "eu_2127_projekti"] = len(eu2)
    godine["eu_2127_ugovoreno"] = godine["eu_2127_projekti"] = f"stanje {presjek2}"
    drz = eu2[eu2["lokacija"].map(len) == 0]
    print(
        f"  EU projekti 2021.–2027. ({len(eu2)} operacija, stanje {presjek2}); "
        f"{len(drz)} državnih ili bez lokacije ({drz.eu_eur.sum() / 1e6:,.0f} mil. EUR) "
        "ulazi samo u zbroj države"
    )

    hb = citaci.hbor_krediti()
    t["hbor_krediti"] = hb.groupby("zupanija")["iznos_eur"].sum()
    t.loc[ZUPANIJE.keys(), "hbor_krediti"] = t.loc[list(ZUPANIJE), "hbor_krediti"].fillna(0)
    t.loc["HR", "hbor_krediti"] = hb["iznos_eur"].sum()
    godine["hbor_krediti"] = postavke.HBOR_RAZDOBLJE
    print(f"  HBOR ESIF krediti ({len(hb)} korisnika)")

    try:
        bdv, bdp, god = citaci.bdp_regije()
        t["bruto_dodana_vrijednost"] = bdv.set_index("zupanija")["bdv_eur"]
        t.loc["HR", "bdp"] = bdp["bdp_eur"]
        godine["bdp"] = godine["bruto_dodana_vrijednost"] = god
        print(f"  BDP (država) i bruto dodana vrijednost (županije) ({god})")
    except FileNotFoundError:
        print("  UPOZORENJE: nema PDF-a s regionalnim BDP-om u data/raw/dzs-bdp-regije/")

    v, god = citaci.hnb_inflacija()
    t.loc["HR", "inflacija"] = v
    godine["inflacija"] = god
    v, god = citaci.hnb_saldo()
    t.loc["HR", "saldo_proracuna"] = v * 1e6
    godine["saldo_proracuna"] = god
    v, god = citaci.hnb_dug()
    t.loc["HR", "javni_dug"] = v * 1e6
    godine["javni_dug"] = god
    v, god = citaci.aktivne_pravne_osobe()
    t.loc["HR", "pravne_osobe_aktivne"] = v
    godine["pravne_osobe_aktivne"] = god
    print("  država: inflacija, saldo, dug, pravne osobe (HNB, DZS)")
    return t


# --------------------------------------------------------------------------- gradovi i općine


def uskladi_po_zupanijama(izvor: pd.DataFrame, cilj: pd.DataFrame) -> pd.Series:
    """Ključevi naziva iz izvora prevedeni na ključeve šifrarnika, županiju po županiju."""
    novi = izvor["kljuc"].copy()
    for z, grupa in izvor.groupby("zupanija"):
        mapa = uskladi(list(grupa["kljuc"]), list(cilj.loc[cilj.zupanija == z, "kljuc"]))
        # bez fillna: kad se u županiji ništa ne spoji, map() daje float NaN (Pandas4Warning)
        novi.loc[grupa.index] = grupa["kljuc"].map(lambda k, m=mapa: m.get(k, k))
    return novi


def eu_jls_po_mjestu(eu: pd.DataFrame, poligoni: gpd.GeoDataFrame) -> pd.DataFrame:
    """Grad ili općina svakog EU projekta prema stupcima mjesto i zupanija iz izvora.

    Izvor daje koordinate po mjestu, a ne po projektu: neke pokazuju na susjedno mjesto ili
    mjesto istog imena (npr. Nedelišće → Čakovec), a neke su u Sloveniji. Zato se grad ili
    općina određuje po nazivu, kao kod EU 2021.–2027. (eu_2127_po_jls), a točka koja ne leži
    u tom gradu ili općini premješta se na representative_point() njegova poligona. Ako se
    naziv ne može spojiti, ostaje grad ili općina u kojoj leži točka.

    eu: stupci mjesto, zupanija, lon, lat. poligoni: sifra, naziv, zupanija, geometry.
    Vraća kopiju eu sa stupcima jls, lon, lat (premještene točke) i premjestena.
    """
    eu = eu.copy()
    jls = poligoni[["sifra", "zupanija"]].assign(kljuc=poligoni["naziv"].map(kljuc))
    sifre = jls.set_index(["zupanija", "kljuc"])["sifra"]
    if not sifre.index.is_unique:
        raise SystemExit("EU projekti: dva grada ili općine istog naziva u istoj županiji")
    eu["kljuc"] = eu["mjesto"].fillna("").str.replace(r"\s*\(.*\)", "", regex=True).map(kljuc)
    eu["kljuc"] = uskladi_po_zupanijama(eu, jls)
    parovi = zip(eu["zupanija"], eu["kljuc"], strict=True)
    eu["jls"] = [sifre.get(par) for par in parovi]

    tocke = gpd.GeoDataFrame(eu, geometry=gpd.points_from_xy(eu.lon, eu.lat), crs=4326)
    sp = gpd.sjoin(
        tocke,
        poligoni[["sifra", "geometry"]].rename(columns={"sifra": "jls_tocke"}),
        how="left",
        predicate="within",
    )
    eu["jls_tocke"] = sp[~sp.index.duplicated()]["jls_tocke"]

    bez_naziva = eu["jls"].isna()
    if bez_naziva.any():
        print(
            f"  UPOZORENJE: {bez_naziva.sum()} EU projekata bez prepoznatog grada ili općine iz "
            "izvora, ostaju u gradu ili općini točke: "
            + ", ".join(sorted(set(eu.loc[bez_naziva, "mjesto"].fillna("?")))[:8])
        )
        eu.loc[bez_naziva, "jls"] = eu.loc[bez_naziva, "jls_tocke"]

    eu["premjestena"] = eu["jls"].notna() & (eu["jls"] != eu["jls_tocke"])
    sredista = poligoni.set_index("sifra").geometry.representative_point()
    prem = eu["premjestena"]
    eu.loc[prem, "lon"] = eu.loc[prem, "jls"].map(sredista.x)
    eu.loc[prem, "lat"] = eu.loc[prem, "jls"].map(sredista.y)
    return eu.drop(columns=["kljuc", "jls_tocke"])


def eu_po_jls(poligoni: gpd.GeoDataFrame | None) -> pd.DataFrame | None:
    """EU projekti 2014.–2020. raspoređeni po gradovima i općinama (eu_jls_po_mjestu)."""
    if poligoni is None:
        return None
    eu, _ = citaci.eu_opkk()
    return eu_jls_po_mjestu(eu.dropna(subset=["lon", "lat"]), poligoni)


def gradovi_i_opcine(
    areas: pd.DataFrame, godine: dict, eu_jls: pd.DataFrame | None = None
) -> pd.DataFrame:
    jls = areas[areas.vrsta != "zupanija"].set_index(["zupanija", "kljuc"])

    pop = citaci.popis_kontingenti()
    pj = pop[pop.razina == "jls"].set_index(["zupanija", "kljuc"])
    zg = pop[(pop.razina == "zupanija") & (pop.zupanija == "21")].assign(kljuc="ZAGREB")
    pj = pd.concat([pj, zg.set_index(["zupanija", "kljuc"])])
    jls["stanovnistvo"] = jls["stanovnistvo_2021"]
    jls["prosjecna_starost"] = pj["prosjecna_starost"]

    dj, _, _ = citaci.dohodak_jls()
    dj["kljuc"] = uskladi_po_zupanijama(dj, jls.reset_index())
    dj = dj.set_index(["zupanija", "kljuc"])
    nespojeno = dj.index.difference(jls.index)
    if len(nespojeno):
        print(f"  UPOZORENJE: {len(nespojeno)} JLS iz Porezne uprave nije spojeno:")
        for z, k in nespojeno:
            print(f"    {z} {k}")
    jls["neto_dohodak"] = dj["neto"]
    jls["porez_na_dohodak"] = dj["porez"]
    jls = jls.reset_index()
    stope, god = citaci.porezne_stope_jls()
    jls = jls.merge(stope, on="sifra", how="left")
    for p in (
        "stopa_poreza_dohodak_niza",
        "stopa_poreza_dohodak_visa",
        "porez_na_potrosnju",
        "porez_na_nekretnine",
    ):
        godine[p] = god
    godine["promjena_stope_niza"] = f"{int(god) - 1}.→{god}."
    opis = "stanovništvo, dob, dohodak, porez, porezne stope"
    pk, _ = citaci.prirodno_kretanje()
    pk = pk[pk.razina == "jls"].copy()
    pk["kljuc"] = uskladi_po_zupanijama(pk, jls)
    jls = jls.merge(
        pk[["zupanija", "kljuc", "prirodni_prirast"]], on=["zupanija", "kljuc"], how="left"
    )
    bez = jls["prirodni_prirast"].isna().sum()
    opis += ", prirodni prirast" + (f" ({bez} bez podatka)" if bez else "")
    eu2 = eu_2127_po_jls(jls)
    jls["eu_2127_ugovoreno"] = jls["sifra"].map(eu2["sum"]).fillna(0)
    jls["eu_2127_projekti"] = jls["sifra"].map(eu2["count"]).fillna(0)
    opis += ", EU 2021.–2027."
    if eu_jls is not None:
        po = eu_jls.groupby("jls")["esif_eur"].agg(["sum", "count"])
        jls["eu_ugovoreno"] = jls["sifra"].map(po["sum"]).fillna(0)
        jls["eu_projekti"] = jls["sifra"].map(po["count"]).fillna(0)
        premjesteno = int(eu_jls["premjestena"].sum())
        bez = int(eu_jls["jls"].isna().sum())
        opis += (
            f", EU projekti po gradu ili općini iz izvora ({premjesteno} točaka premješteno "
            f"u svoj grad ili općinu, {bez} bez grada ili općine)"
        )
    print(f"  {len(jls)} gradova i općina: {opis}")
    return jls


def eu_2127_po_jls(jls: pd.DataFrame) -> pd.DataFrame:
    """EU 2021.–2027. po sjedištu korisnika, samo za projekte provedene u županiji sjedišta."""
    eu, _ = citaci.eu_2021_2027()
    lokalni = eu[eu.apply(lambda r: r["lokacija"] == {r["zupanija_sjedista"]: 1.0}, axis=1)].copy()
    lokalni["zupanija"] = lokalni["zupanija_sjedista"]
    lokalni["kljuc"] = lokalni["mjesto"].str.replace(r"\s*\(.*\)", "", regex=True).map(kljuc)
    lokalni["kljuc"] = uskladi_po_zupanijama(lokalni, jls)
    sifre = jls.set_index(["zupanija", "kljuc"])["sifra"]
    parovi = zip(lokalni["zupanija"], lokalni["kljuc"], strict=True)
    lokalni["sifra"] = [sifre.get(par) for par in parovi]
    nespojeno = lokalni[lokalni["sifra"].isna()]
    if len(nespojeno):
        print(
            f"  EU 2021.–2027.: {len(nespojeno)} projekata bez prepoznatog grada/općine "
            f"({nespojeno.eu_eur.sum() / 1e6:,.1f} mil. EUR): "
            + ", ".join(sorted(set(nespojeno["mjesto"]))[:8])
        )
    return lokalni.groupby("sifra")["eu_eur"].agg(["sum", "count"])


def ponderirane_stope(t: pd.DataFrame, jls: pd.DataFrame) -> None:
    """Stope poreza za županije i državu: prosjek JLS ponderiran stanovništvom."""
    for p in ("stopa_poreza_dohodak_niza", "stopa_poreza_dohodak_visa"):
        tez = jls["stanovnistvo"] * jls[p]
        po_z = tez.groupby(jls["zupanija"]).sum() / jls.groupby("zupanija")["stanovnistvo"].sum()
        t[p] = po_z.round(2)
        t.loc["HR", p] = round(tez.sum() / jls["stanovnistvo"].sum(), 2)


# --------------------------------------------------------------------------- točke


def eu_tocke(eu_jls: pd.DataFrame | None = None) -> dict:
    eu, presjek = citaci.eu_opkk()
    x0, y0, x1, y1 = BBOX
    u_hr = eu["lon"].between(x0, x1) & eu["lat"].between(y0, y1)
    if eu_jls is not None:
        # grad ili općina iz izvora; točka premještena u njega ako je bila izvan (eu_po_jls)
        eu["jls"] = eu_jls["jls"].reindex(eu.index)
        eu.loc[eu_jls.index, ["lon", "lat"]] = eu_jls[["lon", "lat"]]
    else:
        eu["jls"] = None
    print(f"  {u_hr.sum()} od {len(eu)} EU projekata ima ispravne koordinate")
    znacajke = []
    for _, r in eu[u_hr].iterrows():
        znacajke.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [round(r.lon, 5), round(r.lat, 5)]},
                "properties": {
                    "sifra": r.sifra_projekta,
                    "naziv": r.naziv[:160],
                    "korisnik": r.korisnik,
                    "esif_eur": round(r.esif_eur or 0),
                    "ukupno_eur": round(r.ukupno_eur or 0),
                    "zupanija": r.zupanija,
                    "jls": r.jls if isinstance(r.jls, str) else None,
                    "mjesto": r.mjesto,
                    "fond": r.fond,
                    "pocetak": r.pocetak,
                    "kraj": r.kraj,
                    "kategorija": r.kategorija[:3],
                },
            }
        )
    return {"type": "FeatureCollection", "presjek": presjek, "features": znacajke}


EU_NAJVECIH = 5  # najvećih projekata po gradu ili općini u eu-projekti-jls.json


def eu_zbroj_po_jls(tocke: dict) -> dict:
    """EU projekti 2014.–2020. zbrojeni po gradu ili općini (eu-projekti-jls.json).

    Web nikad ne treba pojedinačne projekte, samo krug po gradu ili općini (položaj, broj,
    iznos) i pet najvećih projekata, pa umjesto cijelog tocke/eu-projekti.geojson (~3,8 MB)
    preuzima ovaj zbroj. Pravila su ista kao u pregledniku do sada: točke bez jls se
    preskaču, mjesto je s prve točke, položaj je najčešća koordinata (kod izjednačenja prva
    po redu), a najveći projekti su složeni stabilno po esif_eur.
    """
    po_jls: dict[str, list[dict]] = {}
    for f in tocke["features"]:
        if f["properties"]["jls"]:
            po_jls.setdefault(f["properties"]["jls"], []).append(f)
    podrucja = {}
    for sifra, fs in po_jls.items():
        polozaj = Counter(tuple(f["geometry"]["coordinates"]) for f in fs).most_common(1)[0][0]
        najveci = sorted(fs, key=lambda f: -f["properties"]["esif_eur"])[:EU_NAJVECIH]
        podrucja[sifra] = {
            "sifra": sifra,
            "mjesto": fs[0]["properties"]["mjesto"],
            "polozaj": list(polozaj),
            "broj": len(fs),
            "esif_eur": sum(f["properties"]["esif_eur"] for f in fs),
            "najveci": [
                {k: f["properties"][k] for k in ("naziv", "korisnik", "esif_eur")} for f in najveci
            ],
        }
    return {"presjek": tocke["presjek"], "podrucja": podrucja}


# --------------------------------------------------------------------------- meta


def meta_izvori(potrebni: set[str], dgu: bool) -> dict:
    with (KORIJEN / "data" / "sources.csv").open(encoding="utf-8-sig", newline="") as f:
        izvori = {r["id"]: r for r in csv.DictReader(f)}

    def opis(sid: str) -> dict:
        r = izvori[sid]
        return {
            "naziv": r["naziv"],
            "izdavatelj": r["izdavatelj"],
            "poveznica": r["poveznica"],
            "licenca": r.get("licenca") or None,
            "preuzeto": r.get("datum_preuzimanja") or None,
            # dopunski izvor = nije na data.gov.hr (službene stranice tijela javne vlasti)
            "dopunski": not r.get("slug"),
        }

    out = {}
    for sid in sorted(potrebni):
        if sid in ZBIRNI_IZVORI:
            zb = ZBIRNI_IZVORI[sid]
            dijelovi = [opis(d) for d in zb["dijelovi"] if d in izvori]
            out[sid] = {
                "naziv": zb["naziv"],
                "izdavatelj": zb["izdavatelj"],
                "poveznica": dijelovi[0]["poveznica"],
                "licenca": dijelovi[0]["licenca"],
                "dopunski": all(d["dopunski"] for d in dijelovi),
                "dijelovi": dijelovi,
            }
        else:
            out[sid] = opis(sid)
    granice_id = "granice-upravne-jedinice" if dgu else "natural-earth-admin1"
    out[granice_id] = opis(granice_id)
    return out


def najnovije_preuzeto(izvori: dict) -> str | None:
    """Najnoviji datum preuzimanja među izvorima u meta.json (i dijelovima zbirnih izvora)."""
    datumi = [i.get("preuzeto") for i in izvori.values()]
    datumi += [d.get("preuzeto") for i in izvori.values() for d in i.get("dijelovi", [])]
    return max((d for d in datumi if d), default=None)


# --------------------------------------------------------------------------- provjere


def provjere(t: pd.DataFrame, jls: pd.DataFrame) -> None:
    korak("Provjere")
    greske = []
    z = t.loc[list(ZUPANIJE)]
    if len(z) != 21 or z["stanovnistvo"].isna().any():
        greske.append("nema stanovništva za svih 21 županiju")
    if len(jls) != 556:
        greske.append(f"JLS: {len(jls)} (očekivano 556)")
    print(f"  {'pokazatelj':26} {'zbroj županija':>18} {'država':>18}  razlika")
    for p in (
        "stanovnistvo",
        "stanovnistvo_procjena",
        "zaposleni",
        "kupoprodaje_nekretnina",
        "neto_dohodak",
        "porez_na_dohodak",
        "bruto_dodana_vrijednost",
        "prirodni_prirast",
        "eu_ugovoreno",
        "eu_2127_ugovoreno",
        "hbor_krediti",
        "lokalni_prihodi",
        "lokalni_rashodi",
    ):
        if p not in t:
            continue
        zbroj, hr = z[p].sum(), t.loc["HR", p]
        razlika = (zbroj - hr) / hr * 100 if hr else 0
        oznaka = "ok" if abs(razlika) < 0.5 else "≠"
        print(f"  {p:26} {zbroj:>18,.0f} {hr:>18,.0f}  {razlika:+.2f} % {oznaka}")
        if p == "stanovnistvo" and abs(razlika) > 0:
            greske.append("zbroj stanovnika županija ≠ država")
    for p in ("neto_dohodak", "porez_na_dohodak"):
        zz = jls.groupby("zupanija")[p].sum()
        r = ((zz - z[p]) / z[p] * 100).abs().max()
        print(f"  {p}: najveća razlika zbroj JLS ↔ županija {r:.2f} %")
    for p in ("stopa_poreza_dohodak_niza", "stopa_poreza_dohodak_visa"):
        if jls[p].isna().any() or not jls[p].between(10, 40).all():
            greske.append(f"{p}: nedostaje ili je izvan raspona 10–40 %")
    if "eu_2127_ugovoreno" in t:
        eu2, _ = citaci.eu_2021_2027()
        drzavno = eu2.loc[eu2["lokacija"].map(len) == 0, "eu_eur"].sum()
        r = abs(z["eu_2127_ugovoreno"].sum() + drzavno - t.loc["HR", "eu_2127_ugovoreno"])
        if r > 1:
            greske.append(f"EU 2021.–2027.: županije + državni projekti ≠ država ({r:,.0f} EUR)")
        else:
            print(
                f"  eu_2127_ugovoreno: županije + državni projekti ({drzavno / 1e6:,.0f} mil. EUR)"
                " = država ✔"
            )
        zz = jls.groupby("zupanija")["eu_2127_ugovoreno"].sum()
        if (zz > z["eu_2127_ugovoreno"] + 1).any():
            greske.append("EU 2021.–2027.: zbroj JLS veći od županije")
    if jls["neto_dohodak"].isna().any():
        print(f"  JLS bez podatka o dohotku: {jls['neto_dohodak'].isna().sum()}")
    if greske:
        raise SystemExit("PROVJERE NISU PROŠLE:\n  " + "\n  ".join(greske))
    print("  Sve ključne provjere su prošle.")


# --------------------------------------------------------------------------- glavno


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    godine: dict[str, str] = {}

    korak("1. Šifrarnik")
    areas = sifrarnik.main()

    korak("1. Granice")
    dgu = granice.dgu_zip() is not None
    poligoni = None
    if dgu:
        granice.izvezi_dgu(areas)
        poligoni = pd.concat(
            [gpd.read_file(p) for p in sorted((IZLAZ / "jls").glob("*.geojson"))],
            ignore_index=True,
        )
    else:
        print("  Nema DGU granica – koristim postojeći (probni) zupanije.geojson")
        if not (IZLAZ / "zupanije.geojson").exists():
            granice.main()
    eu_jls = eu_po_jls(poligoni)

    korak("2. Čitanje izvora: država i županije")
    t = zupanije_i_drzava(godine)
    korak("2. Čitanje izvora: gradovi i općine")
    jls = gradovi_i_opcine(areas, godine, eu_jls)
    ponderirane_stope(t, jls)

    korak("2. Proračuni gradova, općina i županija")
    pr = proracuni.ucitaj(jls)
    for p in PRORACUN_POKAZATELJI:
        jls[p] = jls["sifra"].map(pr["jls"][p])
        t[p] = pr["zupanije"][p]
        t.loc["HR", p] = pr["drzava"][p]
        godine[p] = pr["godina"]
    od, do = pr["ulaganja_godine"]
    godine["lokalna_ulaganja"] = f"{od}.–{do}."
    print(
        f"  {pr['broj_jls']} gradova i općina, 21 županija ({pr['godina']}; ulaganja: "
        f"prosjek {od}.–{do}.)"
    )
    upozorenja = proracuni.provjeri(pr)
    krivi = [u for u in upozorenja if u.split()[1] in ("6", "7", "3", "4")]
    if krivi:
        raise SystemExit("Proračuni: zbroj ≠ zbirni list Ministarstva:\n  " + "\n  ".join(krivi))
    print("  ✔ zbrojevi prihoda i rashoda = zbirni listovi Ministarstva (županije i država)")
    if upozorenja:
        print(f"  Greške u zbirnim listovima izvora ({len(upozorenja)}; koristimo zbroj jedinica):")
        for u in upozorenja[:3]:
            print(f"    {u}")

    provjere(t, jls)

    korak("2. Javna nabava (registar ugovora EOJN RH)")
    nab = nabava.izracunaj(jls)
    nabava.provjeri(nab, len(jls))
    for p in NABAVA_POKAZATELJI:
        jls[p] = jls["sifra"].map({s: v[p] for s, v in nab["pokazatelji"].items()})
        for z in SVE:
            t.loc[z, p] = nab["pokazatelji"][z][p]
        godine[p] = nab["razdoblje"]
    print(
        f"  {nab['broj_ugovora']} ugovora, {nab['broj_narucitelja']} naručitelja "
        f"(gradovi, općine, županije), {nab['razdoblje']}"
    )

    korak(f"2. Planirani EU pozivi za {postavke.EU_POZIVI_GODINA}.")
    pozivi = eu_pozivi.izracunaj(jls)
    eu_pozivi.provjeri(pozivi)
    print(
        f"  {len(pozivi['pozivi'])} od {pozivi['ukupno_poziva']} poziva otvoreno je gradovima, "
        "općinama ili županijama"
    )

    korak("2. Vremenski nizovi za grafove")
    nz = nizovi.izracunaj(jls, pr, nab)
    nizovi.provjeri(nz, len(jls))
    for s in nz["serije"].values():
        print(f"  {s['naziv']}: {s['godine'][0]}.–{s['godine'][-1]}. ({', '.join(s['razine'])})")

    korak("2. Tipologija gradova i općina (k-means)")
    tip = tipologija.izracunaj(jls)
    tipologija.provjeri(tip, len(jls))
    for t_id, d in tip["meta"]["tipovi"].items():
        print(f"  {d['broj']:>3}  {d['naziv']} ({t_id})")
    print(f"  silhouette {tip['meta']['silhouette']}")

    OBRADA.mkdir(parents=True, exist_ok=True)
    t.round(2).to_csv(OBRADA / "zupanije.csv", encoding="utf-8-sig")
    jls.drop(columns=["stanovnistvo_2021"]).round(2).to_csv(
        OBRADA / "jls.csv", index=False, encoding="utf-8-sig"
    )

    korak("3. Izvoz u web/public/data/")

    def vrijednosti(red: pd.Series, razina: str) -> dict:
        return {p: red.get(p) for p, d in POKAZATELJI.items() if razina in d["razine"]}

    drzava = zapis_podrucja(
        "HR", "Republika Hrvatska", "drzava", None, vrijednosti(t.loc["HR"], "drzava")
    )
    spremi_json("drzava.json", drzava)

    podrucja = {}
    for sif, (naziv, _) in ZUPANIJE.items():
        podrucja[sif] = zapis_podrucja(
            sif, naziv, "zupanija", "HR", vrijednosti(t.loc[sif], "zupanija")
        )
    dodaj_rang(podrucja)
    dodaj_slicne(podrucja)
    spremi_json("zupanije.json", {"podrucja": podrucja})

    pj = {}
    for _, r in jls.sort_values("sifra").iterrows():
        pj[r.sifra] = zapis_podrucja(r.sifra, r.naziv, r.vrsta, r.zupanija, vrijednosti(r, "jls"))
        pj[r.sifra]["tip"] = tip["tip"].get(r.sifra)
        pj[r.sifra]["slicni_profil"] = tip["slicni"].get(r.sifra, [])
    dodaj_rang(pj)
    dodaj_slicne(pj)
    spremi_json("jls.json", {"podrucja": pj}, uvlaka=None)

    # „Što je neobično ovdje”: odstupanja od gradova i općina istog tipa
    uv = uvidi.izracunaj(pj)
    uvidi.provjeri(uv, len(pj))
    imaju = sum(1 for u in uv["podrucja"].values() if u)
    print(f"  Uvidi „Što je neobično ovdje”: {imaju} od {len(pj)} gradova i općina")
    spremi_json("uvidi.json", uv, uvlaka=None)

    tocke = eu_tocke(eu_jls)
    spremi_json("tocke/eu-projekti.geojson", tocke, uvlaka=None)  # otvoreni podatak
    spremi_json("eu-projekti-jls.json", eu_zbroj_po_jls(tocke), uvlaka=None)  # za web
    pr_json = proracuni.json_nizovi(pr)
    nab_json = nabava.json_veze(nab)
    spremi_json("proracuni.json", pr_json, uvlaka=None)
    spremi_json("nabava.json", nab_json, uvlaka=None)
    spremi_json("eu-pozivi.json", pozivi)
    spremi_json("nizovi.json", nz, uvlaka=None)

    pokazatelji = {p: {**d, "godina": godine.get(p)} for p, d in POKAZATELJI.items()}
    izvori = meta_izvori({d["izvor"] for d in POKAZATELJI.values()} | {"eu-pozivi"}, dgu)
    meta = {
        "verzija_formata": 1,
        # Datum najnovijeg preuzimanja izvora, a ne sat pokretanja: build bez novih podataka
        # ne mijenja nijednu datoteku.
        "generirano": najnovije_preuzeto(izvori),
        "probni_podaci": False,
        "probne_granice": not dgu,
        "napomene": (
            [
                "Granice su pojednostavljene za prikaz (županije ~400 m, općine ~80 m).",
                "EU projekti raspoređeni su po gradu ili općini i po županiji navedenima u izvoru.",
            ]
            if dgu
            else [
                "Granice županija su probne (Natural Earth) dok ne obradimo DGU granice.",
                "Šifre gradova i općina su privremene (vidi data/areas.csv).",
            ]
        ),
        "teme": TEME,
        "pokazatelji": pokazatelji,
        "izvori": izvori,
        "tipologija": tip["meta"],
    }
    spremi_json("meta.json", meta)

    # Engleski tekstovi za sučelje (prekidač HR/EN); build staje ako nekom tekstu fali prijevod.
    en = prijevodi.izracunaj(meta, nz, pr_json, pozivi, nab_json)
    prijevodi.provjeri(en, meta)
    spremi_json("en.json", en)

    korak("4. Gradovi: Zagreb (četvrti) i Rijeka")
    gradovi.main()

    nedostaje = [p for p in POKAZATELJI if p not in godine]
    if nedostaje:
        print(f"\nPokazatelji bez podataka: {', '.join(nedostaje)}")
    print("\nGotovo.")


if __name__ == "__main__":
    main()
