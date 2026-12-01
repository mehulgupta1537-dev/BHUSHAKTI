/* BHUSHAKTI v3 — Light Editorial Studio App, Scrollytelling, Light Charts, All-30 Ranked, Official Language Filter & Live NASA/ISRO Context */
'use strict';

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

const COL = {
  Low: '#047857',
  Watch: '#b45309',
  Warning: '#c2410c',
  Critical: '#b91c1c',
  'Insufficient data': '#64748b',
};

const COMPARE_PALETTE = ['#0284c7', '#ea580c', '#0f766e', '#7c3aed', '#be123c'];

const STATE_ABBR = {
  'Andhra Pradesh': 'AP',
  'Arunachal Pradesh': 'AR',
  Assam: 'AS',
  'Himachal Pradesh': 'HP',
  'Jammu & Kashmir': 'JK',
  Karnataka: 'KA',
  Kerala: 'KL',
  Ladakh: 'LA',
  Maharashtra: 'MH',
  Manipur: 'MN',
  Meghalaya: 'ML',
  Mizoram: 'MZ',
  Nagaland: 'NL',
  Sikkim: 'SK',
  'Tamil Nadu': 'TN',
  Uttarakhand: 'UK',
  'West Bengal': 'WB',
};

const esc = (s) =>
  String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const api = async (path, opts) => {
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
};

const post = (path, body) =>
  api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body ?? {}),
  });

const statusOf = (s) => (s == null ? 'Insufficient data' : s < 25 ? 'Low' : s < 50 ? 'Watch' : s < 75 ? 'Warning' : 'Critical');
const tag = (s) => `<span class="tag ${s === 'Insufficient data' ? 'Insufficient' : esc(s)}">${esc(s)}</span>`;
const bar = (r) => `<div class="bar"><i style="width:${r ?? 0}%;background:${COL[statusOf(r)] || '#64748b'}"></i></div>`;
const fmt = (v, u = '') => (v == null ? 'Unavailable' : `${v}${u}`);
const age = (s) =>
  s == null ? 'No cache' : s < 90 ? `${Math.round(s)} s old` : s < 7200 ? `${Math.round(s / 60)} min old` : `${(s / 3600).toFixed(1)} h old`;

function formatCorridorAxisLabel(z) {
  const cleanName = String(z.name || z.id || '').replace(/\s+corridor$/i, '');
  if (!z.state || z.state === 'Custom check') return cleanName;
  const abbr = STATE_ABBR[z.state] || z.state;
  return abbr ? `${cleanName} (${abbr})` : cleanName;
}

function googleMaps3DUrl(lat, lon) {
  return `https://www.google.com/maps/@${lat.toFixed(5)},${lon.toFixed(5)},1800a,35y,39.5t/data=!3m1!1e3`;
}

function googleEarth3DUrl(lat, lon, elev = 1200) {
  const alt = Math.max(200, Math.round((elev || 800) + 400));
  return `https://earth.google.com/web/@${lat.toFixed(5)},${lon.toFixed(5)},${alt}a,3500d,35y,0h,60t,0r`;
}

function googleSatEmbedUrl(lat, lon) {
  return `https://maps.google.com/maps?q=${lat.toFixed(5)},${lon.toFixed(5)}&t=k&z=14&output=embed`;
}

// --- Application State ---
let Z = [];
let teleZones = [];
let customTelemetry = {}; // id -> full telemetry payload from Location Check
let acks = {};
let officialItems = [];
let officialLanguages = [];
let officialMetaState = { live: true, updated_at: null, errors: [] };
let selectedOfficialLang = 'English';
let sourcesMeta = null;

let selected = null;
let activeBandFilter = 'ALL';
let activeMapMode = '2d'; // '2d' | 'terrain3d' | 'google3d'
let active2DOverlay = 'none';
let activeTeleZoneId = null;
let telemetryViewMode = 'single'; // 'single' | 'compare' | 'all30'
let compareZoneIds = [];
let telemetrySortBy = 'risk';
let focusMode = false;
let motionPaused = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
let simRiskFactor = 0.25;

let map2d = null;
let tileLayer2d = null;
let overlayLayer2d = null;
let markers2d = {};
let customMarker2d = null;
let charts = [];

// Google Maps 3D state
let gmapsKey = '';
let loadedGmapsKey = '';
let gmapsLoaderPromise = null;
let gmp3dMap = null;
let gmp3dMarkers = [];

function toast(msg) {
  const el = $('#toast');
  if (!el) return;
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => {
    el.hidden = true;
  }, 4500);
}

// =========================================================================
// 1. ZERO-LAG SCROLLYTELLING & INTERSECTION CHAPTER ORCHESTRATION
// =========================================================================
const CHAPTERS = [
  ['overview', '01 · Overview'],
  ['command', '02 · 3D Map'],
  ['telemetry', '03 · Weather'],
  ['location', '04 · Lookup'],
  ['simulate', '05 · Simulator'],
  ['alerts', '06 · Alerts'],
  ['official', '07 · Official'],
  ['sensors', '08 · Sensors'],
  ['reports', '09 · Reports'],
  ['model', '10 · Sources'],
];

const STAGE_NAMES = {
  terrain: 'Terrain Peak',
  filaments: 'Contour Streams',
  torus: 'Tectonic Core',
  constellation: 'Orbital Sphere',
};

function initScrollytelling() {
  const railList = $('#railList');
  if (railList) {
    railList.innerHTML = CHAPTERS.map(
      ([id, label], idx) =>
        `<li><a href="#${id}" data-section="${id}" ${idx === 0 ? 'aria-current="true"' : ''}><span class="rail-label">${esc(label)}</span><span class="rail-dot" aria-hidden="true"></span></a></li>`
    ).join('');
  }

  let currentActiveId = 'overview';
  const setActiveChapter = (sectionId) => {
    if (!sectionId || sectionId === currentActiveId) return;
    currentActiveId = sectionId;
    $$('#sectionNav a, #railList a').forEach((a) => {
      if (a.dataset.section === sectionId) a.setAttribute('aria-current', 'true');
      else a.removeAttribute('aria-current');
    });
    const sec = document.getElementById(sectionId);
    if (sec) {
      document.body.setAttribute('data-act', sec.dataset.act || '0');
      const stage = sec.dataset.morph || 'terrain';
      const labelEl = $('#hudStageLabel');
      if (labelEl) labelEl.textContent = STAGE_NAMES[stage] || 'Terrain Peak';
    }
  };

  const syncActiveChapterFromScroll = () => {
    if (focusMode) return;
    const chapters = $$('.chapter');
    const pivot = window.innerHeight * 0.36;
    let active = chapters[0];
    for (const ch of chapters) {
      if (ch.getBoundingClientRect().top <= pivot) active = ch;
    }
    if (active) setActiveChapter(active.id);
  };

  // Use IntersectionObserver for zero-reflow chapter detection during normal scrolling
  if ('IntersectionObserver' in window) {
    const obs = new IntersectionObserver(
      (entries) => {
        if (focusMode) return;
        const visible = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible.length) {
          setActiveChapter(visible[0].target.id);
        }
      },
      { rootMargin: '-32% 0px -54% 0px', threshold: [0, 0.2] }
    );
    $$('.chapter').forEach((ch) => obs.observe(ch));
  }

  const supportsScrollTimeline = typeof CSS !== 'undefined' && CSS.supports?.('animation-timeline', 'scroll()');
  let scrollRaf = null;
  const applyScrollUI = () => {
    scrollRaf = null;
    const doc = document.documentElement;
    const maxScroll = Math.max(1, doc.scrollHeight - window.innerHeight);
    const y = window.scrollY || 0;
    const p = Math.min(1, Math.max(0, y / maxScroll));

    window.BhushaktiBg?.setScroll(p);
    $('#mainHeader')?.classList.toggle('scrolled', y > 36);

    const railFill = $('#railFill');
    if (railFill) railFill.style.height = `${(p * 100).toFixed(2)}%`;

    if (!supportsScrollTimeline) {
      const barEl = $('#scrollProgressBar');
      if (barEl) barEl.style.transform = `scaleX(${p.toFixed(4)})`;
    }
    syncActiveChapterFromScroll();
  };

  const scheduleScrollSync = () => {
    if (!scrollRaf) scrollRaf = requestAnimationFrame(applyScrollUI);
  };

  window.addEventListener('scroll', scheduleScrollSync, { passive: true });
  window.addEventListener('resize', scheduleScrollSync, { passive: true });
  if ('onscrollend' in window) {
    window.addEventListener('scrollend', syncActiveChapterFromScroll, { passive: true });
  }
  applyScrollUI();
  syncActiveChapterFromScroll();

  const activateSection = (id, smooth = true) => {
    if (focusMode) {
      $$('.chapter').forEach((ch) => ch.classList.toggle('focus-active', ch.id === id));
      setActiveChapter(id);
      window.scrollTo({ top: 0, behavior: smooth && !motionPaused ? 'smooth' : 'auto' });
    } else {
      const target = document.getElementById(id);
      if (target) target.scrollIntoView({ behavior: smooth && !motionPaused ? 'smooth' : 'auto', block: 'start' });
      setActiveChapter(id);
    }
    if (id === 'command' && map2d && activeMapMode === '2d') {
      setTimeout(() => map2d.invalidateSize(), 120);
    }
    if (id === 'telemetry' && !charts.length) refreshTelemetryView();
  };

  document.addEventListener('click', (e) => {
    const link = e.target.closest('#sectionNav a, #railList a, .hero-actions a[href^="#"]');
    if (!link) return;
    const href = link.getAttribute('href') || '';
    if (!href.startsWith('#')) return;
    e.preventDefault();
    activateSection(href.slice(1));
    if (focusMode) link.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });

  const viewModeBtn = $('#viewModeBtn');
  if (viewModeBtn) {
    viewModeBtn.onclick = () => {
      focusMode = !focusMode;
      document.body.classList.toggle('focus-mode', focusMode);
      viewModeBtn.textContent = focusMode ? 'Scroll' : 'Focus';
      if (focusMode) {
        const current = $('#sectionNav a[aria-current="true"]')?.dataset.section || 'command';
        activateSection(current, false);
      } else {
        $$('.chapter').forEach((ch) => ch.classList.remove('focus-active'));
        scheduleScrollSync();
        syncActiveChapterFromScroll();
        if (map2d && activeMapMode === '2d') setTimeout(() => map2d.invalidateSize(), 100);
      }
    };
  }

  // Accessible Motion Toggle Button (WCAG 2.2.2)
  const motionBtn = $('#motionToggleBtn');
  const syncMotionBtn = () => {
    if (motionBtn) motionBtn.textContent = motionPaused ? 'Play motion' : 'Pause motion';
    window.BhushaktiBg?.setPaused(motionPaused);
    window.BhushaktiEarth3D?.setMotionPaused(motionPaused);
  };
  syncMotionBtn();
  if (motionBtn) {
    motionBtn.onclick = () => {
      motionPaused = !motionPaused;
      syncMotionBtn();
    };
  }
}

// =========================================================================
// 2. 2D TACTICAL MAP + ISRO/NASA OVERLAYS + 3D EARTH VIEW + GOOGLE MAPS 3D
// =========================================================================
const TILE_LAYERS = {
  light: ['https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png', '© OpenStreetMap · © CARTO', false],
  osm: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png', '© OpenStreetMap contributors', false],
  topo: ['https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', '© OpenTopoMap (CC-BY-SA)', false],
  satellite: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', 'Tiles © Esri & World Imagery', false],
  dark: ['https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', '© OpenStreetMap · © CARTO', false],
};

function setLeafletBaseLayer(key) {
  if (!map2d || typeof L === 'undefined') return;
  const [url, attr, darkFilter] = TILE_LAYERS[key] || TILE_LAYERS.light;
  if (tileLayer2d) map2d.removeLayer(tileLayer2d);
  tileLayer2d = L.tileLayer(url, { maxZoom: 18, attribution: attr }).addTo(map2d);
  tileLayer2d.bringToBack?.();
  $('#map')?.classList.toggle('tile-dark', Boolean(darkFilter));
}

