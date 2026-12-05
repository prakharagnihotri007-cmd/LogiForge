"""Route a LogiForge public PNG using pixel geometry and model-read numbers."""

import argparse
import base64
import io
import json
from pathlib import Path

import networkx as nx
from PIL import Image, ImageDraw, ImageFont

from groq_trial import SETTINGS, call_groq, local_key
from render import INK, NODE_RADIUS, SIZE
from trial_l7 import unique_fields

PROMPT = (
    "Transcribe the numeric labels on this warehouse map reading sheet. "
    "For each lettered box copy the printed travel minutes, in alphabetical order. "
    "Read unloading, inspection and limit from the footer. Return exactly one JSON object "
    'with keys "minutes" (list of integers), "unload", "inspect", and "limit" (integers).'
)
NODE_COLOR = bytes.fromhex(INK[1:])
LANE = (81, 111, 102)
CLOSED = (181, 52, 48)


def read_geometry(image):
    """Find the renderer's circular junctions and straight aisles from RGB pixels."""
    if image.size != SIZE:
        raise ValueError("Expected a native-size LogiForge PNG.")
    pixels = image.load()
    width, _ = image.size
    nodes = []
    radius = NODE_RADIUS
    dot = tuple(NODE_COLOR)
    needle = NODE_COLOR * (2 * radius + 1)
    for y in range(130, 405):
        line = image.crop((0, y, width, y + 1)).tobytes()
        offset = line.find(needle)
        while offset >= 0:
            x = offset // 3 + radius
            if (
                offset % 3 == 0
                and pixels[x, y - radius] == dot
                and pixels[x, y + radius] == dot
                and pixels[x, y - radius - 1] != dot
                and pixels[x, y + radius + 1] != dot
            ):
                nodes.append((x, y))
            offset = line.find(needle, offset + 3)
    rows = sorted({y for _, y in nodes})
    if len(rows) != 2 or not 5 <= len(nodes) <= 8:
        raise ValueError("Could not identify the two warehouse junction rows.")
    bottom = sorted(point for point in nodes if point[1] == rows[-1])
    open_edges = []
    label_centers = []
    closed = []
    for index, a in enumerate(nodes):
        for b in nodes[index + 1 :]:
            if a[0] != b[0] and a[1] != b[1]:
                continue
            if any(
                point != a
                and point != b
                and min(a[0], b[0]) <= point[0] <= max(a[0], b[0])
                and min(a[1], b[1]) <= point[1] <= max(a[1], b[1])
                for point in nodes
            ):
                continue
            if any(
                pixels[(a[0] * k + b[0] * (4 - k)) // 4, (a[1] * k + b[1] * (4 - k)) // 4] != LANE
                for k in (1, 3)
            ):
                continue
            x, y = (a[0] + b[0]) // 2, (a[1] + b[1]) // 2
            if pixels[x, y] == CLOSED:
                closed.append((a, b))
                continue
            if pixels[x, y] != LANE:
                raise ValueError("Ambiguous aisle midpoint.")
            open_edges.append((a, b))
            if a[0] == b[0]:
                label_centers.append((x + (-27 if x < width // 2 else 27), y))
            else:
                label_centers.append((x, y + (-26 if y == rows[0] else 26)))
    if len(closed) != 1:
        raise ValueError("Expected exactly one closed aisle.")
    # The two marked end bays are always the extreme bottom junctions.
    # A bidirectional route has the same duration in either direction.
    return open_edges, label_centers, (bottom[0], bottom[-1])


def prepare_reading(image_bytes):
    with Image.open(io.BytesIO(image_bytes)) as source:
        image = source.convert("RGB")
    edges, centers, bays = read_geometry(image)
    height = 42 + 73 * ((len(edges) + 3) // 4)
    sheet = Image.new("RGB", (850, height + 80), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=23)
    draw.text((12, 6), "Open aisle travel times (minutes)", fill="black", font=font)
    for i, (x, y) in enumerate(centers):
        left, top = 15 + 208 * (i % 4), 40 + 73 * (i // 4)
        draw.text((left, top + 18), chr(65 + i), fill="black", font=font)
        tile = image.crop((x - 18, y - 14, x + 19, y + 15)).resize(
            (74, 58), Image.Resampling.NEAREST
        )
        sheet.paste(tile, (left + 43, top + 3))
    sheet.paste(image.crop((10, 532, 854, 580)), (3, height + 10))
    output = io.BytesIO()
    sheet.save(output, format="PNG")
    return edges, bays, output.getvalue()


def payload(sheet):
    encoded = base64.b64encode(sheet).decode("ascii")
    return {
        **SETTINGS,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": PROMPT},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64," + encoded}},
                ],
            }
        ],
    }


def route_transcription(edges, bays, text):
    fields = json.loads(text, object_pairs_hook=unique_fields)
    if not isinstance(fields, dict) or set(fields) != {"minutes", "unload", "inspect", "limit"}:
        raise ValueError("Unexpected transcription fields.")
    minutes = fields["minutes"]
    if (
        not isinstance(minutes, list)
        or len(minutes) != len(edges)
        or any(type(n) is not int or n < 1 for n in minutes)
        or any(type(fields[k]) is not int or fields[k] < 0 for k in ("unload", "inspect", "limit"))
    ):
        raise ValueError("Incomplete or invalid visual transcription.")
    graph = nx.Graph()
    graph.add_nodes_from(bays)
    graph.add_weighted_edges_from((a, b, w) for (a, b), w in zip(edges, minutes))
    try:
        travel = nx.shortest_path_length(graph, *bays, weight="weight")
    except nx.NetworkXNoPath:
        return {"verdict": "UNREACHABLE", "total_min": None}
    total = fields["unload"] + fields["inspect"] + travel
    return {"verdict": "YES" if total <= fields["limit"] else "NO", "total_min": total}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("png", type=Path, help="A native-size public LogiForge map")
    parser.add_argument("--reading-sheet", type=Path, help="Export the model input PNG offline and exit")
    args = parser.parse_args()
    try:
        edges, bays, sheet = prepare_reading(args.png.read_bytes())
        if args.reading_sheet:
            args.reading_sheet.write_bytes(sheet)
            parser.exit()
        reply = json.loads(call_groq(payload(sheet), local_key()))
        if reply["model"] != SETTINGS["model"]:
            raise ValueError("Unexpected returned model.")
        reading = reply["choices"][0]["message"]["content"]
        print(json.dumps(route_transcription(edges, bays, reading)))
    except (ValueError, OSError, TypeError, KeyError, IndexError) as exc:
        parser.exit(1, f"Could not route the PNG: {exc}\n")
