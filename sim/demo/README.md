# Gazebo tabletop demos

Use [RUNBOOK.md](../../RUNBOOK.md) for the complete walkthrough from a clean checkout.

- `export_blender.py` and `assets.py` export the pinned I-AsSET CADs in meters, check the source and OBJ bounds, and record the checksums.
- `scene.py` samples the configured number of unique classes in a seeded order. Oriented footprints must fit the tabletop and camera view without overlapping. Models stay static at the generated poses.
- `world.py` and `ros_config.py` render SDF, bridge, TF, YOLO and RViz settings. `launch_demo.py` starts the existing ROS packages with the rendered parameters.

To add a demo, copy a YAML file in [sim/config/demos](../config/demos), give it a new ID and seed, and set its part count. Keep the filename equal to the ID. Run `make demo-build DEMO=demo_05` to validate its geometry, then `make demo DEMO=demo_05` to open it. To capture just that layout:

```bash
.venv/bin/python -m sim.demo --common sim/config/demos/common.yaml \
  sample sim/config/demos/demo_05.yaml
```

Common YAML supplies the tabletop material, environment, lights, overhead camera, support, region, CAD catalog, inference settings, topics and paths. `exclude_parts` omits classes from the demo scenes while preserving the E4 class IDs used by the API and ROS. Use meters and radians. For a reproducible layout, keep the demo YAML, common YAML, CAD revision and checksums, Python version and image ID recorded in `data/demo/red-matte/<id>/snapshot.json`. The generated folders are local.
