"""download.py: preuzimanje s data.gov.hr i izravnih poveznica, s lažnom sesijom (bez mreže).
Sve se piše u tmp_path; sources.csv i data/raw u repozitoriju se ne diraju."""

import csv
import json
import sys

import pytest
import requests

from pipeline import download

PODACI = b"stupac;vrijednost\nA;1\n"
HTML = b"<!DOCTYPE html><html><body>Stranica ne postoji</body></html>"


class Odgovor:
    def __init__(self, status=200, sadrzaj=b"", json_=None):
        self.status_code = status
        self._sadrzaj = sadrzaj
        self._json = json_

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self._sadrzaj), 4):
            yield self._sadrzaj[i : i + 4]

    def json(self):
        return self._json


class LaznaSesija:
    """Odgovara po kraju adrese: {"package_show": Odgovor, "x.csv": Odgovor, …}."""

    def __init__(self, odgovori):
        self.odgovori = odgovori
        self.zahtjevi = []

    def get(self, url, params=None, **kwargs):
        self.zahtjevi.append((url, params))
        for kraj, odgovor in self.odgovori.items():
            if url.endswith(kraj):
                return odgovor
        raise requests.ConnectionError(f"nema odgovora za {url}")


@pytest.fixture
def mape(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    monkeypatch.setattr(download, "KORIJEN", tmp_path)
    monkeypatch.setattr(download, "RAW", raw)
    monkeypatch.setattr(download, "DNEVNIK", raw / "_dnevnik.csv")
    monkeypatch.setattr(download, "SOURCES", tmp_path / "sources.csv")
    return tmp_path


def dnevnik(mape):
    with (mape / "raw" / "_dnevnik.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_ime_datoteke_bez_kvacica_i_bez_sudara():
    zauzeta: set[str] = set()
    r = {"url": "https://x.hr/Proračun%20Šibenik%202025.xlsx", "name": "n"}
    assert download.ime_datoteke(r, "xlsx", zauzeta) == "Proracun_Sibenik_2025.xlsx"
    assert download.ime_datoteke(r, "xlsx", zauzeta) == "Proracun_Sibenik_2025_2.xlsx"
    assert download.ime_datoteke({"url": "", "id": "abc"}, "csv", zauzeta) == "abc.csv"


def test_format_resursa_iz_polja_ili_nastavka():
    assert download.format_resursa({"format": ".XLSX"}) == "xlsx"
    assert download.format_resursa({"format": "", "url": "https://x.hr/a.csv"}) == "csv"
    assert download.format_resursa({"format": "HTML", "url": "https://x.hr/a"}) == "html"


def test_preuzmi_datoteku_i_granica_velicine(tmp_path):
    s = LaznaSesija({"a.csv": Odgovor(sadrzaj=PODACI)})
    mb = download.preuzmi_datoteku(s, "https://x.hr/a.csv", tmp_path / "a.csv", 10)
    assert (tmp_path / "a.csv").read_bytes() == PODACI and mb > 0
    with pytest.raises(ValueError, match="veće od"):
        download.preuzmi_datoteku(s, "https://x.hr/a.csv", tmp_path / "b.csv", 1e-6)
    assert not (tmp_path / "b.csv").exists() and not (tmp_path / "b.csv.part").exists()


def test_je_html(tmp_path):
    (tmp_path / "a").write_bytes(b"  " + HTML)
    (tmp_path / "b").write_bytes(PODACI)
    assert download.je_html(tmp_path / "a") and not download.je_html(tmp_path / "b")


def test_obradi_url_preuzme_preskoci_i_odbaci_html(mape):
    red = {"id": "izvor", "poveznica": "https://x.hr/dl/download?name=full.jsonl.gz"}
    s = LaznaSesija({"full.jsonl.gz": Odgovor(sadrzaj=PODACI)})
    assert download.obradi_url(s, red, 10, ponovno=False)
    assert (mape / "raw" / "izvor" / "full.jsonl.gz").exists() and red["datum_preuzimanja"]
    assert download.obradi_url(s, dict(red), 10, ponovno=False)  # postoji → preskoči
    red_html = {"id": "html", "poveznica": "https://x.hr/b.xlsx"}
    s_html = LaznaSesija({"b.xlsx": Odgovor(sadrzaj=HTML)})
    assert not download.obradi_url(s_html, red_html, 10, ponovno=True)
    assert not (mape / "raw" / "html" / "b.xlsx").exists()
    assert [z["status"] for z in dnevnik(mape)] == ["preuzeto", "postoji", "greska"]


def test_obradi_skup_s_portala(mape):
    paket = {
        "name": "skup",
        "title": "Naziv s portala",
        "organization": {"title": "Izdavatelj s portala"},
        "license_title": "Otvorena dozvola",
        "resources": [
            {"name": "Tablica", "format": "CSV", "url": "https://x.hr/t.csv"},
            {"name": "Stranica", "format": "HTML", "url": "https://x.hr/s"},
            {"name": "Pokvaren", "format": "XLSX", "url": "https://x.hr/p.xlsx"},
            {"name": "Nema", "format": "CSV", "url": "https://x.hr/nema.csv"},
        ],
    }
    s = LaznaSesija(
        {
            "package_show": Odgovor(json_={"success": True, "result": paket}),
            "t.csv": Odgovor(sadrzaj=PODACI),
            "p.xlsx": Odgovor(sadrzaj=HTML),
        }
    )
    red = {"id": "skup", "slug": "skup", "naziv": "", "izdavatelj": "", "licenca": ""}
    assert download.obradi_skup(s, red, "https://api", 10, ponovno=False)
    assert red["naziv"] == "Naziv s portala" and red["licenca"] == "Otvorena dozvola"
    assert json.loads((mape / "raw" / "skup" / "_metadata.json").read_text("utf-8"))["name"]
    statusi = sorted(z["status"] for z in dnevnik(mape))
    assert statusi == ["greska", "greska", "preskoceno", "preuzeto"]
    # drugi put datoteka postoji
    assert download.obradi_skup(s, dict(red), "https://api", 10, ponovno=False)


def test_obradi_skup_premjesten_i_greske(mape):
    pretraga = {"result": {"results": [{"name": "nova-adresa", "title": "Naziv"}]}}
    s = LaznaSesija(
        {
            "package_show": Odgovor(status=404),
            "package_search": Odgovor(json_=pretraga),
        }
    )
    red = {"id": "p", "slug": "stara", "naziv": "Naziv", "izdavatelj": "", "licenca": ""}
    # premješten, ali bez resursa → ništa preuzeto
    assert not download.obradi_skup(s, red, "https://api", 10, ponovno=False)
    assert red["slug"] == "nova-adresa"

    s_nema = LaznaSesija(
        {"package_show": Odgovor(status=404), "package_search": Odgovor(json_={"result": {}})}
    )
    assert not download.obradi_skup(s_nema, dict(red), "https://api", 10, ponovno=False)
    s_api = LaznaSesija({"package_show": Odgovor(json_={"success": False, "error": "x"})})
    assert not download.obradi_skup(s_api, dict(red), "https://api", 10, ponovno=False)
    s_url = LaznaSesija({"a.csv": Odgovor(sadrzaj=PODACI)})
    red_url = {"id": "u", "nacin": "url", "poveznica": "https://x.hr/a.csv"}
    assert download.obradi_skup(s_url, red_url, "https://api", 10, ponovno=False)


def napisi_izvore(put, redovi):
    stupci = ["id", "aktivno", "faza", "nacin", "naziv", "izdavatelj", "slug", "poveznica"]
    stupci += ["licenca", "datum_preuzimanja"]
    with put.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=stupci)
        w.writeheader()
        for r in redovi:
            w.writerow({k: r.get(k, "") for k in stupci})


IZVORI = [
    {"id": "a", "aktivno": "da", "faza": "2 Država", "nacin": "url", "naziv": "A"},
    {"id": "b", "aktivno": "ne", "faza": "3 Županija", "nacin": "url", "naziv": "B"},
    {"id": "c", "aktivno": "da", "faza": "3 Županija", "nacin": "preuzimanje", "naziv": "C"},
]


def test_main_popis_faza_i_nepoznati_id(mape, monkeypatch, capsys):
    rows = [dict(r, poveznica=f"https://x.hr/{r['id']}.csv", slug="") for r in IZVORI]
    napisi_izvore(mape / "sources.csv", rows)
    monkeypatch.setattr(sys, "argv", ["download.py", "--popis"])
    assert download.main() == 0
    assert "1 skupova" in capsys.readouterr().out  # samo aktivni i preuzimljivi (a)
    monkeypatch.setattr(sys, "argv", ["download.py", "--popis", "--faza", "3"])
    assert download.main() == 0
    assert "0 skupova" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["download.py", "--samo", "nepostoji"])
    assert download.main() == 2


def test_main_preuzme_i_spremi_datum(mape, monkeypatch):
    rows = [dict(r, poveznica=f"https://x.hr/{r['id']}.csv", slug="") for r in IZVORI]
    napisi_izvore(mape / "sources.csv", rows)
    s = LaznaSesija({"a.csv": Odgovor(sadrzaj=PODACI), "b.csv": Odgovor(status=500)})
    monkeypatch.setattr(download, "napravi_sesiju", lambda: s)
    monkeypatch.setattr(sys, "argv", ["download.py", "--samo", "a,b"])
    download.main()
    _, redovi = download.ucitaj_izvore()
    datumi = {r["id"]: r["datum_preuzimanja"] for r in redovi}
    assert datumi["a"] and not datumi["b"] and not datumi["c"]


def test_napravi_sesiju_ima_ponavljanje():
    s = download.napravi_sesiju()
    assert "KompasHrvatske" in s.headers["User-Agent"]
    assert s.get_adapter("https://data.gov.hr").max_retries.total == 3
