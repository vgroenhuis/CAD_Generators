"""API routes for the Pneumatic Components page: one sub-router per component, each with
defaults (and presets), a summary, glTF preview, 3MF and STEP.

  /blind-plug/...      blind plug for a push-in fitting (pneumatic_app/blind_plug_model.py)
  /connector/...       male part, female part and clip set of the printable connector, any of them
                       on one bed (pneumatic_app/connector_model.py), and the parts assembled
  /cylinder/...        pneumatic cylinder with X-ring seals, straight or curved: print layout of
                       body, cap and piston, and the assembled cylinder (pneumatic_app/cylinder_model.py)

All endpoints of a component take its parameters as query parameters. Built models and
their files are cached (see web_app/model_cache.py); each component's default model is
made when the server starts.
"""

from dataclasses import asdict

from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Query

from pneumatic_app.blind_plug_model import (
	MAX_COUNT, PRESETS as BLIND_PLUG_PRESETS, BlindPlugParams, build_print_layout as build_blind_plugs,
	describe as describe_blind_plug, total_length, validate as validate_blind_plug,
)
from pneumatic_app.connector_model import (
	ConnectorParams, assembly_info as connector_assembly_info, build_assembly as build_connector_assembly,
	build_print_layout as build_connector, describe as describe_connector, validate as validate_connector,
)
from pneumatic_app.cylinder_model import (
	CylinderParams, GEOMETRY_FIELDS as CYLINDER_GEOMETRY, build_assembly as build_cylinder_assembly,
	build_print_layout as build_cylinder, describe as describe_cylinder, info as cylinder_summary,
	motion as cylinder_motion, validate as validate_cylinder,
)
from web_app.exports import download_response, glb_bytes, glb_response, step_bytes, threemf_bytes
from web_app.model_cache import ModelCache, warm as warm_entry

router = APIRouter()

def _files(name: str) -> dict:
	return {
		"glb": lambda part: glb_bytes(part, linear_deflection=0.01, angular_deflection=0.1),
		"3mf": lambda part: threemf_bytes(part, name, tolerance=0.005),
		"step": step_bytes,
	}


# --- Blind plug ---

blind_plug_cache = ModelCache("blind_plug", build_blind_plugs, size=6)
BLIND_PLUG_DEFAULT = BlindPlugParams()  # the model's defaults; the page loads them from /defaults
BLIND_PLUG_FILES = _files("blind_plug")


def _blind_plug_params(
	tube_od: float = Query(..., gt=0, le=30),
	insert_length: float = Query(..., gt=0, le=100),
	tip_chamfer: float = Query(..., ge=0, le=10),
	head_diameter: float = Query(..., gt=0, le=50),
	head_length: float = Query(..., gt=0, le=50),
	count: int = Query(1, ge=1, le=MAX_COUNT),
) -> BlindPlugParams:
	p = BlindPlugParams(tube_od, insert_length, tip_chamfer, head_diameter, head_length, count)
	try:
		validate_blind_plug(p)
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))
	return p


def _blind_plug_file(p: BlindPlugParams, kind: str) -> bytes:
	return blind_plug_cache.file(tuple(vars(p).values()), p, kind, BLIND_PLUG_FILES[kind])


def _blind_plug_filename(p: BlindPlugParams, ext: str) -> str:
	count = f"_x{p.count}" if p.count > 1 else ""
	return f"blind_plug_{p.tube_od:g}mm{count}.{ext}"


@router.get("/blind-plug/defaults")
def blind_plug_defaults() -> dict:
	"""The starting values (by input id) and the presets, so they are defined only in the model."""
	presets = {name: {k: v for k, v in asdict(p).items() if k != "count"} for name, p in BLIND_PLUG_PRESETS.items()}
	return {**asdict(BLIND_PLUG_DEFAULT), "presets": presets}


@router.get("/blind-plug/info")
def blind_plug_info(p: BlindPlugParams = Depends(_blind_plug_params)) -> dict:
	return {"summary": describe_blind_plug(p), "length": total_length(p)}


@router.get("/blind-plug/preview.glb")
def blind_plug_preview(p: BlindPlugParams = Depends(_blind_plug_params)):
	return glb_response(_blind_plug_file(p, "glb"))


@router.get("/blind-plug/export.3mf")
def blind_plug_3mf(p: BlindPlugParams = Depends(_blind_plug_params)):
	return download_response(_blind_plug_file(p, "3mf"), _blind_plug_filename(p, "3mf"))


@router.get("/blind-plug/export.step")
def blind_plug_step(p: BlindPlugParams = Depends(_blind_plug_params)):
	return download_response(_blind_plug_file(p, "step"), _blind_plug_filename(p, "step"))


