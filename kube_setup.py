"""Install only the Codex components in an explicitly selected container."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import kube

ROOT = Path(__file__).resolve().parent
FILES = ("choices.py", "lifecycle.py", "taskroom_mcp.py", "pod_agent.py",
         "codex_hook.py", "launch_codex.py", "install_skill.py", ".codex/hooks.json",
         ".agents/skills/task-room/SKILL.md", ".agents/skills/task-room/agents/openai.yaml")

INSTALL = """
import json, os, shutil, sys
from pathlib import Path
if sys.version_info < (3,11) or not shutil.which('codex'):
    sys.exit('Python 3.11+ and codex on PATH are required')
root=Path.home()/'.local/share/task-room'
if root.is_symlink() or (root.exists() and not (root/'.taskroom-managed').is_file()):
    sys.exit('Existing unmanaged path: '+str(root))
root.mkdir(parents=True,exist_ok=True,mode=0o700)
(root/'.taskroom-managed').touch()
for name,contents in json.load(sys.stdin).items():
    path=root/name
    if root.resolve() not in path.resolve().parents or path.is_symlink():
        sys.exit('Invalid installation path')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(contents,encoding='utf-8')
os.execv(sys.executable,[sys.executable,str(root/'install_skill.py')])
"""


def configure(target, path, remove=False):
    argv = kube.command(target)
    targets = kube.load(path)
    if remove:
        targets = [t for t in targets if kube.command(t) != argv]
    else:
        files = {f: (ROOT / f).read_text() for f in FILES}
        subprocess.run(argv + ["-c", INSTALL], input=json.dumps(files).encode(), check=True)
        if not any(kube.command(t) == argv for t in targets):
            targets.append(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        json.dump(targets, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    os.replace(stream.name, path)


if __name__ == "__main__":
    target = {k: os.environ.get(k.upper(), "") for k in ("context", "namespace", "pod", "container")}
    if not all(target.values()):
        sys.exit("CONTEXT, NAMESPACE, POD, CONTAINER を指定してください")
    try:
        configure(target, kube.CONFIG, remove=sys.argv[1] == "remove")
    except (ValueError, OSError, subprocess.CalledProcessError, KeyError, TypeError) as error:
        sys.exit(str(error))
    print(f"{kube.CONFIG} を更新しました。Mac の Task Room を再起動してください。")
