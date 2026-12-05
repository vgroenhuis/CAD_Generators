"""API routes for the Bit Holder generator (a carousel for hex bits under a turning lid, and a
block for screwdrivers): defaults, a summary, glTF previews (in print orientation, and assembled
with bits), 3MF and STEP.

Built models and their files are cached (see web_app/model_cache.py); the default is made
when the server starts.
"""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query

from bit_holder_app.bit_holder_model import (
	BitHolderParams, build_bit_holder, build_bit_holder_assembled, describe, label_list, sector_angle, validate,
)
from web_app.exports import download_response, glb_bytes, glb_response, step_bytes, threemf_bytes
from web_app.model_cache import ModelCache, warm as warm_entry

router = APIRouter()

cache = ModelCache("bit_holder", build_bit_holder, size=8)
assembled_cache = ModelCache("bit_holder_assembled", build_bit_holder_assembled, size=4)  # for the preview only
DEFAULT = BitHolderParams()  # the model's defaults; the page loads them from /defaults
GLB = {"glb": lambda part: glb_bytes(part, linear_deflection=0.03, angular_deflection=0.15)}
FILES = {
	**GLB,
	"3mf": lambda part: threemf_bytes(part, "bit_holder", tolerance=0.01),
	"step": step_bytes,
}


def _params(
	labels: str = Query(DEFAULT.labels, max_length=200), bits: int = Query(DEFAULT.bits),
	hole_size: float = Query(DEFAULT.hole_size), hole_depth: float = Query(DEFAULT.hole_depth),
	bit_length: float = Query(DEFAULT.bit_length), web: float = Query(DEFAULT.web),
	closed_sector: bool = Query(DEFAULT.closed_sector), lid_thickness: float = Query(DEFAULT.lid_thickness),
	lid_wall: float = Query(DEFAULT.lid_wall), pin_diameter: float = Query(DEFAULT.pin_diameter),
	post_diameter: float = Query(DEFAULT.post_diameter), font_size: float = Query(DEFAULT.font_size),
	label_depth: float = Query(DEFAULT.label_depth),
	large_handles: int = Query(DEFAULT.large_handles), large_diameter: float = Query(DEFAULT.large_diameter),
	small_handles: int = Query(DEFAULT.small_handles), small_diameter: float = Query(DEFAULT.small_diameter),
	handle_clearance: float = Query(DEFAULT.handle_clearance), handle_depth: float = Query(DEFAULT.handle_depth),
	bought: int = Query(DEFAULT.bought), bought_shaft: float = Query(DEFAULT.bought_shaft),
	bought_handle: float = Query(DEFAULT.bought_handle), bought_depth: float = Query(DEFAULT.bought_depth),
) -> BitHolderParams:
	labels = ", ".join(label_list(BitHolderParams(labels=labels)))  # one cache entry however it's spaced
	# Settings that don't matter for this holder take their defaults: one cache entry.
	if label_depth <= 0:
		font_size = DEFAULT.font_size
	if not large_handles:
		large_diameter = DEFAULT.large_diameter
	if not small_handles:
		small_diameter = DEFAULT.small_diameter
	if not large_handles + small_handles:
		handle_depth = DEFAULT.handle_depth
	if not large_handles + small_handles + bought:
		handle_clearance = DEFAULT.handle_clearance
	if not bought:
		bought_shaft, bought_handle, bought_depth = DEFAULT.bought_shaft, DEFAULT.bought_handle, DEFAULT.bought_depth
	p = BitHolderParams(
		labels=labels, bits=bits, hole_size=hole_size, hole_depth=hole_depth, bit_length=bit_length, web=web,
		closed_sector=closed_sector, lid_thickness=lid_thickness, lid_wall=lid_wall, pin_diameter=pin_diameter,
		post_diameter=post_diameter, font_size=font_size, label_depth=label_depth, large_handles=large_handles,
		large_diameter=large_diameter, small_handles=small_handles, small_diameter=small_diameter,
		handle_clearance=handle_clearance, handle_depth=handle_depth, bought=bought, bought_shaft=bought_shaft,
		bought_handle=bought_handle, bought_depth=bought_depth)
	try:
		validate(p)
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))
	return p


def _key(p: BitHolderParams) -> tuple:
	return tuple(vars(p).values())


def _file(p: BitHolderParams, kind: str) -> bytes:
	try:
		return cache.file(_key(p), p, kind, FILES[kind])
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))


def _filename(p: BitHolderParams, ext: str) -> str:
	return f"bit_holder_{len(label_list(p))}x{p.bits}.{ext}"


def warm() -> None:
	warm_entry(cache, _key(DEFAULT), DEFAULT, FILES)
	warm_entry(assembled_cache, _key(DEFAULT), DEFAULT, GLB)


@router.get("/defaults")
def defaults_route() -> dict:
	"""The page's starting values (by input id), so they are defined only in the model."""
	return asdict(DEFAULT)


@router.get("/info")
def info_route(p: BitHolderParams = Depends(_params)) -> dict:
	# For the page's assembled view: the sectors' angle (degrees) and how many there are.
	return {"summary": describe(p), "sector_angle": sector_angle(p), "sizes": label_list(p),
	        "closed_sector": p.closed_sector}


@router.get("/preview.glb")
def preview_glb(p: BitHolderParams = Depends(_params)):
	return glb_response(_file(p, "glb"))


@router.get("/assembled.glb")
def assembled_glb(p: BitHolderParams = Depends(_params)):
	"""The lid in place over the base, bits in the holes (not in the files)."""
	try:
		return glb_response(assembled_cache.file(_key(p), p, "glb", GLB["glb"]))
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))


@router.get("/export.3mf")
def export_3mf(p: BitHolderParams = Depends(_params)):
	return download_response(_file(p, "3mf"), _filename(p, "3mf"))


@router.get("/export.step")
def export_step_route(p: BitHolderParams = Depends(_params)):
	return download_response(_file(p, "step"), _filename(p, "step"))
