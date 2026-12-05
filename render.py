"""Draw a public, answer-blind L7 map from its scene and fixed floor geometry."""

from PIL import Image, ImageDraw, ImageFont


SIZE = (864, 586)
FLOOR = "#F4F6EF"
INK = "#153D36"
LANE_RADIUS = 8
NODE_RADIUS = 7
GAP_RADIUS = 15
MARK_RADIUS = 9


def render_map(scene, closed):
    image = Image.new("RGB", SIZE, "#FCFBF6")
    draw = ImageDraw.Draw(image)
    labels = {}

    def label(name, xy, value, size=18, anchor="mm", fill=INK):
        font = ImageFont.load_default(size=size)
        labels[name] = draw.textbbox(xy, value, font=font, anchor=anchor)
        draw.text(xy, value, font=font, fill=fill, anchor=anchor)

    draw.rectangle((0, 0, 863, 85), fill="#164B42")
    label("title", (32, 42), "Warehouse floor plan", 33, "lm", "#FFFFFF")
    label("lot", (832, 42), f"Lot {scene['lot']}", 25, "rm", "#FFFFFF")
    draw.rounded_rectangle((26, 104, 838, 474), radius=14, fill=FLOOR, outline="#C4CFC3", width=2)
    plan = scene["floor_plan"]
    nodes = plan["nodes"]
    for left, top, right, bottom in plan["racks"]:
        draw.rectangle((left, top, right, bottom), fill="#BACDC0", outline="#839E8D", width=2)
        for i in range(1, 5):
            x = left + (right - left) * i // 5
            draw.line((x, top+3, x, bottom-3), fill="#E7EEE6", width=2)
        draw.line((left+2, (top+bottom)//2, right-2, (top+bottom)//2), fill="#E7EEE6", width=3)

    for aisle in scene["aisles"]:
        a, b = (nodes[key] for key in aisle["ends"])
        if a[0] != b[0] and a[1] != b[1]:
            raise ValueError("The L7 template requires orthogonal aisles.")
        draw.line([tuple(a), tuple(b)], fill="#CEDAD4", width=2*LANE_RADIUS+1)
        draw.line([tuple(a), tuple(b)], fill="#516F66", width=2)
        x, y = (a[0]+b[0])//2, (a[1]+b[1])//2
        if a[0] == b[0]:
            xy = (x-27 if x < SIZE[0]//2 else x+27, y)
        else:
            xy = (x, y-26 if y < SIZE[1]//2 else y+26)
        size = 18 if scene.get("edition") == 2 and aisle["minutes"] >= 10 else 22
        if size == 18 and a[0] == b[0]:
            xy = (x-30 if x < SIZE[0]//2 else x+30, y)
        label(aisle["id"], xy, str(aisle["minutes"]), size)
        if aisle["id"] == closed:
            draw.rectangle((x-GAP_RADIUS, y-GAP_RADIUS, x+GAP_RADIUS, y+GAP_RADIUS), fill=FLOOR)
            r = MARK_RADIUS
            for sign in (-1, 1):
                draw.line((x-r, y-sign*r, x+r, y+sign*r), fill="#B53430", width=4)

    for x, y in nodes.values():
        r = NODE_RADIUS
        draw.ellipse((x-r, y-r, x+r, y+r), fill=INK)
    for key, title in [(scene["start"], "Inspect"), (scene["goal"], "Cold room")]:
        x, y = nodes[key]
        draw.line((x, y+NODE_RADIUS+1, x, y+47), fill="#A9B9AF", width=2)
        draw.rounded_rectangle((x-63, y+47, x+63, y+78), radius=5, fill="#D9E7DD")
        label("bay_"+key, (x, y+62), title)
    draw.rounded_rectangle((350, 424, 514, 455), radius=5, fill="#E9E0C8")
    if scene.get("edition") == 2:
        label("dock", (432, 439), "Handling time only", 16)
        for key,(x,y) in nodes.items():
            label("junction_"+key, (x+16,y-22 if key.startswith("T") else y+22), key, 15)
    else:
        label("dock", (432, 439), "Unloading dock")
    label("legend", (36, 503), "Aisle numbers = travel minutes     /     X = closed aisle", 17, "lm")
    draw.line((32, 529, 832, 529), fill="#C4CFC3")
    label("dwell", (36, 554), f"Unload {scene['unload_min']} min   +   inspect {scene['inspect_min']} min   +   travel", 20, "lm")
    label("limit", (828, 554), f"Limit {scene['allowance_min']} min", 20, "rm")
    return image, labels
