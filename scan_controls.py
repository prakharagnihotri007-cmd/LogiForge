"""Create six unscored scan-style controls from the frozen diagnostic panel."""
import json
from math import cos, radians, sin, dist

from PIL import Image, ImageChops, ImageOps

from render_l7 import pixel_digest
from visual_study import ROOT, persist, PROMPTS
from validate import marker_window


def scan_style(rgb, scene, closed, angle):
    """Recolour, rotate and verify a scan-style copy that keeps one visible closure."""
    # One subdued amber X remains distinguishable against blue-grey aisles.
    layers = [ch.point(lambda v, wanted=w: 255 if v == wanted else 0)
              for ch,w in zip(rgb.split(), (181,52,48))]
    marker = ImageChops.darker(ImageChops.darker(*layers[:2]),layers[2])
    paper = ImageOps.colorize(ImageOps.grayscale(rgb), "#293947", "#e9eef0")
    ink = (160,111,73)
    paper.paste(ink, (0,0,*paper.size), marker)
    image = paper.rotate(angle, Image.Resampling.BILINEAR, expand=True, fillcolor="#e9eef0")
    channels = [ch.point(lambda v,wanted=w: 255 if v == wanted else 0)
                for ch,w in zip(image.split(),ink)]
    footprint = ImageChops.darker(ImageChops.darker(*channels[:2]),channels[2])
    bounds = footprint.getbbox()
    if not bounds:
        raise ValueError("The scan transformation erased the closure.")
    x0,y0,x1,y1 = marker_window(scene,closed)
    dx,dy=(x0+x1)/2-rgb.width/2,(y0+y1)/2-rgb.height/2
    theta=radians(angle)
    expected=(image.width/2+dx*cos(theta)+dy*sin(theta),
              image.height/2-dx*sin(theta)+dy*cos(theta))
    if dist(expected,((bounds[0]+bounds[2]-1)/2,(bounds[1]+bounds[3]-1)/2))>2:
        raise ValueError("Closure moved to the wrong rendered position.")
    return image


def make_controls(root=ROOT):
    target = root.parent / "visual-style-controls"
    manifest = json.loads((root / "manifest.json").read_bytes())
    items = []
    for item in manifest["items"]:
        pair = item["pair"]
        if pair not in ("p001", "p002", "p003"):
            continue
        scene = json.loads((root / pair / "scene.json").read_bytes())
        path = (root / item["id"]).with_suffix(".png")
        with Image.open(path) as source:
            rgb = source.convert("RGB")
        if pixel_digest(rgb) != item["pixel_sha256"]:
            raise ValueError("Source raster differs from its frozen input.")
        angle = {"p001": 2, "p002": -2, "p003": 3}[pair]
        image = scan_style(rgb, scene, item["closed"], angle)
        folder=target/pair
        folder.mkdir(parents=True,exist_ok=True)
        file=(target/item["id"]).with_suffix(".png")
        if file.exists():
            with Image.open(file) as previous:
                if pixel_digest(image)!=pixel_digest(previous):
                    raise ValueError("Frozen scan changed.")
        else:
            image.save(file)
        persist(folder/"scene.json",scene)
        items.append({**item,"pixel_sha256":pixel_digest(image),"source_pixel_sha256":item["pixel_sha256"],
                      "rotation_degrees":angle})
    persist(target/"manifest.json",dict(items=items,schedule=[[i["id"],"direct"] for i in items],
                                       prompts=PROMPTS))
    return target


if __name__ == "__main__":
    print(make_controls())

