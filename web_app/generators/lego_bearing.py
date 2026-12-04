"""API routes for the Lego Technic bearing beam (a ball bearing in a Technic beam, with a hub
adapter for a Technic axle and a washer): defaults, a summary, glTF preview, 3MF and STEP.

Built models and their files are cached (see web_app/model_cache.py); the default is made
when the server starts.
"""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query

from lego_app.bearing_adapter_model import BearingParams, build_assembled, build_bearing_beam, describe, validate
from web_app.exports import download_response, glb_bytes, glb_response, step_bytes, threemf_bytes
from web_app.model_cache import ModelCache, warm as warm_entry

router = APIRouter()

cache = ModelCache("lego_bearing", build_bearing_beam, size=8)
assembled_cache = ModelCache("lego_bearing_assembled", lambda pc: build_assembled(*pc), size=4)  # for the preview only
DEFAULT = BearingParams()  # the model's defaults; the page loads them from /defaults
FILES = {
	"glb": lambda part: glb_bytes(part, linear_deflection=0.01, angular_deflection=0.1),
	"3mf": lambda part: threemf_bytes(part, "lego_bearing_beam", tolerance=0.005),
	"step": step_bytes,
}


def _params(
	holes_left: int = Query(DEFAULT.holes_left), holes_right: int = Query(DEFAULT.holes_right),
	bearing_od: float = Query(DEFAULT.bearing_od),
	bearing_id: float = Query(DEFAULT.bearing_id), bearing_width: float = Query(DEFAULT.bearing_width),
	seat_fit: float = Query(DEFAULT.seat_fit), hub_fit: float = Query(DEFAULT.hub_fit),
	pin_clearance: float = Query(DEFAULT.pin_clearance), axle_clearance: float = Query(DEFAULT.axle_clearance),
	spacer: float = Query(DEFAULT.spacer),
) -> BearingParams:
	p = BearingParams(holes_left=holes_left, holes_right=holes_right, bearing_od=bearing_od, bearing_id=bearing_id, bearing_width=bearing_width,
	                  seat_fit=seat_fit, hub_fit=hub_fit, pin_clearance=pin_clearance, axle_clearance=axle_clearance,
	                  spacer=spacer)
	try:
		validate(p)
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))
	return p


def _key(p: BearingParams) -> tuple:
	return tuple(vars(p).values())


def _file(p: BearingParams, kind: str) -> bytes:
	try:
		return cache.file(_key(p), p, kind, FILES[kind])
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))


def _filename(p: BearingParams, ext: str) -> str:
	return f"lego_bearing_beam_{p.bearing_id:g}x{p.bearing_od:g}x{p.bearing_width:g}_{p.holes_left}+{p.holes_right}holes.{ext}"


def warm() -> None:
	warm_entry(cache, _key(DEFAULT), DEFAULT, FILES)


@router.get("/defaults")
def defaults_route() -> dict:
	"""The page's starting values (by input id), so they are defined only in the model."""
	return asdict(DEFAULT)


@router.get("/info")
def info_route(p: BearingParams = Depends(_params)) -> dict:
	return {"summary": describe(p)}


@router.get("/preview.glb")
def preview_glb(p: BearingParams = Depends(_params)):
	return glb_response(_file(p, "glb"))


@router.get("/assembled.glb")
def assembled_glb(p: BearingParams = Depends(_params), cut: bool = Query(False)):
	"""The parts in place, with the bearing, cut in half if `cut` (preview only: the files hold
	the print layout)."""
	return glb_response(assembled_cache.file(_key(p) + (cut,), (p, cut), "glb", FILES["glb"]))


@router.get("/export.3mf")
def export_3mf(p: BearingParams = Depends(_params)):
	return download_response(_file(p, "3mf"), _filename(p, "3mf"))


@router.get("/export.step")
def export_step_route(p: BearingParams = Depends(_params)):
	return download_response(_file(p, "step"), _filename(p, "step"))
