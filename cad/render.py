"""Render the saved models through a running FreeCAD GUI (FreeCADMCP RPC).

usage: python render.py <port> <file.FCStd> [<file.FCStd> ...]
Host-side script - never push it into FreeCAD (it would RPC itself).
"""
import base64
import io
import os
import socket
import sys
import xmlrpc.client

from PIL import Image

socket.setdefaulttimeout(60)
HERE = os.path.dirname(os.path.abspath(__file__))
COLORS = {  # label prefix -> RGB 0..1
    "base_": (0.75, 0.75, 0.78), "deck": (0.80, 0.80, 0.75), "tower": (0.75, 0.75, 0.78),
    "outrigger": (0.75, 0.75, 0.78), "arm_bar": (0.55, 0.57, 0.60), "arm_tube": (0.75, 0.75, 0.78), "cross_tube": (0.75, 0.75, 0.78),
    "turntable": (0.20, 0.45, 0.85), "tt_": (0.15, 0.15, 0.15), "kfl08": (0.80, 0.80, 0.82), "arm_motor": (0.15, 0.15, 0.15),
    "arm_mount": (0.95, 0.55, 0.10), "hub": (0.95, 0.55, 0.10), "saddle": (0.95, 0.55, 0.10), "clamp": (0.95, 0.55, 0.10),
    "cam_bracket": (0.95, 0.55, 0.10), "pedestal": (0.95, 0.55, 0.10), "roller_bracket": (0.95, 0.55, 0.10), "skate_608": (0.80, 0.80, 0.82), "closeup": (0.10, 0.10, 0.10),
    "projector": (0.92, 0.92, 0.92), "camera": (0.10, 0.60, 0.30),
    "part_envelope": (0.85, 0.20, 0.20), "projector_cone": (1.0, 0.95, 0.30),
    "camera_cone": (0.30, 0.90, 0.50),
}
CODE = r'''
import FreeCAD as App, FreeCADGui as Gui
for d in list(App.listDocuments()):
    if d.startswith("scanner"): App.closeDocument(d)
doc = App.openDocument(PATH)
Gui.setActiveDocument(doc.Name)
for o in doc.Objects:
    if not hasattr(o, "Shape"): continue
    v = o.ViewObject
    o.Visibility = True
    v.show()
    for k, c in COLORS.items():
        if o.Label.startswith(k):
            v.ShapeColor = c
            break
    v.DisplayMode = "Flat Lines"
    if o.Label == "part_envelope": v.Transparency = 75
    if o.Label.endswith("_cone"): v.Transparency = 80; v.DisplayMode = "Shaded"
Gui.Selection.clearSelection()
view = Gui.activeDocument().activeView()
view.viewIsometric()
view.fitAll()
'''


def main(port, files):
    s = xmlrpc.client.ServerProxy(f"http://127.0.0.1:{port}", allow_none=True)
    print(s.get_instance_info())
    for f in files:
        path = os.path.abspath(f).replace("\\", "/")
        r = s.execute_code(f"PATH={path!r}\nCOLORS={COLORS!r}\n" + CODE)
        if not r.get("success", True):
            print(r)
        shot = s.get_active_screenshot(os.environ.get("SL_VIEW", "Back"), 1400, 1100)
        data = shot.get("data", shot) if isinstance(shot, dict) else shot
        img = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
        bb = Image.eval(img, lambda p: 255 - p).getbbox()
        if bb:
            img = img.crop((max(bb[0] - 20, 0), max(bb[1] - 20, 0), bb[2] + 20, bb[3] + 20))
        out = os.path.splitext(path)[0] + ".png"
        img.save(out)
        print("wrote", out, img.size)


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2:])
