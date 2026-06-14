#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# KERN MAP ENGINE — Финальная версия: Этичный Полюс
# Semyon Shiryayev, Барнаул, Алтай

import os
import json
import math
import numpy as np
from flask import Flask, request, jsonify, Response
from shapely.geometry import Point, Polygon
import rasterio
import elevation
import osmnx as ox
import networkx as nx
from heapq import heappush, heappop

app = Flask(__name__)

CACHE_DIR = os.path.abspath("kern_cache")
DEM_DIR = os.path.join(CACHE_DIR, "dem")
OSM_DIR = os.path.join(CACHE_DIR, "osm")
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(DEM_DIR, exist_ok=True)
os.makedirs(OSM_DIR, exist_ok=True)

# Разрешённые дороги (вне городов — можно всё, в городе — только основные)
ALLOWED_HIGHWAYS = {
    'motorway', 'trunk', 'primary', 'secondary', 'tertiary'
}
ALLOWED_OUTSIDE = {
    'motorway', 'trunk', 'primary', 'secondary', 'tertiary',
    'unclassified', 'track', 'service'
}

def geodetic_distance(p1, p2):
    lat1, lon1 = math.radians(p1[0]), math.radians(p1[1])
    lat2, lon2 = math.radians(p2[0]), math.radians(p2[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    return 6371000 * c

def get_road_params(highway_type):
    if 'motorway' in highway_type or 'trunk' in highway_type:
        return 3.0, 0.3
    elif 'primary' in highway_type:
        return 2.8, 0.35
    elif 'secondary' in highway_type:
        return 2.5, 0.4
    elif 'tertiary' in highway_type:
        return 2.0, 0.5
    elif 'unclassified' in highway_type or 'track' in highway_type:
        return 1.8, 0.6
    else:
        return 1.5, 0.7

def get_offroad_params(landuse, slope_deg):
    if landuse in ['water', 'wetland', 'swamp']:
        return 0.3, 2.0
    elif landuse in ['forest', 'wood', 'scrub']:
        return 0.8, 1.2
    elif slope_deg > 20:
        return 0.4, 2.5
    elif slope_deg > 15:
        return 0.6, 1.8
    elif slope_deg > 8:
        return 1.2, 1.0
    else:
        return 1.5, 0.8

def is_in_urban_area(lat, lon, G, landuse_polygons):
    """Определяет, находится ли точка в городе"""
    # 1. По плотности дорог
    if G is not None:
        try:
            nodes = list(G.nodes())
            if len(nodes) > 0:
                # Считаем дороги в радиусе 500 м
                count = 0
                for node in nodes[:100]:  # лимит для скорости
                    n_lat = G.nodes[node]['y']
                    n_lon = G.nodes[node]['x']
                    if geodetic_distance((lat, lon), (n_lat, n_lon)) < 500:
                        count += 1
                        if count >= 3:
                            return True
        except:
            pass
    
    # 2. По landuse
    point = Point(lon, lat)
    for poly, lu in landuse_polygons:
        if lu == 'residential' and poly.contains(point):
            return True
    return False

def filter_osm_graph(G, urban_mode=False):
    allowed_set = ALLOWED_HIGHWAYS if urban_mode else ALLOWED_OUTSIDE
    edges_to_remove = []
    for u, v, key, data in G.edges(keys=True, data=True):
        hw = data.get('highway', '')
        bridge = data.get('bridge', '')
        maxweight = data.get('maxweight', '')
        
        # Мосты — особый случай
        if bridge == 'yes':
            allowed = True
            if isinstance(maxweight, str):
                try:
                    weight_ton = float(maxweight.split()[0])
                    if weight_ton < 7.5:
                        allowed = False
                except:
                    pass
            if allowed:
                continue
        
        # Обычные дороги
        if isinstance(hw, list):
            hw = hw[0] if hw else ''
        if isinstance(hw, str):
            if not any(h in hw for h in allowed_set):
                edges_to_remove.append((u, v, key))
        else:
            edges_to_remove.append((u, v, key))
    
    G_filtered = G.copy()
    G_filtered.remove_edges_from(edges_to_remove)
    G_filtered = ox.utils_graph.remove_isolated_nodes(G_filtered)
    return G_filtered

def create_passability_grid(bbox, dem_path, G_osm, landuse_polygons, urban_mode=False):
    min_lat, min_lon, max_lat, max_lon = bbox
    height, width = 150, 150
    grid = np.full((height, width), 5.0, dtype=np.float32)
    cell_centers = []

    dem_array = None
    dem_transform = None
    try:
        with rasterio.open(dem_path) as src:
            dem_array = src.read(1)
            dem_transform = src.transform
    except:
        pass

    for i in range(height):
        row = []
        for j in range(width):
            lat = min_lat + (i + 0.5) * (max_lat - min_lat) / height
            lon = min_lon + (j + 0.5) * (max_lon - min_lon) / width
            row.append((lat, lon))
        cell_centers.append(row)

    # В городе — внедорожник запрещён
    if urban_mode:
        for i in range(height):
            for j in range(width):
                grid[i, j] = 1000.0  # непроходимо
        return grid, cell_centers

    # Собираем водные объекты
    water_polygons = []
    for poly, lu in landuse_polygons:
        if lu in ['water', 'wetland', 'river', 'stream']:
            water_polygons.append(poly)

    for i in range(height):
        for j in range(width):
            lat, lon = cell_centers[i][j]
            point = Point(lon, lat)
            
            # Вода = непроходимо
            in_water = any(poly.contains(point) for poly in water_polygons)
            if in_water:
                grid[i, j] = 1000.0
                continue

            # Landuse
            landuse = 'unknown'
            for poly, lu in landuse_polygons:
                if lu not in ['water', 'wetland'] and poly.contains(point):
                    landuse = lu
                    break

            # Уклон
            slope = 0.0
            if dem_array is not None and dem_transform is not None:
                try:
                    row, col = rasterio.transform.rowcol(dem_transform, lon, lat)
                    if 0 <= row < dem_array.shape[0] and 0 <= col < dem_array.shape[1]:
                        h_center = dem_array[row, col]
                        neighbors = []
                        for dr, dc in [(-1,0),(1,0),(0,-1),(0,1)]:
                            nr, nc = row+dr, col+dc
                            if 0 <= nr < dem_array.shape[0] and 0 <= nc < dem_array.shape[1]:
                                neighbors.append(dem_array[nr, nc])
                        if neighbors:
                            dh_max = max(abs(h - h_center) for h in neighbors)
                            dist_m = max(1, geodetic_distance((lat, lon), (lat + 0.0001, lon)))
                            slope = math.degrees(math.atan2(dh_max, dist_m))
                except:
                    pass

            speed, energy = get_offroad_params(landuse, slope)
            cost = 10.0 / max(0.1, speed) + energy
            grid[i, j] = cost

    return grid, cell_centers

def get_landuse_polygons(bbox):
    landuse_polygons = []
    try:
        gdf = ox.geometries_from_bbox(
            bbox[2], bbox[1], bbox[0], bbox[3],
            tags={'landuse': True, 'natural': True, 'waterway': True}
        )
        for _, row in gdf.iterrows():
            geom = row.geometry
            lu = row.get('landuse') or row.get('natural') or row.get('waterway') or 'unknown'
            if isinstance(geom, Polygon):
                landuse_polygons.append((geom, lu))
    except:
        pass
    return landuse_polygons

def astar_offroad(start, goal, grid, cell_centers):
    height, width = len(cell_centers), len(cell_centers[0])
    
    def find_closest(lat, lon):
        min_d = float('inf')
        best = (0, 0)
        for i in range(height):
            for j in range(width):
                d = geodetic_distance((lat, lon), cell_centers[i][j])
                if d < min_d:
                    min_d = d
                    best = (i, j)
        return best
    
    start_i, start_j = find_closest(*start)
    goal_i, goal_j = find_closest(*goal)
    
    if grid[start_i][start_j] >= 1000 or grid[goal_i][goal_j] >= 1000:
        return None

    open_set = []
    heappush(open_set, (0, start_i, start_j))
    came_from = {}
    g_score = {(i, j): float('inf') for i in range(height) for j in range(width)}
    g_score[(start_i, start_j)] = 0

    directions = [(0,1),(1,0),(0,-1),(-1,0),(1,1),(-1,-1),(1,-1),(-1,1)]
    
    while open_set:
        _, i, j = heappop(open_set)
        if (i, j) == (goal_i, goal_j):
            path = []
            curr = (i, j)
            while curr in came_from:
                path.append(curr)
                curr = came_from[curr]
            path.append((start_i, start_j))
            path.reverse()
            return [cell_centers[i][j] for i, j in path]
        
        for di, dj in directions:
            ni, nj = i + di, j + dj
            if 0 <= ni < height and 0 <= nj < width and grid[ni][nj] < 1000:
                tentative_g = g_score[(i, j)] + grid[ni][nj]
                if tentative_g < g_score[(ni, nj)]:
                    came_from[(ni, nj)] = (i, j)
                    g_score[(ni, nj)] = tentative_g
                    heuristic = geodetic_distance(cell_centers[ni][nj], cell_centers[goal_i][goal_j]) / 1000
                    heappush(open_set, (tentative_g + heuristic, ni, nj))
    
    return None

def load_region_data(bbox):
    bbox_name = f"{bbox[0]:.4f}_{bbox[1]:.4f}_{bbox[2]:.4f}_{bbox[3]:.4f}"
    osm_path = os.path.abspath(os.path.join(OSM_DIR, f"{bbox_name}.graphml"))
    dem_path = os.path.abspath(os.path.join(DEM_DIR, f"{bbox_name}.tif"))

    os.makedirs(os.path.dirname(dem_path), exist_ok=True)
    dem_bbox = [bbox[1], bbox[0], bbox[3], bbox[2]]
    if not os.path.exists(dem_path):
        try:
            elevation.clip(bounds=dem_bbox, output=dem_path)
        except:
            pass

    G = None
    if os.path.exists(osm_path):
        try:
            G = ox.load_graphml(osm_path)
            if len(G.nodes) == 0:
                G = None
        except:
            G = None

    if G is None:
        try:
            G = ox.graph_from_bbox(
                bbox[2], bbox[3], bbox[0], bbox[1],
                network_type='drive',
                retain_all=False,
                simplify=True
            )
            if len(G.nodes) > 0:
                ox.save_graphml(G, osm_path)
        except:
            G = None

    return osm_path, dem_path, G

def plan_route(points_geo, osm_path, dem_path, G_osm, bbox):
    landuse_polygons = get_landuse_polygons(bbox)
    total_path = []
    total_time = 0.0
    total_energy = 0.0

    for idx in range(len(points_geo) - 1):
        start = points_geo[idx]
        goal = points_geo[idx + 1]

        # Определяем, в городе ли точки
        start_urban = is_in_urban_area(start[0], start[1], G_osm, landuse_polygons)
        goal_urban = is_in_urban_area(goal[0], goal[1], G_osm, landuse_polygons)
        segment_urban = start_urban or goal_urban

        # === Попытка 1: по дорогам ===
        road_success = False
        if G_osm is not None:
            try:
                G_filtered = filter_osm_graph(G_osm, urban_mode=segment_urban)
                if len(G_filtered.nodes) == 0:
                    raise Exception("No roads")
                start_node = ox.distance.nearest_nodes(G_filtered, start[1], start[0])
                goal_node = ox.distance.nearest_nodes(G_filtered, goal[1], goal[0])
                route = nx.shortest_path(G_filtered, start_node, goal_node, weight='length')
                
                segment_geom = []
                segment_time = 0.0
                segment_energy = 0.0
                for j in range(len(route) - 1):
                    u, v = route[j], route[j+1]
                    edge = G_filtered.get_edge_data(u, v, 0)
                    hw = edge.get('highway', 'unclassified')
                    speed, energy_per_km = get_road_params(hw)
                    
                    if 'geometry' in edge:
                        coords = [(y, x) for x, y in edge['geometry'].coords]
                    else:
                        coords = [
                            (G_filtered.nodes[u]['y'], G_filtered.nodes[u]['x']),
                            (G_filtered.nodes[v]['y'], G_filtered.nodes[v]['x'])
                        ]
                    if j == 0:
                        segment_geom.extend(coords)
                    else:
                        segment_geom.extend(coords[1:])
                    
                    dist_m = ox.distance.great_circle_vec(
                        G_filtered.nodes[u]['y'], G_filtered.nodes[u]['x'],
                        G_filtered.nodes[v]['y'], G_filtered.nodes[v]['x']
                    )
                    dist_km = dist_m / 1000
                    segment_time += dist_km / max(0.1, speed)
                    segment_energy += dist_km * energy_per_km
                
                total_path.extend(segment_geom if idx == 0 else segment_geom[1:])
                total_time += segment_time
                total_energy += segment_energy
                road_success = True
            except:
                pass

        # === Попытка 2: внедорожник (только вне города!) ===
        if not road_success and not segment_urban:
            grid, cell_centers = create_passability_grid(bbox, dem_path, G_osm, landuse_polygons, urban_mode=False)
            offroad_path = astar_offroad(start, goal, grid, cell_centers)
            if offroad_path:
                segment_time = 0.0
                segment_energy = 0.0
                for k in range(1, len(offroad_path)):
                    p1, p2 = offroad_path[k-1], offroad_path[k]
                    dist_km = geodetic_distance(p1, p2) / 1000
                    speed, energy_per_km = 1.5, 0.8  # среднее по грунту
                    segment_time += dist_km / max(0.1, speed)
                    segment_energy += dist_km * energy_per_km
                
                total_path.extend(offroad_path if idx == 0 else offroad_path[1:])
                total_time += segment_time
                total_energy += segment_energy
            else:
                return {'error': f'No path from point {idx} to {idx+1}'}
        elif not road_success:
            return {'error': f'No road path in urban area (point {idx} to {idx+1})'}

    return {
        'path_geo': total_path,
        'time_hours': round(total_time, 1),
        'energy_kwh': round(total_energy, 2),
        'cost': round(total_time * 10 + total_energy * 5, 2)
    }

# === ЭНДПОИНТЫ ===

@app.route('/map/region', methods=['POST'])
def load_region():
    bbox = request.json['bbox']
    osm_path, dem_path, G = load_region_data(bbox)
    return jsonify({'osm_file': osm_path, 'dem_file': dem_path})

@app.route('/plan', methods=['POST'])
def plan_endpoint():
    points_geo = request.json['points']
    bbox = request.json['bbox']
    osm_path, dem_path, G = load_region_data(bbox)
    result = plan_route(points_geo, osm_path, dem_path, G, bbox)
    return jsonify(result)

# === UI (без изменений) ===

@app.route('/')
def ui():
    return Response("""
<!DOCTYPE html>
<html>
<head>
  <title>Керн: Полюс — Финальная версия</title>
  <meta charset="utf-8">
  <style>
    body { font-family: monospace; background: #000; color: #0f0; padding: 1em; margin: 0 }
    button { margin: 5px; padding: 6px; background: #0f0; color: #000; border: 0; cursor: pointer }
    pre { background: #001100; padding: 1  em; white-space: pre-wrap; height: 150px; overflow: auto }
    #map { height: 500px; margin-top: 10px; }
    .controls { background: #001100; padding: 10px; margin: 10px 0; border: 1px solid #0f0 }
    #drawBtn.active { background: #0a0; }
  </style>
</head>
<body>
  <h2>Керн: Полюс — Этичный маршрутизатор</h2>
  <div class="controls">
    <button id="drawBtn">Выбрать район</button>
    <button id="planBtn">Построить маршрут</button>
    <button id="clearBtn">Очистить</button>
    <div style="font-size:0.9em;color:#0a0">Левый клик — добавить точку. Правый клик — построить.</div>
  </div>
  <pre id="out">Нажмите "Выбрать район" и выделите область.</pre>
  <div id="map"></div>

  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />

  <script>
    let map, bbox = null, waypoints = [], markers = [], routeLayer = null, drawMode = false;

    map = L.map('map').setView([53.35, 83.77], 10);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png').addTo(map);

    document.getElementById('drawBtn').addEventListener('click', () => {
      drawMode = !drawMode;
      document.getElementById('drawBtn').className = drawMode ? 'active' : '';
      if (drawMode) document.getElementById('out').textContent = 'Выделите прямоугольник...';
    });

    map.on('mousedown', (e) => {
      if (!drawMode) return;
      const start = e.latlng;
      let rect;
      const dragHandler = (moveE) => {
        if (rect) map.removeLayer(rect);
        const end = moveE.latlng;
        const bounds = L.latLngBounds(start, end);
        rect = L.rectangle(bounds, {color: "#0f0", weight: 2, fill: false}).addTo(map);
      };
      const upHandler = (upE) => {
        if (rect) map.removeLayer(rect);
        const end = upE.latlng;
        const bounds = L.latLngBounds(start, end);
        const sw = bounds.getSouthWest(), ne = bounds.getNorthEast();
        bbox = [sw.lat, sw.lng, ne.lat, ne.lng];
        fetch('/map/region', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({bbox})
        }).then(r => r.json()).then(() => {
          document.getElementById('out').textContent = 'Район загружен. Добавьте точки.';
          drawMode = false;
          document.getElementById('drawBtn').className = '';
        });
        map.off('mousemove', dragHandler);
        map.off('mouseup', upHandler);
      };
      map.on('mousemove', dragHandler);
      map.on('mouseup', upHandler);
    });

    map.on('click', (e) => {
      if (drawMode || !bbox) return;
      addWaypoint(e.latlng.lat, e.latlng.lng);
    });

    map.on('contextmenu', () => {
      if (bbox) planAndDraw();
    });

    function addWaypoint(lat, lng) {
      waypoints.push([lat, lng]);
      updateMarkers();
      document.getElementById('out').textContent = `Точек: ${waypoints.length}`;
    }

    function updateMarkers() {
      markers.forEach(m => map.removeLayer(m));
      markers = [];
      waypoints.forEach((pt, i) => {
        const label = i === 0 ? 'S' : String(i);
        const color = i === 0 ? '#0f0' : '#0af';
        const marker = L.marker(pt, {
          icon: L.divIcon({
            html: `<div style="background:${color};color:#000;width:24px;height:24px;border-radius:50%;text-align:center;line-height:24px;font-weight:bold;">${label}</div>`,
            className: '', iconSize: [24,24]
          })
        }).addTo(map);
        markers.push(marker);
      });
    }

    async function planAndDraw() {
      if (waypoints.length < 2 || !bbox) return;
      const resp = await fetch('/plan', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({points: waypoints, bbox: bbox})
      });
      const result = await resp.json();
      if (result.error) {
        document.getElementById('out').textContent = 'Ошибка: ' + result.error;
        return;
      }
      if (routeLayer) map.removeLayer(routeLayer);
      routeLayer = L.polyline(result.path_geo, {color:'#0f0', weight:4}).addTo(map);
      map.fitBounds(routeLayer.getBounds(), {padding:[50,50]});
      document.getElementById('out').textContent = 
        `⏱ Время: ${result.time_hours} ч\n⚡ Энергия: ${result.energy_kwh} кВт·ч\nТочек: ${result.path_geo.length}`;
    }

    document.getElementById('planBtn').addEventListener('click', planAndDraw);
    document.getElementById('clearBtn').addEventListener('click', () => {
      waypoints = []; updateMarkers();
      if (routeLayer) { map.removeLayer(routeLayer); routeLayer = null; }
      document.getElementById('out').textContent = 'Очищено.';
    });
  </script>
</body>
</html>
    """, mimetype='text/html')

if __name__ == '__main__':
    print("🚀 KERN MAP ENGINE — Финальная версия")
    print("   UI: http://localhost:5002")
    app.run(host='0.0.0.0', port=5002, debug=False)

