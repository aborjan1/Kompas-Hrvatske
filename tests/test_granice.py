"""granice.py: čitanje DGU GML-a (mali ZIP u tmp_path), provjere, pojednostavljenje,
izvoz i probne Natural Earth granice (mali GeoJSON umjesto preuzimanja)."""

import json
import zipfile

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Polygon, box

from pipeline import granice
from pipeline.zupanije import ZUPANIJE

NS = (
    'xmlns:au="http://inspire.ec.europa.eu/schemas/au/4.0" '
    'xmlns:gn="http://inspire.ec.europa.eu/schemas/gn/4.0" '
    'xmlns:gml="http://www.opengis.net/gml/3.2" '
    'xmlns:xlink="http://www.w3.org/1999/xlink"'
)


def _pos(x0, y0, x1, y1):
    """posList u redoslijedu sjever, istok (N E), kako ga piše DGU."""
    tocke = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    return " ".join(f"{y} {x}" for x, y in tocke)


def _jedinica(gid, razina, sifra, naziv, kvadrat, gore=None, rupa=None):
    unutarnji = (
        f"<gml:interior><gml:LinearRing><gml:posList>{_pos(*rupa)}</gml:posList>"
        "</gml:LinearRing></gml:interior>"
        if rupa
        else ""
    )
    gore_el = f'<au:upperLevelUnit xlink:href="#{gore}"/>' if gore else ""
    return f"""
  <au:AdministrativeUnit gml:id="{gid}">
    <au:nationalLevel xlink:href="http://inspire.ec.europa.eu/codelist/AdministrativeHierarchyLevel/{razina}"/>
    <au:nationalCode> {sifra} </au:nationalCode>
    <au:name><gn:GeographicalName><gn:spelling><gn:SpellingOfName>
      <gn:text>{naziv}</gn:text>
    </gn:SpellingOfName></gn:spelling></gn:GeographicalName></au:name>
    {gore_el}
    <au:geometry><gml:MultiSurface><gml:surfaceMember><gml:Polygon>
      <gml:exterior><gml:LinearRing><gml:posList>{_pos(*kvadrat)}</gml:posList></gml:LinearRing></gml:exterior>
      {unutarnji}
    </gml:Polygon></gml:surfaceMember></gml:MultiSurface></au:geometry>
  </au:AdministrativeUnit>"""


@pytest.fixture
def dgu(tmp_path, monkeypatch):
    jedinice = [
        _jedinica("HR", "1stOrder", "HR", "Hrvatska", (0, 0, 40, 40)),
        _jedinica("Z5", "2ndOrder", "05", "Varaždinska", (0, 0, 20, 10), "HR", (1, 1, 2, 2)),
        _jedinica("J1", "3rdOrder", "04634", "Varaždin", (0, 0, 10, 10), "Z5"),
        _jedinica("J2", "3rdOrder", "04650", "Sračinec", (10, 0, 20, 10), "Z5"),
    ]
    gml = f'<?xml version="1.0" encoding="UTF-8"?>\n<root {NS}>{"".join(jedinice)}\n</root>'
    mapa = tmp_path / "granice-upravne-jedinice"
    mapa.mkdir()
    with zipfile.ZipFile(mapa / "AU.zip", "w") as z:
        z.writestr("INSPIRE_AU.gml", gml)
    monkeypatch.setattr(granice, "DGU_ZIP", mapa)
    return mapa


def test_ucitaj_au(dgu):
    g = granice.ucitaj_au()
    assert list(g.razina) == ["zupanija", "jls", "jls"]
    assert list(g.sifra) == ["05", "04634", "04650"]
    assert list(g.zupanija) == ["05", "05", "05"]
    assert g.crs.to_epsg() == 3035
    # osi okrenute: x = istok (do 20), y = sjever (do 10); rupa u županiji
    assert g.geometry.iloc[0].bounds == (0.0, 0.0, 20.0, 10.0)
    assert g.geometry.iloc[0].area == 200 - 1
    bez = granice.ucitaj_au(razine=("3rdOrder",), geometrija=False)
    assert len(bez) == 2 and bez.geometry.isna().all() and bez.zupanija.isna().all()


def test_bez_zipa(tmp_path, monkeypatch):
    monkeypatch.setattr(granice, "DGU_ZIP", tmp_path / "nema")
    assert granice.dgu_zip() is None
    with pytest.raises(FileNotFoundError):
        granice.ucitaj_au()


