import asyncio
import os
import shutil
import subprocess

try:
    import edge_tts
except ImportError:
    edge_tts = None

try:
    from gTTS import gTTS
except ImportError:
    gTTS = None

OUT_MP4 = "arkadas_uyumu_3d.mp4"
WORK = "_work_3d"
VOICE = "tr-TR-EmelNeural"

SCENES = [
    ("Giris", "Arkadaş ortamında uyum saygı, sınır ve güvenle ayakta kalır. Bugün beş temel kurala bakıyoruz.", (0.16, 0.24, 0.42), 8.5),
    ("Kural 1", "Birinci kural: Karşındaki konuşurken sözünü kesme; önce anlamaya çalış.", (0.14, 0.36, 0.44), 10.0),
    ("Kural 2", "İkinci kural: Herkesin zamanına, alanına ve hayır deme hakkına saygı göster.", (0.18, 0.40, 0.34), 10.0),
    ("Kural 3", "Üçüncü kural: Arkadan konuşmak yerine kırgınlığı doğrudan ve sakin dile getir.", (0.42, 0.28, 0.18), 10.0),
    ("Kural 4", "Dördüncü kural: Planlara zamanında uy, yükü tek kişinin sırtına bırakma.", (0.30, 0.22, 0.44), 10.0),
    ("Kural 5", "Beşinci kural: Şakalar küçültmemeli; kırgınlık olursa içtenlikle özür dile.", (0.16, 0.34, 0.48), 10.0),
    ("Ozet", "Özetle: Dinlemek, sınır koymak ve paylaşmak dostluğu kalıcı kılar.", (0.15, 0.22, 0.38), 9.5),
]

BLENDER_SCRIPT = """
import bpy, math, sys, mathutils

args = sys.argv[sys.argv.index("--") + 1:]
out_png = args[0]
r, g, b = float(args[1]), float(args[2]), float(args[3])
idx = int(args[4])

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
if 'CYCLES' in engines:
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
elif 'BLENDER_EEVEE_NEXT' in engines:
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
else:
    scene.render.engine = engines[0]

scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.filepath = out_png

world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (r * 0.65, g * 0.65, b * 0.75, 1.0)
    bg.inputs[1].default_value = 1.2

def make_mat(name, col, rough=0.35, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*col, 1.0)
        if "Roughness" in bsdf.inputs:
            bsdf.inputs["Roughness"].default_value = rough
        if "Metallic" in bsdf.inputs:
            bsdf.inputs["Metallic"].default_value = metal
    return m

bpy.ops.mesh.primitive_plane_add(size=18, location=(0, 0, 0))
floor = bpy.context.active_object
floor.data.materials.append(make_mat("Floor", (0.12, 0.14, 0.18), rough=0.22))

bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1.8, depth=0.12, location=(0, 0, 0.95))
table = bpy.context.active_object
table.data.materials.append(make_mat("Table", (0.45, 0.28, 0.16), rough=0.35))

palette = [
    ((0.85, 0.35, 0.28), (0.86, 0.66, 0.54)),
    ((0.22, 0.62, 0.55), (0.78, 0.58, 0.46)),
    ((0.90, 0.68, 0.24), (0.91, 0.74, 0.62)),
]
positions = [(-2.2, -0.4), (0.0, 0.35), (2.2, -0.4)]

for i, (px, py) in enumerate(positions):
    coat_c, skin_c = palette[(i + idx) % len(palette)]
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.52, location=(px, py, 1.35))
    body = bpy.context.active_object
    body.scale = (1.05, 0.75, 1.35)
    body.data.materials.append(make_mat(f"Coat_{i}", coat_c, rough=0.65))

    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=24, radius=0.34, location=(px, py, 2.25))
    head = bpy.context.active_object
    head.data.materials.append(make_mat(f"Skin_{i}", skin_c, rough=0.45))

bpy.ops.object.light_add(type='AREA', location=(3.5, -4.0, 5.5))
key = bpy.context.active_object
key.data.energy = 450
key.data.color = (1.0, 0.94, 0.86)

bpy.ops.object.light_add(type='POINT', location=(-4.0, -2.0, 3.2))
fill = bpy.context.active_object
fill.data.energy = 180
fill.data.color = (0.72, 0.85, 1.0)

cam_x = math.sin(idx * 0.7) * 1.1
bpy.ops.object.camera_add(location=(cam_x, -6.4, 2.45))
cam = bpy.context.active_object
direction = mathutils.Vector((0.0, 0.0, 1.55)) - cam.location
cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
scene.camera = cam

bpy.ops.render.render(write_still=True)
"""


