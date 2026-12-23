# Blender side of card3d.py: one card on a transparent frame, as PNG frames.
#   blender -b -P card3d_blender.py -- '{"front":..,"back":..,"out":"dir/sway_","move":"sway|flip|spin","frames":72,"w":880,"h":1080,"card_px":760,"cycles":false}'
# sway loops seamlessly (last frame leads into the first); flip (back -> front) and spin (one turn) end on the sway's
# first pose, so the reel can hand over to the loop without a jump. "Standard" colours keep the printing exact.
import bpy, json, math, sys

a = json.loads(sys.argv[sys.argv.index("--") + 1])
N, Wpx, Hpx = a["frames"], a.get("w", 880), a.get("h", 1080)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
if a.get("cycles"):
    sc.render.engine = "CYCLES"
    # fast settings for GitHub's CPU: 6 samples, no lamps, no clean-up = as fast as the old 3 + clean-up and text stays sharp (measured 2026-12-23)
    sc.cycles.device = "CPU"; sc.cycles.samples = 6; sc.cycles.use_denoising = False  # no noise to clean: the clean-up smeared small card text (2026-12-23)
    sc.cycles.max_bounces = 0; sc.cycles.use_adaptive_sampling = False
    sc.render.use_persistent_data = True
else:
    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            sc.render.engine = eng; break
        except TypeError:
            pass
sc.render.resolution_x, sc.render.resolution_y = Wpx, Hpx
sc.render.fps = 30; sc.frame_start, sc.frame_end = 1, N
sc.render.film_transparent = True
sc.view_settings.view_transform = "Standard"
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[1].default_value = 0.6

front = bpy.data.images.load(a["front"])
H = 2.0; W = H * front.size[0] / front.size[1]


def mat(name, image=None, color=(0.05, 0.05, 0.05, 1), emit=0.35):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.45
    for k, v in (("Coat Weight", 0.0), ("Specular IOR Level", 0.06)):
        try: b.inputs[k].default_value = v
        except KeyError: pass
    if image:
        t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = image
        t.interpolation = "Cubic"
        # The printing shows exactly as in the picture (owner, 2026-12-23: "sharp, clear, text is clear"): it gives its own light and
        # the lamps only add a thin gloss. Before, the lamps were added on top of the picture: light text boxes went plain white.
        b.inputs["Base Color"].default_value = (0, 0, 0, 1)
        m.node_tree.links.new(t.outputs["Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = 0.97
    else:
        b.inputs["Base Color"].default_value = color
    return m


card = bpy.data.objects.new("Card", None); sc.collection.objects.link(card)
back = bpy.data.images.load(a["back"]) if a.get("back") else None
for side, m, rz in (("F", mat("Front", front), 0), ("B", mat("Back", back), math.pi)):
    bpy.ops.mesh.primitive_plane_add(size=1); p = bpy.context.object
    p.scale = (W, H, 1); p.rotation_euler = (math.pi / 2, 0, rz)
    p.location = (0, -0.005 if side == "F" else 0.005, 0); p.data.materials.append(m); p.parent = card
bpy.ops.mesh.primitive_cube_add(size=1); e = bpy.context.object
e.scale = (W * 0.996, 0.009, H * 0.996); e.data.materials.append(mat("Edge", color=(0.85, 0.85, 0.82, 1))); e.parent = card

vis = H * Hpx / a.get("card_px", 760)
cam = bpy.data.cameras.new("C"); cam.lens = 50; cam.sensor_fit = "VERTICAL"; cam.sensor_height = 24
co = bpy.data.objects.new("Cam", cam); co.location = (0, -vis / 2 / (12 / 50), 0); co.rotation_euler = (math.pi / 2, 0, 0)
sc.collection.objects.link(co); sc.camera = co
for loc, en, col in () if a.get("cycles") else (((-3, -4, 3), 380, (1, 0.95, 0.9)), ((3, -3, -1), 220, (0.7, 0.85, 1)), ((0, 3, 2), 320, (1, 0.85, 0.6))):
    bpy.ops.object.light_add(type="AREA", location=loc); L = bpy.context.object
    L.data.energy = en; L.data.color = col; L.data.size = 3
    c = L.constraints.new("TRACK_TO"); c.target = card


def sway(i, n=72):  # i = 0.. : loops every n frames, starts at (0, 0)
    t = 2 * math.pi * i / n
    return 3.0 * math.sin(t), 11.0 * math.sin(t)


def ease(x):  # ease-out with a small overshoot
    s = 1.4
    x -= 1
    return x * x * ((s + 1) * x + s) + 1


move = a.get("move", "sway")
for i in range(N):
    if move == "sway":
        rx, rz = sway(i, N)
    elif move == "flip":
        k = ease(min(1, i / (N - 1)))
        rx, rz = 6 * (1 - k), 180 + 180 * k
    else:  # spin
        k = ease(min(1, i / (N - 1)))
        rx, rz = 4 * math.sin(math.pi * k), 360 * k
    card.rotation_euler = (math.radians(rx), 0, math.radians(rz))
    card.keyframe_insert("rotation_euler", frame=i + 1)

sc.render.filepath = a["out"]
bpy.ops.render.render(animation=True)
