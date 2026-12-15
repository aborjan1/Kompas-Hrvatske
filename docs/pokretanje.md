# Kompas Hrvatske – pokretanje

Upute za Windows i PowerShell. Projekt ima dva dijela: **web aplikaciju** (`web/`) i
**obradu podataka** (`pipeline/`). Za pregled i razvoj aplikacije dovoljna je web
aplikacija: gotovi podaci su već u repozitoriju (`web/public/data/`).

## Preduvjeti

| Alat | Verzija | Za što |
| --- | --- | --- |
| [Git](https://git-scm.com/) | bilo koja novija | preuzimanje koda |
| [Node.js](https://nodejs.org/) | LTS, 22 ili noviji | web aplikacija |
| [Python](https://www.python.org/) | 3.12 ili noviji | samo za obradu podataka |

```powershell
git clone https://github.com/aborjan1/Kompas-Hrvatske.git
cd Kompas-Hrvatske
```

## Web aplikacija

Sve naredbe za web pokreću se **u mapi `web`**.

```powershell
cd web
npm install
```

Karta koristi podlogu Mapbox, za koju treba pristupni token. Napravi besplatni račun na
<https://account.mapbox.com/>, kopiraj javni token (počinje s `pk.`) i upiši ga u
`web/.env.local`. Ta datoteka ne ide u Git.

```powershell
Copy-Item .env.example .env.local
notepad .env.local      # upiši VITE_MAPBOX_TOKEN=pk....
```

Razvoj (promjene u kodu odmah se vide u pregledniku):

```powershell
npm run dev             # http://localhost:5173
```

Produkcijska verzija, ista kao na GitHub Pages:

```powershell
npm run build           # izlaz u web/dist/
npm run preview         # http://localhost:4173
```

U produkcijskoj verziji radi i zagrijavanje za prezentaciju:
`http://localhost:4173/?zagrij` (vidi [sucelje.md](sucelje.md#prezentacija)).

## Obrada podataka

Potrebna samo kad se podaci preuzimaju ili osvježavaju. Pokreće se **iz korijena
repozitorija**.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

python pipeline/download.py   # preuzima izvore u data/raw/ (oko 1 GB)
python pipeline/build.py      # obrada → web/public/data/ (1–2 minute, s provjerama)
python -m pytest              # testovi i provjera datoteka za kartu
```

Za Sudski registar i SRDI potrebni su ključevi u datoteci `.env` u korijenu (predložak:
`.env.example`). Detalji obrade su u
[podaci-dokumentacija.md](podaci-dokumentacija.md#10-pokretanje).

## Objava

Svaki push na granu `main` automatski builda aplikaciju i objavljuje je na
<https://aborjan1.github.io/Kompas-Hrvatske/> (`.github/workflows/pages.yaml`). Token za kartu
na objavljenoj stranici čita se iz GitHub tajne `VITE_MAPBOX_TOKEN` i ograničen je na tu
adresu. Uz to se pri svakom pushu pokreću provjere podataka (`.github/workflows/podaci.yaml`).

## Mjesečno osvježavanje

Workflow „Osvježavanje podataka” (`.github/workflows/osvjezavanje.yaml`) pokreće se sam
5. u mjesecu. Preuzme aktivne izvore iz `data/sources.csv` (osim Rijeke, vidi dolje),
pokrene `build.py`, `popis_izvora.py` i `pytest`, i otvori PR s grane
`osvjezavanje-podataka`. Ako padne ijedan korak, PR se ne otvara; dnevnik
preuzimanja tada je u prilogu pokretanja (`dnevnik-preuzimanja`). Novo pokretanje ažurira
isti PR. Tajne ne trebaju, jer su Sudski registar i SRDI isključeni (`aktivno = ne`).

Provjere (`Podaci`, `Web`) se na tom PR-u ne pokreću same, jer PR otvara GitHub Actions.
Pokrenu se kad PR zatvoriš i ponovno otvoriš.

**Ručno pokretanje:** Actions → „Osvježavanje podataka” → Run workflow, ili:

```powershell
gh workflow run osvjezavanje.yaml
```

**Rijeka se osvježava lokalno.** Poslužitelji Rijeke (`data.rijeka.hr`,
`e-usluge2.rijeka.hr`) ne puštaju GitHub Actions: svaka veza istekne, pa bi samo to trajalo
oko 45 minuta. Workflow zato preuzima s `--osim ri-proracun,ri-prostori-zakup,ri-eu-projekti`,
a `build.py` bez tih datoteka zadrži postojeće `web/public/data/gradovi/rijeka/`. Kad Rijeka
objavi novi proračun (jednom godišnje), osvježi je na svom računalu:

```powershell
python pipeline/download.py --samo ri-proracun,ri-prostori-zakup,ri-eu-projekti --ponovno
python pipeline/build.py
```

`build.py` gradi cijeli `web/public/data` iz tvog lokalnog `data/raw/`. Ako je on stariji od
zadnjeg mjesečnog PR-a, ostali izvori bi se vratili unatrag. Zato ili prvo preuzmi sve iznova
(`python pipeline/download.py --ponovno`, oko 1 GB), ili commitaj samo Rijeku: mapu
`gradovi/rijeka/`, a iz `gradovi/meta.json` samo dio `"rijeka"` (`git add -p` pita za svaki
dio datoteke posebno):

```powershell
git add web/public/data/gradovi/rijeka
git add -p web/public/data/gradovi/meta.json
```

Ako za Rijeku fali samo dio izvora (npr. jedan nije preuzet), `build.py` staje s porukom
koji izvor preuzeti. Postojeći podaci Rijeke ostaju samo kad ne postoji nijedan od tri izvora.

**Izvori koje treba ručno zamijeniti.** Kod 10 izvora izdanje je u imenu datoteke, pa za novo
izdanje treba zamijeniti poveznicu u `data/sources.csv`:

| Kada | Izvori |
| --- | --- |
| tromjesečno | `eu-pkk-2021-2027`, `eu-itp-2021-2027`, `eu-uljp-2021-2027` |
| kod izmjene plana poziva | `eu-pozivi-pkk-2026`, `eu-pozivi-itp-2026`, `eu-pozivi-uljp-2026` |
| godišnje | `dzs-bdp-regije`, `dzs-procjena-stanovnistva`, `dzs-prirodno-kretanje` (priopćenja DZS-a), `mfin-lokalni-proracuni` (ZIP) |

Skupovi Zagreba s godinom u id-u (`zg-proracun-2026`, `zg-kapitalna-2024`) za novu godinu
trebaju novi redak.

**Isključen posao.** GitHub u javnom repozitoriju isključi zakazani posao nakon 60 dana bez
aktivnosti u repozitoriju. Provjera:

```powershell
gh workflow list --all
```

Ako uz „Osvježavanje podataka” piše `disabled_inactivity`, uključi ga u Actions →
„Osvježavanje podataka” → „Enable workflow”, ili:

```powershell
gh workflow enable osvjezavanje.yaml
```

**Obavijest o padu.** E-mail o padu zakazanog posla dobiva onaj tko je zadnji mijenjao
`cron` u `osvjezavanje.yaml`.

Da bi workflow mogao otvoriti PR, vlasnik repozitorija jednom uključi Settings → Actions →
General → Workflow permissions → „Allow GitHub Actions to create and approve pull requests”.

## Česti problemi

| Poruka ili simptom | Uzrok i rješenje |
| --- | --- |
| `npm error enoent … package.json` | Naredba je pokrenuta u korijenu repozitorija. Prvo `cd web`. |
| `Port 5173 is already in use` | Već radi jedan dev server (npr. u drugom terminalu). Zatvori ga ili otvori adresu koju Vite ispiše. |
| Karta je prazna, u konzoli `VITE_MAPBOX_TOKEN is missing` | Nema tokena u `web/.env.local`. Upiši ga i ponovno pokreni `npm run dev`. |
| `Activate.ps1 cannot be loaded … running scripts is disabled` | PowerShell blokira skripte. Jednom pokreni `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| `py` nije prepoznat | Python nije instaliran ili nije u PATH-u. Instaliraj ga s python.org i označi „Add python.exe to PATH”. |
