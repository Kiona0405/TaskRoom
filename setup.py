from pathlib import Path
import runpy
Path("build").mkdir(exist_ok=True)
runpy.run_path("make_icon.py")
from setuptools import setup

setup(
    name="Task Room",
    app=["desktop.py"],
    options={"py2app": dict(
        argv_emulation=False,
        iconfile="build/room.icns", resources=["index.html", "focus.sh"], strip=False, excludes=["tkinter","setuptools","pip"],
        plist=dict(CFBundleIdentifier="local.nao.taskroom",
                   CFBundleDisplayName="Task Room",
                   NSHighResolutionCapable=True,
                   NSAppleEventsUsageDescription="作業を選択したときに iTerm の該当ペインを表示します。"),
    )},
)
