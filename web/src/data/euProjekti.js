// EU projects (OPKK 2014.–2020.) summed per city or municipality: eu-projekti-jls.json,
// made by pipeline/build.py (eu_zbroj_po_jls) from tocke/eu-projekti.geojson. The source
// places every project at its town rather than its address, so one circle per JLS is what
// the data can honestly show. Loaded on first use (about 70 KB gzipped), since most visits
// never switch the layer on.

import { get, writable } from 'svelte/store';
import { t } from '../jezik.js';

const ADRESA = `${import.meta.env.BASE_URL}data/eu-projekti-jls.json`;

/**
 * @typedef {object} EuProjekt
 * @property {string} naziv
 * @property {string} korisnik
 * @property {number} esif_eur EU share of the project.
 */

/**
 * @typedef {object} EuJls
 * @property {string} sifra JLS code.
 * @property {string} mjesto
 * @property {[number, number]} polozaj Where the projects sit (the town).
 * @property {number} broj Number of projects.
 * @property {number} esif_eur Sum of the EU share.
 * @property {EuProjekt[]} najveci The largest projects by EU share, at most five.
 */

/**
 * @typedef {object} EuProjekti
 * @property {boolean} prikazano Whether the layer is switched on.
 * @property {Record<string, EuJls> | null} poJls Null until the file has loaded.
 * @property {string | null} presjek Date of the data, e.g. "31.05.2023".
 * @property {string | null} greska
 */

/** @type {import('svelte/store').Writable<EuProjekti>} */
const store = writable({ prikazano: false, poJls: null, presjek: null, greska: null });

/** @type {import('svelte/store').Readable<EuProjekti>} */
export const euProjekti = { subscribe: store.subscribe };

let zatrazeno = false;

/** @param {boolean} prikazano */
export function prikaziEuProjekte(prikazano) {
  store.update((s) => ({ ...s, prikazano }));
  if (!prikazano || zatrazeno) return;
  zatrazeno = true;
  fetch(ADRESA)
    .then((odgovor) => {
      if (!odgovor.ok) throw new Error(`eu-projekti-jls.json: HTTP ${odgovor.status}`);
      return odgovor.json();
    })
    .then((d) => store.update((s) => ({ ...s, poJls: d.podrucja, presjek: d.presjek })))
    .catch((error) => {
      console.error(error);
      zatrazeno = false;
      store.update((s) => ({ ...s, greska: t('EU projekti se nisu učitali.', 'EU projects did not load.') }));
    });
}

export function prebaciEuProjekte() {
  prikaziEuProjekte(!get(store).prikazano);
}