def ffprobe_sec(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path
    ], text=True).strip()
    return float(out)


async def _edge_save(text, mp3_path):
    comm = edge_tts.Communicate(text, VOICE, rate="-3%")
    await asyncio.wait_for(comm.save(mp3_path), timeout=30)


def make_tts(text, mp3_path):
    if edge_tts is not None:
        try:
            asyncio.run(_edge_save(text, mp3_path))
            if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 400:
                return True
        except Exception as e:
            print(f"[edge-tts fallback] {e}")
    if gTTS is not None:
        try:
            gTTS(text=text, lang="tr").save(mp3_path)
            return os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 400
        except Exception as e:
            print(f"[gTTS failed] {e}")
    return False


def main():
    if os.path.exists(WORK):
        shutil.rmtree(WORK)
    if os.path.exists(OUT_MP4):
        os.remove(OUT_MP4)
    os.makedirs(WORK, exist_ok=True)

    bl_path = os.path.join(WORK, "scene.py")
    with open(bl_path, "w", encoding="utf-8") as f:
        f.write(BLENDER_SCRIPT)

    env = os.environ.copy()
    env.setdefault("MESA_GL_VERSION_OVERRIDE", "3.3")

    segments = []
    for i, (title, narration, (r, g, b), min_dur) in enumerate(SCENES):
        png_path = os.path.join(WORK, f"scene_{i}.png")
        mp3_path = os.path.join(WORK, f"voice_{i}.mp3")
        seg_path = os.path.join(WORK, f"seg_{i}.mp4")

        print(f"[Blender] Sahne {i} ({title}) renderlaniyor...")
        proc = subprocess.run(
            [
                "blender", "--background", "--factory-startup",
                "--python", bl_path, "--",
                png_path, str(r), str(g), str(b), str(i),
            ],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if proc.returncode != 0:
            print(proc.stdout[-3000:])
            raise subprocess.CalledProcessError(proc.returncode, proc.args)

        ok = make_tts(narration, mp3_path)
        dur = max(ffprobe_sec(mp3_path) + 1.0, min_dur) if ok else min_dur

        vf = (
            "scale=1380:776,"
            "zoompan=z='min(zoom+0.0008,1.12)':d=1:s=1280x720:fps=24,"
            "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
            f"text='{title}':fontcolor=white:fontsize=44:x=48:y=36:"
            "box=1:boxcolor=black@0.55:boxborderw=12,"
            "format=yuv420p"
        )

        cmd = ["ffmpeg", "-y", "-loop", "1", "-i", png_path]
        if ok:
            cmd += ["-i", mp3_path]
        else:
            cmd += ["-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]

        cmd += [
            "-t", f"{dur:.2f}",
            "-vf", vf,
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-shortest",
            seg_path,
        ]
        subprocess.run(cmd, check=True)
        segments.append(seg_path)

    list_txt = os.path.join(WORK, "list.txt")
    with open(list_txt, "w", encoding="utf-8") as f:
        for s in segments:
            f.write(f"file '{os.path.abspath(s)}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_txt,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        OUT_MP4,
    ], check=True)
    print("HAZIR:", OUT_MP4)


if __name__ == "__main__":
    main()
