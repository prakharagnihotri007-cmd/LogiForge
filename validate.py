"""Check the orthogonal L7 layout and inspect the decoded pixels of each twin."""

from itertools import combinations
from math import dist

from PIL import Image, ImageChops, ImageDraw, ImageFont

from render import GAP_RADIUS, LANE_RADIUS, MARK_RADIUS, NODE_RADIUS, SIZE


def padded(box, n):
    x1, y1, x2, y2 = box
    return (x1-n, y1-n, x2+n, y2+n)


def overlaps(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def edge_box(scene, aisle):
    coords = scene["floor_plan"]["nodes"]
    (x1, y1), (x2, y2) = (coords[node] for node in aisle["ends"])
    if (x1 == x2) == (y1 == y2):
        raise ValueError("Expected a nonzero horizontal or vertical aisle.")
    return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))


def midpoint(box):
    return ((box[0]+box[2]) / 2, (box[1]+box[3]) / 2)


def marker_window(scene, closed):
    aisle = next(a for a in scene["aisles"] if a["id"] == closed)
    x, y = map(int, midpoint(edge_box(scene, aisle)))
    return padded((x, y, x, y), GAP_RADIUS)


def validate_geometry(scene, closed, labels):
    coords = scene["floor_plan"]["nodes"]
    if set(coords) != set(scene["nodes"]):
        raise ValueError("Floor-plan nodes differ from the warehouse graph.")
    nodes = {k: padded((*xy, *xy), NODE_RADIUS) for k, xy in coords.items()}
    racks = scene["floor_plan"]["racks"]
    lanes = {a["id"]: padded(edge_box(scene, a), LANE_RADIUS) for a in scene["aisles"]}
    marker = marker_window(scene, closed)
    features = [*nodes.values(), *racks, *lanes.values(), marker]
    for a, b in combinations([*nodes.values(), *racks], 2):
        if overlaps(a, b):
            raise ValueError("Overlapping rack or junction geometry.")
    for aisle in scene["aisles"]:
        lane = lanes[aisle["id"]]
        obstacles = [*racks, *(v for k, v in nodes.items() if k not in aisle["ends"])]
        if any(overlaps(lane, box) for box in obstacles):
            raise ValueError(f"Aisle collision: {aisle['id']}")
    for a, b in combinations(scene["aisles"], 2):
        if not overlaps(lanes[a["id"]], lanes[b["id"]]):
            continue
        shared = set(a["ends"]) & set(b["ends"])
        if len(shared) == 1:
            # Incident lanes can meet inside their shared junction only.
            x, y = coords[next(iter(shared))]
            junction = padded((x, y, x, y), LANE_RADIUS)
            u, v = lanes[a["id"]], lanes[b["id"]]
            intersection = (max(u[0],v[0]), max(u[1],v[1]), min(u[2],v[2]), min(u[3],v[3]))
            if all(junction[i] <= intersection[i] for i in (0,1)) and all(
                junction[i] >= intersection[i] for i in (2,3)
            ):
                continue
        raise ValueError("Aisles intersect away from a shared junction.")
    if any(overlaps(marker, box) for box in [*racks, *nodes.values()]):
        raise ValueError("Marker intersects a rack or junction.")
    for name, box in labels.items():
        clear = padded(box, 2)
        if clear[0] < 0 or clear[1] < 0 or clear[2] >= SIZE[0] or clear[3] >= SIZE[1]:
            raise ValueError(f"Clipped label: {name}")
        if any(overlaps(clear, obstacle) for obstacle in features):
            raise ValueError(f"Label collision: {name}")
    for (name, a), (other, b) in combinations(labels.items(), 2):
        if overlaps(padded(a, 2), b):
            raise ValueError(f"Label collision: {name}, {other}")


