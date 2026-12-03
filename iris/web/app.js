"use strict";

const $ = (id) => document.getElementById(id);
const number = new Intl.NumberFormat("en-GB");
const units = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 2 });
const headings = { overview: "Overview", workflow: "Workflow", map: "Map Explorer" };
const page = { "/workflow": "workflow", "/map": "map" }[location.pathname] || "overview";

const icons = {
  logo: '<path d="m3 17 5-9 4 5 4-9 5 9m-18 7h18"/><circle cx="8" cy="8" r="1"/>',
  overview: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  workflow: '<rect x="8" y="2" width="8" height="6" rx="1"/><rect x="2" y="16" width="8" height="6" rx="1"/><rect x="14" y="16" width="8" height="6" rx="1"/><path d="M12 8v4M6 16v-4h12v4"/>',
  map: '<path d="m2 6 6-3 8 3 6-3v15l-6 3-8-3-6 3zm6-3v15m8-12v15"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
  target: '<circle cx="12" cy="12" r="7"/><path d="M12 2v4m0 12v4M2 12h4m12 0h4"/><circle cx="12" cy="12" r="1.5"/>',
  external: '<path d="M14 4h6v6m0-6-9 9m-1-8H5v14h14v-5"/>',
  play: '<path d="m8 4 12 8-12 8z"/>',
  search: '<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 5 5"/>'
};

function addIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach((el) => {
    const path = icons[el.dataset.icon];
    if (path) el.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">' + path + "</svg>";
  });
}

function node(tag, value, cls) {
  const el = document.createElement(tag);
  if (value !== undefined) el.textContent = value;
  if (cls) el.className = cls;
  return el;
}

function notice(id, message, error = false) {
  const el = $(id);
  el.textContent = message;
  el.hidden = !message;
  el.classList.toggle("error", error);
}

async function api(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed.");
  return data;
}

$(page).hidden = false;
$("crumb").textContent = headings[page];
document.querySelector('[data-route="' + page + '"]').setAttribute("aria-current", "page");
document.title = headings[page] + " · Hessen Land Value Explorer";
addIcons();

function connection(ready) {
  const el = $("connection");
  el.className = "connection " + (ready ? "ready" : "error");
  el.replaceChildren(node("i"), document.createTextNode(ready ? "PostGIS connected" : "Database unavailable"));
}

const steps = [
  ["Docker services", "Start the explorer and PostGIS with Compose."],
  ["Database connection", "Check the connection to the staging database."],
  ["Choose the data source", "Use the bundled GML or query the published WFS."],
  ["Read the input", "Read GML, check identifiers and paginate the live source."],
  ["Prepare the geometries", "Run make_valid and prepare EPSG:25832 MultiPolygons."],
  ["Write to staging", "Insert or update changed rows inside one transaction."],
  ["Validate the result", "Count stored rows and check geometry validity and SRID."]
];

const stageIndex = { connect: 1, source: 2, extract: 3, prepare: 4, load: 5, validate: 6, done: 7 };

function showWorkflow(status) {
  const ready = status.database === "ready";
  const job = status.job || { state: "idle" };
  connection(ready);
  $("workflow-db").textContent = ready ? "Connected" : "Unavailable";
  $("stored-count").textContent = status.stored === null ? "—" : number.format(status.stored);
  $("run").disabled = !ready || job.state === "running";
  $("job-state").textContent = { idle: "Ready", running: "Running", complete: "Completed", failed: "Failed" }[job.state];
  $("flow-subtitle").textContent = job.mode ? (job.mode === "sample" ? "Real BORIS sample" : "Full BORIS Hessen WFS") : "Start a run to see its progress here.";
  const selected = stageIndex[job.stage] || 0;
  const messages = new Map();
  if (job.total) messages.set(2, number.format(job.total) + " records reported for this run.");
  if (job.read) messages.set(3, number.format(job.read) + " source records read.");
  if (job.processed) messages.set(4, number.format(job.processed) + " checked · " + number.format(job.repaired || 0) + " repaired.");
  if (job.written !== undefined) messages.set(5, number.format(job.written) + (job.state === "running" ? " writes pending validation." : job.state === "failed" ? " writes rolled back." : " rows written."));
  if (job.result) {
    messages.set(6, number.format(job.result.staging_rows) + " stored · " + number.format(job.result.invalid) + " invalid · " + number.format(job.result.wrong_srid) + " wrong SRID.");
  }
  $("steps").replaceChildren(...steps.map(([title, detail], i) => {
    const done = (i === 0 && ready) || i < selected;
    const active = job.state === "running" && i === selected;
    const el = node("li", undefined, "step" + (done ? " done" : active ? " active" : ""));
    const info = node("div");
    info.append(node("h3", title), node("p", messages.get(i) || detail));
    el.append(node("span", done ? "✓" : String(i+1), "step-no"), info);
    return el;
  }));
  if (job.error) notice("run-feedback", job.error, true);
  else if (job.result) notice("run-feedback", number.format(job.result.written) + " written · " + number.format(job.result.unchanged) + " unchanged · " + number.format(job.result.staging_rows) + " total in PostGIS.");
  else if (job.state === "running") notice("run-feedback", "Run in progress. Changes commit after validation.");
  else if (!ready) notice("run-feedback", "Start PostGIS with Docker Compose to run the pipeline.", true);
  else notice("run-feedback", "");
}