def _sve_jedinice(n_jls=556):
    """21 županija u redu i n_jls gradova i općina (mali kvadrati) u EPSG:3035."""
    redovi = []
    for i, z in enumerate(ZUPANIJE):
        x = 4_800_000 + i * 10_000
        geom = box(x, 2_400_000, x + 10_000, 2_410_000)
        redovi.append(
            {"razina": "zupanija", "sifra": z, "naziv": z, "zupanija": z, "geometry": geom}
        )
    for k in range(n_jls):
        z = list(ZUPANIJE)[k % 21]
        x = 4_800_000 + (k % 21) * 10_000 + (k // 21) * 300
        geom = box(x, 2_400_000, x + 300, 2_400_300)
        redovi.append(
            {
                "razina": "jls",
                "sifra": f"{k:05d}",
                "naziv": f"Općina {k}",
                "zupanija": z,
                "geometry": geom,
            }
        )
    return gpd.GeoDataFrame(redovi, crs=3035)


def test_provjeri_au():
    granice.provjeri_au(_sve_jedinice())
    with pytest.raises(SystemExit, match="JLS: 555"):
        granice.provjeri_au(_sve_jedinice(555))
    g = _sve_jedinice()
    g.loc[g.razina == "jls", "zupanija"] = None
    g = g[g.sifra != "21"]
    with pytest.raises(SystemExit, match="šifre županija") as e:
        granice.provjeri_au(g)
    assert "bez županije" in str(e.value)


def test_pojednostavi_cuva_zajednicku_granicu():
    g = gpd.GeoDataFrame(
        {"sifra": ["a", "b"]},
        geometry=[
            box(4_800_000, 2_400_000, 4_801_000, 2_401_000),
            box(4_801_000, 2_400_000, 4_802_000, 2_401_000),
        ],  # fmt: skip
        crs=3035,
    )
    p = granice._pojednostavi(g, 80)
    assert p.crs.to_epsg() == 4326
    assert p.geometry.iloc[0].intersection(p.geometry.iloc[1]).length > 0
    assert not p.geometry.iloc[0].overlaps(p.geometry.iloc[1])


def test_pojednostavi_kad_pokrivenost_nije_valjana(monkeypatch, capsys):
    def ne_radi(*a, **k):
        raise ValueError("nevaljana pokrivenost")

    monkeypatch.setattr(granice.shapely, "coverage_simplify", ne_radi)
    g = gpd.GeoDataFrame(geometry=[box(4_800_000, 2_400_000, 4_801_000, 2_401_000)], crs=3035)
    assert granice._pojednostavi(g, 80).crs.to_epsg() == 4326
    assert "pojednostavljujem zasebno" in capsys.readouterr().out


def test_izvezi_dgu(tmp_path, monkeypatch):
    monkeypatch.setattr(granice, "ucitaj_au", lambda: _sve_jedinice())
    monkeypatch.setattr(granice, "IZLAZ", tmp_path / "web" / "public" / "data")
    monkeypatch.setattr(granice, "KORIJEN", tmp_path)
    areas = pd.DataFrame(
        {"sifra": ["00000", "05"], "vrsta": ["grad", "zupanija"], "naziv": ["Grad Nula", "x"]}
    )
    assert granice.izvezi_dgu(areas) == {"zupanija": 21, "jls": 556}
    izlaz = tmp_path / "web" / "public" / "data"
    z = json.loads((izlaz / "zupanije.geojson").read_text("utf-8"))
    assert len(z["features"]) == 21
    assert z["features"][4]["properties"]["naziv"] == ZUPANIJE["05"][0]
    j01 = json.loads((izlaz / "jls" / "01.geojson").read_text("utf-8"))
    prvi = j01["features"][0]["properties"]
    assert (prvi["sifra"], prvi["naziv"], prvi["vrsta"]) == ("00000", "Grad Nula", "grad")
    assert len(list((izlaz / "jls").glob("*.geojson"))) == 21


def test_zupanije_natural_earth(tmp_path, monkeypatch):
    def znacajka(drzava, iso, fips, x):
        return {
            "type": "Feature",
            "properties": {"adm0_a3": drzava, "iso_3166_2": iso, "fips": fips},
            "geometry": Polygon([(x, 45), (x + 1, 45), (x + 1, 46), (x, 46)]).__geo_interface__,
        }

    cache = tmp_path / "ne.geojson"
    cache.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    znacajka("HRV", "HR-05", "HR05", 16),
                    znacajka("HRV", "HR-12", "HR11", 17),  # greška u Natural Earthu
                    znacajka("SVN", "SI-01", "SI01", 14),
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(granice, "NE_CACHE", cache)
    hr = granice.zupanije_natural_earth()
    assert list(hr.sifra) == ["05", "11"]
    assert list(hr.naziv) == [ZUPANIJE["05"][0], ZUPANIJE["11"][0]]
    assert hr.crs.to_epsg() == 4326
