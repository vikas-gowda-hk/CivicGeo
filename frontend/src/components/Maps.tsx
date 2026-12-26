import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "leaflet.heat";
import { useEffect, useRef, useState } from "react";
import { GeoJSON, MapContainer, Marker, Popup, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { Link } from "react-router-dom";
import { api, type Brief } from "../api";
import { PriorityBadge, StatusBadge } from "./ui";

const OSM = { url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' };
const COLORS: Record<string, string> = { critical: "#dc2626", high: "#f97316", medium: "#f5b335", low: "#64748b" };
export const pin = (color = "#11695c") =>
  L.divIcon({ className: "", iconSize: [28, 36], iconAnchor: [14, 34], popupAnchor: [0, -30],
    html: `<svg width="28" height="36" viewBox="0 0 28 36"><path d="M14 1C7 1 1.5 6.4 1.5 13.2 1.5 22.4 14 35 14 35s12.5-12.6 12.5-21.8C26.5 6.4 21 1 14 1z" fill="${color}" stroke="#fff" stroke-width="2"/><circle cx="14" cy="13" r="4.5" fill="#fff"/></svg>` });

let lastNominatim = 0;
async function nominatim(path: string) {
  // Nominatim usage policy: max 1 request/second, no bulk/autocomplete use.
  const wait = Math.max(0, 1100 - (Date.now() - lastNominatim));
  if (wait) await new Promise((r) => setTimeout(r, wait));
  lastNominatim = Date.now();
  const r = await fetch(`https://nominatim.openstreetmap.org/${path}`, { headers: { "Accept-Language": "en" } });
  if (!r.ok) throw new Error(`Geocoder error ${r.status}`);
  return r.json();
}

function Recenter({ lat, lon }: { lat: number; lon: number }) {
  const map = useMap();
  useEffect(() => { map.setView([lat, lon], Math.max(map.getZoom(), 15)); }, [lat, lon, map]);
  return null;
}
function Clicker({ onPick }: { onPick: (lat: number, lon: number) => void }) {
  useMapEvents({ click: (e) => onPick(e.latlng.lat, e.latlng.lng) });
  return null;
}

export function JurisdictionLayer() {
  const [gj, setGj] = useState<GeoJSON.FeatureCollection | null>(null);
  useEffect(() => { api.get("/api/meta/jurisdictions.geojson").then((r) => setGj(r.data)).catch(() => undefined); }, []);
  if (!gj) return null;
  return (
    <GeoJSON data={gj} style={(f) => ({
      color: f?.properties.level === "city_core" ? "#11695c" : f?.properties.level === "corporation" ? "#7c3aed" : "#94a3b8",
      weight: 1.5, dashArray: f?.properties.verified ? undefined : "6 6", fillOpacity: 0.04 })}
      onEachFeature={(f, layer) => layer.bindTooltip(`${f.properties.name}${f.properties.verified ? "" : " (approximate)"}`)} />
  );
}

export interface PickedLocation { lat: number; lon: number; address?: string }
export interface LocateInfo { city: string | null; in_core: boolean; corporation: string | null; ward: string | null; facilities: { name: string; kind: string; distance_m: number }[] }

export function MapPicker({ value, onChange }: { value: PickedLocation | null; onChange: (v: PickedLocation) => void }) {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const [info, setInfo] = useState<LocateInfo | null>(null);
  const [manual, setManual] = useState({ lat: "", lon: "" });
  const center = value ? [value.lat, value.lon] : [12.3052, 76.6552];

  const pick = async (lat: number, lon: number, address?: string) => {
    setErr("");
    onChange({ lat, lon, address });
    setManual({ lat: lat.toFixed(6), lon: lon.toFixed(6) });
    api.get("/api/meta/locate", { params: { lat, lon } }).then((r) => setInfo(r.data)).catch(() => setInfo(null));
    if (!address) {
      try {
        const r = await nominatim(`reverse?format=jsonv2&lat=${lat}&lon=${lon}`);
        onChange({ lat, lon, address: r.display_name });
      } catch { /* reverse geocoding is optional */ }
    }
  };
  const gps = () => {
    if (!navigator.geolocation) { setErr("Location is not supported by this browser. Click the map or enter coordinates."); return; }
    setBusy("Getting your location…");
    navigator.geolocation.getCurrentPosition(
      (p) => { setBusy(""); pick(p.coords.latitude, p.coords.longitude); },
      (e) => { setBusy(""); setErr(e.code === 1 ? "Location permission denied. Click on the map, search an address or type coordinates." : "Could not get your location. Try again or pick on the map."); },
      { enableHighAccuracy: true, timeout: 12000 });
  };
  const search = async () => {
    if (q.trim().length < 3) return;
    setBusy("Searching…"); setErr("");
    try {
      const r = await nominatim(`search?format=jsonv2&countrycodes=in&limit=1&q=${encodeURIComponent(q)}`);
      if (!r.length) setErr("No match found. Try a nearby landmark.");
      else pick(parseFloat(r[0].lat), parseFloat(r[0].lon), r[0].display_name);
    } catch { setErr("Address search is unavailable right now. Pick on the map instead."); } finally { setBusy(""); }
  };
  const applyManual = () => {
    const lat = parseFloat(manual.lat), lon = parseFloat(manual.lon);
    if (!(lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180) || (lat === 0 && lon === 0)) { setErr("Enter valid latitude (−90..90) and longitude (−180..180)."); return; }
    pick(lat, lon);
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row">
        <button type="button" className="btn-accent" onClick={gps}>📍 Use my location</button>
        <div className="flex flex-1 gap-2">
          <input className="input" placeholder="Search address or landmark" value={q} onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); search(); } }} aria-label="Search address" />
          <button type="button" className="btn-ghost" onClick={search}>Search</button>
        </div>
      </div>
      <div className="h-80 overflow-hidden rounded-2xl border border-slate-200">
        <MapContainer center={center as [number, number]} zoom={value ? 15 : 12} className="h-full w-full">
          <TileLayer {...OSM} />
          <JurisdictionLayer />
          <Clicker onPick={(a, b) => pick(a, b)} />
          {value && <>
            <Recenter lat={value.lat} lon={value.lon} />
            <Marker position={[value.lat, value.lon]} icon={pin()} draggable
              eventHandlers={{ dragend: (e) => { const p = (e.target as L.Marker).getLatLng(); pick(p.lat, p.lng); } }} />
          </>}
        </MapContainer>
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-[1fr_1fr_auto]">
        <input className="input" inputMode="decimal" placeholder="Latitude" value={manual.lat} onChange={(e) => setManual({ ...manual, lat: e.target.value })} aria-label="Latitude" />
        <input className="input" inputMode="decimal" placeholder="Longitude" value={manual.lon} onChange={(e) => setManual({ ...manual, lon: e.target.value })} aria-label="Longitude" />
        <button type="button" className="btn-ghost col-span-2 sm:col-span-1" onClick={applyManual}>Set</button>
      </div>
      {busy && <p className="muted">{busy}</p>}
      {err && <p className="text-sm text-red-700" role="alert">{err}</p>}
      {value?.address && <p className="text-sm text-ink-700">📍 {value.address}</p>}
      {info && (
        <div className="rounded-xl bg-slate-50 p-3 text-sm">
          {info.city ? <>Detected: <b>{info.city}</b>{info.corporation && <> · {info.corporation}</>}{info.ward && <> · {info.ward}</>}
            {!info.in_core && <span className="text-amber-700"> · near service-area edge (will be reviewed)</span>}</>
            : <span className="text-amber-700">Outside configured service areas (Bengaluru, Mysuru) – it will go to manual review.</span>}
          {info.facilities.length > 0 && <div className="mt-1 text-ink-500">Nearby: {info.facilities.slice(0, 3).map((f) => `${f.name} (${f.kind}, ${f.distance_m} m)`).join(", ")}</div>}
        </div>
      )}
    </div>
  );
}

