import mapboxgl from "mapbox-gl";
import "mapbox-gl/dist/mapbox-gl.css";
import "./style.css";

// ---------------------------------------------------------------------------
// Innstillinger
// ---------------------------------------------------------------------------
const TOKEN = import.meta.env.VITE_MAPBOX_TOKEN;
const BASE = import.meta.env.BASE_URL;            // riktig både på localhost og GitHub Pages
const DATA = `${BASE}data/nve/`;                  // må stemme med UT i eksporter_web.py

// Bakgrunnskart brukeren kan velge mellom. Legg til eller fjern linjer her.
const KARTVERKET = {
  version: 8,
  sources: {
    kartverket: {
      type: "raster",
      tiles: ["https://cache.kartverket.no/v1/wmts/1.0.0/topo/default/webmercator/{z}/{y}/{x}.png"],
      tileSize: 256,
      maxzoom: 18,
      attribution: "© Kartverket",
    },
  },
  layers: [{ id: "kartverket", type: "raster", source: "kartverket" }],
};

const STILER = [
  { id: "outdoors",  navn: "Terreng",         stil: "mapbox://styles/mapbox/outdoors-v12" },
  { id: "streets",   navn: "Gatekart",        stil: "mapbox://styles/mapbox/streets-v12" },
  { id: "light",     navn: "Lyst",            stil: "mapbox://styles/mapbox/light-v11" },
  { id: "dark",      navn: "Mørkt",           stil: "mapbox://styles/mapbox/dark-v11" },
  { id: "satellitt", navn: "Satellitt",       stil: "mapbox://styles/mapbox/satellite-streets-v12" },
  { id: "kartverket", navn: "Kartverket topo", stil: KARTVERKET },
];
const STANDARD_STIL = "outdoors";

function lagretStil() {
  try {
    const id = localStorage.getItem("bakgrunnskart");
    return STILER.some((s) => s.id === id) ? id : STANDARD_STIL;
  } catch {
    return STANDARD_STIL;
  }
}

const FARGE = {
  fare: "#f4a259",
  upavirket: "#9e9e9e",
  lengre: "#2a9d8f",
  avskaaret: "#c0392b",
  stasjon: "#111111",
};

const TOM = { type: "FeatureCollection", features: [] };

// ---------------------------------------------------------------------------
// Sideoppsett
// ---------------------------------------------------------------------------
document.querySelector("#app").innerHTML = `
  <aside class="sidepanel">
    <header>
      <p class="overtittel" id="overtittel">TDT4560</p>
      <h1>Vegstengning ved skred</h1>
      <p class="ingress">
        Hva skjer med tilgangen til <span class="maalnavn">sykehus</span> når veger i
        NVEs skredfaresoner stenges? Velg en faresone for å se hvilke boliger
        som rammes og hvilke veglenker som er mest kritiske.
      </p>
    </header>

    <section id="maalseksjon">
      <h2>Tilgang til</h2>
      <div class="knapper" id="maalknapper"></div>
    </section>

    <section>
      <h2>Faresone</h2>
      <div class="knapper" id="scenarioknapper"></div>
    </section>

    <section>
      <h2>Når alle utsatte veger stenges</h2>
      <div class="tall" id="nokkeltall"></div>
    </section>

    <section>
      <h2>Mest kritiske veger</h2>
      <p class="hjelp">Boliger rammet når vegen stenges alene. Klikk for å zoome.</p>
      <ol class="toppliste" id="toppliste"></ol>
    </section>

    <section>
      <h2>Kartlag</h2>
      <label><input type="checkbox" data-lag="fare" checked>
        <span class="tegn flate" style="background:${FARGE.fare}"></span>Skredfaresone</label>
      <label><input type="checkbox" data-lag="utsatt" checked>
        <span class="tegn strek skala-strek"></span>Utsatte veglenker</label>
      <label><input type="checkbox" data-lag="boliger" checked>Boliger</label>
      <div class="innrykk">
        <div><span class="tegn" style="background:${FARGE.upavirket}"></span>Upåvirket</div>
        <div><span class="tegn" style="background:${FARGE.lengre}"></span>Lengre vei / reisetid</div>
        <div><span class="tegn" style="background:${FARGE.avskaaret}"></span>Avskåret</div>
      </div>
      <label><input type="checkbox" data-lag="mal" checked>
        <span class="tegn ring"></span><span class="maalnavn maalstor">Sykehus</span></label>
      <label><input type="checkbox" data-lag="vegnett" checked>
        <span class="tegn strek" style="background:#888"></span>Vegnett</label>
      <label><input type="checkbox" data-lag="ferje" checked>
        <span class="tegn strek ferjestrek"></span>Ferjesamband</label>
    </section>

    <section>
      <h2>Bakgrunnskart</h2>
      <div class="stilvalg" id="stilvalg">
        ${STILER.map((s) => `<button data-stil="${s.id}">${s.navn}</button>`).join("")}
      </div>
    </section>

    <footer>
      Data: NVDB (Statens vegvesen), FKB-Bygning (Kartverket), skredfaresoner (NVE).
      Avskåret = ingen vegforbindelse til noen <span class="maalnavn">sykehus</span>; ferje og båt er ikke med.
    </footer>
  </aside>
  <div id="kart"></div>
`;

