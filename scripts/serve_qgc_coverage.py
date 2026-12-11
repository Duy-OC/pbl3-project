"""Serve a local QGroundControl map of the Gazebo gateway coverage zones."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree

from PIL import Image, ImageColor, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
TILE_SIZE = 256
TILE_PATH = re.compile(r"/tiles/(\d{1,2})/(\d{1,8})/(\d{1,8})\.png")
BACKGROUND = "#f0f4f8"
EARTH_RADIUS = 6378137.0
# EPSG:3857 bounds of the SWISSIMAGE GetMap request for Irchelpark.
ORTHOPHOTO_BOUNDS = (950907, 6006855, 951675, 6007623)


class CoverageMap:
    def __init__(self):
        zones = json.loads((ROOT / "config/zones.json").read_text(encoding="utf-8"))
        world = ElementTree.parse(ROOT / "simulation/worlds" / (zones["world_name"] + ".sdf"))
        origin = world.find(f"./world[@name='{zones['world_name']}']/spherical_coordinates")
        if (origin is None or origin.findtext("surface_model") != "EARTH_WGS84"
                or origin.findtext("world_frame_orientation") != "ENU"
                or float(origin.findtext("heading_deg", "0")) != 0):
            raise ValueError("The Gazebo world must declare WGS84, ENU and zero heading")

        self.latitude = math.radians(float(origin.findtext("latitude_deg")))
        self.longitude = math.radians(float(origin.findtext("longitude_deg")))
        # Use the WGS84 local tangent around the SDF origin for the 40 m zones.
        eccentricity_squared = 6.69437999014e-3
        curvature = 1 - eccentricity_squared * math.sin(self.latitude) ** 2
        self.east_scale = EARTH_RADIUS * math.cos(self.latitude) / math.sqrt(curvature)
        self.north_scale = EARTH_RADIUS * (1 - eccentricity_squared) / curvature ** 1.5

        with Image.open(ROOT / "simulation/maps/irchelpark-swissimage.jpg") as photo:
            self.orthophoto = photo.convert("RGB")

        self.zones = [
            (gateway["id"], gateway["antenna_position_m"]["x"],
             gateway["antenna_position_m"]["y"], gateway["coverage_radius_m"],
             ImageColor.getcolor(gateway["display"]["color"], "RGB"))
            for gateway in zones["gateways"]
        ]

    def tile_point(self, east, north, zoom, x, y):
        latitude = self.latitude + north / self.north_scale
        longitude = self.longitude + east / self.east_scale
        size = TILE_SIZE * (1 << zoom)
        px = size * (0.5 + longitude / (2 * math.pi))
        py = size * (0.5 - math.asinh(math.tan(latitude)) / (2 * math.pi))
        return px - TILE_SIZE * x, py - TILE_SIZE * y

    def basemap_tile(self, zoom, x, y):
        min_x, min_y, max_x, max_y = ORTHOPHOTO_BOUNDS
        half_world = math.pi * EARTH_RADIUS
        span = 2 * half_world / (1 << zoom)
        left = -half_world + x * span
        top = half_world - y * span
        if left >= max_x or left + span <= min_x or top <= min_y or top - span >= max_y:
            return Image.new("RGB", (TILE_SIZE, TILE_SIZE), BACKGROUND), False

        pixels_per_x = self.orthophoto.width / (max_x - min_x)
        pixels_per_y = self.orthophoto.height / (max_y - min_y)
        transform = (
            span * pixels_per_x / TILE_SIZE, 0, (left - min_x) * pixels_per_x,
            0, span * pixels_per_y / TILE_SIZE, (max_y - top) * pixels_per_y,
        )
        tile = self.orthophoto.transform((TILE_SIZE, TILE_SIZE), Image.Transform.AFFINE,
                                        transform, Image.Resampling.BICUBIC,
                                        fillcolor=BACKGROUND)
        return tile, True

    def render(self, zoom, x, y):
        image, has_orthophoto = self.basemap_tile(zoom, x, y)
        draw = ImageDraw.Draw(image, "RGBA")
        circles = []
        for gateway_id, east, north, radius, color in self.zones:
            cx, cy = self.tile_point(east, north, zoom, x, y)
            west, top = self.tile_point(east - radius, north + radius, zoom, x, y)
            east_edge, bottom = self.tile_point(east + radius, north - radius, zoom, x, y)
            if east_edge < -25 or bottom < -25 or west > TILE_SIZE + 25 or top > TILE_SIZE + 25:
                continue
            bounds = (west, top, east_edge, bottom)
            draw.ellipse(bounds, fill=(*color, 22))
            circles.append((bounds, cx, cy, gateway_id, color))

        for bounds, cx, cy, gateway_id, color in circles:
            draw.ellipse(bounds, outline="#152336", width=4)
            draw.ellipse(bounds, outline=(*color, 255), width=2)
            draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=(*color, 255))
            if zoom >= 16:
                draw.text((cx + 6, cy - 11), f"GW {gateway_id}", fill="white",
                          stroke_width=2, stroke_fill="#152336")

        if has_orthophoto:
            draw.text((252, 253), "© swisstopo", anchor="rd", fill="white",
                      stroke_width=1, stroke_fill="#152336")

        output = BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765, help="Local HTTP port (default: 8765)")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    coverage_map = CoverageMap()

    class TileHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            match = TILE_PATH.fullmatch(self.path)
            if match is None:
                self.send_error(404)
                return
            zoom, x, y = map(int, match.groups())
            if zoom > 24 or max(x, y) >= 1 << zoom:
                self.send_error(404)
                return

            tile = coverage_map.render(zoom, x, y)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(tile)))
            self.end_headers()
            self.wfile.write(tile)

    with ThreadingHTTPServer(("127.0.0.1", args.port), TileHandler) as server:
        print(f"QGC Custom Map URL: http://127.0.0.1:{args.port}/tiles/{{z}}/{{x}}/{{y}}.png", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
