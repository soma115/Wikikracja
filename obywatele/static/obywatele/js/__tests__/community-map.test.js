const { spreadOverlappingMarkers, haversineDistanceKm } = require('../community-map');

describe('community map marker positioning', () => {
  const project = ([latitude, longitude]) => [longitude * 1000, latitude * 1000];
  const unproject = ([x, y]) => [y / 1000, x / 1000];

  test('keeps overlapping citizens, partners, and resources as separate markers', () => {
    const markers = [
      { type: 'citizen', latitude: 52, longitude: 21, items: [{ name: 'A' }] },
      { type: 'partner', latitude: 52, longitude: 21, items: [{ name: 'Partner' }] },
      { type: 'resource', latitude: 52, longitude: 21, items: [{ name: 'Drill' }] },
    ];

    const positioned = spreadOverlappingMarkers(markers, project, unproject);

    expect(positioned.map(({ marker }) => marker)).toEqual(markers);
    expect(positioned.map(({ marker }) => marker.type)).toEqual(['citizen', 'partner', 'resource']);
    expect(new Set(positioned.map(({ position }) => position.join(','))).size).toBe(3);
  });

  test('leaves non-overlapping marker locations unchanged', () => {
    const marker = { type: 'resource', latitude: 52, longitude: 21, items: [{ name: 'Drill' }] };

    expect(spreadOverlappingMarkers([marker], project, unproject)).toEqual([{ marker, position: [52, 21] }]);
  });

  test('calculates straight-line distance between coordinates in kilometers', () => {
    expect(haversineDistanceKm({ lat: 0, lon: 0 }, { lat: 0, lon: 1 })).toBeCloseTo(111.2, 1);
  });

  test('starts over Poland and renders guest locations as non-interactive points', async () => {
    document.body.innerHTML = `
      <div id="community-map"
        data-map-data-url="/obywatele/mapa/data/"
        data-map-tiles-url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        data-map-member="false"
        data-map-error="Map data could not be loaded."></div>
      <div id="community-map-empty" class="tw-d-none"></div>
      <p id="community-map-status"></p>
    `;

    const map = { setView: jest.fn().mockReturnThis(), on: jest.fn() };
    const tileLayer = { addTo: jest.fn() };
    const layerGroup = { addTo: jest.fn().mockReturnThis(), clearLayers: jest.fn() };
    const pointMarker = { addTo: jest.fn() };
    const circleMarker = jest.fn(() => pointMarker);
    window.L = {
      map: jest.fn(() => map),
      tileLayer: jest.fn(() => tileLayer),
      layerGroup: jest.fn(() => layerGroup),
      circleMarker,
    };
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ points: [{ lat: 52.1, lon: 19.4 }] }),
    });

    await window.WikikracjaCommunityMap.initializeMap();

    expect(map.setView).toHaveBeenCalledWith([52.1, 19.4], 6);
    expect(window.L.tileLayer).toHaveBeenCalledWith(
      'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
      expect.objectContaining({ referrerPolicy: 'origin' }),
    );
    expect(circleMarker).toHaveBeenCalledWith(
      [52.1, 19.4],
      expect.objectContaining({ interactive: false }),
    );
    expect(pointMarker.addTo).toHaveBeenCalledWith(layerGroup);
    expect(window.L.marker).toBeUndefined();
  });

  test('opens a marker popup on first click and zooms on the next click', async () => {
    document.body.innerHTML = `
      <div id="community-map"
        data-map-data-url="/obywatele/mapa/data/"
        data-map-tiles-url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        data-map-member="true"
        data-map-error="Map data could not be loaded."
        data-map-citizen="Citizen"
        data-map-resource="Resource"
        data-map-details="Details"
        data-map-distance-label="Approximate straight-line distance"></div>
      <div id="community-map-empty" class="tw-d-none"></div>
      <section id="community-map-unmapped" class="tw-d-none"><h2></h2><div id="community-map-location-list"></div></section>
      <p id="community-map-status"></p>
    `;
    const clickHandlers = [];
    let popupOpen = false;
    const marker = {
      bindPopup: jest.fn(function () {
        clickHandlers.push(() => { popupOpen = !popupOpen; });
        return this;
      }),
      addTo: jest.fn().mockReturnThis(),
      isPopupOpen: jest.fn(() => popupOpen),
      on: jest.fn((event, handler) => clickHandlers.push(handler)),
    };
    const map = {
      setView: jest.fn().mockReturnThis(),
      on: jest.fn(),
      getZoom: jest.fn(() => 6),
      latLngToLayerPoint: ([latitude, longitude]) => ({ x: longitude * 1000, y: latitude * 1000 }),
      layerPointToLatLng: ([x, y]) => [y / 1000, x / 1000],
      project: ([latitude, longitude], zoom) => ({ x: longitude * 1000 * 2 ** (zoom - 6), y: latitude * 1000 * 2 ** (zoom - 6) }),
      unproject: ([x, y], zoom) => [y / (1000 * 2 ** (zoom - 6)), x / (1000 * 2 ** (zoom - 6))],
    };
    const layerGroup = { addTo: jest.fn().mockReturnThis(), clearLayers: jest.fn() };
    window.L = {
      map: jest.fn(() => map),
      tileLayer: jest.fn(() => ({ addTo: jest.fn() })),
      layerGroup: jest.fn(() => layerGroup),
      divIcon: jest.fn((options) => options),
      popup: jest.fn(() => ({ setContent: (content) => content })),
      marker: jest.fn(() => marker),
    };
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        markers: [
          { type: 'citizen', latitude: 52.1, longitude: 19.4, items: [{ name: '<Jan>', address: 'Długa 4', url: '/obywatele/1/' }] },
          { type: 'resource', latitude: 52.1, longitude: 19.4, items: [{ name: 'Drill', address: 'Krakow', url: '/bookkeeping/resource/?q=Drill' }] },
          { type: 'partner', latitude: 53.1, longitude: 18.4, items: [{ name: 'Shop', address: 'Torun', url: '/bookkeeping/partner/1/' }] },
        ],
        origin: { lat: 52.1, lon: 19.4 },
        unmapped: [],
      }),
    });

    await window.WikikracjaCommunityMap.initializeMap();

    expect(window.L.map).toHaveBeenCalledWith(document.getElementById('community-map'), { scrollWheelZoom: true });
    expect(marker.bindPopup).toHaveBeenCalledTimes(3);
    const popup = marker.bindPopup.mock.calls[0][0];
    expect(popup.textContent).toContain('<Jan>');
    expect(popup.textContent).toContain('Approximate straight-line distance: 0 km');
    expect(popup.querySelectorAll('.tw-text-primary')).toHaveLength(2);
    expect(popup.querySelector('.tw-text-muted')).toBeNull();
    expect(popup.querySelector('script')).toBeNull();
    expect(marker.bindPopup.mock.calls[1][0].textContent).toContain('Resource');
    const markerIcons = window.L.divIcon.mock.calls.map(([options]) => options.html);
    expect(markerIcons[0]).toContain('tw-citizen-color-9');
    expect(markerIcons[0]).toContain('tw-text-white');
    expect(markerIcons[1]).toContain('tw-bg-[var(--color-success)]');
    expect(markerIcons[2]).toContain('tw-bg-warning');
    expect(markerIcons[1]).toContain('fa-boxes-stacked');
    clickHandlers[0]();
    expect(map.setView).toHaveBeenCalledTimes(1);
    clickHandlers[1]();
    expect(popupOpen).toBe(true);
    clickHandlers[0]();
    expect(map.setView).toHaveBeenLastCalledWith([52.09971875, 19.4], 12, { animate: true });
    clickHandlers[1]();
    expect(popupOpen).toBe(false);
  });

  test('renders an active member dashboard preview as points without details', async () => {
    document.body.innerHTML = `
      <div id="community-map"
        data-map-data-url="/obywatele/mapa/data/"
        data-map-tiles-url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        data-map-member="true"
        data-map-display-only="true"
        data-map-full-url="/obywatele/mapa/"></div>
    `;
    const map = { setView: jest.fn().mockReturnThis(), on: jest.fn() };
    const layerGroup = { addTo: jest.fn().mockReturnThis() };
    const circleMarker = jest.fn(() => ({ addTo: jest.fn() }));
    window.L = {
      map: jest.fn(() => map),
      tileLayer: jest.fn(() => ({ addTo: jest.fn() })),
      layerGroup: jest.fn(() => layerGroup),
      circleMarker,
      marker: jest.fn(),
    };
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        markers: [{
          latitude: 52.1,
          longitude: 19.4,
          items: [{ name: 'Private name', address: 'Private address' }],
        }],
        unmapped: [{ name: 'Unmapped name' }],
      }),
    });

    await window.WikikracjaCommunityMap.initializeMap();

    expect(window.L.map).toHaveBeenCalledWith(document.getElementById('community-map'), { scrollWheelZoom: false });
    expect(map.setView).toHaveBeenCalledWith([52.1, 19.4], 5);
    expect(map.on).toHaveBeenCalledWith('click', expect.any(Function));
    expect(circleMarker).toHaveBeenCalledWith(
      [52.1, 19.4],
      expect.objectContaining({ interactive: false }),
    );
    expect(window.L.marker).not.toHaveBeenCalled();
    expect(document.body.textContent).not.toContain('Private name');
    expect(document.body.textContent).not.toContain('Unmapped name');
    expect(document.getElementById('community-map-status')).toBeNull();
  });

  test('keeps the base map visible when map data cannot be loaded', async () => {
    document.body.innerHTML = `
      <div id="community-map"
        data-map-data-url="/obywatele/mapa/data/"
        data-map-tiles-url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        data-map-error="Map data could not be loaded."></div>
      <div id="community-map-empty" class="tw-d-none"></div>
      <p id="community-map-status" class="tw-d-none"></p>
    `;
    const map = { setView: jest.fn().mockReturnThis() };
    const tileLayer = { addTo: jest.fn() };
    window.L = {
      map: jest.fn(() => map),
      tileLayer: jest.fn(() => tileLayer),
      layerGroup: jest.fn(() => ({ addTo: jest.fn().mockReturnThis() })),
    };
    global.fetch = jest.fn().mockRejectedValue(new Error('Network failure'));

    await window.WikikracjaCommunityMap.initializeMap();

    expect(window.L.map).toHaveBeenCalledWith(document.getElementById('community-map'), { scrollWheelZoom: true });
    expect(tileLayer.addTo).toHaveBeenCalledWith(map);
    expect(document.getElementById('community-map-status').textContent).toBe('Map data could not be loaded.');
    expect(document.getElementById('community-map-empty').classList.contains('tw-d-none')).toBe(false);
  });

  test('rebuilds a map restored from HTMX history and fetches fresh data', async () => {
    document.body.innerHTML = `
      <div id="community-map"
        class="tw-theme-aware-map leaflet-container leaflet-touch-drag"
        data-map-initialized="true"
        data-map-data-url="/obywatele/mapa/data/"
        data-map-tiles-url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        data-map-member="false"
        data-map-error="Map data could not be loaded."
        tabindex="0">
        <div class="leaflet-pane leaflet-map-pane"><div class="stale-marker"></div></div>
      </div>
    `;
    const map = { setView: jest.fn().mockReturnThis(), on: jest.fn() };
    window.L = {
      map: jest.fn(() => map),
      tileLayer: jest.fn(() => ({ addTo: jest.fn() })),
      layerGroup: jest.fn(() => ({ addTo: jest.fn().mockReturnThis() })),
    };
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ points: [] }),
    });

    await window.WikikracjaCommunityMap.initializeMap();
    await window.WikikracjaCommunityMap.initializeMap();

    const root = document.getElementById('community-map');
    expect(window.L.map).toHaveBeenCalledTimes(1);
    expect(global.fetch).toHaveBeenCalledTimes(1);
    expect(document.querySelector('.stale-marker')).toBeNull();
    expect(root.classList.contains('tw-theme-aware-map')).toBe(true);
    expect(root.classList.contains('leaflet-touch-drag')).toBe(false);
    expect(root.hasAttribute('tabindex')).toBe(false);
    expect(root.dataset.mapInitialized).toBeUndefined();
  });

  test('initializes a newly inserted map only once and only after HTMX settles', async () => {
    const renderMap = () => {
      document.body.innerHTML = `
        <div id="community-map"
          data-map-data-url="/obywatele/mapa/data/"
          data-map-tiles-url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          data-map-member="false"
          data-map-error="Map data could not be loaded."></div>
      `;
    };
    const map = { setView: jest.fn().mockReturnThis() };
    window.L = {
      map: jest.fn(() => map),
      tileLayer: jest.fn(() => ({ addTo: jest.fn() })),
      layerGroup: jest.fn(() => ({ addTo: jest.fn().mockReturnThis() })),
    };
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ points: [] }),
    });

    renderMap();
    document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));
    await new Promise((resolve) => setTimeout(resolve, 0));

    document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(window.L.map).toHaveBeenCalledTimes(1);
    expect(global.fetch).toHaveBeenCalledTimes(1);

    renderMap();
    window.htmx = { config: { swappingClass: 'htmx-swapping', settlingClass: 'htmx-settling' } };
    document.body.classList.add('htmx-settling');
    document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));
    document.body.classList.remove('htmx-settling');
    delete window.htmx;
    expect(document.getElementById('community-map').dataset.mapInitialized).toBeUndefined();

    document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(window.L.map).toHaveBeenCalledTimes(2);
    expect(global.fetch).toHaveBeenCalledTimes(2);
  });
});
