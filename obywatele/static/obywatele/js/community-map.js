(function (root, createApi) {
  const api = createApi();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.WikikracjaCommunityMap = api;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  const ICONS = {
    citizen: 'fa-user',
    partner: 'fa-handshake',
    resource: 'fa-boxes-stacked',
  };
  const MARKER_STYLES = {
    citizen: 'tw-citizen-color-9 tw-text-white',
    partner: 'tw-bg-warning tw-text-gray-900',
    resource: 'tw-bg-[var(--color-success)] tw-text-gray-900',
  };
  const INITIAL_CENTER = [52.1, 19.4];
  const INITIAL_ZOOM = 6;
  const DASHBOARD_TILE_ZOOM = 5;
  const EARTH_RADIUS_KM = 6371;
  const initializedMaps = globalThis.WikikracjaCommunityMapInitializedMaps || new WeakSet();
  globalThis.WikikracjaCommunityMapInitializedMaps = initializedMaps;

  function projectPoint(point) {
    return Array.isArray(point) ? point : [point.x, point.y];
  }

  function haversineDistanceKm(origin, target) {
    const toRadians = (degrees) => (degrees * Math.PI) / 180;
    const latitudeDelta = toRadians(target.lat - origin.lat);
    const longitudeDelta = toRadians(target.lon - origin.lon);
    const originLatitude = toRadians(origin.lat);
    const targetLatitude = toRadians(target.lat);
    const haversine = Math.min(
      1,
      Math.sin(latitudeDelta / 2) ** 2 + Math.cos(originLatitude) * Math.cos(targetLatitude) * Math.sin(longitudeDelta / 2) ** 2,
    );
    return 2 * EARTH_RADIUS_KM * Math.atan2(Math.sqrt(haversine), Math.sqrt(1 - haversine));
  }

  function spreadOverlappingMarkers(markers, project, unproject, radius = 32) {
    const groups = [];
    for (const marker of markers) {
      const projected = projectPoint(project([marker.latitude, marker.longitude]));
      const entry = { marker, projected };
      const matches = groups.filter((group) => group.some((candidate) => Math.hypot(candidate.projected[0] - projected[0], candidate.projected[1] - projected[1]) <= radius));

      if (!matches.length) {
        groups.push([entry]);
        continue;
      }

      matches[0].push(entry);
      for (const duplicate of matches.slice(1)) {
        matches[0].push(...duplicate);
        groups.splice(groups.indexOf(duplicate), 1);
      }
    }

    return groups.flatMap((group) => {
      if (group.length === 1) {
        const { marker } = group[0];
        return [{ marker, position: [marker.latitude, marker.longitude] }];
      }

      const center = group.reduce(
        (point, entry) => [point[0] + entry.projected[0] / group.length, point[1] + entry.projected[1] / group.length],
        [0, 0],
      );
      const offsetRadius = (radius + 4) / (2 * Math.sin(Math.PI / group.length));
      return group.map(({ marker }, index) => {
        const angle = -Math.PI / 2 + (index * 2 * Math.PI) / group.length;
        const point = [center[0] + Math.cos(angle) * offsetRadius, center[1] + Math.sin(angle) * offsetRadius];
        return { marker, position: unproject(point) };
      });
    });
  }

  function markerPositionAtZoom(markers, target, map, zoom) {
    const positionedMarkers = spreadOverlappingMarkers(
      markers,
      (coordinates) => map.project(coordinates, zoom),
      (point) => map.unproject(point, zoom),
    );
    return positionedMarkers.find(({ marker }) => marker === target)?.position || [target.latitude, target.longitude];
  }

  function createMarkerIcon(leaflet, type) {
    const marker = document.createElement('span');
    marker.className = `tw-w-8 tw-h-8 tw-rounded-full ${MARKER_STYLES[type] || 'tw-bg-info tw-text-gray-900'} tw-flex tw-items-center tw-justify-center tw-border-2 tw-border-white tw-shadow-lg`;
    const icon = document.createElement('i');
    icon.className = `fas ${ICONS[type] || 'fa-map-marker-alt'} fa-fw`;
    icon.setAttribute('aria-hidden', 'true');
    marker.appendChild(icon);
    return leaflet.divIcon({
      html: marker.outerHTML,
      className: '',
      iconSize: [32, 32],
      iconAnchor: [16, 16],
      popupAnchor: [0, -16],
    });
  }

  function makePopup(leaflet, entries, root, distanceKm) {
    const content = document.createElement('div');
    content.className = 'tw-flex tw-flex-col tw-gap-2';
    if (Number.isFinite(distanceKm)) {
      const distance = document.createElement('span');
      distance.className = 'tw-text-xs tw-text-primary';
      const formattedDistance = new Intl.NumberFormat(document.documentElement.lang || undefined, { maximumFractionDigits: 1 }).format(distanceKm);
      distance.textContent = `${root.dataset.mapDistanceLabel}: ${formattedDistance} km`;
      content.appendChild(distance);
    }

    for (const entry of entries) {
      const item = document.createElement('div');
      item.className = 'tw-flex tw-flex-col tw-gap-1';

      if (entry.type) {
        const typeLabel = document.createElement('span');
        typeLabel.className = 'tw-text-xs tw-text-primary';
        const labelKey = `map${entry.type.replace(/(^|_)([a-z])/g, (_, __, letter) => letter.toUpperCase())}`;
        typeLabel.textContent = root.dataset[labelKey] || '';
        item.appendChild(typeLabel);
      }

      const name = document.createElement('strong');
      name.textContent = entry.name || '';
      item.appendChild(name);

      if (entry.address) {
        const address = document.createElement('span');
        address.textContent = entry.address;
        item.appendChild(address);
      }

      if (entry.url) {
        const link = document.createElement('a');
        link.href = entry.url;
        link.textContent = document.getElementById('community-map').dataset.mapDetails;
        item.appendChild(link);
      }
      content.appendChild(item);
    }
    return leaflet.popup().setContent(content);
  }

  function detailRecords(data) {
    return [
      ...(data.markers || []).flatMap((marker) => (marker.items || []).map((item) => ({ ...item, type: marker.type }))),
      ...(data.unmapped || []).map((item) => ({ ...item, unmapped: true })),
    ];
  }

  function renderDetailsList(records, root, { allRecords = false } = {}) {
    const panel = document.getElementById('community-map-unmapped');
    const list = document.getElementById('community-map-location-list');
    if (!panel || !list) return;

    const visibleRecords = allRecords ? records : records.filter((record) => !record.url || record.unmapped);
    list.replaceChildren();
    for (const record of visibleRecords) {
      const card = document.createElement('div');
      card.className = 'tw-card tw-p-3 tw-flex tw-flex-col tw-gap-1';
      const label = document.createElement('span');
      label.className = 'tw-text-xs tw-text-muted';
      label.textContent = root.dataset[`map${record.type.replace(/(^|_)([a-z])/g, (_, __, letter) => letter.toUpperCase())}`] || '';
      card.appendChild(label);

      const name = document.createElement('strong');
      name.textContent = record.name || '';
      card.appendChild(name);

      if (record.address) {
        const address = document.createElement('span');
        address.textContent = record.address;
        card.appendChild(address);
      }

      if (record.url) {
        const link = document.createElement('a');
        link.href = record.url;
        link.textContent = root.dataset.mapDetails;
        card.appendChild(link);
      }
      list.appendChild(card);
    }
    panel.classList.toggle('tw-d-none', visibleRecords.length === 0);
    panel.querySelector('h2').textContent = root.dataset.mapUnmappedTitle;
  }

  function resetRestoredLeafletMarkup(root) {
    if (!root.classList.contains('leaflet-container')) return;
    root.replaceChildren();
    for (const className of Array.from(root.classList)) {
      if (className.startsWith('leaflet-')) root.classList.remove(className);
    }
    root.removeAttribute('tabindex');
    delete root.dataset.mapInitialized;
  }

  function initializeMap() {
    const root = document.getElementById('community-map');
    if (!root || initializedMaps.has(root)) return;
    resetRestoredLeafletMarkup(root);
    initializedMaps.add(root);

    const status = document.getElementById('community-map-status');
    const empty = document.getElementById('community-map-empty');
    const displayOnly = root.dataset.mapDisplayOnly === 'true';
    const showDetails = root.dataset.mapMember === 'true' && !displayOnly;
    const reportError = () => {
      if (!status) return;
      status.textContent = root.dataset.mapError;
      status.classList.remove('tw-d-none');
    };
    const leaflet = window.L;
    let map;
    let markersLayer;
    if (leaflet) {
      const initialZoom = displayOnly ? DASHBOARD_TILE_ZOOM : INITIAL_ZOOM;
      map = leaflet.map(root, { scrollWheelZoom: !displayOnly }).setView(INITIAL_CENTER, initialZoom);
      if (displayOnly && root.dataset.mapFullUrl) {
        map.on('click', (event) => {
          if (event.originalEvent?.target?.closest?.('.leaflet-control')) return;
          if (typeof window.wkNavigate === 'function') window.wkNavigate(root.dataset.mapFullUrl);
          else window.location.assign(root.dataset.mapFullUrl);
        });
      }
      leaflet.tileLayer(root.dataset.mapTilesUrl, {
        maxZoom: 19,
        noWrap: true,
        keepBuffer: 0,
        updateWhenIdle: true,
        updateInterval: 1000,
        referrerPolicy: 'origin',
        attribution: root.dataset.mapTilesAttribution,
      }).addTo(map);
      markersLayer = leaflet.layerGroup().addTo(map);
    }

    return fetch(root.dataset.mapDataUrl, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      .then((response) => {
        if (!response.ok) throw new Error('Map data request failed');
        return response.json();
      })
      .then((data) => {
        const records = showDetails ? detailRecords(data) : [];
        if (showDetails) renderDetailsList(records, root);

        if (!leaflet) {
          reportError();
          if (showDetails) renderDetailsList(records, root, { allRecords: true });
          if (empty) empty.classList.toggle('tw-d-none', records.length > 0);
          return;
        }

        if (showDetails) {
          const markers = data.markers || [];
          const drawMarkers = () => {
            markersLayer.clearLayers();
            const positionedMarkers = spreadOverlappingMarkers(
              markers,
              (coordinates) => map.latLngToLayerPoint(coordinates),
              (point) => map.layerPointToLatLng(point),
            );
            for (const { marker: mapMarker, position } of positionedMarkers) {
              const entries = (mapMarker.items || []).map((item) => ({ ...item, type: mapMarker.type }));
              const marker = leaflet.marker(position, { icon: createMarkerIcon(leaflet, mapMarker.type) });
              const distanceKm = data.origin ? haversineDistanceKm(data.origin, { lat: mapMarker.latitude, lon: mapMarker.longitude }) : null;
              marker.on('click', () => {
                if (!marker.isPopupOpen()) return;
                const zoom = Math.max(map.getZoom(), 12);
                map.setView(markerPositionAtZoom(markers, mapMarker, map, zoom), zoom, { animate: true });
              });
              marker.bindPopup(makePopup(leaflet, entries, root, distanceKm)).addTo(markersLayer);
            }
          };
          drawMarkers();
          map.on('zoomend', drawMarkers);
          map.on('tileerror', () => {
            reportError();
            renderDetailsList(records, root, { allRecords: true });
          });
          if (empty) empty.classList.toggle('tw-d-none', markers.length + (data.unmapped || []).length > 0);
        } else {
          const points = data.points || (displayOnly
            ? (data.markers || []).map((marker) => ({ lat: marker.latitude, lon: marker.longitude }))
            : []);
          for (const point of points) {
            leaflet.circleMarker([point.lat, point.lon], {
              radius: 5,
              color: '#ffffff',
              weight: 1,
              fillColor: '#3976c5',
              fillOpacity: 0.85,
              interactive: false,
            }).addTo(markersLayer);
          }
          if (empty) empty.classList.toggle('tw-d-none', points.length > 0);
        }
      })
      .catch(() => {
        reportError();
        if (empty) empty.classList.remove('tw-d-none');
      });
  }

  return { spreadOverlappingMarkers, haversineDistanceKm, initializeMap };
});

if (typeof window !== 'undefined' && !window.WikikracjaCommunityMapLifecycleInitialized) {
  window.WikikracjaCommunityMapLifecycleInitialized = true;
  const initializeMap = () => window.WikikracjaCommunityMap?.initializeMap();
  window.addEventListener('DOMContentLoaded', initializeMap);
  document.addEventListener('wk:page-content-loaded', () => {
    const config = window.htmx?.config;
    const classes = document.body.classList;
    // HTMX can still restore the map's classes before the settled page event.
    if (config && (classes.contains(config.swappingClass) || classes.contains(config.settlingClass))) return;
    initializeMap();
  });
}
