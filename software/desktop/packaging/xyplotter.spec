# PyInstaller tarifi: tek dosyalık XYPlotter.exe
# Çalıştırma (software/desktop içinden):  packaging\build.ps1
import importlib.util
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, copy_metadata

ROOT = Path(SPECPATH).parent

datas = [
    (str(ROOT / "xyplotter" / "ui" / "icons"), "xyplotter/ui/icons"),
    (str(ROOT / "xyplotter" / "gcode" / "gwrite_xyplotter.toml"), "xyplotter/gcode"),
    (str(ROOT / "examples"), "examples"),
    (str(ROOT / "xyplotter" / "remote" / "static"), "xyplotter/remote/static"),
]
# vpype komutları (gwrite dahil) paket metaverisindeki "entry point"lerden
# bulunuyor; PyInstaller metaveriyi kendiliğinden almaz.
datas += collect_data_files("vpype") + collect_data_files("vpype_cli")
datas += collect_data_files("vpype_gcode")
# recursive: pnoise gibi bazı bağımlılıklar da kendi metaverisini okuyor.
datas += copy_metadata("vpype", recursive=True) + copy_metadata("vpype-gcode")

# tomli (vpype'ın TOML okuyucusu) mypyc ile derlenmiş; asıl kod adı her sürümde
# değişen ayrı bir modülde ("c787...__mypyc") ve PyInstaller onu göremiyor.
SITE = Path(importlib.util.find_spec("tomli").origin).parent.parent
MYPYC = [f.name.split(".")[0] for f in SITE.glob("*__mypyc*.pyd")]

a = Analysis(
    [str(ROOT / "packaging" / "run_app.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=["vpype_gcode", "vpype_gcode.gwrite", "serial.tools.list_ports_windows",
                   *MYPYC],
    # Kullanılmayan ağır modüller (vpype'ın görüntüleyicisi, test araçları)
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.QtNetwork", "PySide6.QtTest", "PySide6.QtOpenGL"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas,
    name="XYPlotter",
    icon=str(ROOT / "packaging" / "xyplotter.ico"),
    console=False,
    upx=False,                # UPX'li exe'leri virüs tarayıcıları daha sık işaretliyor
)