if (!TOKEN) {
  document.querySelector("#kart").innerHTML = `
    <div class="feilmelding">
      <b>Mangler Mapbox-token.</b><br>
      Lag fila <code>web/.env.local</code> med linjen<br>
      <code>VITE_MAPBOX_TOKEN=pk.din_token</code><br>
      og start <code>npm run dev</code> på nytt.
    </div>`;
  throw new Error("VITE_MAPBOX_TOKEN mangler");
}

// ---------------------------------------------------------------------------
// Kart
// ---------------------------------------------------------------------------
mapboxgl.accessToken = TOKEN;
let aktivStil = lagretStil();
const map = new mapboxgl.Map({
  container: "kart",
  style: STILER.find((s) => s.id === aktivStil).stil,
  center: [19.0, 69.4],     // Troms – zoomes til dataene når de er lastet
  zoom: 6.5,
});
map.addControl(new mapboxgl.NavigationControl(), "top-right");
map.addControl(new mapboxgl.ScaleControl({ unit: "metric" }), "bottom-right");
lagStilvalg();

async function hentJson(fil) {
  const svar = await fetch(`${DATA}${fil}`);
  if (!svar.ok) throw new Error(`Fant ikke ${DATA}${fil} – har du kjørt eksporter_web.py?`);
  return svar.json();
}

// Eksporten kan være i km (close_hazard.py) eller minutter (stengning.py).
// Disse hjelperne leser det navnet som finnes.
const forst = (...v) => v.find((x) => x !== null && x !== undefined);
const enhet = () => oppsummering?.enhet ?? "min";
const rammetUttrykk = ["coalesce", ["get", "rammet_boliger"], ["get", "rammet"], 0];

const tall = (v, des = 1) =>
  v === null || v === undefined || Number.isNaN(Number(v)) ? "–" : Number(v).toFixed(des);

// Data lastes uavhengig av kartet, så sidepanelet fungerer selv om kartet feiler
const oppsummeringP = hentJson("oppsummering.json");
const scenarioCache = {};

// Mål: "sykehus" (som før) eller "legevakt". Legevakt-filene har suffikset _legevakt.
const MAAL_SUFFIKS = { sykehus: "", legevakt: "_legevakt" };
const MAAL_NAVN = { sykehus: "sykehus", legevakt: "legevakt" };
let maal = "sykehus";

const hentScenario = (id) =>
  (scenarioCache[`${maal}:${id}`] ??= Promise.all([
    hentJson(`veger_${id}${MAAL_SUFFIKS[maal]}.geojson`),
    hentJson(`boliger_${id}${MAAL_SUFFIKS[maal]}.geojson`),
    hentJson(`fare_${id}.geojson`),            // faresonene er felles for begge mål
  ]));

// Scenariene for valgt mål (eldre oppsummering.json uten "maal" gir bare sykehus)
const maalScenarier = () => oppsummering.maal?.[maal]?.scenarier ?? oppsummering.scenarier;

let oppsummering;
let aktivt;
let gjeldende = null;   // [veger, boliger, fare] for valgt scenario
let kartKlart = false;
let malData = null;     // { sykehus, legevakt } – målpunktene for begge mål

function visFeil(feil) {
  console.error(feil);
  document.querySelector("#nokkeltall").innerHTML =
    `<p class="feiltekst">${feil.message}</p>`;
}

let harZoomet = false;

function zoomTilOmradet() {
  if (harZoomet || !oppsummering?.bbox) return;
  harZoomet = true;
  map.fitBounds(oppsummering.bbox, { padding: 40, duration: 0 });
}

