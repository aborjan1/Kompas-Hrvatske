"""Funkcije iz build.py na malim tablicama, s podmetnutim čitačima (bez data/raw)."""

import csv
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from pipeline import build, citaci
from pipeline.zupanije import ZUPANIJE

PODACI = Path(__file__).resolve().parent.parent / "web" / "public" / "data"


def test_korak_ispisuje_naslov(capsys):
    build.korak("1. Šifrarnik")
    assert capsys.readouterr().out == "\n== 1. Šifrarnik\n"


def test_uskladi_po_zupanijama_samo_unutar_zupanije():
    izvor = pd.DataFrame({"zupanija": ["18", "18", "05"], "kljuc": ["KAŠTELIR", "PULA", "PULA"]})
    cilj = pd.DataFrame(
        {"zupanija": ["18", "18"], "kljuc": ["KAŠTELIR LABINCI CASTELLIERE SANTA DOMENICA", "PULA"]}
    )
    assert list(build.uskladi_po_zupanijama(izvor, cilj)) == [
        "KAŠTELIR LABINCI CASTELLIERE SANTA DOMENICA",
        "PULA",
        "PULA",  # u 05 nema Pule, ključ ostaje
    ]


def test_ponderirane_stope():
    t = pd.DataFrame(index=pd.Index(["05", "HR"], name="zupanija"))
    jls = pd.DataFrame(
        {
            "zupanija": ["05", "05"],
            "stanovnistvo": [300, 100],
            "stopa_poreza_dohodak_niza": [20.0, 16.0],
            "stopa_poreza_dohodak_visa": [30.0, 26.0],
        }
    )
    build.ponderirane_stope(t, jls)
    assert t.loc["05", "stopa_poreza_dohodak_niza"] == 19.0
    assert t.loc["HR", "stopa_poreza_dohodak_visa"] == 29.0


# --------------------------------------------------------------------------- EU 2014.–2020.

POLIGONI = gpd.GeoDataFrame(
    {"sifra": ["00604", "02798"], "naziv": ["Čakovec", "Nedelišće"], "zupanija": ["20", "20"]},
    geometry=[box(16.40, 46.36, 16.46, 46.42), box(16.34, 46.36, 16.40, 46.42)],
    crs=4326,
)


def _eu_opkk():
    return pd.DataFrame(
        {
            "sifra_projekta": ["KK.1", "KK.2", "KK.3", "KK.4", "KK.5"],
            "fond": ["EFRR"] * 5,
            "korisnik": ["Grad Čakovec", "Općina Nedelišće", "Tvrtka", "Udruga", "Ministarstvo"],
            "oib": [""] * 5,
            "naziv": ["Vrtić", "Cesta", "Pogon " + "x" * 200, "Centar", "Država"],
            "pocetak": ["2018-01-01"] * 5,
            "kraj": ["2020-01-01"] * 5,
            "ukupno_eur": [200.0, 120.0, 90.0, 50.0, None],
            "esif_eur": [100.0, 60.0, 45.0, 25.0, None],
            # Nedelišće ima točku u Čakovcu (KK.2); KK.4 ima nepoznato mjesto
            "mjesto": ["Čakovec", "Nedelišće (Pušćine)", "Čakovec", "Nepoznato", "Zagreb"],
            "zupanija": ["20", "20", "20", "20", None],
            "lon": [16.43, 16.43, 16.44, 16.38, 99.0],
            "lat": [46.39, 46.39, 46.40, 46.39, 99.0],
            "kategorija": ["0601", "0602", "0603", "0604", "0605"],
        }
    )


def test_eu_jls_po_mjestu_premjesti_tocku_u_svoju_opcinu(capsys):
    eu = build.eu_jls_po_mjestu(_eu_opkk().iloc[:4], POLIGONI)
    assert list(eu.jls) == ["00604", "02798", "00604", "02798"]
    assert list(eu.premjestena) == [False, True, False, False]
    assert POLIGONI.geometry[1].contains(gpd.points_from_xy([eu.lon[1]], [eu.lat[1]])[0])
    assert "Nepoznato" in capsys.readouterr().out  # ostaje u općini točke


def test_eu_jls_po_mjestu_dvostruki_naziv():
    dvaput = pd.concat([POLIGONI, POLIGONI.iloc[[0]].assign(sifra="99999")], ignore_index=True)
    with pytest.raises(SystemExit, match="istog naziva"):
        build.eu_jls_po_mjestu(_eu_opkk().iloc[:1], dvaput)


def test_eu_po_jls_i_tocke(monkeypatch):
    monkeypatch.setattr(citaci, "eu_opkk", lambda: (_eu_opkk(), "31.05.2023"))
    assert build.eu_po_jls(None) is None
    eu_jls = build.eu_po_jls(POLIGONI)
    assert len(eu_jls) == 5  # i točka izvan Hrvatske ima koordinate
    tocke = build.eu_tocke(eu_jls)
    assert tocke["presjek"] == "31.05.2023"
    assert len(tocke["features"]) == 4  # KK.5 je izvan Hrvatske
    p = {f["properties"]["sifra"]: f for f in tocke["features"]}
    assert p["KK.2"]["properties"]["jls"] == "02798"
    assert len(p["KK.3"]["properties"]["naziv"]) == 160
    assert p["KK.1"]["properties"]["kategorija"] == "060"
    bez = build.eu_tocke()
    assert all(f["properties"]["jls"] is None for f in bez["features"])


