"""Host-side launcher. Launch one UE Python map or camera example."""
import argparse
import os
from pathlib import Path
import subprocess

from .common import CAMERA, camera_config, path_samples, read

ROOT = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser()
    p.add_argument("job", choices=["map", "capture"])
    p.add_argument("scene")
    p.add_argument("--editor", default=os.getenv("UE_EDITOR"))
    p.add_argument("--poses", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--camera", type=Path, default=CAMERA)
    a = p.parse_args()
    if not a.editor or not a.scene.isascii() or not a.scene.replace("_", "a").isalnum():
        p.error("Set UE_EDITOR and supply a scene name using letters, digits and underscores")
    content = ROOT / "Content"
    level = content / "Maps" / (a.scene + ".umap")
    for suffix in ("_splat", "_collision"):
        asset = content / "SceneAssets" / (a.scene + suffix + ".uasset")
        if not asset.is_file():
            raise FileNotFoundError(asset)
    env = dict(os.environ, INDOOR_SCENE=a.scene, INDOOR_ENV=str(ROOT))
    cmd = [a.editor, str(ROOT / "Indoor.uproject"), "-unattended", "-nosplash",
           "-nosound", "-nop4", "-stdout", "-FullStdOutLogOutput"]
    if a.job == "map":
        script = ROOT / "build_map.py"
        if level.exists():
            raise FileExistsError(level)
        cmd += ["-nullrhi", "-run=pythonscript", f"-script={script}"]
    else:
        script = ROOT.parent / "trajectory" / "capture.py"
        if not level.is_file():
            raise FileNotFoundError(level)
        if not a.poses or not a.out:
            p.error("capture requires --poses and --out")
        camera_config(a.camera)
        count = sum(1 for _ in path_samples(read(a.poses)))
        if not count:
            p.error("No path samples")
        a.out.mkdir(parents=True, exist_ok=False)
        env.update(INDOOR_POSES=str(a.poses.resolve()), INDOOR_OUT=str(a.out.resolve()),
                   INDOOR_CAMERA=str(a.camera.resolve()))
        cmd += ["-RenderOffscreen", f"-ExecutePythonScript={script}"]
    subprocess.run(cmd, env=env, check=True)
    if not level.is_file():
        raise RuntimeError("No level saved; inspect Saved/Logs")
    if a.job == "capture" and len(read(a.out / "capture_frames.json")) != count:
        raise RuntimeError("Incomplete image sequence")


if __name__ == "__main__":
    main()
