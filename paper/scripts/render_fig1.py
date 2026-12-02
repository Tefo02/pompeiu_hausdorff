"""Renderiza a Figura 1 do artigo (par tetwild_1088140) no Blender.

Uso (a partir da raiz do repositório):
    blender -b -P paper/scripts/render_fig1.py -- <pasta_do_par> <pasta_de_saida> [tamanho_px]

<pasta_do_par> contém A.obj (malha original do Thingi10K) e B.obj (superfície
gerada pelo TetWild), como em meshes/thingi10k/obj/tetwild_1088140/. São
gerados três PNG com fundo transparente:
    1088140_original.png      malha A sozinha
    1088140_sobreposta.png    A (magenta) e B (cinza) sobrepostas
    1088140_detalhe.png       detalhe da sobreposição

Renderizador Workbench, iluminação de estúdio e câmeras fixas, para que a
figura seja reproduzível. Testado com Blender 5.3.0.
Com o Blender instalado via snap, as pastas de entrada e saída precisam estar
dentro de $HOME (o snap não enxerga o /tmp do sistema). Tamanho padrão: 1000 px.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if len(args) < 2:
    sys.exit("uso: blender -b -P render_fig1.py -- <pasta_do_par> <pasta_de_saida> [tamanho_px]")
PAR, SAIDA = args[0], args[1]
TAMANHO = int(args[2]) if len(args) > 2 else 1000
PREFIXO = "1088140"

MAGENTA = (0.80, 0.15, 0.80, 1.0)
CINZA = (0.80, 0.80, 0.80, 1.0)

# Câmeras: direção (a partir do centro do objeto), alvo relativo ao centro
# (em unidades da malha) e distância em múltiplos do raio da caixa envolvente.
VISTA_GERAL = dict(direcao=(0.45, -0.9, 1.25), alvo=(0.0, 0.0, -1.0), distancia=2.55)
VISTA_DETALHE = dict(direcao=(0.55, -1.0, 0.95), alvo=(-8.0, -8.0, 2.0), distancia=0.55)


def limpar_cena():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def importar(caminho, nome, cor):
    bpy.ops.wm.obj_import(filepath=caminho, forward_axis="Y", up_axis="Z")
    obj = bpy.context.selected_objects[0]
    obj.name = nome
    mat = bpy.data.materials.new(nome + "_mat")
    mat.diffuse_color = cor
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.use_smooth = False
    return obj


def caixa(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return (lo + hi) / 2, (hi - lo).length / 2


def configurar_render(cena):
    cena.render.engine = "BLENDER_WORKBENCH"
    cena.render.resolution_x = TAMANHO
    cena.render.resolution_y = TAMANHO
    cena.render.resolution_percentage = 100
    cena.render.film_transparent = True
    cena.render.image_settings.file_format = "PNG"
    cena.render.image_settings.color_mode = "RGBA"
    cena.display.render_aa = "16"
    sh = cena.display.shading
    sh.light = "STUDIO"
    sh.color_type = "MATERIAL"
    sh.show_cavity = True
    sh.cavity_type = "WORLD"
    sh.show_shadows = False
    cena.view_settings.view_transform = "Standard"


def posicionar_camera(cena, centro, raio, vista):
    cam = cena.camera
    alvo = centro + Vector(vista["alvo"])
    direcao = Vector(vista["direcao"]).normalized()
    cam.location = alvo + direcao * raio * vista["distancia"]
    cam.rotation_euler = (alvo - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 50
    cam.data.clip_start = raio * 0.01
    cam.data.clip_end = raio * 20


def renderizar(cena, arquivo):
    cena.render.filepath = os.path.join(SAIDA, arquivo)
    bpy.ops.render.render(write_still=True)
    print("gravado:", cena.render.filepath)


limpar_cena()
cena = bpy.context.scene
configurar_render(cena)
cam_data = bpy.data.cameras.new("camera")
cam = bpy.data.objects.new("camera", cam_data)
cena.collection.objects.link(cam)
cena.camera = cam

A = importar(os.path.join(PAR, "A.obj"), "A_original", MAGENTA)
B = importar(os.path.join(PAR, "B.obj"), "B_tetwild", CINZA)
centro, raio = caixa([A])
os.makedirs(SAIDA, exist_ok=True)

# (a) malha original sozinha
B.hide_render = True
posicionar_camera(cena, centro, raio, VISTA_GERAL)
renderizar(cena, f"{PREFIXO}_original.png")

# (b) e (c) A (magenta) sobreposta a B (cinza)
B.hide_render = False
renderizar(cena, f"{PREFIXO}_sobreposta.png")
posicionar_camera(cena, centro, raio, VISTA_DETALHE)
renderizar(cena, f"{PREFIXO}_detalhe.png")