let statusPending = false;
let lastReport = "";
async function refresh() {
  if (statusPending) return;
  statusPending = true;
  try {
    const status = await api("/api/status");
    if (page === "workflow") {
      const report = JSON.stringify(status);
      if (report !== lastReport) showWorkflow(status);
      lastReport = report;
    }
    else connection(status.database === "ready");
  } catch {
    connection(false);
    lastReport = "";
    if (page === "workflow") showWorkflow({ database: "unavailable", stored: null });
  } finally { statusPending = false; }
}

if (page === "workflow") {
  $("run").addEventListener("click", async () => {
    const mode = document.querySelector('input[name="mode"]:checked').value;
    $("run").disabled = true;
    try {
      await api("/api/run", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({mode}) });
      await refresh();
    } catch (error) {
      await refresh();
      notice("run-feedback", error.message, true);
    }
  });
  setInterval(refresh, 1800);
}
refresh();

function valueColor(value) {
  return value < 50 ? "#79c9ba" : value < 150 ? "#40ae9d" : value < 400 ? "#27868b" : value < 1000 ? "#5263a0" : "#40346e";
}

if (page === "map") {
  const hessen = [[49.40, 7.77], [51.64, 10.25]];
  const map = L.map("zone-map", { zoomSnap: 0.5, maxZoom: 17, minZoom: 6, preferCanvas: true });
  const canvas = L.canvas({padding:0.16});
  const dataLayer = L.layerGroup().addTo(map);
  const selectedLayer = L.layerGroup().addTo(map);
  const labels = [
    ["Kassel", 51.3127, 9.4797], ["Marburg", 50.8078, 8.771], ["Fulda", 50.5558, 9.6808],
    ["Frankfurt", 50.1109, 8.6821], ["Wiesbaden", 50.0782, 8.2398], ["Darmstadt", 49.8728, 8.6512],
    ["Gießen", 50.5845, 8.6784]
  ];
  labels.forEach(([name, lat, lng]) => {
    const icon = L.divIcon({ className:"city-label", html:node("span",name), iconSize:[75,14], iconAnchor:[-3,7] });
    L.marker([lat,lng], {icon,interactive:false,keyboard:false,zIndexOffset:100}).addTo(map);
  });
  L.control.scale({ imperial:false, position:"bottomright" }).addTo(map);
  map.attributionControl.setPrefix(false);
  map.attributionControl.addAttribution('<a href="https://www.geoportal.hessen.de/spatial-objects/864" target="_blank" rel="noreferrer">BORIS Hessen 2024</a>');
  let request, scheduled, gridData, detailRequest = 0;
  const detail = $("zone-detail");

  function fit() {
    map.fitBounds(hessen, { padding:[20,20], animate:false });
  }

  function showFeature(feature, zoom = false) {
    const id = feature.properties.feature_id;
    const sequence = ++detailRequest;
    selectedLayer.clearLayers();
    const outline = L.geoJSON(feature, {renderer:canvas, interactive:false, style:{color:"#132e39",weight:3,fillColor:"#a2f5d6",fillOpacity:.42}}).addTo(selectedLayer);
    outline.eachLayer((layer) => layer.bringToFront());
    if (zoom) map.fitBounds(outline.getBounds(), { maxZoom:15, padding:[34,34], animate:false });
    detail.replaceChildren(node("h2", "Zone " + feature.properties.zone_number), node("p", "Loading details…"));
    api("/api/feature?id=" + encodeURIComponent(id)).then((record) => {
      if (sequence !== detailRequest) return;
      const title = node("h2", "Zone " + record.zone_number);
      const value = node("div", units.format(record.value), "zone-value");
      value.append(node("small", " €/m²"));
      const facts = node("dl", undefined, "facts");
      [
        ["Reference date",record.reference_date], ["Area",units.format(record.area_m2) + " m²"],
        ["Repaired",record.geometry_repaired ? "Yes" : "No"], ["Feature ID",record.feature_id]
      ].forEach(([key,val]) => {
        const row = node("div");
        row.append(node("dt",key),node("dd",val));
        facts.append(row);
      });
      detail.replaceChildren(title, value, facts);
    }).catch((error) => {
      if (sequence === detailRequest) detail.replaceChildren(node("h2", "Zone details"), node("p",error.message));
    });
  }

  async function draw() {
    request?.abort();
    request = new AbortController();
    const {signal} = request;
    const wide = map.getZoom() < 10.5;
    $("map-note").textContent = wide ? "Loading regional grid…" : "Loading zones in view…";
    try {
      let result;
      if (wide) {
        result = gridData || await api("/api/grid", {signal});
        gridData = result;
      } else {
        const b = map.getBounds();
        const extent = [b.getWest(),b.getSouth(),b.getEast(),b.getNorth()].map((n) => n.toFixed(5)).join(",");
        result = await api("/api/zones?bounds=" + encodeURIComponent(extent), {signal});
      }
      if (signal.aborted) return;
      dataLayer.clearLayers();
      if (wide) {
        L.geoJSON(result, {
          pointToLayer: (f, latlng) => L.circleMarker(latlng, {
            renderer:canvas, radius:Math.min(7, 2.7 + Math.log2(f.properties.zones + 1) * .64),
            color:"#f2f8f6",weight:.55,fillColor:valueColor(f.properties.value),fillOpacity:.88
          }),
          onEachFeature: (f, layer) => {
            layer.on("click", () => map.setView(layer.getLatLng(), 11, {animate:false}));
            layer.bindTooltip(number.format(f.properties.zones) + " zones · " + units.format(f.properties.value) + " €/m² mean");
          }
        }).addTo(dataLayer);
      } else {
        L.geoJSON(result, {
          renderer:canvas,
          style: f => ({ color:valueColor(f.properties.value), weight:.75, fillOpacity:.6 }),
          onEachFeature: (f, layer) => {
            layer.on("click", () => showFeature(f));
            layer.bindTooltip("Zone " + f.properties.zone_number);
          }
        }).addTo(dataLayer);
      }
      selectedLayer.eachLayer((group) => group.eachLayer((layer) => layer.bringToFront()));
      const count = result.features.length;
      $("map-note").textContent = !count ? (wide ? "No zones loaded. Run ingestion from Workflow." : "No zones in this view.") :
        wide ? number.format(count) + " grid cells · zoom in for zones" :
        result.truncated ? "Showing " + number.format(count) + " zones · zoom in for more detail" : number.format(count) + " zones in view";
    } catch (error) {
      if (!signal.aborted) $("map-note").textContent = error.message;
    }
  }

  $("reset-map").addEventListener("click", () => {
    ++detailRequest;
    selectedLayer.clearLayers();
    detail.replaceChildren(node("h2","Zone details"),node("p","Select a zone on the map or search by its eight-digit number."));
    notice("map-feedback","");
    fit();
  });

  $("zone-search").addEventListener("submit", async (event) => {
    event.preventDefault();
    const zone = $("zone-number").value.trim();
    const button = $("zone-search").querySelector("button");
    button.disabled = true;
    notice("map-feedback","Searching…");
    try {
      const result = await api("/api/search?number=" + encodeURIComponent(zone));
      if (!result.features.length) return notice("map-feedback","No loaded zone matches " + zone + ".",true);
      notice("map-feedback","");
      if (result.features.length === 1) return showFeature(result.features[0], true);
      ++detailRequest;
      const list = node("ul",undefined,"zone-choices");
      result.features.forEach((f) => {
        const item = node("li");
        const choose = node("button",f.properties.feature_id + " · " + units.format(f.properties.value) + " €/m²");
        choose.type = "button";
        choose.addEventListener("click",() => showFeature(f,true));
        item.append(choose);
        list.append(item);
      });
      detail.replaceChildren(node("h2","Matching zones"),list);
    } catch (error) { notice("map-feedback",error.message,true); }
    finally { button.disabled = false; }
  });

  fit();
  map.on("moveend",() => {
    clearTimeout(scheduled);
    scheduled = setTimeout(draw,120);
  });
  draw();
}
