from __future__ import annotations
import warnings
from typing import Optional, Union, Dict, Any

import osmnx as ox
import geopandas as gpd
import pandas as pd
import networkx as nx
from shapely.geometry import Polygon, MultiPolygon, shape
from shapely.geometry.base import BaseGeometry

Geometry = Union[Polygon, MultiPolygon, BaseGeometry]

def _to_single_geometry(gdf: gpd.GeoDataFrame) -> Geometry:
    geom = gdf.geometry.unary_union
    return geom

def load_boundary(place: Optional[str] = None, geojson_path: Optional[str] = None) -> Geometry:
    """
    Load a boundary geometry either by geocoding a place or reading a GeoJSON file.
    Exactly one of `place` or `geojson_path` must be provided.
    """
    if (place is None) == (geojson_path is None):
        raise ValueError("Provide exactly one of `place` or `geojson_path`.")
    if place:
        gdf = ox.geocode_to_gdf(place)
        geom = _to_single_geometry(gdf)
    else:
        gdf = gpd.read_file(geojson_path)
        if gdf.empty:
            raise ValueError(f"No geometry found in {geojson_path}")
        geom = _to_single_geometry(gdf)
    return geom

def _buffer_in_meters(geom: Geometry, buffer_m: float) -> Geometry:
    if buffer_m <= 0:
        return geom
    gdf = gpd.GeoDataFrame(geometry=[geom], crs="EPSG:4326")
    gdf_proj = ox.project_gdf(gdf)  # UTM per centroid
    buffered = gdf_proj.geometry.values[0].buffer(buffer_m)
    # project back to WGS84
    out = gpd.GeoDataFrame(geometry=[buffered], crs=gdf_proj.crs).to_crs("EPSG:4326").geometry.values[0]
    return out

def _estimate_lanes(data: dict) -> float:
    """
    Estimate number of lanes from OSM data, with reasonable defaults.
    """
    # Try to get lanes tag first
    lanes = data.get('lanes', None)
    if lanes:
        try:
            return float(lanes)
        except (ValueError, TypeError):
            pass
    
    # Estimate based on highway type if no lanes tag
    highway = data.get('highway', '')
    if highway in ['motorway', 'trunk']:
        return 4.0
    elif highway in ['primary', 'secondary']:
        return 2.0
    elif highway in ['tertiary', 'residential', 'unclassified']:
        return 1.0
    else:
        return 1.0  # Default to 1 lane

def build_road_graph(geom: Geometry, network_type: str = "drive", buffer_m: float = 0) -> nx.MultiDiGraph:
    """
    Build an OSMnx road graph within `geom`, optionally buffered by `buffer_m` meters.
    Adds lane count information from OSM data.
    """
    target_geom = _buffer_in_meters(geom, buffer_m)
    G = ox.graph_from_polygon(target_geom, network_type=network_type, simplify=True)
    
    # Add lane information
    for _, _, data in G.edges(data=True):
        data['lanes_est'] = _estimate_lanes(data)
        # Weight length by number of lanes
        data['length_weighted'] = data['length'] * data['lanes_est']
    
    # Street count (degree-like) per node
    street_counts = ox.stats.count_streets_per_node(G)
    nx.set_node_attributes(G, street_counts, name="street_count")
    return G

def _area_km2(geom: Geometry) -> float:
    gdf = gpd.GeoDataFrame(geometry=[geom], crs="EPSG:4326")
    # Use UTM based on centroid for reasonable area calc
    gdf_proj = ox.project_gdf(gdf)
    area_m2 = gdf_proj.geometry.area.values[0]
    return float(area_m2) / 1_000_000.0

def compute_metrics(G: nx.MultiDiGraph, geom: Geometry) -> Dict[str, Any]:
    """
    Compute intersection density (deg>=3 per km^2), street km per km^2, and average circuity.
    Now includes lane-weighted metrics.
    """
    # Convert to GeoDataFrames for stats
    nodes_gdf, edges_gdf = ox.graph_to_gdfs(G, nodes=True, edges=True, fill_edge_geometry=True)
    area_km2 = _area_km2(geom)

    # Intersections: nodes with street_count >= 3
    if "street_count" not in nodes_gdf.columns:
        # Fallback if not set (shouldn't happen if build_road_graph used)
        sc = ox.stats.count_streets_per_node(G)
        nodes_gdf["street_count"] = nodes_gdf.index.map(sc)
    intersections = nodes_gdf[nodes_gdf["street_count"] >= 3]
    intersection_count = int(len(intersections))
    intersection_density = intersection_count / area_km2 if area_km2 > 0 else float("nan")

    # Street length density (both raw and lane-weighted)
    total_street_km = float(edges_gdf["length"].sum()) / 1000.0
    total_street_km_weighted = float(edges_gdf["length_weighted"].sum()) / 1000.0
    
    street_km_per_km2 = total_street_km / area_km2 if area_km2 > 0 else float("nan")
    street_km_per_km2_weighted = total_street_km_weighted / area_km2 if area_km2 > 0 else float("nan")

    # Average lanes
    avg_lanes = float(edges_gdf["lanes_est"].mean())

    # Circuity
    try:
        circuity_avg = float(ox.stats.circuity_avg(G))
    except Exception:
        warnings.warn("Could not compute circuity_avg; returning NaN.")
        circuity_avg = float("nan")

    return {
        "area_km2": round(area_km2, 4),
        "intersection_count": intersection_count,
        "intersection_density_per_km2": round(intersection_density, 4),
        "street_km_per_km2": round(street_km_per_km2, 4),
        "street_km_per_km2_weighted": round(street_km_per_km2_weighted, 4),
        "avg_lanes": round(avg_lanes, 2),
        "circuity_avg": round(circuity_avg, 4) if circuity_avg == circuity_avg else float("nan"),
    }

def export_graph_gpkg(G: nx.MultiDiGraph, gpkg_path: str) -> None:
    nodes_gdf, edges_gdf = ox.graph_to_gdfs(G, nodes=True, edges=True, fill_edge_geometry=True)
    edges_gdf.to_file(gpkg_path, layer="edges", driver="GPKG")
    nodes_gdf.to_file(gpkg_path, layer="nodes", driver="GPKG")