# --- Connector: male part (with clips) and female part ---

connector_cache = ModelCache("connector", build_connector, size=8)
CONNECTOR_DEFAULT = ConnectorParams()
CONNECTOR_FILES = _files("pneumatic_connector")


def _connector_params(
	ports: int = Query(..., ge=1, le=100),  # validate() gives the friendly limits
	pitch: float = Query(..., gt=0, le=30),
	hole: float = Query(3.1, gt=0, le=10),
	clips: bool = Query(True),
	back_bore: float = Query(4.05, gt=0, le=10),
	male: bool = Query(True),
	female: bool = Query(True),
) -> ConnectorParams:
	p = ConnectorParams(ports, pitch, hole, clips, back_bore, male, female)
	try:
		validate_connector(p)
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))
	return p


def _connector_key(p: ConnectorParams) -> tuple:
	"""Only what the selected parts depend on (e.g. the hole size only matters for the male part)."""
	return (
		p.ports, p.pitch, p.hole if p.male else None, p.back_bore if p.female else None, p.male, p.female, p.clips,
	)


def _connector_file(p: ConnectorParams, kind: str) -> bytes:
	return connector_cache.file(_connector_key(p), p, kind, CONNECTOR_FILES[kind])


def _connector_filename(p: ConnectorParams, ext: str) -> str:
	parts = [name for name, on in (("male", p.male), ("female", p.female), ("clips", p.clips)) if on]
	return f"connector_{p.ports}x_{'_'.join(parts)}.{ext}"


# The assembled connector (preview only), keyed without the clips flag (both clips are always shown).
connector_assembly_cache = ModelCache("connector_assembly", build_connector_assembly, size=6)


def _assembly_key(p: ConnectorParams) -> tuple:
	return (p.ports, p.pitch, p.hole, p.back_bore)


@lru_cache(maxsize=32)
def _assembly_info(key: tuple) -> dict:
	"""Hinge lines, opening limit and insertion (a collision search of a second or two, so cached)."""
	ports, pitch, hole, back_bore = key
	return connector_assembly_info(ConnectorParams(ports, pitch, hole, back_bore=back_bore))


@router.get("/connector/defaults")
def connector_defaults() -> dict:
	return asdict(CONNECTOR_DEFAULT)


@router.get("/connector/info")
def connector_info(p: ConnectorParams = Depends(_connector_params)) -> dict:
	return {"summary": describe_connector(p)}


@router.get("/connector/preview.glb")
def connector_preview(p: ConnectorParams = Depends(_connector_params)):
	return glb_response(_connector_file(p, "glb"))


@router.get("/connector/assembly")
def connector_assembly(p: ConnectorParams = Depends(_connector_params)) -> dict:
	"""For animating assembly.glb: the clips' hinge lines (assembly frame, mm, as in the glTF
	before its Z-up to Y-up turn), their largest opening angle (degrees), and which nodes move,
	in which direction and how far, when the male part is pulled out of the female part."""
	return _assembly_info(_assembly_key(p))


@router.get("/connector/assembly.glb")
def connector_assembly_glb(p: ConnectorParams = Depends(_connector_params)):
	return glb_response(connector_assembly_cache.file(_assembly_key(p), p, "glb", CONNECTOR_FILES["glb"]))


@router.get("/connector/export.3mf")
def connector_3mf(p: ConnectorParams = Depends(_connector_params)):
	return download_response(_connector_file(p, "3mf"), _connector_filename(p, "3mf"))


@router.get("/connector/export.step")
def connector_step(p: ConnectorParams = Depends(_connector_params)):
	return download_response(_connector_file(p, "step"), _connector_filename(p, "step"))


# --- Pneumatic cylinder ---

cylinder_cache = ModelCache("pneumatic_cylinder", build_cylinder, size=6)
cylinder_assembly_cache = ModelCache("pneumatic_cylinder_assembly", build_cylinder_assembly, size=6)
CYLINDER_DEFAULT = CylinderParams()
CYLINDER_FILES = _files("pneumatic_cylinder")


