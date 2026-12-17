"""Unreal Editor Python only. The host passes absolute paths via the environment."""
import os
from pathlib import Path
import struct
import sys

import unreal as ue

sys.path.insert(0, os.environ["INDOOR_ENV"])
from common import camera_config, path_samples, read, save

scene = os.environ["INDOOR_SCENE"]
level = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
package = "/Game/Maps/" + scene


def capture():
    cfg = camera_config(os.environ["INDOOR_CAMERA"])
    out = Path(os.environ["INDOOR_OUT"])
    images = out / "img"
    images.mkdir()
    if not level.load_level(package):
        raise RuntimeError(package)
    world = editor.get_editor_world()
    actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
    for actor in actors.get_all_level_actors():
        if isinstance(actor, ue.Pawn) or "GeneratedSceneCollision" in map(str, actor.tags):
            actor.set_actor_hidden_in_game(True)
            for c in actor.get_components_by_class(ue.PrimitiveComponent):
                c.set_visibility(False, True)
    camera = actors.spawn_actor_from_class(ue.SceneCapture2D, ue.Vector(), ue.Rotator())
    comp = camera.get_component_by_class(ue.SceneCaptureComponent2D)
    lib = ue.RenderingLibrary
    size = cfg["width"], cfg["height"]
    target = lib.create_render_target2d(world_context_object=world, width=size[0], height=size[1],
        format=ue.TextureRenderTargetFormat.RTF_RGBA8,
        clear_color=ue.LinearColor(0, 0, 0, 1), auto_generate_mip_maps=False)
    frames = []
    try:
        target.set_editor_property("target_gamma", cfg["gamma"])
        comp.set_editor_property("texture_target", target)
        comp.set_editor_property("fov_angle", cfg["fov_deg"])
        comp.set_editor_property("capture_source", ue.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
        comp.set_editor_property("capture_every_frame", False)
        comp.set_editor_property("capture_on_movement", False)
        poses = read(os.environ["INDOOR_POSES"])
        for frame, (i, row, (pos, quat)) in enumerate(path_samples(poses), 1):
            camera.set_actor_location(ue.Vector(*pos), False, False)
            camera.set_actor_rotation(ue.Quat(*quat).rotator(), False)
            if frame == 1:
                for _ in range(cfg["warmup_frames"]):
                    comp.capture_scene()
            comp.capture_scene()
            name = f"{frame:05d}.png"
            lib.export_render_target(world, target, str(images), name)
            with (images / name).open("rb") as f:
                header = f.read(24)
            if header[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", header[16:]) != size:
                raise RuntimeError("Invalid RGB export: " + name)
            frames.append({"frame": frame, "image": "img/" + name, "source_index": i,
                           "source_elapsed_s": row.get("elapsed_s"),
                           "source_ground_truth_pose": row["ground_truth_pose"]})
        save(out / "capture_summary.json", dict(cfg, scene=scene, frames=len(frames)))
        save(out / "capture_frames.json", frames)
    finally:
        comp.set_editor_property("texture_target", None)
        lib.release_render_target2d(target)
        actors.destroy_actor(camera)


ue.AssetRegistryHelpers.get_asset_registry().wait_for_completion()
capture()
