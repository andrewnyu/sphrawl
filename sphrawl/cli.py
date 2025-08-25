import argparse
import csv
import os
from datetime import datetime
from sphrawl.metrics import load_boundary, build_road_graph, compute_metrics, export_graph_gpkg

def parse_args():
    p = argparse.ArgumentParser(description="Compute baseline sprawl metrics from OSM.")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--place", type=str, help='Place name, e.g., "Quezon City, Philippines"')
    g.add_argument("--geojson", type=str, help="Path to a GeoJSON polygon")
    p.add_argument("--network-type", type=str, default="drive", choices=["all", "drive", "walk", "bike"],
                   help="OSMnx network type (default: drive)")
    p.add_argument("--buffer-m", type=float, default=0, help="Optional buffer in meters around boundary")
    p.add_argument("--out", type=str, default="metrics.csv", help="Path to output CSV (appends if exists)")
    p.add_argument("--gpkg", type=str, default=None, help="Optional path to output GeoPackage of graph")
    return p.parse_args()

def main():
    args = parse_args()
    geom = load_boundary(place=args.place, geojson_path=args.geojson)
    G = build_road_graph(geom, network_type=args.network_type, buffer_m=args.buffer_m)
    stats = compute_metrics(G, geom)

    # add metadata
    stats_row = {
        "timestamp": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "place": args.place or "",
        "geojson": args.geojson or "",
        "network_type": args.network_type,
        "buffer_m": args.buffer_m,
        **stats,
    }

    file_exists = os.path.exists(args.out)
    with open(args.out, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(stats_row.keys()))
        if not file_exists:
            writer.writeheader()
        writer.writerow(stats_row)

    if args.gpkg:
        export_graph_gpkg(G, args.gpkg)

    print("✓ Done")
    print(f"CSV: {os.path.abspath(args.out)}")
    if args.gpkg:
        print(f"GPKG: {os.path.abspath(args.gpkg)}")

if __name__ == "__main__":
    main()
