"""Unreal Editor Python only. The host passes absolute paths via the environment."""
import os

import unreal as ue

scene = os.environ["INDOOR_SCENE"]
level = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
package = "/Game/Maps/" + scene


def build():
    assets = ue.get_editor_subsystem(ue.EditorAssetSubsystem)
    if assets.does_asset_exist(package):
        raise FileExistsError(package)
    base = "/Game/SceneAssets/" + scene
    splat = assets.load_asset(base + "_splat")
    mesh = assets.load_asset(base + "_collision")
    if not isinstance(splat, ue.GaussianSplatAsset) or not isinstance(mesh, ue.StaticMesh):
        raise TypeError("Expected a NanoGS GaussianSplatAsset and a StaticMesh")
    if not level.new_level(package, is_partitioned_world=False):
        raise RuntimeError(package)
    world = editor.get_editor_world()
    spawn = ue.IndoorMapLibrary.spawn_direct
    wall = spawn(world, ue.StaticMeshActor, ue.Rotator(roll=-90, pitch=0, yaw=90))
    wall.tags = [ue.Name("GeneratedSceneCollision"), ue.Name(scene)]
    wall.set_actor_label(scene + "_collision")
    c = wall.static_mesh_component
    c.set_static_mesh(mesh)
    c.set_collision_profile_name("BlockAll")
    c.set_collision_enabled(ue.CollisionEnabled.QUERY_AND_PHYSICS)
    c.set_editor_property("generate_overlap_events", False)
    c.set_hidden_in_game(True, True)
    c.set_editor_property("cast_shadow", False)
    visual = spawn(world, ue.GaussianSplatActor, ue.Rotator())
    visual.tags = [ue.Name("GeneratedSceneSplat"), ue.Name(scene)]
    visual.set_actor_label(scene + "_splat")
    g = visual.get_editor_property("gaussian_splat_component")
    g.set_splat_asset(splat)
    if g.get_splat_asset() != splat or c.static_mesh != mesh:
        raise RuntimeError("Asset binding failed")
    if not level.save_current_level():
        raise RuntimeError("Could not save " + package)


ue.AssetRegistryHelpers.get_asset_registry().wait_for_completion()
build()
