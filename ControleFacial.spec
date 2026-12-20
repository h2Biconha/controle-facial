from PyInstaller.utils.hooks import collect_dynamic_libs

analise = Analysis(
    ["rosto.py"],
    binaries=collect_dynamic_libs("mediapipe"),
    datas=[("face_landmarker.task", ".")],
    hiddenimports=["mediapipe.tasks.c"],
    excludes=["tkinter", "PIL.AvifImagePlugin", "PIL._avif"],
    hooksconfig={"matplotlib": {"backends": ["Agg"]}},
)
# Somente webcams locais (MSMF ou DirectShow). Não abrimos arquivos de vídeo.
analise.binaries = [item for item in analise.binaries
                    if "opencv_videoio_ffmpeg" not in item[0].lower()]
exe = EXE(
    PYZ(analise.pure), analise.scripts, analise.binaries, analise.datas, [],
    name="ControleFacial", console=False, upx=False,
)