def test_eu_zbroj_po_jls():
    def t(jls, xy, esif, naziv):
        return {
            "geometry": {"type": "Point", "coordinates": xy},
            "properties": {"jls": jls, "mjesto": "M", "naziv": naziv, "korisnik": "K",
                           "esif_eur": esif},
        }  # fmt: skip

    tocke = {
        "presjek": "31.05.2023",
        "features": [
            t("A", [1, 1], 10, "a1"),
            t("A", [2, 2], 30, "a2"),
            t("A", [2, 2], 20, "a3"),
            t(None, [3, 3], 99, "bez"),
            *[t("B", [5, 5], i, f"b{i}") for i in range(7)],
        ],
    }
    z = build.eu_zbroj_po_jls(tocke)
    a = z["podrucja"]["A"]
    assert (a["broj"], a["esif_eur"], a["polozaj"]) == (3, 60, [2, 2])
    assert [p["naziv"] for p in a["najveci"]] == ["a2", "a3", "a1"]
    assert len(z["podrucja"]["B"]["najveci"]) == 5 and set(z["podrucja"]) == {"A", "B"}


# --------------------------------------------------------------------------- EU 2021.–2027.


def test_eu_2127_po_jls(monkeypatch, capsys):
    eu = pd.DataFrame(
        {
            "lokacija": [{"20": 1.0}, {"20": 1.0}, {"20": 0.5, "05": 0.5}, {}, {"20": 1.0}],
            "zupanija_sjedista": ["20", "20", "20", "21", "20"],
            "mjesto": ["Čakovec", "Čakovec (Mihovljan)", "Čakovec", "Zagreb", "Nepoznato"],
            "eu_eur": [100.0, 50.0, 70.0, 900.0, 5.0],
        }
    )
    monkeypatch.setattr(citaci, "eu_2021_2027", lambda: (eu, "30.9.2026"))
    jls = pd.DataFrame({"zupanija": ["20"], "kljuc": ["ČAKOVEC"], "sifra": ["00604"]})
    r = build.eu_2127_po_jls(jls)
    assert r.loc["00604", "sum"] == 150 and r.loc["00604", "count"] == 2
    assert "1 projekata bez prepoznatog grada/općine" in capsys.readouterr().out


# --------------------------------------------------------------------------- meta


def test_meta_izvori_i_najnovije_preuzeto():
    izvori = build.meta_izvori({"dzs-popis2021", "hbor-esif", "eu-pozivi"}, dgu=True)
    assert set(izvori) == {"dzs-popis2021", "hbor-esif", "eu-pozivi", "granice-upravne-jedinice"}
    assert izvori["dzs-popis2021"]["dopunski"] is False  # s Portala
    assert izvori["granice-upravne-jedinice"]["poveznica"]
    hbor = izvori["hbor-esif"]
    # koliko je dijelova, odlučuju ZBIRNI_IZVORI i sources.csv, ne test
    with (build.KORIJEN / "data" / "sources.csv").open(encoding="utf-8-sig", newline="") as f:
        u_csv = {r["id"] for r in csv.DictReader(f)}
    ocekivani = [d for d in build.ZBIRNI_IZVORI["hbor-esif"]["dijelovi"] if d in u_csv]
    assert len(hbor["dijelovi"]) == len(ocekivani) > 0
    assert hbor["poveznica"] == hbor["dijelovi"][0]["poveznica"]
    assert "natural-earth-admin1" in build.meta_izvori(set(), dgu=False)

    assert (
        build.najnovije_preuzeto(
            {"a": {"preuzeto": "2026-10-01"}, "b": {"dijelovi": [{"preuzeto": "2026-11-03"}]}}
        )
        == "2026-11-03"
    )
    assert build.najnovije_preuzeto({"a": {"preuzeto": None}}) is None


# --------------------------------------------------------------------------- provjere


def _iz_podataka():
    """Tablica t (županije + HR) i jls iz gotovih datoteka u web/public/data."""
    zup = json.loads((PODACI / "zupanije.json").read_text("utf-8"))["podrucja"]
    hr = json.loads((PODACI / "drzava.json").read_text("utf-8"))["pokazatelji"]
    t = pd.DataFrame({z: p["pokazatelji"] for z, p in zup.items()}).T
    t.loc["HR"] = pd.Series(hr)
    t = t.apply(pd.to_numeric, errors="coerce")
    podrucja = json.loads((PODACI / "jls.json").read_text("utf-8"))["podrucja"]
    jls = pd.DataFrame(
        [{**p["pokazatelji"], "zupanija": p["nadredeno"]} for p in podrucja.values()]
    )
    return t, jls


@pytest.fixture
def stvarni(monkeypatch):
    t, jls = _iz_podataka()
    drzavno = t.loc["HR", "eu_2127_ugovoreno"] - t.loc[list(ZUPANIJE), "eu_2127_ugovoreno"].sum()
    eu2 = pd.DataFrame({"lokacija": [{}], "eu_eur": [drzavno]})
    monkeypatch.setattr(citaci, "eu_2021_2027", lambda: (eu2, "30.9.2026"))
    return t, jls


def test_provjere_prolaze_na_gotovim_podacima(stvarni, capsys):
    t, jls = stvarni
    build.provjere(t, jls)
    izlaz = capsys.readouterr().out
    assert "Sve ključne provjere su prošle." in izlaz and "prirodni_prirast" in izlaz


def test_provjere_padnu_na_pogreskama(stvarni):
    t, jls = stvarni
    t.loc["05", "stanovnistvo"] += 1
    t.loc["HR", "eu_2127_ugovoreno"] += 1000
    jls = jls.iloc[1:].copy()
    jls.loc[jls.index[0], "stopa_poreza_dohodak_niza"] = 50
    with pytest.raises(SystemExit) as e:
        build.provjere(t, jls)
    poruka = str(e.value)
    for dio in ("JLS: 555", "zbroj stanovnika", "stopa_poreza_dohodak_niza", "EU 2021.–2027."):
        assert dio in poruka