(async function start() {
  oppsummering = await oppsummeringP;
  if (oppsummering.omrade) {
    document.querySelector("#overtittel").textContent = `TDT4560 · ${oppsummering.omrade}`;
    document.title = `Vegstengning ved skred – ${oppsummering.omrade}`;
  }
  zoomTilOmradet();
  lagMaalknapper();
  lagScenarioknapper();
  koblePaKartlag();
  await velgScenario(maalScenarier()[0].id);
})().catch(visFeil);

map.on("error", (e) => console.error("Mapbox:", e.error?.message ?? e));

const fellesP = Promise.all([
  hentJson("vegnett.geojson"),
  hentJson("mal.geojson").then((sykehus) => ({
    sykehus,
    legevakt: TOM,
  })),
]).then(async ([vegnett, mal]) => {
  try { mal.legevakt = await hentJson("mal_legevakt.geojson"); } catch { /* ingen legevakt-eksport */ }
  return [vegnett, mal];
});
fellesP.catch(visFeil);

// "style.load" kommer første gang kartet lastes OG hver gang bakgrunnskartet byttes.
// Et nytt bakgrunnskart fjerner alle egne lag, så de legges til på nytt her.
let stilVersjon = 0;
let popupsLagt = false;

map.on("style.load", async () => {
  const versjon = ++stilVersjon;
  kartKlart = false;
  const [opp, [vegnett, mal]] = await Promise.all([oppsummeringP, fellesP]);
  if (versjon !== stilVersjon || map.getSource("fare")) return;   // ny stil valgt i mellomtiden

  malData = mal;
  leggTilLag(Math.max(opp.maks_rammet, 1), vegnett, mal[maal]);
  if (!popupsLagt) {
    leggTilPopups();
    popupsLagt = true;
  }
  synkroniserSynlighet();
  kartKlart = true;
  zoomTilOmradet();
  tegnScenario();
});

function leggTilLag(maks, vegnett, mal) {
  for (const kilde of ["fare", "vegnett", "utsatt", "boliger", "mal"]) {
    map.addSource(kilde, { type: "geojson", data: TOM });
  }
  map.getSource("vegnett").setData(vegnett);
  map.getSource("mal").setData(mal);

  map.addLayer({
    id: "fare", type: "fill", source: "fare",
    paint: { "fill-color": FARGE.fare, "fill-opacity": 0.90 },
  });

  map.addLayer({
    id: "vegnett", type: "line", source: "vegnett",
    filter: ["!=", ["get", "er_ferje"], true],
    paint: {
      "line-color": "#888",
      "line-width": ["match", ["get", "vegkategori"], ["E", "R", "F"], 1.4, 0.7],
    },
  });

  map.addLayer({
    id: "ferje", type: "line", source: "vegnett",
    filter: ["==", ["get", "er_ferje"], true],
    paint: { "line-color": "#2b6cb0", "line-width": 1.5, "line-dasharray": [2, 2] },
  });

  map.addLayer({
    id: "utsatt", type: "line", source: "utsatt",
    layout: { "line-cap": "round", "line-join": "round" },
    paint: {
      "line-width": ["interpolate", ["linear"], ["zoom"], 8, 3, 14, 8],
      "line-color": [
        "interpolate", ["linear"], rammetUttrykk,
        0, "#fed976", maks * 0.3, "#fd8d3c", maks, "#bd0026",
      ],
    },
  });

  map.addLayer({
    id: "boliger", type: "circle", source: "boliger",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 1.6, 14, 5],
      "circle-color": [
        "match", ["get", "status"],
        "avskåret", FARGE.avskaaret,
        ["lengre reisetid", "lengre vei"], FARGE.lengre,
        FARGE.upavirket,
      ],
      "circle-stroke-width": 0.4,
      "circle-stroke-color": "#fff",
    },
  });

  map.addLayer({
    id: "mal", type: "circle", source: "mal",
    paint: {
      "circle-radius": 7, "circle-color": FARGE.stasjon,
      "circle-stroke-width": 2.5, "circle-stroke-color": "#fff",
    },
  });
}

// ---------------------------------------------------------------------------
// Bakgrunnskart
// ---------------------------------------------------------------------------
function lagStilvalg() {
  document.querySelectorAll("[data-stil]").forEach((knapp) => {
    knapp.classList.toggle("aktiv", knapp.dataset.stil === aktivStil);
    knapp.addEventListener("click", () => byttStil(knapp.dataset.stil));
  });
}

