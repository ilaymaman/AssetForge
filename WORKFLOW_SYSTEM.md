# Workflow system (spec §12)

The engine side is `engine/assetforge_engine/workflows.py`, and its runner sits in `jobs.py` (`_run_workflow`). The UI is a React Flow builder in `apps/studio/src/pages/WorkflowsPage.tsx`.

## Graph model

A workflow is `{nodes: [{id, type, params, position}], edges: [{source, sourceHandle, target, targetHandle}]}`. Ports are typed (`text`, `spec`, `asset`, `assets`, `images`, `flow`). `validate_graph` rejects the following:
- unknown node types and unknown parameters;
- values that fail type or range checks;
- edges between ports of mismatched types;
- missing required inputs;
- cycles, except the bounded repair loop.

Execution follows topological order, and a job's stages appear as `node:<id>`.

## Node types (23)

| Group | Node types |
|---|---|
| Inputs | prompt, reference_images, asset_input, project_knowledge, style_references |
| AI | ai_planning, image_analysis, image_generation\*, ai_modify, visual_evaluation, automated_repair |
| Build | procedural_geometry, blender_modeling, uv_mapping, material_generation, texture_baking, rendering |
| Control | technical_validation, conditional (review_pass / technical_score / ai_estimate / triangles), human_approval, asset_comparison, batch_generation |
| Output | export (glb/fbx/blend/png, prefix) |

\* `image_generation` reports "skipped" until an image provider is configured. It never fakes a concept image.

## Behaviour

- **Conditional:** routes the asset along its `true` or `false` output. Repair branches are bounded by the `retries` setting on `automated_repair`, which is 4 at most.
- **Human approval:** puts the job in the `waiting` state. The UI shows Approve and Reject buttons (`POST /jobs/{id}/approval`). Rejecting fails the job with your note.
- **Material generation and reskins:** these are geometry-locked. The builder loads the source mesh, and geometry and UV hashes confirm the lock.
- **Run history:** each run is a job. It shows live per-node status in the builder, and its runs are listed per workflow.

## Templates (15)

The templates are:
- Text-to-3D prop
- Reference image to 3D
- Roblox simulator asset
- Low-poly asset
- Stylized fantasy asset
- Realistic PBR asset
- Equipment progression
- Treasure chest progression
- Geometry-locked reskins
- Asset repair
- Asset optimization
- Material generation
- Texture baking
- Existing asset improvement
- Batch asset collection

You can duplicate, edit, save, export and import any template.

Tests: `engine/tests/test_workflows.py`. Acceptance Test 13 runs a custom 7-node graph: a triangle-budget gate, then a controlled AI repair, then export.