function encodeProxyUrlTemplate(rawUrl) {
  if (String(rawUrl).includes('/api/v1/tiles/wms-proxy')) return rawUrl;
  return `/api/v1/tiles/wms-proxy?url=${encodeURIComponent(rawUrl).replace(/%7B/gi, '{').replace(/%7D/gi, '}')}`;
}

function apply2DOverlay(mode) {
  active2DOverlay = mode || 'none';
  if (!map2d || typeof L === 'undefined') return;
  if (overlayLayer2d) {
    map2d.removeLayer(overlayLayer2d);
    overlayLayer2d = null;
  }
  if (active2DOverlay === 'none') return;

  if (active2DOverlay === 'isro-landslide') {
    const isroMeta = sourcesMeta?.isro_layers?.landslide_inventory;
    const stateMap = isroMeta?.state_layers || {};
    const layerName = (selected?.state && stateMap[selected.state]) || isroMeta?.layers || 'disaster:SK_LS_180911';
    const base = isroMeta?.proxy_wms_base || `/api/v1/tiles/wms-proxy?url=${encodeURIComponent('https://bhuvan-vec2.nrsc.gov.in/bhuvan/wms')}`;
    overlayLayer2d = L.tileLayer.wms(base, {
      layers: layerName,
      format: 'image/png',
      transparent: true,
      version: '1.1.1',
      opacity: 0.78,
      attribution: 'Landslides © ISRO / NRSC Bhuvan',
    }).addTo(map2d);
  } else if (active2DOverlay === 'isro-watershed') {
    const wsMeta = sourcesMeta?.isro_layers?.watershed;
    const base = wsMeta?.proxy_wms_base || `/api/v1/tiles/wms-proxy?url=${encodeURIComponent('https://bhuvan-vec1.nrsc.gov.in/bhuvan/gwc/service/wms')}`;
    overlayLayer2d = L.tileLayer.wms(base, {
      layers: wsMeta?.layers || 'cite:bhuvan_watershed',
      format: 'image/png',
      transparent: true,
      version: '1.1.1',
      opacity: 0.65,
      attribution: 'Watersheds © ISRO / NRSC Bhuvan',
    }).addTo(map2d);
  } else if (active2DOverlay === 'nasa-imerg') {
    const gibsMeta = sourcesMeta?.nasa_layers?.imerg_precipitation;
    const fallbackDate = new Date(Date.now() - 86400 * 1000).toISOString().slice(0, 10);
    const direct = `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/IMERG_Precipitation_Rate/default/${fallbackDate}/GoogleMapsCompatible_Level6/{z}/{y}/{x}.png`;
    const url = encodeProxyUrlTemplate(gibsMeta?.proxy_tile_url_template || gibsMeta?.tile_url_template || direct);
    overlayLayer2d = L.tileLayer(url, {
      maxNativeZoom: 6,
      maxZoom: 18,
      opacity: 0.66,
      attribution: 'IMERG Precipitation © NASA GIBS',
    }).addTo(map2d);
  }
}

function initMap2D() {
  if (typeof L === 'undefined' || !$('#map')) return;
  map2d = L.map('map', { scrollWheelZoom: false }).setView([23.8, 82.5], 5);
  setLeafletBaseLayer('light');
  $('#leafletLayerSelect')?.addEventListener('change', (e) => setLeafletBaseLayer(e.target.value));
  $('#mapOverlaySelect')?.addEventListener('change', (e) => apply2DOverlay(e.target.value));
}

function switchMapMode(mode) {
  activeMapMode = mode;
  $('#btn2DMap')?.classList.toggle('active', mode === '2d');
  $('#btn3DTerrain')?.classList.toggle('active', mode === 'terrain3d');
  $('#btnGoogle3D')?.classList.toggle('active', mode === 'google3d');

  $('#map').hidden = mode !== '2d';
  $('#terrain3dWrap').hidden = mode !== 'terrain3d';
  $('#google3dWrap').hidden = mode !== 'google3d';
  if ($('#leafletLayerSelect')) $('#leafletLayerSelect').hidden = mode !== '2d';
  if ($('#mapOverlaySelect')) $('#mapOverlaySelect').hidden = mode !== '2d';

  const target = selected || Z[0] || { id: 'nh10-sikkim', lat: 27.33, lon: 88.61, name: 'NH-10 / Gangtok corridor', state: 'Sikkim', risk_score: 20, status: 'Low' };
  if (mode !== 'terrain3d') {
    window.BhushaktiEarth3D?.stop();
  }

  if (mode === '2d' && map2d) {
    setTimeout(() => map2d.invalidateSize(), 60);
  } else if (mode === 'terrain3d') {
    window.BhushaktiEarth3D?.mountOrFly(target, Z, (zid) => selectZone(zid, { scrollDetail: false }));
  } else if (mode === 'google3d') {
    syncGoogleMaps3D(target.lat, target.lon, target.name, target.terrain?.elevation);
  }
}

// --- Google Maps 3D Integration ---
async function initGoogleMapsConfig() {
  const savedKey = localStorage.getItem('bhushakti_gmaps_key') || '';
  try {
    const cfg = await api('/api/v1/maps/config');
    gmapsKey = cfg.google_maps_api_key || savedKey;
  } catch {
    gmapsKey = savedKey;
  }
  if ($('#gmapsKeyInput') && savedKey) $('#gmapsKeyInput').value = savedKey;
}