def validate_pixels(scene, closed, image):
    if image.mode != "RGB" or image.size != SIZE:
        raise ValueError("Unexpected PNG mode or dimensions.")
    r, g, b = image.split()
    mask = ImageChops.darker(r.point(lambda n: 255 if 155 <= n <= 205 else 0),
                             g.point(lambda n: 255 if 25 <= n <= 80 else 0))
    mask = ImageChops.darker(mask, b.point(lambda n: 255 if 20 <= n <= 75 else 0))
    bounds = mask.getbbox()
    if bounds is None:
        raise ValueError("Missing closure X.")
    if max(bounds[2]-bounds[0], bounds[3]-bounds[1]) > 2*MARK_RADIUS+6:
        raise ValueError("Multiple or oversized closure marks.")
    points = {(x,y) for x in range(bounds[0],bounds[2]) for y in range(bounds[1],bounds[3])
              if mask.getpixel((x,y))}
    # Count connected components with 8-neighbour connectivity inside the small crop.
    unseen = points.copy()
    stack = [unseen.pop()]
    while stack:
        px, py = stack.pop()
        neighbours = {(px+dx, py+dy) for dx in (-1,0,1) for dy in (-1,0,1)} & unseen
        unseen.difference_update(neighbours)
        stack.extend(neighbours)
    if unseen:
        raise ValueError("Disconnected closure ink.")
    cx = sum(x for x, _ in points)/len(points)
    cy = sum(y for _, y in points)/len(points)
    boxes = {a["id"]: edge_box(scene, a) for a in scene["aisles"]}
    expected = midpoint(boxes.pop(closed))
    error = dist((cx,cy), expected)
    if error > 2:
        raise ValueError(f"Closure centroid misses the expected aisle by {error:.1f} pixels.")
    # Verify both diagonals over their full length and reject off-diagonal ink.
    x, y = round(cx), round(cy)
    for offset in range(-MARK_RADIUS+1, MARK_RADIUS):
        if (x+offset,y+offset) not in points or (x+offset,y-offset) not in points:
            raise ValueError("Closure mark is missing a diagonal.")
    if any(abs(abs(px-cx)-abs(py-cy)) > 4 for px, py in points):
        raise ValueError("Unexpected ink outside the closure X.")
    nearest = min(dist((cx, cy), (max(x1, min(cx, x2)), max(y1, min(cy, y2))))
                  for x1,y1,x2,y2 in boxes.values())
    if nearest <= MARK_RADIUS*2**0.5 + LANE_RADIUS + 2:
        raise ValueError("Closure X is too close to an open aisle.")
    return {"centroid_px": [cx,cy], "centroid_error_px": error,
            "nearest_open_aisle_px": nearest}


def validate_readings(scene, closed, image):
    """Compare printed glyphs, bay endpoints and the open graph with the reference."""
    from assisted import read_geometry
    from render import FLOOR, INK

    def printed(value, box, origin, size, anchor, background):
        actual = image.crop(box).convert("RGB")
        expected = Image.new("RGB", actual.size, background)
        ImageDraw.Draw(expected).text(origin, value, font=ImageFont.load_default(size=size),
                                      anchor=anchor, fill=INK)
        if ImageChops.difference(actual, expected).getbbox():
            raise ValueError(f"Raster transcription mismatch for {value!r}.")

    nodes = scene["floor_plan"]["nodes"]
    open_edges, _, bays = read_geometry(image.convert("RGB"))
    expected = {frozenset(tuple(nodes[n]) for n in a["ends"]) for a in scene["aisles"]
                if a["id"] != closed}
    if {frozenset(edge) for edge in open_edges} != expected or set(bays) != {
            tuple(nodes[scene[k]]) for k in ("start","goal")}:
        raise ValueError("Decoded aisle geometry differs from the reference.")
    for aisle in scene["aisles"]:
        (ax,ay),(bx,by) = (nodes[n] for n in aisle["ends"])
        x,y = (ax+bx)//2,(ay+by)//2
        size = 18 if scene.get("edition") == 2 and aisle["minutes"] >= 10 else 22
        if ax == bx:
            offset = 30 if size == 18 else 27
            x += -offset if x < SIZE[0]//2 else offset
        else:
            y += -26 if y < SIZE[1]//2 else 26
        printed(str(aisle["minutes"]), (x-14,y-12,x+15,y+13), (14,12),size,"mm",FLOOR)
    printed(f"Unload {scene['unload_min']} min   +   inspect {scene['inspect_min']} min   +   travel",
            (16,533,490,580),(20,21),20,"lm","#FCFBF6")
    printed(f"Limit {scene['allowance_min']} min",(620,533,850,580),(208,21),20,"rm","#FCFBF6")


def validate_twins(scene, first, second):
    diff = ImageChops.difference(first, second)
    for closed in scene["closures"]:
        x1,y1,x2,y2 = marker_window(scene, closed)
        box = (x1,y1,x2+1,y2+1)
        if diff.crop(box).getbbox() is None:
            raise ValueError(f"Missing twin difference at {closed}.")
        diff.paste((0,0,0), box)
    if diff.getbbox() is not None:
        raise ValueError("Twins differ outside the closure windows.")
