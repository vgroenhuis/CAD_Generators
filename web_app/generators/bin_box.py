"""API routes for the Bin Box generator (an open box divided into bins, with a thumb cut):
defaults, a summary, glTF preview, 3MF and STEP.

Built models and their files are cached (see web_app/model_cache.py); the default is made
when the server starts.
"""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query

from bin_box_app.lid_art import ARTS
from bin_box_app.bin_box_model import PRESETS, BinBoxParams, build_bin_box, describe, validate
from web_app.exports import download_response, glb_bytes, glb_response, step_bytes, threemf_bytes
from web_app.model_cache import ModelCache, warm as warm_entry

router = APIRouter()

cache = ModelCache("bin_box", build_bin_box, size=8)
DEFAULT = BinBoxParams()  # the model's defaults; the page loads them from /defaults
FILES = {
	"glb": lambda part: glb_bytes(part, linear_deflection=0.02, angular_deflection=0.1),
	"3mf": lambda part: threemf_bytes(part, "bin_box", tolerance=0.01),
	"step": step_bytes,
}


def _params(
	width: float = Query(DEFAULT.width), depth: float = Query(DEFAULT.depth), height: float = Query(DEFAULT.height),
	wall: float = Query(DEFAULT.wall), floor: float = Query(DEFAULT.floor), inner_wall: float = Query(DEFAULT.inner_wall),
	columns: int = Query(DEFAULT.columns), rows: int = Query(DEFAULT.rows),
	corner_radius: float = Query(DEFAULT.corner_radius), thumb_cut: bool = Query(DEFAULT.thumb_cut),
	thumb_width: float = Query(DEFAULT.thumb_width), thumb_depth: float = Query(DEFAULT.thumb_depth),
	lid: bool = Query(DEFAULT.lid), lid_height: float = Query(DEFAULT.lid_height),
	lid_clearance: float = Query(DEFAULT.lid_clearance), inner_wall_drop: float = Query(DEFAULT.inner_wall_drop),
	side_ribs: float = Query(DEFAULT.side_ribs),
	lid_art: str = Query(DEFAULT.lid_art, max_length=20),
) -> BinBoxParams:
	if not lid:  # one cache entry
		lid_height, lid_clearance, lid_art = DEFAULT.lid_height, DEFAULT.lid_clearance, DEFAULT.lid_art
	if inner_wall_drop == 0:  # one cache entry
		side_ribs = DEFAULT.side_ribs
	if not thumb_cut:  # one cache entry
		thumb_width, thumb_depth = DEFAULT.thumb_width, DEFAULT.thumb_depth
	p = BinBoxParams(width=width, depth=depth, height=height, wall=wall, floor=floor, inner_wall=inner_wall,
	                 columns=columns, rows=rows, corner_radius=corner_radius, thumb_cut=thumb_cut,
	                 thumb_width=thumb_width, thumb_depth=thumb_depth, lid=lid, lid_height=lid_height,
	                 lid_clearance=lid_clearance, inner_wall_drop=inner_wall_drop, side_ribs=side_ribs,
	                 lid_art=lid_art)
	try:
		validate(p)
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))
	return p


def _key(p: BinBoxParams) -> tuple:
	return tuple(vars(p).values())


def _file(p: BinBoxParams, kind: str) -> bytes:
	try:
		return cache.file(_key(p), p, kind, FILES[kind])
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))


def _filename(p: BinBoxParams, ext: str) -> str:
	return f"bin_box_{p.width:g}x{p.depth:g}x{p.height:g}_{p.columns}x{p.rows}.{ext}"


def warm() -> None:
	warm_entry(cache, _key(DEFAULT), DEFAULT, FILES)


@router.get("/defaults")
def defaults_route() -> dict:
	"""The page's starting values (by input id) and the presets, so they are defined only in the model."""
	return {**asdict(DEFAULT), "presets": {name: asdict(p) for name, p in PRESETS.items()}, "lid_arts": ARTS}


@router.get("/info")
def info_route(p: BinBoxParams = Depends(_params)) -> dict:
	return {"summary": describe(p)}


@router.get("/preview.glb")
def preview_glb(p: BinBoxParams = Depends(_params)):
	return glb_response(_file(p, "glb"))


@router.get("/export.3mf")
def export_3mf(p: BinBoxParams = Depends(_params)):
	return download_response(_file(p, "3mf"), _filename(p, "3mf"))


@router.get("/export.step")
def export_step_route(p: BinBoxParams = Depends(_params)):
	return download_response(_file(p, "step"), _filename(p, "step"))