function Heat({ points }: { points: [number, number, number][] }) {
  const map = useMap();
  const ref = useRef<L.Layer>();
  useEffect(() => {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const layer = (L as any).heatLayer(points, { radius: 25, blur: 18, maxZoom: 16 });
    layer.addTo(map); ref.current = layer;
    return () => { map.removeLayer(layer); };
  }, [points, map]);
  return null;
}

export function ComplaintsMap({ items, linkBase, heat = false, height = "h-[520px]" }: { items: Brief[]; linkBase: string; heat?: boolean; height?: string }) {
  const center: [number, number] = items.length ? [items[0].latitude, items[0].longitude] : [12.65, 77.1];
  return (
    <div className={`${height} overflow-hidden rounded-2xl border border-slate-200`}>
      <MapContainer center={center} zoom={items.length ? 12 : 8} className="h-full w-full">
        <TileLayer {...OSM} />
        <JurisdictionLayer />
        {heat && <Heat points={items.map((c) => [c.latitude, c.longitude, Math.max(0.3, c.priority_score / 100)])} />}
        {!heat && items.map((c) => (
          <Marker key={c.id} position={[c.latitude, c.longitude]} icon={pin(COLORS[c.priority])}>
            <Popup>
              <div className="space-y-1">
                <b>{c.category_label || "Unclassified"}</b><br />
                <span className="text-xs">{c.tracking_id}</span>
                <div className="flex gap-1"><StatusBadge s={c.status} /><PriorityBadge p={c.priority} /></div>
                <div className="text-xs">{c.department || "Awaiting review"}</div>
                <Link to={`${linkBase}/${c.id}`}>Open →</Link>
              </div>
            </Popup>
          </Marker>
        ))}
      </MapContainer>
    </div>
  );
}

export function SingleMap({ lat, lon }: { lat: number; lon: number }) {
  return (
    <div className="h-56 overflow-hidden rounded-2xl border border-slate-200">
      <MapContainer center={[lat, lon]} zoom={16} className="h-full w-full" scrollWheelZoom={false}>
        <TileLayer {...OSM} /><Marker position={[lat, lon]} icon={pin()} />
      </MapContainer>
    </div>
  );
}
