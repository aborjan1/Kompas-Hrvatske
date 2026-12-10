"""Godine, nazivi listova i id-jevi izvora koji se mijenjaju s novim izdanjima podataka.

Za novu godinu ili novo izdanje izvora mijenjaju se samo dvije stvari:
  1. novi redovi (nove poveznice) u data/sources.csv;
  2. vrijednosti u ovoj datoteci.
Nijedna druga datoteka se ne mijenja.

Ovo je Python modul, a ne dio sources.csv, jer download.py prepisuje sources.csv (datum
preuzimanja, poveznice s Portala), a nazivi listova i razdoblja nisu podaci o izvoru.
"""

# --------------------------------------------------------------------------- DZS

# dzs-place (Zaposlenost i plaće – pregled po županijama): list s prosječnom neto plaćom po
# županijama. „NKD 2025.” je verzija klasifikacije djelatnosti, a ne godina podataka.
PLACE_LIST = "9.4.9. NKD 2025."

# dzs-place, list 9.4.8.: godina stanja zaposlenih (31. ožujka). Namjerno 2024., a ne 2025.:
# u 2025. DZS je promijenio obradu i serija ima lom (npr. Grad Zagreb pada s 472.598 na
# 377.586, a Zagrebačka raste za 32 %).
ZAPOSLENI_GODINA = "2024"

# --------------------------------------------------------------------------- Porezna uprava

# pu-porez-dohodak: dio imena datoteke s neto dohotkom po gradovima i općinama (godine u
# datoteci). Ako takve datoteke nema, uzima se najveća datoteka s „neto-dohodak” u imenu.
DOHODAK_DATOTEKA = "2022_2025"

# pu-porezne-stope-jls: dio imena datoteke s usporedbom stopa poreza na dohodak s prošlom
# godinom.
STOPE_USPOREDBA = "usporedba-2025"

# --------------------------------------------------------------------------- Javna nabava

# eojn-ugovori (registar ugovora EOJN RH, OCDS): prva i zadnja godina potpisivanja ugovora.
# Od listopada 2024. (prelazak na novi EOJN) registar u toj objavi nije potpun, pa se
# razdoblje ne produljuje dok nema potpunog izvora (#145).
NABAVA_PRVA = 2018
NABAVA_ZADNJA = 2023

# --------------------------------------------------------------------------- HBOR

# hbor-esif (zbirni izvor, pet skupova HBOR-a): razdoblje objave popisa korisnika ESIF kredita.
HBOR_RAZDOBLJE = "2018.–2023."

# --------------------------------------------------------------------------- EU pozivi

# Indikativni godišnji planovi objave poziva Ministarstva regionalnoga razvoja i fondova EU
# (eufondovi.gov.hr): godina plana i id-jevi triju planova u data/sources.csv.
EU_POZIVI_GODINA = 2026
EU_POZIVI = {
    "PKK": "eu-pozivi-pkk-2026",
    "ITP": "eu-pozivi-itp-2026",
    "ULJP": "eu-pozivi-uljp-2026",
}

# Napomena ispod popisa poziva: koje izdanje svakog plana je obrađeno. Mijenja se s novim
# izdanjem ili izmjenom plana.
EU_POZIVI_NAPOMENA = {
    "hr": "Indikativni planovi objave poziva za 2026. (PKK, ITP: listopad 2026.; ULJP: "
    "III. izmjena). Prihvatljivost je zaključena iz teksta plana; točni uvjeti su u pozivu.",
    "en": "Indicative plans of calls for 2026 (Competitiveness and Cohesion, Integrated "
    "Territorial Programme: October 2026; Efficient Human Resources: 3rd amendment). "
    "Eligibility is inferred from the text of the plan; the exact conditions are in the call.",
}
