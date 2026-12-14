"""API routes for the Bit Holder Handle generator (a knurled handle for heavier work around a
bought magnetic bit holder: a round bore for its tube and a hex socket for its shank, and a domed
cap bolted on its bottom with a countersunk M4 bolt): defaults, a summary, glTF preview (as printed or
assembled), 3MF and STEP.

Built models and their files are cached (see web_app/model_cache.py); the default handle is made
when the server starts.
"""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query

from screwdriver_handle_app.bit_holder_handle_model import (
	HolderHandleParams, build_assembled, build_holder, build_holder_handle, describe, validate,
)
from web_app.exports import download_response, glb_bytes, glb_response, step_bytes, threemf_bytes
from web_app.model_cache import ModelCache, warm as warm_entry

router = APIRouter()

cache = ModelCache("bit_holder_handle", build_holder_handle, size=6)
holder_cache = ModelCache("bit_holder_handle_holder", build_holder, size=6)  # for the preview only
assembled_cache = ModelCache("bit_holder_handle_assembled", build_assembled, size=6)  # for the preview only
DEFAULT = HolderHandleParams()  # the model's defaults; the page loads them from /defaults
FILES = {
	"glb": lambda part: glb_bytes(part, linear_deflection=0.05, angular_deflection=0.2),
	"3mf": lambda part: threemf_bytes(part, "bit_holder_handle", tolerance=0.01),
	"step": step_bytes,
}


def _params(
	diameter: float = Query(...), length: float = Query(...), taper_length: float = Query(0.0),
	tip_diameter: float = Query(DEFAULT.tip_diameter), knurl: bool = Query(True), knurl_depth: float = Query(...),
	knurl_count: int = Query(...),
	bore_diameter: float = Query(...), bore_depth: float = Query(...),
	hex_size: float = Query(...), hex_depth: float = Query(...), hex_reliefs: bool = Query(DEFAULT.hex_reliefs),
	hex_relief: float = Query(DEFAULT.hex_relief), cap: bool = Query(DEFAULT.cap),
	cap_height: float = Query(DEFAULT.cap_height), bolt_length: float = Query(DEFAULT.bolt_length),
	bolt_hole: float = Query(DEFAULT.bolt_hole), head_diameter: float = Query(DEFAULT.head_diameter),
	head_height: float = Query(DEFAULT.head_height),
) -> HolderHandleParams:
	if not knurl:  # its settings don't matter: one cache entry
		knurl_depth, knurl_count = DEFAULT.knurl_depth, DEFAULT.knurl_count
	if taper_length == 0:
		tip_diameter = DEFAULT.tip_diameter
	if not hex_reliefs:  # its size doesn't matter: one cache entry
		hex_relief = DEFAULT.hex_relief
	if not cap:
		cap_height, bolt_length, bolt_hole = DEFAULT.cap_height, DEFAULT.bolt_length, DEFAULT.bolt_hole
		head_diameter, head_height = DEFAULT.head_diameter, DEFAULT.head_height
	if bore_depth == 0:
		bore_diameter = DEFAULT.bore_diameter
	p = HolderHandleParams(
		diameter=diameter, length=length, taper_length=taper_length, tip_diameter=tip_diameter, knurl=knurl,
		knurl_depth=knurl_depth, knurl_count=knurl_count, bore_diameter=bore_diameter, bore_depth=bore_depth,
		hex_size=hex_size, hex_depth=hex_depth, hex_reliefs=hex_reliefs, hex_relief=hex_relief, cap=cap,
		cap_height=cap_height, bolt_length=bolt_length, bolt_hole=bolt_hole, head_diameter=head_diameter,
		head_height=head_height,
	)
	try:
		validate(p)
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))
	return p


def _key(p: HolderHandleParams) -> tuple:
	return tuple(vars(p).values())


def _file(p: HolderHandleParams, kind: str) -> bytes:
	try:
		return cache.file(_key(p), p, kind, FILES[kind])
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))


def _filename(p: HolderHandleParams, ext: str) -> str:
	return f"bit_holder_handle_{p.diameter:g}x{p.length:g}mm.{ext}"


def warm() -> None:
	"""The default handle, so the page shows it at once."""
	warm_entry(cache, _key(DEFAULT), DEFAULT, FILES)


@router.get("/defaults")
def defaults_route() -> dict:
	"""The page's starting values (by input id), so they are defined only in the model."""
	return asdict(DEFAULT)


@router.get("/info")
def info_route(p: HolderHandleParams = Depends(_params)) -> dict:
	return {"summary": describe(p)}


@router.get("/preview.glb")
def preview_glb(p: HolderHandleParams = Depends(_params)):
	return glb_response(_file(p, "glb"))


@router.get("/assembled.glb")
def assembled_glb(p: HolderHandleParams = Depends(_params)):
	"""The cap bolted on the handle, with the bolt, for the page's assembled view (the files hold the parts as printed)."""
	if not p.cap:
		return preview_glb(p)
	return glb_response(assembled_cache.file(_key(p), p, "glb", FILES["glb"]))


@router.get("/holder.glb")
def holder_glb(p: HolderHandleParams = Depends(_params)):
	"""The bought bit holder in its socket, with a bit, to show on the page (not in the files)."""
	return glb_response(holder_cache.file(_key(p), p, "glb", FILES["glb"]))


@router.get("/export.3mf")
def export_3mf(p: HolderHandleParams = Depends(_params)):
	return download_response(_file(p, "3mf"), _filename(p, "3mf"))


@router.get("/export.step")
def export_step_route(p: HolderHandleParams = Depends(_params)):
	return download_response(_file(p, "step"), _filename(p, "step"))
