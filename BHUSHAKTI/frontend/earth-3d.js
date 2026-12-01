/* BHUSHAKTI v3 — Google Earth-Grade 3D Location Modelling via MapLibre GL JS */
'use strict';

(function initBhushaktiEarth3D() {
  const RISK_COLORS = {
    Low: '#047857',
    Watch: '#b45309',
    Warning: '#c2410c',
    Critical: '#b91c1c',
    'Insufficient data': '#64748b',
  };

  const BHUVAN_STATE_LAYERS = {
    Sikkim: 'disaster:SK_LS_180911,disaster:AR_SLIM_2014_GCS',
    Kerala: 'disaster:kl_landslides_new,disaster:KERALA_MERGE_gcs',
    'Himachal Pradesh': 'disaster:HP_SLIM_2014_GCS',
    Uttarakhand: 'lhz_invent_kedarnath,disaster:nainital_L_Oct_2021_GCS',
    'Jammu & Kashmir': 'disaster:JK_SLIM_2014_GCS',
    Ladakh: 'disaster:JK_SLIM_2014_GCS',
    'Arunachal Pradesh': 'disaster:AR_SLIM_2014_GCS',
    Assam: 'disaster:AS_SLIM_2014_GCS',
    Maharashtra: 'disaster:Taliye_final_merge_2_CGS',
    'Tamil Nadu': 'disaster:TN_merge_gcs',
    Karnataka: 'disaster:Karnatka_gcs',
    Mizoram: 'disaster:AR_SLIM_2014_GCS',
    Manipur: 'disaster:AR_SLIM_2014_GCS',
    Nagaland: 'disaster:AR_SLIM_2014_GCS',
    Meghalaya: 'disaster:AR_SLIM_2014_GCS',
    'West Bengal': 'disaster:SK_LS_180911',
  };

  const EXAG_STEPS = [2.0, 2.8, 1.2];

  let map = null;
  let mapReady = false;
  let zonesCache = [];
  let activeTarget = null;
  let onSelectCb = null;
  let activeBeacon = null;
  let hoverPopup = null;
  let controlsWired = false;
  let currentStatsToken = 0;

  let styleMode = 'satellite-hybrid'; // 'satellite-hybrid' | 'satellite' | 'topo-3d'
  let exagIdx = 0;
  let tiltAngle = 66;
  let orbitOn = false;
  let orbitRaf = null;
  let orbitLastTs = 0;
  let motionPaused = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let isroEnabled = false;
  let nasaEnabled = false;
  let activeIsroLayer = 'disaster:SK_LS_180911';
  let activeIsroTileTemplate = null;
  let activeNasaGibsTemplate = null;

  const $ = (s) => document.querySelector(s);
  const esc = (s) =>
    String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function encodeProxyUrlTemplate(rawUrl) {
    if (String(rawUrl).includes('/api/v1/tiles/wms-proxy')) return rawUrl;
    return `/api/v1/tiles/wms-proxy?url=${encodeURIComponent(rawUrl).replace(/%7B/gi, '{').replace(/%7D/gi, '}')}`;
  }

  function defaultNasaGibsUrl() {
    const d = new Date(Date.now() - 2 * 86400 * 1000).toISOString().slice(0, 10);
    const direct = `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/IMERG_Precipitation_Rate/default/${d}/GoogleMapsCompatible_Level6/{z}/{y}/{x}.png`;
    return encodeProxyUrlTemplate(direct);
  }

  function buildBhuvanTileUrl(layerName, customTemplate = null) {
    if (customTemplate) {
      return encodeProxyUrlTemplate(customTemplate);
    }
    const layers = layerName || 'disaster:SK_LS_180911';
    const wms = `https://bhuvan-vec2.nrsc.gov.in/bhuvan/wms?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&LAYERS=${encodeURIComponent(
      layers
    )}&STYLES=&FORMAT=image/png&TRANSPARENT=true&SRS=EPSG:3857&WIDTH=256&HEIGHT=256&BBOX={bbox-epsg-3857}`;
    return encodeProxyUrlTemplate(wms);
  }

  function zonesToGeoJson(zones, selectedId) {
    return {
      type: 'FeatureCollection',
      features: (zones || []).map((z) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [z.lon, z.lat] },
        properties: {
          id: z.id,
          name: z.name,
          state: z.state || '',
          status: z.status || 'Insufficient data',
          risk_score: z.risk_score,
          color: RISK_COLORS[z.status] || RISK_COLORS['Insufficient data'],
          selected: z.id === selectedId ? 1 : 0,
        },
      })),
    };
  }

  function buildInitialStyle() {
    return {
      version: 8,
      sources: {
        'esri-sat': {
          type: 'raster',
          tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
          tileSize: 256,
          maxzoom: 18,
          attribution: 'Imagery © Esri',
        },
        'esri-labels': {
          type: 'raster',
          tiles: ['https://services.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}'],
          tileSize: 256,
          maxzoom: 18,
        },
        'topo-3d': {
          type: 'raster',
          tiles: [
            'https://a.tile.opentopomap.org/{z}/{x}/{y}.png',
            'https://b.tile.opentopomap.org/{z}/{x}/{y}.png',
            'https://c.tile.opentopomap.org/{z}/{x}/{y}.png',
          ],
          tileSize: 256,
          maxzoom: 17,
          attribution: '© OpenTopoMap',
        },
        'terrain-dem': {
          type: 'raster-dem',
          tiles: ['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],
          encoding: 'terrarium',
          tileSize: 256,
          maxzoom: 15,
          attribution: 'DEM © Mapzen / AWS Open Data',
        },
        'hillshade-dem': {
          type: 'raster-dem',
          tiles: ['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],
          encoding: 'terrarium',
          tileSize: 256,
          maxzoom: 15,
        },
        corridors: {
          type: 'geojson',
          data: zonesToGeoJson(zonesCache, activeTarget?.id),
        },
      },
      layers: [
        {
          id: 'esri-sat-layer',
          type: 'raster',
          source: 'esri-sat',
          layout: { visibility: 'visible' },
        },
        {
          id: 'topo-3d-layer',
          type: 'raster',
          source: 'topo-3d',
          layout: { visibility: 'none' },
        },
        {
          id: 'terrain-hillshade',
          type: 'hillshade',
          source: 'hillshade-dem',
          paint: {
            'hillshade-exaggeration': 0.46,
            'hillshade-shadow-color': '#0f172a',
            'hillshade-highlight-color': '#fffdf9',
            'hillshade-accent-color': '#64748b',
          },
        },
        {
          id: 'esri-labels-layer',
          type: 'raster',
          source: 'esri-labels',
          layout: { visibility: 'visible' },
          paint: { 'raster-opacity': 0.9 },
        },
        {
          id: 'corridor-points',
          type: 'circle',
          source: 'corridors',
          paint: {
            'circle-radius': ['case', ['==', ['get', 'selected'], 1], 9, 6.5],
            'circle-color': ['get', 'color'],
            'circle-stroke-color': '#ffffff',
            'circle-stroke-width': ['case', ['==', ['get', 'selected'], 1], 2.6, 1.8],
            'circle-opacity': 0.94,
          },
        },
      ],
    };
  }

  function applySkyAndTerrain() {
    if (!map || !mapReady) return;
    const exag = EXAG_STEPS[exagIdx];
    try {
      map.setTerrain({ source: 'terrain-dem', exaggeration: exag });
    } catch {
      // Ignore if terrain source not yet loaded
    }
    try {
      map.setSky({
        'sky-color': '#7ab8e8',
        'horizon-color': '#e9f2f9',
        'fog-color': '#ece8df',
        'fog-ground-blend': 0.52,
        'horizon-fog-blend': 0.68,
        'sky-horizon-blend': 0.65,
        'atmosphere-blend': 0.88,
      });
    } catch {
      // Optional atmosphere API
    }
  }

  function applyStyleMode() {
    if (!map || !mapReady) return;
    const isTopo = styleMode === 'topo-3d';
    const showLabels = styleMode === 'satellite-hybrid';
    if (map.getLayer('esri-sat-layer')) {
      map.setLayoutProperty('esri-sat-layer', 'visibility', isTopo ? 'none' : 'visible');
    }
    if (map.getLayer('topo-3d-layer')) {
      map.setLayoutProperty('topo-3d-layer', 'visibility', isTopo ? 'visible' : 'none');
    }
    if (map.getLayer('esri-labels-layer')) {
      map.setLayoutProperty('esri-labels-layer', 'visibility', showLabels ? 'visible' : 'none');
    }
    if (map.getLayer('terrain-hillshade')) {
      map.setPaintProperty('terrain-hillshade', 'hillshade-exaggeration', isTopo ? 0.56 : 0.46);
    }
  }

  function syncIsroOverlayLayer() {
    if (!map || !mapReady) return;
    const layerId = 'isro-bhuvan-layer';
    const sourceId = 'isro-bhuvan-src';
    if (map.getLayer(layerId)) map.removeLayer(layerId);
    if (map.getSource(sourceId)) map.removeSource(sourceId);

    if (!isroEnabled) return;

    const tileUrl = buildBhuvanTileUrl(activeIsroLayer, activeIsroTileTemplate);
    map.addSource(sourceId, {
      type: 'raster',
      tiles: [tileUrl],
      tileSize: 256,
      maxzoom: 16,
      attribution: 'Landslide Inventory © ISRO / NRSC Bhuvan',
    });
    const beforeId = map.getLayer('esri-labels-layer') ? 'esri-labels-layer' : 'corridor-points';
    map.addLayer(
      {
        id: layerId,
        type: 'raster',
        source: sourceId,
        paint: { 'raster-opacity': 0.78 },
      },
      beforeId
    );
  }

  function syncNasaOverlayLayer() {
    if (!map || !mapReady) return;
    const layerId = 'nasa-gibs-layer';
    const sourceId = 'nasa-gibs-src';
    if (map.getLayer(layerId)) map.removeLayer(layerId);
    if (map.getSource(sourceId)) map.removeSource(sourceId);

    if (!nasaEnabled) return;

    const tileUrl = activeNasaGibsTemplate || defaultNasaGibsUrl();
    map.addSource(sourceId, {
      type: 'raster',
      tiles: [tileUrl],
      tileSize: 256,
      maxzoom: 6, // GIBS IMERG Level6 native maxzoom; MapLibre overzooms cleanly beyond zoom 6
      attribution: 'IMERG Precipitation © NASA GIBS',
    });
    const beforeId = map.getLayer('esri-labels-layer') ? 'esri-labels-layer' : 'corridor-points';
    map.addLayer(
      {
        id: layerId,
        type: 'raster',
        source: sourceId,
        paint: { 'raster-opacity': 0.62 },
      },
      beforeId
    );
  }

  function updateSelectedBeacon(target) {
    if (!map || !target || typeof maplibregl === 'undefined') return;
    const color = RISK_COLORS[target.status] || '#0f766e';
    if (!activeBeacon) {
      const el = document.createElement('div');
      el.className = 'earth3d-marker selected';
      activeBeacon = new maplibregl.Marker({ element: el, anchor: 'center' })
        .setLngLat([target.lon, target.lat])
        .addTo(map);
    } else {
      activeBeacon.setLngLat([target.lon, target.lat]);
    }
    const el = activeBeacon.getElement();
    el.style.backgroundColor = color;
    el.title = `${target.name} (${target.status || 'Screening'})`;
  }

  function updateHudButtons() {
    const isroBtn = $('#earthIsroToggle');
    if (isroBtn) {
      isroBtn.textContent = `ISRO Landslides: ${isroEnabled ? 'On' : 'Off'}`;
      isroBtn.classList.toggle('active', isroEnabled);
    }
    const nasaBtn = $('#earthNasaToggle');
    if (nasaBtn) {
      nasaBtn.textContent = `NASA Rain: ${nasaEnabled ? 'On' : 'Off'}`;
      nasaBtn.classList.toggle('active', nasaEnabled);
    }
    const exagBtn = $('#terrainExagBtn');
    if (exagBtn) {
      exagBtn.textContent = `Relief ${EXAG_STEPS[exagIdx]}×`;
    }
    const tiltBtn = $('#terrainTiltBtn');
    if (tiltBtn) {
      tiltBtn.textContent = `Tilt ${tiltAngle}°`;
      tiltBtn.classList.toggle('active', tiltAngle >= 50);
    }
    const orbitBtn = $('#terrainOrbitBtn');
    if (orbitBtn) {
      orbitBtn.textContent = `Orbit: ${orbitOn ? 'On' : 'Off'}`;
      orbitBtn.classList.toggle('active', orbitOn);
    }
    const styleSel = $('#earthStyleSelect');
    if (styleSel && styleSel.value !== styleMode) {
      styleSel.value = styleMode;
    }
  }

  function stopOrbit() {
    if (orbitRaf) {
      cancelAnimationFrame(orbitRaf);
      orbitRaf = null;
    }
    if (orbitOn) {
      orbitOn = false;
      updateHudButtons();
    }
    window.BhushaktiBg?.setExternalBusy(false);
  }

  function runOrbitTick(now) {
    const wrap = $('#terrain3dWrap');
    if (!orbitOn || motionPaused || document.hidden || !map || !mapReady || !wrap || wrap.hidden) {
      orbitRaf = null;
      window.BhushaktiBg?.setExternalBusy(false);
      return;
    }
    const dt = Math.min(0.05, Math.max(0.001, (now - orbitLastTs) / 1000));
    orbitLastTs = now;
    const nextBearing = (map.getBearing() + dt * 7.5) % 360;
    map.setBearing(nextBearing);
    orbitRaf = requestAnimationFrame(runOrbitTick);
  }

  function startOrbit() {
    if (!orbitOn || motionPaused || document.hidden || !map || !mapReady) return;
    if (orbitRaf) return;
    orbitLastTs = performance.now();
    window.BhushaktiBg?.setExternalBusy(true);
    orbitRaf = requestAnimationFrame(runOrbitTick);
  }

  function wireHudControls() {
    if (controlsWired) return;
    controlsWired = true;

    $('#earthStyleSelect')?.addEventListener('change', (e) => {
      styleMode = e.target.value || 'satellite-hybrid';
      applyStyleMode();
    });

    $('#earthIsroToggle')?.addEventListener('click', () => {
      isroEnabled = !isroEnabled;
      updateHudButtons();
      syncIsroOverlayLayer();
    });

    $('#earthNasaToggle')?.addEventListener('click', () => {
      nasaEnabled = !nasaEnabled;
      updateHudButtons();
      syncNasaOverlayLayer();
    });

    $('#terrainExagBtn')?.addEventListener('click', () => {
      exagIdx = (exagIdx + 1) % EXAG_STEPS.length;
      updateHudButtons();
      if (map && mapReady) {
        try {
          map.setTerrain({ source: 'terrain-dem', exaggeration: EXAG_STEPS[exagIdx] });
        } catch {
          // Ignore
        }
      }
    });

    $('#terrainTiltBtn')?.addEventListener('click', () => {
      tiltAngle = tiltAngle >= 50 ? 20 : 66;
      updateHudButtons();
      if (map && mapReady) {
        map.easeTo({ pitch: tiltAngle, duration: 750 });
      }
    });

    $('#terrainOrbitBtn')?.addEventListener('click', () => {
      orbitOn = !orbitOn;
      updateHudButtons();
      if (orbitOn) startOrbit();
      else {
        if (orbitRaf) {
          cancelAnimationFrame(orbitRaf);
          orbitRaf = null;
        }
        window.BhushaktiBg?.setExternalBusy(false);
      }
    });

    $('#terrainResetNorthBtn')?.addEventListener('click', () => {
      stopOrbit();
      tiltAngle = 66;
      updateHudButtons();
      if (map && mapReady) {
        map.easeTo({ bearing: 0, pitch: 66, duration: 850 });
      }
    });

    document.addEventListener('visibilitychange', () => {
      if (document.hidden && orbitRaf) {
        cancelAnimationFrame(orbitRaf);
        orbitRaf = null;
        window.BhushaktiBg?.setExternalBusy(false);
      } else if (!document.hidden && orbitOn) {
        startOrbit();
      }
    });
  }

  async function refreshLocationStats(target) {
    const token = ++currentStatsToken;
    const titleEl = $('#terrain3dTitle');
    const statsEl = $('#terrain3dStats');
    if (titleEl) titleEl.textContent = `${target.name}${target.state ? ` · ${target.state}` : ''}`;
    if (statsEl) statsEl.textContent = `${target.lat.toFixed(4)}°N, ${target.lon.toFixed(4)}°E · Loading terrain & ISRO Bhuvan context…`;

    const stateParam = target.state ? `&state=${encodeURIComponent(target.state)}` : '';
    const [meshRes, isroRes, nasaRes] = await Promise.allSettled([
      fetch(`/api/v1/terrain-mesh?lat=${target.lat}&lon=${target.lon}&span_deg=0.03`).then((r) => (r.ok ? r.json() : null)),
      fetch(`/api/v1/isro/context?lat=${target.lat}&lon=${target.lon}${stateParam}`).then((r) => (r.ok ? r.json() : null)),
      fetch(`/api/v1/nasa/context?lat=${target.lat}&lon=${target.lon}`).then((r) => (r.ok ? r.json() : null)),
    ]);

    if (token !== currentStatsToken) return;

    const mesh = meshRes.status === 'fulfilled' ? meshRes.value : null;
    const isro = isroRes.status === 'fulfilled' ? isroRes.value : null;
    const nasa = nasaRes.status === 'fulfilled' ? nasaRes.value : null;

    // Update dynamic ISRO state layer & NASA GIBS date template from backend
    const nextIsroLayer =
      isro?.landslide_inventory?.layer ||
      isro?.layers?.landslide_inventory?.layers ||
      BHUVAN_STATE_LAYERS[target.state] ||
      activeIsroLayer;
    const nextIsroTpl =
      isro?.landslide_inventory?.wms_overlay_url_template ||
      isro?.layers?.landslide_inventory?.proxy_tile_url_template ||
      null;
    const layerChanged = nextIsroLayer !== activeIsroLayer || nextIsroTpl !== activeIsroTileTemplate;
    activeIsroLayer = nextIsroLayer;
    activeIsroTileTemplate = nextIsroTpl;
    if (isroEnabled && layerChanged) syncIsroOverlayLayer();

    const gibsUrl =
      nasa?.gibs?.proxy_tile_url_template ||
      nasa?.gibs?.tile_url_template ||
      null;
    if (gibsUrl) {
      const nextNasaUrl = encodeProxyUrlTemplate(gibsUrl);
      if (nextNasaUrl !== activeNasaGibsTemplate) {
        activeNasaGibsTemplate = nextNasaUrl;
        if (nasaEnabled) syncNasaOverlayLayer();
      }
    }

    const parts = [];
    if (mesh) {
      parts.push(`Elev ${mesh.center_elevation} m (relief ${mesh.min_elevation}–${mesh.max_elevation} m)`);
    } else if (target.terrain?.elevation != null) {
      parts.push(`Elev ${target.terrain.elevation} m`);
    }
    if (target.terrain?.slope_angle != null) {
      parts.push(`Slope ${target.terrain.slope_angle}°`);
    }
    if (target.risk_score != null) {
      parts.push(`Score ${target.risk_score} (${target.status})`);
    }
    const bhuvanCount =
      isro?.landslide_inventory?.feature_count ??
      isro?.landslide_inventory?.features?.length;
    if (bhuvanCount != null) {
      parts.push(`ISRO Bhuvan records: ${bhuvanCount}`);
    }
    if (statsEl) {
      statsEl.textContent = parts.length ? parts.join(' · ') : `${target.lat.toFixed(4)}°N, ${target.lon.toFixed(4)}°E · Drag to orbit, right-drag to tilt`;
    }
  }

  function ensureMapInitialized(initialTarget) {
    const container = $('#earth3dContainer');
    if (!container || typeof maplibregl === 'undefined') {
      const statsEl = $('#terrain3dStats');
      if (statsEl) statsEl.textContent = 'MapLibre GL JS unavailable in browser.';
      return false;
    }

    if (map) {
      map.resize();
      return true;
    }

    try {
      map = new maplibregl.Map({
        container,
        style: buildInitialStyle(),
        center: [initialTarget.lon, initialTarget.lat],
        zoom: 13.3,
        pitch: tiltAngle,
        bearing: 24,
        maxPitch: 85,
        antialias: true,
        attributionControl: true,
      });
    } catch (err) {
      const statsEl = $('#terrain3dStats');
      if (statsEl) statsEl.textContent = `3D Earth init failed: ${err.message}`;
      return false;
    }

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'bottom-left');

    map.on('load', () => {
      mapReady = true;
      applySkyAndTerrain();
      applyStyleMode();
      if (isroEnabled) syncIsroOverlayLayer();
      if (nasaEnabled) syncNasaOverlayLayer();
      if (zonesCache.length) setZones(zonesCache);
      if (activeTarget) updateSelectedBeacon(activeTarget);
      map.resize();
    });

    // Pause background shader while user actively orbits/drags/zooms 3D Earth
    const setBusy = () => window.BhushaktiBg?.setExternalBusy(true);
    const releaseBusyIfIdle = () => {
      if (!orbitOn) window.BhushaktiBg?.setExternalBusy(false);
    };
    map.on('dragstart', (e) => {
      if (e.originalEvent) stopOrbit();
      setBusy();
    });
    map.on('zoomstart', (e) => {
      if (e.originalEvent) stopOrbit();
      setBusy();
    });
    map.on('pitchstart', (e) => {
      if (e.originalEvent) stopOrbit();
      setBusy();
    });
    map.on('rotatestart', (e) => {
      if (e.originalEvent) {
        stopOrbit();
        setBusy();
      }
    });
    map.on('moveend', releaseBusyIfIdle);
    map.on('idle', releaseBusyIfIdle);

    map.on('click', 'corridor-points', (e) => {
      const feat = e.features?.[0];
      if (!feat) return;
      const zid = feat.properties?.id;
      if (zid && typeof onSelectCb === 'function') {
        onSelectCb(zid);
      }
    });

    map.on('mouseenter', 'corridor-points', (e) => {
      map.getCanvas().style.cursor = 'pointer';
      const feat = e.features?.[0];
      if (!feat) return;
      const p = feat.properties || {};
      if (!hoverPopup) {
        hoverPopup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 12 });
      }
      hoverPopup
        .setLngLat(feat.geometry.coordinates)
        .setHTML(`<strong>${esc(p.name)}</strong><br><span>${esc(p.state)} · ${esc(p.status)} (${esc(p.risk_score ?? '—')})</span>`)
        .addTo(map);
    });

    map.on('mouseleave', 'corridor-points', () => {
      map.getCanvas().style.cursor = '';
      hoverPopup?.remove();
    });

    return true;
  }

  function setZones(zones) {
    zonesCache = Array.isArray(zones) ? zones : [];
    if (map && mapReady) {
      const src = map.getSource('corridors');
      if (src) src.setData(zonesToGeoJson(zonesCache, activeTarget?.id));
    }
  }

  function mountOrFly(target, allZones, onSelectZone) {
    if (Array.isArray(allZones) && allZones.length) zonesCache = allZones;
    if (typeof onSelectZone === 'function') onSelectCb = onSelectZone;
    if (!target) return;

    activeTarget = target;
    activeIsroLayer = BHUVAN_STATE_LAYERS[target.state] || activeIsroLayer;
    wireHudControls();
    updateHudButtons();

    const ok = ensureMapInitialized(target);
    if (!ok) return;

    setZones(zonesCache);
    updateSelectedBeacon(target);
    refreshLocationStats(target);

    if (mapReady) {
      if (isroEnabled) syncIsroOverlayLayer();
      window.BhushaktiBg?.setExternalBusy(true);
      map.flyTo({
        center: [target.lon, target.lat],
        zoom: 13.3,
        pitch: tiltAngle,
        bearing: 26,
        duration: motionPaused ? 0 : 1750,
        essential: true,
      });
    }
  }

  function setMotionPaused(b) {
    motionPaused = Boolean(b);
    if (motionPaused && orbitRaf) {
      cancelAnimationFrame(orbitRaf);
      orbitRaf = null;
      window.BhushaktiBg?.setExternalBusy(false);
    } else if (!motionPaused && orbitOn) {
      startOrbit();
    }
  }

  function stop() {
    if (orbitRaf) {
      cancelAnimationFrame(orbitRaf);
      orbitRaf = null;
    }
    orbitOn = false;
    updateHudButtons();
    window.BhushaktiBg?.setExternalBusy(false);
  }

  window.BhushaktiEarth3D = {
    mountOrFly,
    setZones,
    setMotionPaused,
    stop,
  };
})();