def _cylinder_params(
	top_x_ring_id: float = Query(..., gt=0, le=100),
	top_x_ring_thickness: float = Query(..., gt=0, le=20),
	bottom_x_ring_id: float = Query(..., gt=0, le=150),
	bottom_x_ring_thickness: float = Query(..., gt=0, le=20),
	cylinder_height: float = Query(..., gt=0, le=300),
	radius_of_curvature: float = Query(0.0, ge=0, le=5000),
	wall_thickness: float = Query(..., gt=0, le=20),
	cylinder_bottom_thickness: float = Query(..., gt=0, le=20),
	top_flange_height: float = Query(..., gt=0, le=100),
	piston_flange_thickness: float = Query(..., gt=0, le=20),
	piston_pin_height: float = Query(..., gt=0, le=100),
	mounting_hole_diameter: float = Query(..., gt=0, le=30),
	mounting_hole_wall_thickness: float = Query(..., gt=0, le=30),
	pneumatic_tube_diameter: float = Query(..., gt=0, le=20),
	air_inlet_diameter: float = Query(..., gt=0, le=20),
	body: bool = Query(True),
	cap: bool = Query(True),
	piston: bool = Query(True),
) -> CylinderParams:
	p = CylinderParams(
		top_x_ring_id, top_x_ring_thickness, bottom_x_ring_id, bottom_x_ring_thickness, cylinder_height,
		radius_of_curvature, wall_thickness, cylinder_bottom_thickness, top_flange_height, piston_flange_thickness,
		piston_pin_height, mounting_hole_diameter, mounting_hole_wall_thickness, pneumatic_tube_diameter,
		air_inlet_diameter, body, cap, piston,
	)
	try:
		validate_cylinder(p)
		if not (body or cap or piston):
			raise ValueError("Select at least one part to print: body, cap or piston.")
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))
	return p


def _cylinder_geometry(p: CylinderParams) -> tuple:
	return tuple(getattr(p, name) for name in CYLINDER_GEOMETRY)


def _cylinder_key(p: CylinderParams) -> tuple:
	return _cylinder_geometry(p) + (p.body, p.cap, p.piston)


def _cylinder_file(p: CylinderParams, kind: str) -> bytes:
	return cylinder_cache.file(_cylinder_key(p), p, kind, CYLINDER_FILES[kind])


def _cylinder_filename(p: CylinderParams, ext: str) -> str:
	shape = f"_r{p.radius_of_curvature:g}" if p.radius_of_curvature > 0 else ""
	parts = [name for name in ("body", "cap", "piston") if getattr(p, name)]
	return f"pneumatic_cylinder_{p.bottom_x_ring_id + 2 * p.bottom_x_ring_thickness:g}x{p.cylinder_height:g}{shape}_{'_'.join(parts)}.{ext}"


@router.get("/cylinder/defaults")
def cylinder_defaults() -> dict:
	return asdict(CYLINDER_DEFAULT)


@router.get("/cylinder/info")
def cylinder_info(p: CylinderParams = Depends(_cylinder_params)) -> dict:
	return {"summary": describe_cylinder(p), **cylinder_summary(p)}


@router.get("/cylinder/preview.glb")
def cylinder_preview(p: CylinderParams = Depends(_cylinder_params)):
	return glb_response(_cylinder_file(p, "glb"))


@router.get("/cylinder/assembly")
def cylinder_assembly(p: CylinderParams = Depends(_cylinder_params)) -> dict:
	"""How the piston nodes of assembly.glb move from the lowest to the highest position
	(assembly frame, mm, Z up, as in the glTF before its Z-up to Y-up turn)."""
	return cylinder_motion(p)


@router.get("/cylinder/assembly.glb")
def cylinder_assembly_glb(p: CylinderParams = Depends(_cylinder_params)):
	return glb_response(cylinder_assembly_cache.file(_cylinder_geometry(p), p, "glb", CYLINDER_FILES["glb"]))


@router.get("/cylinder/export.3mf")
def cylinder_3mf(p: CylinderParams = Depends(_cylinder_params)):
	return download_response(_cylinder_file(p, "3mf"), _cylinder_filename(p, "3mf"))


@router.get("/cylinder/export.step")
def cylinder_step(p: CylinderParams = Depends(_cylinder_params)):
	return download_response(_cylinder_file(p, "step"), _cylinder_filename(p, "step"))


def warm() -> None:
	warm_entry(blind_plug_cache, tuple(vars(BLIND_PLUG_DEFAULT).values()), BLIND_PLUG_DEFAULT, BLIND_PLUG_FILES)
	warm_entry(connector_cache, _connector_key(CONNECTOR_DEFAULT), CONNECTOR_DEFAULT, CONNECTOR_FILES)
	key = _assembly_key(CONNECTOR_DEFAULT)
	connector_assembly_cache.file(key, CONNECTOR_DEFAULT, "glb", CONNECTOR_FILES["glb"])
	_assembly_info(key)
	warm_entry(cylinder_cache, _cylinder_key(CYLINDER_DEFAULT), CYLINDER_DEFAULT, CYLINDER_FILES)
	cylinder_assembly_cache.file(_cylinder_geometry(CYLINDER_DEFAULT), CYLINDER_DEFAULT, "glb", CYLINDER_FILES["glb"])
