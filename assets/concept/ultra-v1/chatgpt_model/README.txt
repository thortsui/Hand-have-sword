RUNE STONE GOLEM — HEAD / GAME ASSET
===================================
Procedural interpretation of the supplied concept art. Head only, single glowing
angular eye, layered faceted dark granite, metallic gold veins and rune strokes.

FILES
  rune_golem_head.glb       glTF 2.0 binary, self-contained, preferred for three.js
  rune_golem_head.obj       Wavefront mesh, triangulated, flat normals, UVs
  rune_golem_head.mtl       Wavefront materials (keep next to OBJ and PNG)
  granite_basecolor.png    512 x 512 seamless color map, embedded in GLB
  rebuild_golem.py         deterministic Blender 4.x procedural rebuild script
  preview_3quarter.png     actual geometry render, 1440 x 1200, with bloom

SPECIFICATIONS
  12,699 triangles total (both exports verified)
  38,097 face-corner vertices before any importer optimization
  11 used material groups / GLB primitives
  Bounds: X [-1.196882, 1.164710], Y [-0.004367, 2.503830], Z [-1.018388, 1.013070]
  Size: 2.361592 m wide x 2.508197 m tall x 2.031458 m deep
  Y-up, +Z faces forward, right-handed, units meters; origin near bottom center.
  Stone: 6 used granite color variants, shared tiling texture, flat normals.
  Gold: Rune_Gold (3,762 triangles), actual narrow mesh inlay / veins.
  Eye: Eye_Amber (21 triangles) and Eye_Hot_Core (16 triangles).
  GLB emissive strengths: 2.15 gold, 5.0 amber, 8.0 core via
  KHR_materials_emissive_strength. Texture is embedded; no external file needed.

THREE.JS
  Load the GLB using GLTFLoader; no scale or axis conversion is necessary.
  Supply lights (e.g. ambient/hemisphere plus directional) for the stone.
  Emission is built into the material, but the soft halo in the preview is a
  post-process effect. Use UnrealBloomPass with an appropriate threshold/strength
  and a linear/HDR postprocessing pipeline. Adjust exposure for your game.
  OBJ/MTL has Ke emission values, but support for these, especially HDR emission,
  differs between OBJ importers. GLB is recommended.

BLENDER 4.x
  WARNING: running rebuild_golem.py clears the current scene. Use a blank file.
  Open the script in Blender's Text Editor, then Run Script. Alternatively:
    blender --background --python rebuild_golem.py
  Optional -- --export produces separate Blender-generated exports.
  The script reconstructs the geometry using seeded Voronoi-like clipping,
  irregular bevels, surface-conforming gold ribbons, and eye geometry; it does not
  load the supplied GLB or OBJ. If the adjacent texture is missing, it regenerates
  it from a fixed seed. Blender native coordinates are Z-up, as expected.

VALIDATION AND LIMITATIONS
  GLB binary structure, accessor bounds, indices and geometry were checked;
  both GLB and OBJ were independently loaded using trimesh. Triangle counts match,
  and maximum corresponding oriented vertex difference is less than 0.000001 m.
  Python syntax checked and standalone procedural generator executed. Blender
  and browser three.js execution were not available in the build environment;
  Blender-specific execution and actual browser performance remain untested.
  Preview uses a Python software rasterizer with actual model geometry, lighting,
  shadows and bloom; it is not a Blender or three.js screenshot. The asset is
  layered, not a single watertight/manifold solid. No rig, animation, collider,
  LODs, or baked high-resolution normal map. The hidden/back surfaces and one-eye
  design are interpretations of the single supplied concept view.