function loadGoogleMaps3DLib(apiKey) {
  if (window.google?.maps?.importLibrary && loadedGmapsKey === apiKey) return Promise.resolve();
  if (loadedGmapsKey && loadedGmapsKey !== apiKey) {
    return Promise.reject(new Error('Reload page to switch to a different Google Maps API key.'));
  }
  if (gmapsLoaderPromise) return gmapsLoaderPromise;
  gmapsLoaderPromise = new Promise((resolve, reject) => {
    window.__bhushaktiGmapsReady = () => {
      loadedGmapsKey = apiKey;
      resolve();
    };
    const prev = document.querySelector('script[data-gmaps-loader]');
    if (prev) prev.remove();
    const s = document.createElement('script');
    s.async = true;
    s.dataset.gmapsLoader = '1';
    s.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(apiKey)}&v=beta&libraries=maps3d&callback=__bhushaktiGmapsReady`;
    s.onerror = () => {
      gmapsLoaderPromise = null;
      reject(new Error('Failed to load Google Maps 3D script. Check API key and network.'));
    };
    document.head.appendChild(s);
  });
  return gmapsLoaderPromise;
}

async function syncGoogleMaps3D(lat, lon, label, elev) {
  const gUrl = googleMaps3DUrl(lat, lon);
  const eUrl = googleEarth3DUrl(lat, lon, elev);
  $('#gmapsDirectLink').href = gUrl;
  $('#gearthDirectLink').href = eUrl;
  $('#gmapsOverlayMapsLink').href = gUrl;
  $('#gmapsOverlayEarthLink').href = eUrl;
  $('#gmapsOverlayZone').textContent = `${label} · ${lat.toFixed(4)}°N, ${lon.toFixed(4)}°E`;

  if (!gmapsKey) {
    $('#gmp3dHost').hidden = true;
    $('#gmapsFallbackHost').hidden = false;
    $('#gmapsOrbitBtn').hidden = true;
    $('#gmapsTiltBtn').hidden = true;
    $('#gmapsResetBtn').hidden = true;
    $('#gmapsStatusText').textContent = `Google Satellite Preview · ${label} (Connect API Key for inline Photorealistic 3D)`;
    const frame = $('#gmapsSatFrame');
    const nextSrc = googleSatEmbedUrl(lat, lon);
    if (frame && frame.src !== nextSrc) frame.src = nextSrc;
    return;
  }

  $('#gmapsStatusText').textContent = `Google Maps Photorealistic 3D · ${label}`;
  try {
    await loadGoogleMaps3DLib(gmapsKey);
    const { Map3DElement, Marker3DInteractiveElement, PopoverElement } = await google.maps.importLibrary('maps3d');
    const host = $('#gmp3dHost');
    host.hidden = false;
    $('#gmapsFallbackHost').hidden = true;
    $('#gmapsOrbitBtn').hidden = false;
    $('#gmapsTiltBtn').hidden = false;
    $('#gmapsResetBtn').hidden = false;

    if (!gmp3dMap) {
      gmp3dMap = new Map3DElement({
        center: { lat, lng: lon, altitude: 0 },
        tilt: 67.5,
        range: 4200,
        heading: 20,
        mode: 'HYBRID',
      });
      host.innerHTML = '';
      host.appendChild(gmp3dMap);
      renderGoogle3DMarkers(Marker3DInteractiveElement, PopoverElement);
    } else if (typeof gmp3dMap.flyCameraTo === 'function') {
      gmp3dMap.flyCameraTo({
        endCamera: {
          center: { lat, lng: lon, altitude: 0 },
          tilt: 67.5,
          range: 3600,
          heading: 25,
        },
        durationMillis: 2200,
      });
    } else {
      gmp3dMap.center = { lat, lng: lon, altitude: 0 };
      gmp3dMap.tilt = 67.5;
      gmp3dMap.range = 3600;
    }
  } catch (err) {
    $('#gmp3dHost').hidden = true;
    $('#gmapsFallbackHost').hidden = false;
    $('#gmapsOrbitBtn').hidden = true;
    $('#gmapsTiltBtn').hidden = true;
    $('#gmapsResetBtn').hidden = true;
    $('#gmapsStatusText').textContent = `Google Maps 3D fallback active (${err.message})`;
    const frame = $('#gmapsSatFrame');
    if (frame) frame.src = googleSatEmbedUrl(lat, lon);
    toast(err.message);
  }
}

function renderGoogle3DMarkers(Marker3DInteractiveElement, PopoverElement) {
  if (!gmp3dMap || !Z.length) return;
  gmp3dMarkers.forEach((m) => m.remove());
  gmp3dMarkers = [];
  Z.forEach((z) => {
    const pop = new PopoverElement({ open: false });
    pop.textContent = `${z.name} · ${z.status} (${z.risk_score ?? '—'})`;
    const mk = new Marker3DInteractiveElement({
      position: { lat: z.lat, lng: z.lon, altitude: 0 },
      altitudeMode: 'CLAMP_TO_GROUND',
      gmpPopoverTargetElement: pop,
    });
    mk.addEventListener('gmp-click', () => selectZone(z.id, { scrollDetail: false }));
    gmp3dMap.append(mk, pop);
    gmp3dMarkers.push(mk, pop);
  });
}

function wireMapControls() {
  $('#btn2DMap')?.addEventListener('click', () => switchMapMode('2d'));
  $('#btn3DTerrain')?.addEventListener('click', () => switchMapMode('terrain3d'));
  $('#btnGoogle3D')?.addEventListener('click', () => switchMapMode('google3d'));
  $('#gmapsSwitchTerrainBtn')?.addEventListener('click', () => switchMapMode('terrain3d'));

  $('#gmapsKeyToggleBtn')?.addEventListener('click', () => {
    const d = $('#gmapsKeyDrawer');
    d.hidden = !d.hidden;
  });
  $('#gmapsKeyForm')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const val = ($('#gmapsKeyInput')?.value || '').trim();
    if (!val) return;
    localStorage.setItem('bhushakti_gmaps_key', val);
    gmapsKey = val;
    gmapsLoaderPromise = null;
    gmp3dMap = null;
    $('#gmapsKeyDrawer').hidden = true;
    const t = selected || Z[0];
    if (t) await syncGoogleMaps3D(t.lat, t.lon, t.name, t.terrain?.elevation);
    toast('Google Maps 3D key activated.');
  });
  $('#gmapsKeyClearBtn')?.addEventListener('click', () => {
    localStorage.removeItem('bhushakti_gmaps_key');
    gmapsKey = '';
    gmp3dMap = null;
    gmapsLoaderPromise = null;
    if ($('#gmapsKeyInput')) $('#gmapsKeyInput').value = '';
    const t = selected || Z[0];
    if (t) syncGoogleMaps3D(t.lat, t.lon, t.name, t.terrain?.elevation);
    toast('Cleared stored Google Maps key.');
  });
  $('#gmapsOrbitBtn')?.addEventListener('click', () => {
    if (!gmp3dMap) return;
    const t = selected || Z[0];
    if (typeof gmp3dMap.flyCameraAround === 'function' && t) {
      gmp3dMap.flyCameraAround({
        camera: { center: { lat: t.lat, lng: t.lon, altitude: 0 }, tilt: 65, range: 3400 },
        durationMillis: 9000,
        rounds: 1,
      });
    } else if (typeof gmp3dMap.flyCameraTo === 'function' && t) {
      gmp3dMap.flyCameraTo({
        endCamera: { center: { lat: t.lat, lng: t.lon, altitude: 0 }, tilt: 68, range: 2800, heading: ((gmp3dMap.heading || 0) + 120) % 360 },
        durationMillis: 2600,
      });
    }
  });
  $('#gmapsTiltBtn')?.addEventListener('click', () => {
    if (!gmp3dMap) return;
    const nextTilt = gmp3dMap.tilt > 45 ? 20 : 67.5;
    gmp3dMap.tilt = nextTilt;
    $('#gmapsTiltBtn').textContent = `Tilt ${nextTilt}°`;
  });
  $('#gmapsResetBtn')?.addEventListener('click', () => {
    if (!gmp3dMap) return;
    const t = selected || Z[0];
    if (!t) return;
    if (typeof gmp3dMap.flyCameraTo === 'function') {
      gmp3dMap.flyCameraTo({
        endCamera: { center: { lat: t.lat, lng: t.lon, altitude: 0 }, tilt: 67.5, range: 3800, heading: 0 },
        durationMillis: 1400,
      });
    } else {
      gmp3dMap.heading = 0;
      gmp3dMap.tilt = 67.5;
    }
  });
}

// =========================================================================
// 3. ZONE DETAILS, PRIORITY LIST & HERO SNAPSHOT
// =========================================================================
function metricsHTML(r) {
  const f = r.features_used || {};
  return `<div class="detail-grid">
    <div class="metric"><span>24 h rainfall</span><b>${fmt(f.rainfall_24h, ' mm')}</b></div>
    <div class="metric"><span>7-day rainfall</span><b>${fmt(f.antecedent_rainfall_7d, ' mm')}</b></div>
    <div class="metric"><span>Surface moisture</span><b>${fmt(f.soil_moisture, '% vol')}</b></div>
    <div class="metric"><span>DEM slope proxy</span><b>${fmt(f.slope_angle, '°')}</b></div>
    <div class="metric"><span>Elevation</span><b>${fmt(f.elevation, ' m')}</b></div>
    <div class="metric"><span>Data coverage</span><b>${r.data_coverage != null ? Math.round(r.data_coverage * 100) + '%' : '—'}</b></div>
  </div>`;
}

function driversHTML(r) {
  return (r.drivers || []).length
    ? `<h3 class="mt-sm">Main contributing indicators</h3>` +
        r.drivers.map((d) => `<div class="driver"><span>${esc(d.label)} · ${esc(d.value)}</span><b>+${d.contribution}</b></div>`).join('')
    : '';
}

function assessmentHTML(r) {
  return `<div class="result-head">
    <div class="score" style="color:${COL[r.status] || '#64748b'}">${r.risk_score ?? '—'}</div>
    <div>
      ${tag(r.status)}
      <p class="muted small">${esc(r.confidence || '')} · ${esc(r.method || '')}</p>
    </div>
  </div>
  ${metricsHTML(r)}
  ${driversHTML(r)}
  <p class="notice">${esc(r.note || '')} ${esc(r.disclaimer || '')}</p>`;
}

function renderPriorityList() {
  const q = ($('#zoneSearchInput')?.value || '').trim().toLowerCase();
  const filtered = Z.filter((z) => {
    const matchesQ = !q || `${z.name} ${z.state} ${z.region}`.toLowerCase().includes(q);
    const matchesBand =
      activeBandFilter === 'ALL'
        ? true
        : activeBandFilter === 'Watch+'
        ? z.risk_score != null && z.risk_score >= 25
        : z.status === activeBandFilter;
    return matchesQ && matchesBand;
  });

  $('#zoneCount').textContent = `${filtered.length} of ${Z.length} points`;
  $('#priority').innerHTML = filtered.length
    ? filtered
        .map(
          (z) => `<div class="zone-row ${selected?.id === z.id ? 'selected' : ''}" data-id="${esc(z.id)}" tabindex="0">
            <div>
              <b>${esc(z.name)}</b>
              <div class="muted small">${esc(z.state)} · ${esc(z.region)}${z.stale ? ' · stale' : ''}</div>
              ${bar(z.risk_score)}
            </div>
            <div style="text-align:right">
              ${tag(z.status)}
              <div class="mono-coord">${z.risk_score ?? '—'}</div>
            </div>
          </div>`
        )
        .join('')
    : '<div class="empty"><p>No matching corridors.</p></div>';

  $$('.zone-row').forEach((el) => {
    el.onclick = () => selectZone(el.dataset.id);
    el.onkeydown = (k) => k.key === 'Enter' && el.click();
  });
}

function selectZone(id, opts = {}) {
  const found = Z.find((z) => z.id === id);
  if (!found) return;
  const prevState = selected?.state;
  selected = found;

  $$('.zone-row').forEach((e) => e.classList.toggle('selected', e.dataset.id === id));

  $('#gmapsDirectLink').href = googleMaps3DUrl(found.lat, found.lon);
  $('#gearthDirectLink').href = googleEarth3DUrl(found.lat, found.lon, found.terrain?.elevation);

  if (map2d && opts.fly !== false) {
    map2d.flyTo([found.lat, found.lon], 9, { duration: 0.9 });
  }
  if (active2DOverlay === 'isro-landslide' && prevState !== found.state) {
    apply2DOverlay('isro-landslide');
  }
  if (activeMapMode === 'terrain3d') {
    window.BhushaktiEarth3D?.mountOrFly(found, Z, (zid) => selectZone(zid, { scrollDetail: false }));
  } else if (activeMapMode === 'google3d') {
    syncGoogleMaps3D(found.lat, found.lon, found.name, found.terrain?.elevation);
  }

  if (opts.syncWeather !== false && telemetryViewMode === 'single' && found.weather) {
    activeTeleZoneId = found.id;
    loadTelemetry(found.id);
  }

  const s = found.sensor_context?.readings || [];
  const detail = $('#zoneDetail');
  detail.hidden = false;
  detail.innerHTML = `<div class="card-head">
      <div>
        <h3>${esc(found.name)}</h3>
        <p class="muted">${esc(found.state)} · ${esc(found.region)} · <span class="mono-coord">${found.lat.toFixed(3)}°N, ${found.lon.toFixed(3)}°E</span></p>
      </div>
      <div class="button-row" style="margin-top:0">
        ${tag(found.status)}
        <button type="button" class="btn-glass btn-xs" onclick="inspectZone3D('${esc(found.id)}','terrain3d')">3D Earth View</button>
        <button type="button" class="btn-glass btn-xs" onclick="inspectZone3D('${esc(found.id)}','google3d')">Google Maps 3D</button>
        <button type="button" class="btn-primary btn-xs" onclick="jumpToWeather('${esc(found.id)}')">Weather Series →</button>
      </div>
    </div>
    ${assessmentHTML(found)}
    <p class="muted small mt-xs">
      Weather: ${esc(found.weather?.source || 'Unavailable')} · series ends ${esc(found.weather?.series_end_local || 'unknown')}<br>
      Terrain: ${esc(found.terrain?.source || 'Unavailable')}<br>
      Vegetation: ${esc(found.vegetation?.class_label || 'Unavailable')} · ${esc(found.vegetation?.source || '')}<br>
      Drainage: ${fmt(found.drainage?.drainage_density, ' km/km²')} · ${esc(found.drainage?.source || 'Unavailable')}<br>
      ${esc(found.inventory_status)}
    </p>
    ${s.length ? `<h3 class="mt-sm">Fresh physical-sensor readings</h3>` + s.map((x) => `<div class="driver"><span>${esc(x.name)} · ${esc(x.metric)}: ${x.value} ${esc(x.unit)}</span><b>${age(x.age_seconds)}</b></div>`).join('') : ''}
    ${(found.nearby_earthquakes || []).length ? `<h3 class="mt-sm">Nearby earthquakes (100 km, 7 days)</h3>` + found.nearby_earthquakes.map((e) => `<div class="driver"><span>M${e.magnitude} · ${esc(e.place)} · ${e.distance_km} km</span><a href="${esc(e.url)}" target="_blank" rel="noopener">USGS ↗</a></div>`).join('') : ''}`;

  if (opts.scrollDetail) {
    detail.scrollIntoView({ behavior: motionPaused ? 'auto' : 'smooth', block: 'nearest' });
  }
}

window.selectZone = selectZone;
window.inspectZone3D = (id, mode) => {
  selectZone(id, { fly: true, syncWeather: false });
  switchMapMode(mode);
  document.getElementById('command')?.scrollIntoView({ behavior: motionPaused ? 'auto' : 'smooth', block: 'start' });
};
window.jumpToWeather = (id) => {
  setTelemetryViewMode('single', { render: false });
  loadTelemetry(id);
  document.getElementById('telemetry')?.scrollIntoView({ behavior: motionPaused ? 'auto' : 'smooth', block: 'start' });
};

async function loadZones() {
  try {
    const d = await api('/api/v1/hazards/zones');
    Z = d.zones || [];
    acks = await api('/api/v1/alerts/acknowledgements').catch(() => ({}));

    const badge = $('#liveBadge');
    badge.className = 'badge ' + (d.stale ? 'stale' : 'live');
    badge.innerHTML = `<span class="pulse-dot" aria-hidden="true"></span><span>${
      d.refreshing
        ? 'Refreshing…'
        : d.updated_at
        ? (d.stale ? 'Stale cache · ' : 'Live · ') + age((Date.now() - Date.parse(d.updated_at)) / 1000)
        : 'No live cache'
    }</span>`;

    const assessed = Z.filter((z) => z.risk_score != null);
    const elevated = Z.filter((z) => z.risk_score >= 25).length;
    $('#stats').innerHTML = [
      ['Reference points', Z.length],
      ['Live assessed', assessed.length],
      ['Watch / Elevated', elevated],
      ['Last refresh', d.updated_at ? new Date(d.updated_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—'],
    ]
      .map(([l, v]) => `<div class="stat"><b>${v}</b><span>${l}</span></div>`)
      .join('');

    $('#heroTopCorridors').innerHTML = Z.slice(0, 4)
      .map(
        (z) => `<div class="hero-corridor-item" data-jump-zone="${esc(z.id)}" tabindex="0">
          <div>
            <strong>${esc(z.name)}</strong>
            <div class="muted small">${esc(z.state)} · 24h rain ${fmt(z.features_used?.rainfall_24h, ' mm')}</div>
          </div>
          <div style="text-align:right">
            ${tag(z.status)}
            <div class="mono-coord">${z.risk_score ?? '—'}</div>
          </div>
        </div>`
      )
      .join('');
    $$('[data-jump-zone]').forEach((el) => {
      el.onclick = () => {
        selectZone(el.dataset.jumpZone, { scrollDetail: true });
        document.getElementById('command')?.scrollIntoView({ behavior: motionPaused ? 'auto' : 'smooth' });
      };
      el.onkeydown = (k) => k.key === 'Enter' && el.click();
    });

    renderPriorityList();
    window.BhushaktiEarth3D?.setZones(Z);

    if (map2d) {
      Object.values(markers2d).forEach((m) => map2d.removeLayer(m));
      markers2d = {};
      Z.forEach((z) => {
        const m = L.circleMarker([z.lat, z.lon], {
          radius: z.risk_score >= 75 ? 10 : z.risk_score >= 25 ? 8.5 : 6.8,
          color: '#161615',
          weight: 1.75,
          fillColor: COL[z.status] || '#64748b',
          fillOpacity: 0.92,
        })
          .addTo(map2d)
          .bindPopup(
            `<b>${esc(z.name)}</b><br>${esc(z.state)}<br>Score ${z.risk_score ?? 'unavailable'} · ${esc(z.status)}<br>
             <button type="button" onclick="selectZone('${esc(z.id)}',{scrollDetail:true})">Details</button>
             <button type="button" onclick="inspectZone3D('${esc(z.id)}','terrain3d')">3D Earth</button>
             <button type="button" onclick="jumpToWeather('${esc(z.id)}')">Weather</button>`
          );
        m.on('click', () => selectZone(z.id, { fly: false }));
        markers2d[z.id] = m;
      });
    }

    drawAlerts();
    $('#sourceErrors').hidden = !d.errors?.length;
    $('#sourceErrors').textContent = d.errors?.length ? 'Source issues: ' + d.errors.map((e) => `${e.source}: ${e.error}`).join(' | ') : '';

    if (!selected && Z.length) {
      selectZone(Z[0].id, { fly: false, scrollDetail: false, syncWeather: false });
    }
  } catch (e) {
    $('#priority').innerHTML = `<p class="notice">Cannot reach API: ${esc(e.message)}. Start the backend with run.ps1 or run.bat.</p>`;
    $('#liveBadge').className = 'badge stale';
    $('#liveBadge').innerHTML = '<span class="pulse-dot"></span><span>API offline</span>';
  }
}

// =========================================================================
// 4. ALL-LOCATIONS WEATHER SERIES (#telemetry: Single / Compare / All-30 Ranked)
// =========================================================================
function getAllTelemetryLocations() {
  const customList = Object.values(customTelemetry).map((c) => ({
    id: c.zone_id,
    name: `${c.zone} (Custom)`,
    state: 'Custom check',
    region: 'Custom lookup',
    risk_score: c.risk_score,
    status: c.status || 'Low',
    rainfall_24h: c.summary?.rainfall_24h,
    antecedent_rainfall_7d: c.summary?.antecedent_rainfall_7d,
    soil_moisture: c.summary?.soil_moisture,
    peak_hourly_rain: c.hourly?.precipitation?.length ? Math.max(...c.hourly.precipitation.filter(Number.isFinite)) : null,
  }));
  const all = [...customList, ...teleZones];
  return all.sort((a, b) => {
    if (telemetrySortBy === 'rain7d') return (b.antecedent_rainfall_7d ?? -1) - (a.antecedent_rainfall_7d ?? -1);
    if (telemetrySortBy === 'rain24h') return (b.rainfall_24h ?? -1) - (a.rainfall_24h ?? -1);
    if (telemetrySortBy === 'moisture') return (b.soil_moisture ?? -1) - (a.soil_moisture ?? -1);
    if (telemetrySortBy === 'name') return String(a.name).localeCompare(String(b.name));
    return (b.risk_score ?? -1) - (a.risk_score ?? -1);
  });
}

function updateActiveTelemetryCardStyles() {
  const sel = $('#telemetryZoneSelect');
  if (sel && activeTeleZoneId && sel.value !== activeTeleZoneId) {
    sel.value = activeTeleZoneId;
  }
  $$('#telemetryLocationGrid .tele-loc-card').forEach((card) => {
    const id = card.dataset.teleId;
    card.classList.toggle('active', telemetryViewMode === 'single' && id === activeTeleZoneId);
    const idx = compareZoneIds.indexOf(id);
    card.classList.toggle('comparing', idx !== -1);
    const btn = card.querySelector('.tele-compare-toggle');
    if (btn) {
      btn.classList.toggle('added', idx !== -1);
      btn.textContent = idx !== -1 ? '✓ Comparing' : '+ Compare';
    }
  });
  renderCompareChips();
}

function renderCompareChips() {
  const barEl = $('#teleCompareBar');
  const chipsEl = $('#teleCompareChips');
  if (!barEl || !chipsEl) return;
  barEl.hidden = telemetryViewMode !== 'compare';
  if (telemetryViewMode !== 'compare') return;

  const allMap = Object.fromEntries(getAllTelemetryLocations().map((z) => [z.id, z]));
  if (!compareZoneIds.length) {
    chipsEl.innerHTML = 'Select up to 5 corridors below (or click <b>Compare Top 4 Rain</b>) to overlay their 168-hour curves.';
    return;
  }
  chipsEl.innerHTML = compareZoneIds
    .map((id, idx) => {
      const z = allMap[id];
      const color = COMPARE_PALETTE[idx % COMPARE_PALETTE.length];
      return `<span class="compare-chip"><i style="background:${color}"></i>${esc(z?.name || id)}<button type="button" data-remove-compare="${esc(id)}" aria-label="Remove ${esc(z?.name || id)}">×</button></span>`;
    })
    .join('');

  $$('[data-remove-compare]').forEach((btn) => {
    btn.onclick = () => toggleCompareZone(btn.dataset.removeCompare);
  });
}

function renderTelemetrySelectorAndGrid() {
  const q = ($('#telemetryZoneSearch')?.value || '').trim().toLowerCase();
  const all = getAllTelemetryLocations();
  const filtered = all.filter((z) => !q || `${z.name} ${z.state} ${z.region || ''}`.toLowerCase().includes(q));

  const sel = $('#telemetryZoneSelect');
  if (sel) {
    sel.innerHTML = filtered.length
      ? filtered
          .map(
            (z) =>
              `<option value="${esc(z.id)}" ${z.id === activeTeleZoneId ? 'selected' : ''}>${esc(z.name)} (${esc(z.state)}) — Score ${
                z.risk_score ?? '—'
              } · 7d ${fmt(z.antecedent_rainfall_7d, 'mm')}</option>`
          )
          .join('')
      : '<option value="">No matching locations</option>';
  }

  $('#telemetryGridCount').textContent = `${filtered.length} of ${all.length} locations`;
  const grid = $('#telemetryLocationGrid');
  if (grid) {
    grid.innerHTML = filtered.length
      ? filtered
          .map((z) => {
            const isComp = compareZoneIds.includes(z.id);
            const isAct = telemetryViewMode === 'single' && z.id === activeTeleZoneId;
            return `<div class="tele-loc-card ${isAct ? 'active' : ''} ${isComp ? 'comparing' : ''}" data-tele-id="${esc(z.id)}" role="button" tabindex="0">
              <div class="card-head" style="margin-bottom:0">
                <div>
                  <strong>${esc(z.name)}</strong>
                  <div class="muted small">${esc(z.state)}</div>
                </div>
                ${tag(z.status || statusOf(z.risk_score))}
              </div>
              <div class="tele-loc-metrics">
                <span>24h: ${fmt(z.rainfall_24h, 'mm')}</span>
                <span>7d: ${fmt(z.antecedent_rainfall_7d, 'mm')}</span>
                <span>Wet: ${fmt(z.soil_moisture, '%')}</span>
              </div>
              <div class="tele-loc-footer">
                <span class="mono-coord">Score ${z.risk_score ?? '—'}</span>
                <button type="button" class="tele-compare-toggle ${isComp ? 'added' : ''}" data-toggle-compare="${esc(z.id)}">${
                  isComp ? '✓ Comparing' : '+ Compare'
                }</button>
              </div>
            </div>`;
          })
          .join('')
      : '<p class="muted">No locations match your filter.</p>';

    $$('#telemetryLocationGrid .tele-loc-card').forEach((card) => {
      card.onclick = (e) => {
        const cmpBtn = e.target.closest('[data-toggle-compare]');
        if (cmpBtn) {
          e.stopPropagation();
          toggleCompareZone(cmpBtn.dataset.toggleCompare, true);
          return;
        }
        const id = card.dataset.teleId;
        if (telemetryViewMode === 'compare') {
          toggleCompareZone(id, false);
        } else {
          setTelemetryViewMode('single', { render: false });
          loadTelemetry(id);
        }
      };
      card.onkeydown = (k) => k.key === 'Enter' && card.click();
    });
  }
  renderCompareChips();
}

function toggleCompareZone(id, autoSwitchToCompare = false) {
  const idx = compareZoneIds.indexOf(id);
  if (idx !== -1) {
    compareZoneIds.splice(idx, 1);
  } else {
    if (compareZoneIds.length >= 5) {
      toast('Compare mode overlays up to 5 corridors at once. Remove one first.');
      return;
    }
    compareZoneIds.push(id);
  }
  if (autoSwitchToCompare && compareZoneIds.length >= 1 && telemetryViewMode !== 'compare') {
    setTelemetryViewMode('compare', { render: false });
  }
  updateActiveTelemetryCardStyles();
  if (telemetryViewMode === 'compare') {
    loadMultiCompareTelemetry();
  }
}

function setTelemetryViewMode(mode, opts = { render: true }) {
  telemetryViewMode = mode;
  $$('#teleModeSwitch .map-toggle-btn').forEach((b) => b.classList.toggle('active', b.dataset.teleMode === mode));
  $$('#telemetry .chart-box').forEach((box) => box.classList.toggle('all30-tall', mode === 'all30'));

  const zoneSelectCtrl = $('#telemetryZoneSelectControl');
  if (zoneSelectCtrl) zoneSelectCtrl.hidden = mode === 'all30';
  const summaryEl = $('#teleAll30Summary');
  if (summaryEl) summaryEl.hidden = mode !== 'all30';
  const tableEl = $('#teleAll30TableWrap');
  if (tableEl) tableEl.hidden = mode !== 'all30';

  const hint = $('#telemetryGridHint');
  if (hint) {
    hint.textContent =
      mode === 'compare'
        ? 'Compare mode active: click up to 5 location cards below to overlay their 168-hour rainfall & soil moisture curves.'
        : mode === 'all30'
        ? 'All-30 Ranked mode active: both horizontal charts and the comparison matrix above share the active sort order. Click any row or bar to drill into its 168-hour curve.'
        : 'Click any location card to inspect its 168-hour rainfall & moisture series, or click "+ Compare" to overlay multiple corridors.';
  }

  updateActiveTelemetryCardStyles();
  if (opts.render !== false) refreshTelemetryView();
}

async function initTelemetryZones() {
  try {
    const res = await api('/api/v1/telemetry/zones');
    teleZones = res.zones || [];
    if (!activeTeleZoneId && teleZones.length) {
      activeTeleZoneId = teleZones[0].id;
    }
    renderTelemetrySelectorAndGrid();
  } catch (err) {
    $('#teleNote').textContent = `Could not load location list: ${err.message}`;
  }
}

function destroyCharts() {
  charts.forEach((c) => c.destroy());
  charts = [];
}

function lightScaleOptions(opts = {}) {
  return {
    ticks: { color: '#5c5751', ...(opts.ticks || {}) },
    grid: { color: 'rgba(22, 22, 21, 0.08)', ...(opts.grid || {}) },
    ...(opts.extra || {}),
  };
}

function drawTelemetrySeries(t) {
  if (!t || !t.live) {
    $('#teleNote').textContent = t?.note || 'No cached live weather yet.';
    $('#rainNote').textContent = '';
    return;
  }
  activeTeleZoneId = t.zone_id || activeTeleZoneId;
  updateActiveTelemetryCardStyles();

  $('#rainChartHeading').textContent = 'Hourly Rainfall (mm/hr)';
  $('#soilChartHeading').textContent = 'Surface Volumetric Moisture (% vol)';
  $('#teleNote').textContent = `${t.zone}${t.state ? ` (${t.state})` : ''} · ${t.source} · series ends ${t.series_end_local} · retrieved ${t.retrieved_at}`;
  $('#rainZoneBadge').textContent = t.zone;
  $('#soilZoneBadge').textContent = t.zone;

  const s = t.summary || {};
  $('#telemetrySummaryKpis').innerHTML = [
    ['24h Rain', fmt(s.rainfall_24h, ' mm')],
    ['7d Rain', fmt(s.antecedent_rainfall_7d, ' mm')],
    ['Moisture', fmt(s.soil_moisture, '%')],
    ['Score', t.risk_score ?? '—'],
  ]
    .map(([l, v]) => `<div class="mini-kpi"><span>${l}</span><b>${v}</b></div>`)
    .join('');

  destroyCharts();
  const h = t.hourly || { time: [], precipitation: [], soil_moisture_0_to_7cm: [] };
  const rainValues = (h.precipitation || []).filter(Number.isFinite);
  $('#rainNote').textContent = !rainValues.length
    ? 'Rainfall values are unavailable for this series.'
    : Math.max(...rainValues) === 0
    ? 'No modeled precipitation in this 7-day window; the flat zero line represents valid model data.'
    : `Peak hourly rate: ${Math.max(...rainValues).toFixed(2)} mm/hr over ${rainValues.length} hours.`;
  $('#soilNote').textContent = '0–7 cm weather-model volumetric soil moisture (not percent saturation).';

  if (typeof Chart !== 'undefined') {
    const mk = (id, label, data, color, fillRgba) =>
      new Chart($(id), {
        type: 'line',
        data: {
          labels: (h.time || []).map((x) => x.slice(5, 16).replace('T', ' ')),
          datasets: [
            {
              label,
              data,
              borderColor: color,
              backgroundColor: fillRgba,
              fill: true,
              tension: 0.28,
              pointRadius: 0,
              borderWidth: 2.2,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: 'index', intersect: false },
          plugins: { legend: { display: false } },
          scales: {
            x: lightScaleOptions({ ticks: { maxTicksLimit: 7 } }),
            y: lightScaleOptions({ extra: { beginAtZero: true } }),
          },
        },
      });
    charts = [
      mk('#rainChart', 'Rainfall (mm/hr)', h.precipitation, '#0284c7', 'rgba(2, 132, 199, 0.14)'),
      mk(
        '#soilChart',
        'Moisture (% vol)',
        (h.soil_moisture_0_to_7cm || []).map((v) => (v == null ? null : +(v * 100).toFixed(2))),
        '#0f766e',
        'rgba(15, 118, 110, 0.14)'
      ),
    ];
  }

  $('#sensorTelemetry').innerHTML = (t.sensor_readings || []).length
    ? `<div class="panel glass-panel mt-sm"><h3>Fresh sensor readings assigned to ${esc(t.zone)}</h3>` +
      t.sensor_readings.map((x) => `<div class="driver"><span>${esc(x.name)} · ${esc(x.metric)}: ${x.value} ${esc(x.unit)}</span><b>${age(x.age_seconds)}</b></div>`).join('') +
      '</div>'
    : '';
}

async function loadMultiCompareTelemetry() {
  if (!teleZones.length) await initTelemetryZones();
  if (!compareZoneIds.length) {
    const top = [...teleZones]
      .sort((a, b) => (b.antecedent_rainfall_7d || 0) - (a.antecedent_rainfall_7d || 0))
      .slice(0, 3)
      .map((z) => z.id);
    compareZoneIds = top;
    updateActiveTelemetryCardStyles();
  }
  const serverIds = compareZoneIds.filter((id) => !customTelemetry[id]);
  let payloads = [];
  try {
    if (serverIds.length) {
      const res = await api('/api/v1/telemetry/batch?zone_ids=' + encodeURIComponent(serverIds.join(',')));
      payloads = res.series || [];
    }
    compareZoneIds.forEach((id) => {
      if (customTelemetry[id]) payloads.push(customTelemetry[id]);
    });
    const mapById = Object.fromEntries(payloads.map((p) => [p.zone_id, p]));
    const ordered = compareZoneIds.map((id) => mapById[id]).filter(Boolean);
    if (!ordered.length) return;

    $('#rainChartHeading').textContent = `Hourly Rainfall Overlay (${ordered.length} Corridors)`;
    $('#soilChartHeading').textContent = `Surface Moisture Overlay (${ordered.length} Corridors)`;
    $('#rainZoneBadge').textContent = `${ordered.length} Compared`;
    $('#soilZoneBadge').textContent = `${ordered.length} Compared`;
    $('#teleNote').textContent = `Overlaying 168-hour Open-Meteo series across ${ordered.map((p) => p.zone).join(' · ')}`;
    $('#rainNote').textContent = 'Comparing hourly precipitation (mm/hr) simultaneously across selected corridors.';
    $('#soilNote').textContent = 'Comparing 0–7 cm volumetric soil moisture (% vol) across selected corridors.';

    const max7d = Math.max(...ordered.map((p) => p.summary?.antecedent_rainfall_7d ?? 0));
    const maxWet = Math.max(...ordered.map((p) => p.summary?.soil_moisture ?? 0));
    const maxScore = Math.max(...ordered.map((p) => p.risk_score ?? 0));
    $('#telemetrySummaryKpis').innerHTML = [
      ['Compared', ordered.length],
      ['Peak 7d Rain', `${max7d.toFixed(1)} mm`],
      ['Peak Moisture', `${maxWet.toFixed(1)}%`],
      ['Peak Score', maxScore.toFixed(1)],
    ]
      .map(([l, v]) => `<div class="mini-kpi"><span>${l}</span><b>${v}</b></div>`)
      .join('');

    destroyCharts();
    const labels = (ordered[0].hourly?.time || []).map((x) => x.slice(5, 16).replace('T', ' '));
    if (typeof Chart !== 'undefined') {
      const opts = {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { display: true, labels: { color: '#161615', boxWidth: 12, font: { size: 11 } } } },
        scales: {
          x: lightScaleOptions({ ticks: { maxTicksLimit: 7 } }),
          y: lightScaleOptions({ extra: { beginAtZero: true } }),
        },
      };
      charts = [
        new Chart($('#rainChart'), {
          type: 'line',
          data: {
            labels,
            datasets: ordered.map((p, i) => ({
              label: p.zone,
              data: p.hourly?.precipitation || [],
              borderColor: COMPARE_PALETTE[i % COMPARE_PALETTE.length],
              backgroundColor: 'transparent',
              tension: 0.25,
              pointRadius: 0,
              borderWidth: 2.2,
            })),
          },
          options: opts,
        }),
        new Chart($('#soilChart'), {
          type: 'line',
          data: {
            labels,
            datasets: ordered.map((p, i) => ({
              label: p.zone,
              data: (p.hourly?.soil_moisture_0_to_7cm || []).map((v) => (v == null ? null : +(v * 100).toFixed(2))),
              borderColor: COMPARE_PALETTE[i % COMPARE_PALETTE.length],
              backgroundColor: 'transparent',
              tension: 0.25,
              pointRadius: 0,
              borderWidth: 2.2,
            })),
          },
          options: opts,
        }),
      ];
    }
    $('#sensorTelemetry').innerHTML = '';
  } catch (err) {
    $('#teleNote').textContent = `Compare error: ${err.message}`;
  }
}

async function renderAll30OverviewCharts() {
  if (!teleZones.length) await initTelemetryZones();
  const sorted = getAllTelemetryLocations();
  if (!sorted.length) return;

  const sortLabels = {
    risk: 'Screening Score (High → Low)',
    rain7d: '7-Day Antecedent Rainfall (High → Low)',
    rain24h: '24-Hour Rainfall (High → Low)',
    moisture: 'Surface Soil Moisture (High → Low)',
    name: 'Alphabetical (A → Z)',
  };

  const byRain = [...sorted].sort((a, b) => (b.antecedent_rainfall_7d ?? -1) - (a.antecedent_rainfall_7d ?? -1));
  const bySoil = [...sorted].sort((a, b) => (b.soil_moisture ?? -1) - (a.soil_moisture ?? -1));
  const byRisk = [...sorted].sort((a, b) => (b.risk_score ?? -1) - (a.risk_score ?? -1));
  const wettest = byRain[0];
  const dampest = bySoil[0];
  const topRisk = byRisk[0];
  const rainActiveCount = sorted.filter((z) => (z.antecedent_rainfall_7d ?? 0) > 0).length;
  const baselineText =
    rainActiveCount === 0
      ? `Dry baseline across all ${sorted.length} corridors (0 mm rainfall in the 7-day window); variations in screening score are driven by terrain slope, soil moisture, and drainage.`
      : `${rainActiveCount} of ${sorted.length} corridors recorded active rainfall over the last 7 days (${sorted.length - rainActiveCount} dry baseline).`;

  $('#rainChartHeading').textContent = `All ${sorted.length} Corridors — 24h & 7-Day Rainfall (mm)`;
  $('#soilChartHeading').textContent = `All ${sorted.length} Corridors — Surface Soil Moisture (% vol)`;
  $('#rainZoneBadge').textContent = `Sorted: ${sortLabels[telemetrySortBy] || 'Score'}`;
  $('#soilZoneBadge').textContent = `Sorted: ${sortLabels[telemetrySortBy] || 'Score'}`;
  $('#teleNote').textContent = `Pan-India ranked comparison across all ${sorted.length} corridors (${sortLabels[telemetrySortBy]}). Click any bar or table row to inspect its 168-hour curve.`;
  $('#rainNote').textContent = 'Horizontal bars compare 24-hour (blue) and 7-day total rainfall (copper-amber) aligned row-for-row with the soil moisture chart.';
  $('#soilNote').textContent = 'Horizontal bars show 0–7 cm volumetric soil moisture (% vol), aligned in the exact same corridor rank order.';

  $('#telemetrySummaryKpis').innerHTML = [
    ['Corridors', sorted.length],
    ['Rain > 0 (7d)', `${rainActiveCount}/${sorted.length}`],
    ['Top 7d Rain', fmt(wettest?.antecedent_rainfall_7d, ' mm')],
    ['Top Moisture', fmt(dampest?.soil_moisture, '%')],
  ]
    .map(([l, v]) => `<div class="mini-kpi"><span>${l}</span><b>${v}</b></div>`)
    .join('');

  const summaryEl = $('#teleAll30Summary');
  if (summaryEl) {
    summaryEl.hidden = false;
    summaryEl.innerHTML = `<div class="all30-summary-head">
        <div>
          <h3>Pan-India All-30 Ranked Hydrology &amp; Moisture Overview</h3>
          <p>Both charts and the matrix below are aligned row-by-row using <strong>${esc(sortLabels[telemetrySortBy] || 'Risk Score')}</strong>. ${esc(baselineText)}</p>
        </div>
        <span class="badge live">${sorted.length} Monitored Corridors</span>
      </div>
      <div class="all30-summary-kpis">
        <div class="mini-kpi"><span>Active Rain (7d &gt; 0 mm)</span><b>${rainActiveCount} of ${sorted.length}</b></div>
        <div class="mini-kpi"><span>Wettest Corridor (7d)</span><b>${esc(wettest?.name || '—')} · ${fmt(wettest?.antecedent_rainfall_7d, ' mm')}</b></div>
        <div class="mini-kpi"><span>Highest Soil Moisture</span><b>${esc(dampest?.name || '—')} · ${fmt(dampest?.soil_moisture, '%')}</b></div>
        <div class="mini-kpi"><span>Highest Screening Score</span><b>${esc(topRisk?.name || '—')} · ${topRisk?.risk_score ?? '—'}</b></div>
      </div>
      <div class="all30-legend">
        <span><i class="dot" style="background:#0284c7"></i> 24h Rainfall (mm)</span>
        <span><i class="dot" style="background:#ea580c"></i> 7-Day Antecedent Rainfall (mm)</span>
        <span><i class="dot" style="background:#0f766e"></i> Soil Moisture &lt; 40% vol</span>
        <span><i class="dot" style="background:#b45309"></i> Elevated Soil Moisture ≥ 40% vol</span>
        <span class="muted small">Click any bar or click "View 168h" in the matrix to open its hourly time series.</span>
      </div>`;
  }

  const axisLabels = sorted.map(formatCorridorAxisLabel);

  destroyCharts();
  if (typeof Chart !== 'undefined') {
    const onBarClick = (_, els) => {
      if (els.length) {
        const target = sorted[els[0].index];
        if (target) {
          setTelemetryViewMode('single', { render: false });
          loadTelemetry(target.id);
        }
      }
    };
    const onBarHover = (evt, els) => {
      if (evt?.native?.target) evt.native.target.style.cursor = els.length ? 'pointer' : 'default';
    };

    charts = [
      new Chart($('#rainChart'), {
        type: 'bar',
        data: {
          labels: axisLabels,
          datasets: [
            {
              label: '7-Day Rain (mm)',
              data: sorted.map((z) => z.antecedent_rainfall_7d ?? 0),
              backgroundColor: 'rgba(234, 88, 12, 0.82)',
              borderRadius: 4,
              maxBarThickness: 11,
            },
            {
              label: '24h Rain (mm)',
              data: sorted.map((z) => z.rainfall_24h ?? 0),
              backgroundColor: 'rgba(2, 132, 199, 0.85)',
              borderRadius: 4,
              maxBarThickness: 11,
            },
          ],
        },
        options: {
          indexAxis: 'y',
          responsive: true,
          maintainAspectRatio: false,
          onClick: onBarClick,
          onHover: onBarHover,
          plugins: {
            legend: { display: true, labels: { color: '#161615', boxWidth: 12, font: { size: 11 } } },
          },
          scales: {
            x: lightScaleOptions({ extra: { beginAtZero: true } }),
            y: lightScaleOptions({
              ticks: { autoSkip: false, color: '#161615', font: { size: 11 } },
              grid: { display: false },
            }),
          },
        },
      }),
      new Chart($('#soilChart'), {
        type: 'bar',
        data: {
          labels: axisLabels,
          datasets: [
            {
              label: 'Surface Moisture (% vol)',
              data: sorted.map((z) => z.soil_moisture ?? 0),
              backgroundColor: sorted.map((z) => ((z.soil_moisture ?? 0) >= 40 ? 'rgba(180, 83, 9, 0.84)' : 'rgba(15, 118, 110, 0.80)')),
              borderRadius: 4,
              maxBarThickness: 15,
            },
          ],
        },
        options: {
          indexAxis: 'y',
          responsive: true,
          maintainAspectRatio: false,
          onClick: onBarClick,
          onHover: onBarHover,
          plugins: {
            legend: { display: true, labels: { color: '#161615', boxWidth: 12, font: { size: 11 } } },
          },
          scales: {
            x: lightScaleOptions({ extra: { beginAtZero: true, max: 100 } }),
            y: lightScaleOptions({
              ticks: { autoSkip: false, color: '#161615', font: { size: 11 } },
              grid: { display: false },
            }),
          },
        },
      }),
    ];
  }

  const tableWrap = $('#teleAll30TableWrap');
  if (tableWrap) {
    tableWrap.hidden = false;
    tableWrap.innerHTML = `<div class="card-head">
        <div>
          <h3>All-30 Ranked Comparison Matrix</h3>
          <p class="muted small">Sorted by ${esc(sortLabels[telemetrySortBy] || 'Score')} · click column headers to re-sort</p>
        </div>
        <span class="mono-coord">${sorted.length} rows</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Rank</th>
              <th data-sort-col="name" style="cursor:pointer">Corridor</th>
              <th>State</th>
              <th class="num" data-sort-col="rain24h" style="cursor:pointer">24h Rain</th>
              <th class="num" data-sort-col="rain7d" style="cursor:pointer">7d Rain</th>
              <th class="num" data-sort-col="moisture" style="cursor:pointer">Soil Moisture</th>
              <th class="num">Peak Hourly</th>
              <th class="num" data-sort-col="risk" style="cursor:pointer">Score</th>
              <th>Status</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            ${sorted
              .map(
                (z, i) => `<tr>
                  <td data-label="Rank" class="num">${i + 1}</td>
                  <th scope="row">${esc(z.name)}</th>
                  <td data-label="State">${esc(z.state)}</td>
                  <td data-label="24h Rain" class="num">${fmt(z.rainfall_24h, ' mm')}</td>
                  <td data-label="7d Rain" class="num">${fmt(z.antecedent_rainfall_7d, ' mm')}</td>
                  <td data-label="Soil Moisture" class="num">${fmt(z.soil_moisture, '%')}</td>
                  <td data-label="Peak Hourly" class="num">${fmt(z.peak_hourly_rain, ' mm/h')}</td>
                  <td data-label="Score" class="num">${z.risk_score ?? '—'}</td>
                  <td data-label="Status">${tag(z.status || statusOf(z.risk_score))}</td>
                  <td data-label="Action"><button type="button" class="btn-glass btn-xs" onclick="jumpToWeather('${esc(z.id)}')">View 168h</button></td>
                </tr>`
              )
              .join('')}
          </tbody>
        </table>
      </div>`;

    $$('#teleAll30TableWrap [data-sort-col]').forEach((th) => {
      th.onclick = () => {
        telemetrySortBy = th.dataset.sortCol;
        if ($('#telemetrySortSelect')) $('#telemetrySortSelect').value = telemetrySortBy;
        renderTelemetrySelectorAndGrid();
        renderAll30OverviewCharts();
      };
    });
  }

  $('#sensorTelemetry').innerHTML = '';
}

async function loadTelemetry(zoneId = null) {
  try {
    if (!teleZones.length) await initTelemetryZones();
    if (zoneId && customTelemetry[zoneId]) {
      drawTelemetrySeries(customTelemetry[zoneId]);
      return;
    }
    const qs = zoneId ? `?zone_id=${encodeURIComponent(zoneId)}` : '';
    const t = await api('/api/v1/telemetry' + qs);
    drawTelemetrySeries(t);
  } catch (e) {
    $('#teleNote').textContent = e.message;
  }
}

function refreshTelemetryView() {
  if (telemetryViewMode === 'compare') return loadMultiCompareTelemetry();
  if (telemetryViewMode === 'all30') return renderAll30OverviewCharts();
  return loadTelemetry(activeTeleZoneId);
}

// =========================================================================
// 5. LOCATION CHECK, SIMULATOR, ALERTS, OFFICIAL FEEDS, SENSORS, REPORTS
// =========================================================================
function renderNasaAndIsroContextHTML(r) {
  const cards = [];
  const power = r.nasa?.power;
  if (power) {
    cards.push(`<div class="earth-context-card">
      <h4>NASA POWER Hydrology</h4>
      ${
        power.available
          ? `<p class="small">Latest (${esc(power.latest_date || '—')}): <b>${fmt(power.precip_latest_mm_day, ' mm/day')}</b> · 7d: <b>${fmt(power.precip_7d_mm, ' mm')}</b></p>
             <p class="small">Surface wetness: <b>${fmt(power.surface_wetness_pct, '%')}</b> · Root wetness: <b>${fmt(power.root_wetness_pct, '%')}</b></p>
             <p class="muted small">${esc(power.note || '')}</p>`
          : `<p class="muted small">${esc(power.error || 'Unavailable')}</p>`
      }
    </div>`);
  }

  const eonet = r.nasa?.eonet;
  if (eonet) {
    const topEvents = (eonet.events || []).slice(0, 3);
    cards.push(`<div class="earth-context-card">
      <h4>NASA EONET v3 Events</h4>
      ${
        eonet.available
          ? `<p class="small"><b>${eonet.nearby_count ?? 0}</b> open events near India / 1,200 km</p>
             ${
               topEvents.length
                 ? topEvents
                     .map((ev) => `<div class="small">${esc(ev.title)} · ${ev.distance_km} km ${ev.link ? `<a href="${esc(ev.link)}" target="_blank" rel="noopener">↗</a>` : ''}</div>`)
                     .join('')
                 : `<p class="muted small">No open EONET hazards nearby.</p>`
             }`
          : `<p class="muted small">${esc(eonet.error || 'Unavailable')}</p>`
      }
    </div>`);
  }

  const isroInv = r.isro?.landslide_inventory;
  if (isroInv) {
    const sampleFeats = (isroInv.features || []).slice(0, 2);
    cards.push(`<div class="earth-context-card">
      <h4>ISRO / NRSC Bhuvan Context</h4>
      <p class="small">State: <b>${esc(isroInv.state || r.isro?.state || 'Regional')}</b> · Layer: <code>${esc(isroInv.layer || '—')}</code></p>
      ${
        isroInv.available
          ? `<p class="small">Nearby Bhuvan records: <b>${isroInv.feature_count ?? 0}</b></p>
             ${sampleFeats
               .map((f) => {
                 const summary = Object.entries(f.properties || {})
                   .slice(0, 3)
                   .map(([k, v]) => `${k}: ${v}`)
                   .join(' · ');
                 return summary ? `<div class="muted small">${esc(summary)}</div>` : '';
               })
               .join('')}`
          : `<p class="muted small">${esc(isroInv.error || 'WMS metadata ready; live query unavailable')}</p>`
      }
      <p class="small mt-xs"><a href="${esc(isroInv.source_url || 'https://bhuvan-app1.nrsc.gov.in/disaster/disaster.php?id=landslide')}" target="_blank" rel="noopener">Bhuvan Landslide Portal ↗</a> · <a href="https://www.mosdac.gov.in/" target="_blank" rel="noopener">MOSDAC ↗</a></p>
    </div>`);
  }

  const earthdataObs = (r.nasa?.observations || []).filter((o) => o.product !== 'NASA POWER' && o.product !== 'NASA EONET v3');
  if (earthdataObs.length) {
    cards.push(`<div class="earth-context-card">
      <h4>Optional NASA Earthdata</h4>
      ${earthdataObs
        .map((o) =>
          o.available
            ? `<p class="small"><b>${esc(o.observation)}</b>: ${o.value} ${esc(o.unit)}</p>`
            : `<p class="muted small"><b>${esc(o.product)}</b>: ${esc(o.error)}</p>`
        )
        .join('')}
    </div>`);
  }

  return cards.length ? `<h3 class="mt-sm">NASA &amp; ISRO Satellite Context</h3><div class="earth-context-grid">${cards.join('')}</div>` : '';
}

async function assessLocation(loc) {
  $('#locationResult').innerHTML = '<div class="empty"><p>Fetching live weather, SRTM terrain, ISRO Bhuvan inventory, NASA POWER &amp; EONET, and USGS earthquakes…</p></div>';
  try {
    const r = await post('/api/v1/assess-location', loc);
    let extra = '';
    const customId = `custom:${r.lat.toFixed(3)},${r.lon.toFixed(3)}`;
    if (r.weather) {
      customTelemetry[customId] = {
        live: true,
        zone_id: customId,
        zone: r.name,
        state: r.isro?.state || 'Custom lookup',
        risk_score: r.risk_score,
        status: r.status,
        source: r.weather.source,
        retrieved_at: r.weather.retrieved_at,
        series_end_local: r.weather.series_end_local,
        hourly: r.weather.hourly,
        summary: {
          rainfall_24h: r.weather.rainfall_24h,
          antecedent_rainfall_7d: r.weather.antecedent_rainfall_7d,
          soil_moisture: r.weather.soil_moisture,
          model_elevation: r.weather.model_elevation,
        },
        sensor_readings: [],
      };
      renderTelemetrySelectorAndGrid();
      extra += `<p class="muted small mt-xs">Weather retrieved ${esc(r.weather.retrieved_at)} · series ends ${esc(r.weather.series_end_local)}<br>${esc(r.weather.source)}</p>`;
    }
    if (r.terrain) extra += `<p class="muted small">${esc(r.terrain.source || '')} ${esc(r.terrain.limitations || '')}</p>`;
    extra += renderNasaAndIsroContextHTML(r);
    if (r.errors?.length) extra += `<p class="notice mt-xs">${r.errors.map((e) => esc(e.source + ': ' + e.error)).join('<br>')}</p>`;

    const customWeatherId = r.weather ? customId : '';
    $('#locationResult').innerHTML = `<div class="card-head">
        <div>
          <h3>${esc(r.name)}</h3>
          <span class="mono-coord">${r.lat.toFixed(4)}°N, ${r.lon.toFixed(4)}°E</span>
        </div>
        <div class="button-row" style="margin-top:0">
          <a class="btn-glass btn-xs" href="${googleMaps3DUrl(r.lat, r.lon)}" target="_blank" rel="noopener">Google Maps 3D ↗</a>
          <a class="btn-glass btn-xs" href="${googleEarth3DUrl(r.lat, r.lon, r.terrain?.elevation)}" target="_blank" rel="noopener">Google Earth 3D ↗</a>
          <button type="button" class="btn-glass btn-xs" id="custom3DMeshBtn">3D Earth View</button>
          <button type="button" class="btn-glass btn-xs" id="customGoogle3DBtn">Embed Google 3D</button>
          ${customWeatherId ? `<button type="button" class="btn-primary btn-xs" id="customWeatherBtn">Weather Series →</button>` : ''}
        </div>
      </div>
      ${assessmentHTML(r)}
      ${extra}`;

    const lockCustomSelection = () => {
      selected = {
        id: customId,
        name: r.name,
        state: r.isro?.state || 'Custom lookup',
        region: 'Custom coordinate',
        lat: r.lat,
        lon: r.lon,
        risk_score: r.risk_score,
        status: r.status,
        terrain: r.terrain,
      };
      $('#gmapsDirectLink').href = googleMaps3DUrl(r.lat, r.lon);
      $('#gearthDirectLink').href = googleEarth3DUrl(r.lat, r.lon, r.terrain?.elevation);
      if (map2d) {
        if (customMarker2d) map2d.removeLayer(customMarker2d);
        customMarker2d = L.circleMarker([r.lat, r.lon], {
          radius: 9,
          color: '#161615',
          weight: 2.2,
          fillColor: COL[r.status] || '#0f766e',
          fillOpacity: 0.92,
        })
          .addTo(map2d)
          .bindPopup(`<b>${esc(r.name)}</b><br>Custom lookup · Score ${r.risk_score ?? '—'}`);
        map2d.flyTo([r.lat, r.lon], 10, { duration: 0.9 });
      }
    };

    $('#custom3DMeshBtn')?.addEventListener('click', () => {
      lockCustomSelection();
      switchMapMode('terrain3d');
      document.getElementById('command')?.scrollIntoView({ behavior: motionPaused ? 'auto' : 'smooth' });
    });
    $('#customGoogle3DBtn')?.addEventListener('click', () => {
      lockCustomSelection();
      switchMapMode('google3d');
      document.getElementById('command')?.scrollIntoView({ behavior: motionPaused ? 'auto' : 'smooth' });
    });
    $('#customWeatherBtn')?.addEventListener('click', () => jumpToWeather(customWeatherId));
  } catch (e) {
    $('#locationResult').innerHTML = `<p class="notice">${esc(e.message)}</p>`;
  }
}

function drawAlerts() {
  const a = Z.filter((z) => z.risk_score >= 50);
  $('#alertList').innerHTML = a.length
    ? a
        .map(
          (z) => `<div class="panel glass-panel"><div class="card-head"><b>${esc(z.name)}</b>${tag(z.status)}</div>${bar(z.risk_score)}
          <p class="muted small">${esc(z.state)} · score ${z.risk_score} · ${age(z.cache_age_seconds)}</p>
          <div class="button-row">
            <button type="button" class="btn-glass btn-sm" data-ack="${esc(z.id)}" ${acks[z.id] ? 'disabled' : ''}>${acks[z.id] ? 'Reviewed locally' : 'Acknowledge locally'}</button>
            <button type="button" class="btn-primary btn-sm" data-dispatch="${esc(z.id)}">Send configured alert</button>
          </div></div>`
        )
        .join('')
    : '<div class="panel glass-panel empty"><p>No reference points currently in Warning/Critical bands (≥50).</p></div>';

  $$('[data-ack]').forEach(
    (b) =>
      (b.onclick = async () => {
        try {
          await post(`/api/v1/alerts/${b.dataset.ack}/acknowledge`, { note: 'Reviewed in local dashboard' });
          acks[b.dataset.ack] = true;
          drawAlerts();
          toast('Saved local review.');
        } catch (e) {
          toast(e.message);
        }
      })
  );
  $$('[data-dispatch]').forEach(
    (b) =>
      (b.onclick = async () => {
        b.disabled = true;
        try {
          const r = await post(`/api/v1/alerts/${b.dataset.dispatch}/dispatch`, {});
          toast(`Recorded ${r.deliveries.length} delivery attempts.`);
          loadDeliveries();
        } catch (e) {
          toast(e.message);
        } finally {
          b.disabled = false;
        }
      })
  );
}

async function loadDeliveries() {
  try {
    const d = await api('/api/v1/alerts/deliveries');
    $('#deliveryStatus').textContent = d.configuration.note;
    $('#deliveryList').innerHTML = d.deliveries.length
      ? d.deliveries
          .map(
            (x) => `<div class="panel glass-panel"><b>${esc(x.channel)}</b> <span class="badge ${x.status === 'sent' ? 'live' : 'stale'}">${esc(x.status)}</span>
            <p class="muted small">${esc(x.zone_id)} · ${esc(x.created_at)}</p>${x.detail ? `<p>${esc(x.detail)}</p>` : ''}</div>`
          )
          .join('')
      : '<div class="panel glass-panel empty"><p>No delivery attempts recorded.</p></div>';
  } catch (e) {
    $('#deliveryStatus').textContent = e.message;
  }
}

// Client fallback language detector only used if backend items lack language tag
function detectClientLanguage(text) {
  if (!text) return 'English';
  if (/[\u0D00-\u0D7F]/.test(text)) return 'Malayalam';
  if (/[\u0B80-\u0BFF]/.test(text)) return 'Tamil';
  if (/[\u0C00-\u0C7F]/.test(text)) return 'Telugu';
  if (/[\u0C80-\u0CFF]/.test(text)) return 'Kannada';
  if (/[\u0980-\u09FF]/.test(text)) return /[\u09F0\u09F1]/.test(text) ? 'Assamese' : 'Bengali';
  if (/[\u0A80-\u0AFF]/.test(text)) return 'Gujarati';
  if (/[\u0B00-\u0B7F]/.test(text)) return 'Odia';
  if (/[\u0A00-\u0A7F]/.test(text)) return 'Punjabi';
  if (/[\u0900-\u097F]/.test(text)) {
    return /(पुढील|तासांत|जिल्ह्यात|पावसाच्या|आणि|आहे|नाही)/.test(text) ? 'Marathi' : 'Hindi';
  }
  return 'English';
}

function populateOfficialLanguageSelector() {
  const sel = $('#officialLanguageSelect');
  if (!sel) return;

  const langList = officialLanguages.length
    ? officialLanguages
    : (() => {
        const counts = new Map();
        officialItems.forEach((item) => {
          const lang = item.language || detectClientLanguage(`${item.title || ''} ${item.summary || ''}`);
          counts.set(lang, (counts.get(lang) || 0) + 1);
        });
        return [...counts.entries()]
          .map(([language, count]) => ({ language, count }))
          .sort((a, b) => b.count - a.count || a.language.localeCompare(b.language));
      })();

  const hasEnglish = langList.some((x) => x.language === 'English');
  const options = [];
  if (!hasEnglish) {
    options.push('<option value="English">English only (0)</option>');
  }
  langList.forEach((l) => {
    const label = l.language === 'English' ? `English only (${l.count})` : `${l.language} (${l.count})`;
    options.push(`<option value="${esc(l.language)}">${esc(label)}</option>`);
  });
  options.push(`<option value="ALL">All languages (${officialItems.length})</option>`);

  sel.innerHTML = options.join('');
  if (![...sel.options].some((o) => o.value === selectedOfficialLang)) {
    selectedOfficialLang = 'English';
  }
  sel.value = selectedOfficialLang;
}

function formatOfficialTimestamp(ts) {
  if (!ts) return 'never';
  const d = new Date(ts);
  return Number.isNaN(d.getTime()) ? String(ts) : d.toLocaleString();
}

function renderOfficialList() {
  const q = ($('#officialFilterInput')?.value || '').trim().toLowerCase();
  const list = $('#officialList');

  const langFiltered =
    selectedOfficialLang === 'ALL'
      ? officialItems
      : officialItems.filter((x) => (x.language || detectClientLanguage(`${x.title || ''} ${x.summary || ''}`)) === selectedOfficialLang);

  const keywordMatched = langFiltered.filter(
    (x) => !q || `${x.title} ${x.source} ${x.area || ''} ${x.summary || ''}`.toLowerCase().includes(q)
  );
  const shown = keywordMatched.slice(0, 36);

  const langBadge = $('#officialLangBadge');
  if (langBadge) {
    langBadge.textContent =
      selectedOfficialLang === 'ALL' ? `All languages (${officialItems.length})` : `${selectedOfficialLang} only (${langFiltered.length})`;
  }

  const metaEl = $('#officialMeta');
  if (metaEl) {
    metaEl.hidden = false;
    if (!officialMetaState.live) {
      metaEl.textContent = 'Official feed ingestion is disabled by configuration.';
    } else {
      const langLabel = selectedOfficialLang === 'ALL' ? 'alerts' : `${selectedOfficialLang} alerts`;
      const errNote = officialMetaState.errors?.length
        ? 'Some sources had errors: ' + officialMetaState.errors.map((x) => x.source).join(', ')
        : 'All configured feeds responded.';
      metaEl.textContent = `Showing ${shown.length} of ${keywordMatched.length} ${langLabel} (${officialItems.length} total cached) · Updated ${formatOfficialTimestamp(
        officialMetaState.updated_at
      )} · ${errNote}`;
    }
  }

  list.innerHTML = shown.length
    ? shown
        .map(
          (x) => `<div class="panel glass-panel">
            <div class="card-head"><b>${esc(x.title)}</b><span class="badge live">${esc(x.language || 'English')}</span></div>
            <p class="muted small">${esc(x.source)}${x.area ? ' · ' + esc(x.area) : ''}${x.published_at ? ' · ' + esc(new Date(x.published_at).toLocaleString()) : ''}</p>
            ${x.summary ? `<p class="small">${esc(x.summary.slice(0, 260))}${x.summary.length > 260 ? '…' : ''}</p>` : ''}
            ${x.link ? `<a href="${esc(x.link)}" target="_blank" rel="noopener">Open official source ↗</a>` : ''}
          </div>`
        )
        .join('')
    : `<div class="panel glass-panel empty"><p>No matching ${selectedOfficialLang === 'ALL' ? '' : esc(selectedOfficialLang) + ' '}official feed items.</p></div>`;
}

async function loadOfficial(force = false) {
  try {
    if (force) {
      $('#officialRefresh').disabled = true;
      await post('/api/v1/official-alerts/refresh', {});
    }
    const d = await api('/api/v1/official-alerts');
    officialItems = d.items || [];
    officialLanguages = d.available_languages || [];
    officialMetaState = { live: d.live, updated_at: d.updated_at, errors: d.errors || [] };
    populateOfficialLanguageSelector();
    renderOfficialList();
  } catch (e) {
    $('#officialList').innerHTML = `<p class="notice">${esc(e.message)}</p>`;
  } finally {
    $('#officialRefresh').disabled = false;
  }
}

async function loadReports() {
  try {
    const d = await api('/api/v1/reports');
    $('#reportList').innerHTML = d.reports.length
      ? d.reports
          .map(
            (r) => `<div class="panel glass-panel"><div class="card-head"><b>${esc(r.zone)}</b>${tag(r.severity === 'High' ? 'Critical' : r.severity === 'Medium' ? 'Warning' : 'Low')}</div>
            <p>${esc(r.note)}</p><p class="muted small">${esc(r.reporter)} · ${esc(r.created_at)} UTC · unverified local report</p></div>`
          )
          .join('')
      : '<div class="panel glass-panel empty"><p>No local reports yet.</p></div>';
  } catch (e) {
    $('#reportList').innerHTML = `<p class="notice">${esc(e.message)}</p>`;
  }
}

async function loadSensors() {
  try {
    const d = await api('/api/v1/sensors');
    const opts = Z.map((z) => `<option value="${esc(z.id)}">${esc(z.name)} · ${esc(z.state)}</option>`).join('');
    if ($('#sensorZone') && !$('#sensorZone').options.length) {
      $('#sensorZone').innerHTML = '<option value="">Select a reference point</option>' + opts;
    }
    $('#readingSensor').innerHTML = d.sensors.length
      ? d.sensors.map((s) => `<option value="${esc(s.sensor_id)}">${esc(s.name)} (${esc(s.sensor_id)})</option>`).join('')
      : '<option value="">Register a sensor first</option>';
    $('#sensorList').innerHTML = d.sensors.length
      ? d.sensors.map(
            (s) => `<div class="panel glass-panel"><div class="card-head"><b>${esc(s.name)}</b><span class="badge live">${esc(s.sensor_type)}</span></div>
            <p class="muted small">${esc(s.sensor_id)} · ${esc(s.zone_id || 'coordinates not assigned')} · ${s.reading_count} readings</p>
            <p class="muted small">Latest: ${esc(s.latest_reading_at || 'none')}</p></div>`
          )
          .join('')
      : '<div class="panel glass-panel empty"><p>No sensors registered. Use the form above to add a physical sensor or gateway.</p></div>';
  } catch (e) {
    $('#sensorList').innerHTML = `<p class="notice">${esc(e.message)}</p>`;
  }
}

function renderSourceGroupHTML(title, entries, isOptional = false) {
  if (!entries.length) return '';
  return `<div class="source-group">
    <h4 class="source-group-title">${esc(title)}</h4>
    <div class="source-group-grid">
      ${entries
        .map((x) => {
          const active = isOptional ? Boolean(x.enabled) : x.enabled !== false;
          const badgeLabel = isOptional ? (active ? 'enabled' : 'disabled') : active ? x.status || 'live' : 'disabled';
          return `<div class="source-item">
            <b>${esc(x.name)}</b> <span class="badge ${active ? 'live' : 'neutral'}">${esc(badgeLabel)}</span>
            <p class="muted small">${esc(x.role || (isOptional ? 'Optional Earthdata adapter; context only, not blended into score.' : ''))}</p>
            ${x.url ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">Source documentation ↗</a>` : ''}
          </div>`;
        })
        .join('')}
    </div>
  </div>`;
}

async function loadSources() {
  try {
    const [m, s] = await Promise.all([api('/api/v1/predict/status'), api('/api/v1/sources')]);
    sourcesMeta = s;
    $('#modelMeta').innerHTML = `<p><b>${esc(m.model_type)}</b> · ${m.train_rows} synthetic train / ${m.test_rows} synthetic test rows</p>
      <p>MAE ${m.mae} · RMSE ${m.rmse} · R² ${m.r2}</p><p class="notice">${esc(m.note)}</p>`;

    const live = s.live_default || [];
    const core = live.filter((x) => x.category === 'core' || (!x.category && !/NASA|ISRO|IMD|NDMA|GSI/i.test(x.name)));
    const nasa = live.filter((x) => x.category === 'nasa' || (!x.category && /NASA/i.test(x.name)));
    const isro = live.filter((x) => x.category === 'isro' || (!x.category && /ISRO|Bhuvan|MOSDAC|Bhoonidhi/i.test(x.name)));
    const official = live.filter((x) => x.category === 'official' || (!x.category && /IMD|NDMA|GSI/i.test(x.name)));

    $('#sourceList').innerHTML =
      renderSourceGroupHTML('Core Environmental Feeds', core) +
      renderSourceGroupHTML('NASA Earth Observations', nasa) +
      renderSourceGroupHTML('ISRO / NRSC Bhuvan & MOSDAC', isro) +
      renderSourceGroupHTML('Official Indian Bulletins', official) +
      renderSourceGroupHTML('Optional Authenticated Adapters', s.optional || [], true);

    $('#deliveryConfig').textContent = s.delivery?.note || '';
  } catch (e) {
    $('#modelMeta').textContent = e.message;
  }
}

// --- Simulator Setup ---
const SIM_FIELDS = [
  ['rainfall_24h', '24-hour rainfall (mm)', 0, 500, 120],
  ['soil_moisture', 'Surface moisture proxy (% vol)', 0, 100, 40],
  ['slope_angle', 'Slope angle (°)', 0, 90, 35],
  ['seismic_activity', 'Earthquake context index (0–1)', 0, 1, 0.2, 0.01],
  ['vegetation_cover', 'Vegetation cover (%)', 0, 100, 50],
  ['drainage_density', 'Drainage density (km/km²)', 0, 10, 2.5, 0.1],
  ['antecedent_rainfall_7d', '7-day rainfall (mm)', 0, 1000, 250],
  ['elevation', 'Elevation (m)', 0, 9000, 1200],
];
const SIM_PRESETS = {
  calm: [0, 10, 5, 0, 95, 0.5, 0, 100],
  storm: [350, 85, 55, 0.8, 10, 7, 800, 3000],
};

function initSimulator() {
  const form = $('#simForm');
  if (!form) return;
  form.innerHTML = SIM_FIELDS.map(
    ([k, l, a, b, d, s]) => `<label>${l}: <b id="v_${k}">${d}</b><input type="range" id="${k}" min="${a}" max="${b}" step="${s || 1}" value="${d}"></label>`
  ).join('');
  SIM_FIELDS.forEach(([k]) => {
    $('#' + k).oninput = (e) => {
      $('#v_' + k).textContent = e.target.value;
    };
  });
  $$('[data-preset]').forEach((b) => {
    b.onclick = () => {
      SIM_FIELDS.forEach(([k], i) => {
        $('#' + k).value = SIM_PRESETS[b.dataset.preset][i];
        $('#v_' + k).textContent = $('#' + k).value;
      });
      simulate();
    };
  });
  $('#simulateBtn').onclick = simulate;
}

async function simulate() {
  const body = Object.fromEntries(SIM_FIELDS.map(([k]) => [k, +$('#' + k).value]));
  $('#simResult').innerHTML = '<div class="empty"><p>Estimating…</p></div>';
  try {
    const r = await post('/api/v1/predict/risk', body);
    simRiskFactor = (r.risk_score ?? 25) / 100;
    window.BhushaktiBg?.setRisk(simRiskFactor);
    const m = r.synthetic_model_comparison;
    $('#simResult').innerHTML =
      assessmentHTML(r) +
      `<h3 class="mt-sm">Synthetic XGBoost comparison</h3>
       <p>${m.available ? `Score ${m.risk_score} · <b>synthetic training only</b>` : esc(m.reason)}</p>
       <p class="muted small">${esc(m.note || '')}</p>`;
  } catch (e) {
    $('#simResult').innerHTML = `<p class="notice">${esc(e.message)}</p>`;
  }
}

// =========================================================================
// 6. WIRE EVENTS & BOOTSTRAP
// =========================================================================
function wireFormsAndFilters() {
  $('#refreshBtn').onclick = async () => {
    const b = $('#refreshBtn');
    b.disabled = true;
    b.querySelector('span').textContent = 'Refreshing…';
    try {
      const r = await post('/api/v1/refresh');
      await Promise.all([loadZones(), initTelemetryZones()]);
      await refreshTelemetryView();
      toast(r.errors?.length ? 'Refreshed with source issues; see overview.' : 'Live data refreshed across all 30 corridors.');
    } catch (e) {
      toast(e.message);
    } finally {
      b.disabled = false;
      b.querySelector('span').textContent = 'Refresh';
    }
  };

  $('#zoneSearchInput')?.addEventListener('input', renderPriorityList);
  $$('#bandFilterPills .pill-chip').forEach((btn) => {
    btn.onclick = () => {
      activeBandFilter = btn.dataset.band;
      $$('#bandFilterPills .pill-chip').forEach((x) => x.classList.toggle('active', x === btn));
      renderPriorityList();
    };
  });

  // Weather Series controls (Single / Compare / All-30 Ranked + Sort + Search)
  $$('#teleModeSwitch .map-toggle-btn').forEach((btn) => {
    btn.onclick = () => setTelemetryViewMode(btn.dataset.teleMode);
  });
  $('#telemetryZoneSearch')?.addEventListener('input', renderTelemetrySelectorAndGrid);
  $('#telemetrySortSelect')?.addEventListener('change', (e) => {
    telemetrySortBy = e.target.value;
    renderTelemetrySelectorAndGrid();
    if (telemetryViewMode === 'all30') renderAll30OverviewCharts();
  });
  $('#telemetryZoneSelect')?.addEventListener('change', (e) => {
    if (e.target.value) {
      setTelemetryViewMode('single', { render: false });
      loadTelemetry(e.target.value);
    }
  });
  $('#teleCompareTopBtn')?.addEventListener('click', () => {
    compareZoneIds = [...teleZones]
      .sort((a, b) => (b.antecedent_rainfall_7d || 0) - (a.antecedent_rainfall_7d || 0))
      .slice(0, 4)
      .map((z) => z.id);
    updateActiveTelemetryCardStyles();
    loadMultiCompareTelemetry();
  });
  $('#teleCompareClearBtn')?.addEventListener('click', () => {
    compareZoneIds = [];
    updateActiveTelemetryCardStyles();
    destroyCharts();
    $('#teleNote').textContent = 'Select corridors below to compare their 168-hour curves.';
  });

  $('#searchForm').onsubmit = async (e) => {
    e.preventDefault();
    $('#searchResults').innerHTML = '<p class="muted small mt-xs">Searching India geocoder…</p>';
    try {
      const d = await api('/api/v1/geocode?q=' + encodeURIComponent($('#placeQuery').value));
      $('#searchResults').innerHTML = d.results.length
        ? d.results
            .map(
              (r, i) =>
                `<div class="search-result" data-k="${i}"><b>${esc(r.name)}</b><div class="muted small">${r.lat.toFixed(4)}, ${r.lon.toFixed(4)} · OSM Nominatim</div></div>`
            )
            .join('')
        : '<p class="muted small mt-xs">No results. Try coordinates below.</p>';
      $$('.search-result').forEach((el) => (el.onclick = () => assessLocation(d.results[+el.dataset.k])));
    } catch (err) {
      $('#searchResults').innerHTML = `<p class="notice">${esc(err.message)}</p>`;
    }
  };

  $('#coordForm').onsubmit = (e) => {
    e.preventDefault();
    assessLocation({
      lat: +$('#lat').value,
      lon: +$('#lon').value,
      name: $('#locName').value || 'Custom location',
    });
  };

  $('#officialLanguageSelect')?.addEventListener('change', (e) => {
    selectedOfficialLang = e.target.value || 'English';
    renderOfficialList();
  });
  $('#officialFilterInput')?.addEventListener('input', renderOfficialList);
  $('#officialRefresh').onclick = () => loadOfficial(true);

  $('#reportForm').onsubmit = async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.target));
    try {
      await post('/api/v1/reports', f);
      e.target.reset();
      await loadReports();
      toast('Report saved locally.');
    } catch (err) {
      toast(err.message);
    }
  };

  const dtInput = $('#readingCollectedAt');
  if (dtInput && !dtInput.value) {
    const now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    dtInput.value = now.toISOString().slice(0, 16);
  }

  $('#sensorForm').onsubmit = async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target));
    if (!body.zone_id) delete body.zone_id;
    try {
      await post('/api/v1/sensors', body);
      toast('Sensor saved.');
      e.target.reset();
      await loadSensors();
    } catch (err) {
      toast(err.message);
    }
  };

  $('#readingForm').onsubmit = async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.target));
    if (!f.sensor_id) {
      toast('Register a sensor first.');
      return;
    }
    try {
      const isoUtc = new Date(f.collected_at).toISOString();
      await post(`/api/v1/sensors/${encodeURIComponent(f.sensor_id)}/readings`, {
        collected_at: isoUtc,
        measurements: [{ metric: f.metric, value: +f.value, unit: f.unit }],
      });
      toast('Sensor reading accepted (UTC normalized). Refresh live data to apply it to the assigned zone.');
      await loadSensors();
    } catch (err) {
      toast(err.message);
    }
  };

  $('#trainBtn').onclick = async () => {
    const b = $('#trainBtn');
    b.disabled = true;
    b.textContent = 'Training…';
    try {
      await post('/api/v1/predict/train');
      await loadSources();
      toast('Synthetic model retrained. Not real-world validation.');
    } catch (e) {
      toast(e.message);
    } finally {
      b.disabled = false;
      b.textContent = 'Retrain synthetic model';
    }
  };
}

async function boot() {
  initScrollytelling();
  initMap2D();
  wireMapControls();
  initSimulator();
  wireFormsAndFilters();

  await initGoogleMapsConfig();
  await loadZones();
  await initTelemetryZones();
  await Promise.all([refreshTelemetryView(), simulate(), loadDeliveries(), loadOfficial(false), loadSensors(), loadReports(), loadSources()]);

  setInterval(() => {
    loadZones();
  }, 60000);
}

boot();