function byttStil(id) {
  if (id === aktivStil) return;
  aktivStil = id;
  document.querySelectorAll("[data-stil]").forEach((k) =>
    k.classList.toggle("aktiv", k.dataset.stil === id));
  try { localStorage.setItem("bakgrunnskart", id); } catch { /* privat modus o.l. */ }
  kartKlart = false;
  map.setStyle(STILER.find((s) => s.id === id).stil, { diff: false });
}

function tegnScenario() {
  if (!kartKlart || !gjeldende) return;
  const [veger, boliger, fare] = gjeldende;
  map.getSource("utsatt").setData(veger);
  map.getSource("boliger").setData(boliger);
  map.getSource("fare").setData(fare);
}

// ---------------------------------------------------------------------------
// Scenarier
// ---------------------------------------------------------------------------
function lagScenarioknapper() {
  const boks = document.querySelector("#scenarioknapper");
  boks.innerHTML = maalScenarier()
    .map((s) => `<button data-scenario="${s.id}">${s.navn}</button>`)
    .join("");
  boks.querySelectorAll("button").forEach((knapp) =>
    knapp.addEventListener("click", () => velgScenario(knapp.dataset.scenario)));
}

// ---------------------------------------------------------------------------
// Mål: sykehus / legevakt
// ---------------------------------------------------------------------------
function lagMaalknapper() {
  const maalListe = Object.keys(oppsummering.maal ?? {});
  document.querySelector("#maalseksjon").hidden = maalListe.length < 2;   // skjules hvis bare ett mål er eksportert
  const boks = document.querySelector("#maalknapper");
  boks.innerHTML = maalListe
    .map((id) => `<button data-maal="${id}">${oppsummering.maal[id].navn}</button>`)
    .join("");
  boks.querySelectorAll("button").forEach((knapp) =>
    knapp.addEventListener("click", () => velgMaal(knapp.dataset.maal)));
  oppdaterMaaltekster();
}

function oppdaterMaaltekster() {
  document.querySelectorAll("[data-maal]").forEach((k) =>
    k.classList.toggle("aktiv", k.dataset.maal === maal));
  document.querySelectorAll(".maalnavn").forEach((el) => {
    const navn = MAAL_NAVN[maal] ?? maal;
    el.textContent = el.classList.contains("maalstor") ? navn[0].toUpperCase() + navn.slice(1) : navn;
  });
}

async function velgMaal(id) {
  if (id === maal || !oppsummering.maal?.[id]) return;
  const forrigeScenario = aktivt;
  maal = id;
  oppdaterMaaltekster();
  if (kartKlart && malData) map.getSource("mal").setData(malData[maal] ?? TOM);

  // Behold valgt faresone hvis den finnes også for det nye målet
  lagScenarioknapper();
  const finnes = maalScenarier().some((s) => s.id === forrigeScenario);
  aktivt = null;                       // tving ny innlasting
  gjeldende = null;
  await velgScenario(finnes ? forrigeScenario : maalScenarier()[0].id);
}

async function velgScenario(id) {
  if (id === aktivt) return;
  aktivt = id;
  document.querySelectorAll("[data-scenario]").forEach((k) =>
    k.classList.toggle("aktiv", k.dataset.scenario === id));

  visNokkeltall(maalScenarier().find((s) => s.id === id));

  const mittMaal = maal;
  const data = await hentScenario(id);
  if (id !== aktivt || mittMaal !== maal) return;   // brukeren rakk å klikke et annet scenario/mål
  gjeldende = data;
  visToppliste(data[0]);
  tegnScenario();
}

function visNokkeltall(s) {
  const andel = (n) => `${Math.round((100 * n) / s.boliger_totalt)} %`;
  document.querySelector("#nokkeltall").innerHTML = `
    <div class="tallkort">
      <span class="verdi">${tall(s.utsatt_km)} km</span>
      <span class="etikett">veg i faresone (${s.utsatte_lenker} lenker)</span>
    </div>
    <div class="tallkort">
      <span class="verdi" style="color:${FARGE.avskaaret}">${s.boliger_avskaaret}</span>
      <span class="etikett">boliger avskåret (${andel(s.boliger_avskaaret)})</span>
    </div>
    <div class="tallkort">
      <span class="verdi" style="color:${FARGE.lengre}">${forst(s.boliger_lengre_vei, s.boliger_lengre_tid)}</span>
      <span class="etikett">boliger får ${enhet() === "km" ? "lengre vei" : "lengre reisetid"}</span>
    </div>
    <div class="tallkort">
      <span class="verdi">+${tall(forst(s[`median_okning_${enhet()}`], s.median_okning_min, s.median_okning_km))} ${enhet()}</span>
      <span class="etikett">median økning for dem</span>
    </div>`;
}

function visToppliste(veger) {
  // Én rad per veg (samme navn + nummer), med verste lenke
  const perVeg = new Map();
  for (const f of veger.features) {
    const p = f.properties;
    const nokkel = `${p.adressenavn ?? "Ukjent veg"}|${p.vegnummer ?? ""}`;
    const rad = perVeg.get(nokkel) ?? { navn: p.adressenavn ?? "Ukjent veg",
      nr: p.vegnummer, kat: p.vegkategori, rammet: 0, features: [] };
    rad.rammet = Math.max(rad.rammet, forst(p.rammet_boliger, p.rammet, 0));
    rad.features.push(f);
    perVeg.set(nokkel, rad);
  }
  const topp = [...perVeg.values()].sort((a, b) => b.rammet - a.rammet).slice(0, 5);

  const liste = document.querySelector("#toppliste");
  liste.innerHTML = topp.length
    ? topp.map((r, i) => `
        <li data-i="${i}">
          <span class="vegnavn">${r.navn}${r.nr ? ` <small>(${r.kat ?? ""}v ${r.nr})</small>` : ""}</span>
          <span class="vegtall">${r.rammet}</span>
        </li>`).join("")
    : `<li class="tom">Ingen utsatte veger</li>`;

  liste.querySelectorAll("li[data-i]").forEach((li) =>
    li.addEventListener("click", () => zoomTil(topp[Number(li.dataset.i)].features)));
}

function zoomTil(features) {
  if (!kartKlart) return;
  const b = new mapboxgl.LngLatBounds();
  for (const f of features) {
    const linjer = f.geometry.type === "LineString" ? [f.geometry.coordinates] : f.geometry.coordinates;
    for (const linje of linjer) for (const punkt of linje) b.extend(punkt);
  }
  map.fitBounds(b, { padding: 120, maxZoom: 13.5, duration: 1200 });
}

// ---------------------------------------------------------------------------
// Popups og kartlag
// ---------------------------------------------------------------------------
function leggTilPopups() {
  map.on("click", "utsatt", (e) => {
    const p = e.features[0].properties;
    new mapboxgl.Popup({ maxWidth: "260px" })
      .setLngLat(e.lngLat)
      .setHTML(`
        <b>${p.adressenavn ?? "Ukjent veg"}</b>${p.vegnummer ? ` (${p.vegkategori ?? ""}v ${p.vegnummer})` : ""}<br>
        Boliger rammet hvis denne lenken stenges: <b>${forst(p.rammet_boliger, p.rammet, 0)}</b><br>
        Av disse helt avskåret: ${forst(p.avskaaret_boliger, p.avskaaret, 0)}`)
      .addTo(map);
  });

  map.on("click", "boliger", (e) => {
    const p = e.features[0].properties;
    new mapboxgl.Popup({ maxWidth: "240px" })
      .setLngLat(e.lngLat)
      .setHTML(`
        <b>${p.status[0].toUpperCase() + p.status.slice(1)}</b><br>
        ${enhet() === "km" ? "Avstand" : "Reisetid"} i dag: ${tall(forst(p.avstand_base, p.tid_base))} ${enhet()}<br>
        Med stengte veger: ${p.status === "avskåret" ? "ingen vegforbindelse"
          : `${tall(forst(p.avstand_stengt, p.tid_stengt))} ${enhet()}`}`)
      .addTo(map);
  });

  for (const id of ["utsatt", "boliger"]) {
    map.on("mouseenter", id, () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", id, () => (map.getCanvas().style.cursor = ""));
  }
}

function settSynlighet(boks) {
  if (map.getLayer(boks.dataset.lag)) {
    map.setLayoutProperty(boks.dataset.lag, "visibility", boks.checked ? "visible" : "none");
  }
}

function koblePaKartlag() {
  document.querySelectorAll("[data-lag]").forEach((boks) =>
    boks.addEventListener("change", () => settSynlighet(boks)));
}

// Hvis noen hukker av et lag før kartet er ferdig lastet
function synkroniserSynlighet() {
  document.querySelectorAll("[data-lag]").forEach(settSynlighet);
}