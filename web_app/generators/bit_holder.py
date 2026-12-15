"""API routes for the Bit Holder generator (hex bits in rows under a hinged lid, and a block for
screwdrivers): defaults, a summary, glTF previews (in print orientation, and assembled
with bits), 3MF and STEP.

Built models and their files are cached (see web_app/model_cache.py); the default is made
when the server starts.
"""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query

from bit_holder_app.bit_holder_model import (
	BitHolderParams, build_bit_holder, build_bit_holder_assembled, describe, bit_positions, hinge_axis, label_list, open_angle, validate,
)
from web_app.exports import download_response, glb_bytes, glb_response, step_bytes, threemf_bytes
from web_app.model_cache import ModelCache, warm as warm_entry

router = APIRouter()

cache = ModelCache("bit_holder", build_bit_holder, size=8)
assembled_cache = ModelCache("bit_holder_assembled", build_bit_holder_assembled, size=4)  # for the preview only
DEFAULT = BitHolderParams()  # the model's defaults; the page loads them from /defaults
GLB = {"glb": lambda part: glb_bytes(part, linear_deflection=0.1, angular_deflection=0.3)}
FILES = {
	**GLB,
	"3mf": lambda part: threemf_bytes(part, "bit_holder", tolerance=0.01),
	"step": step_bytes,
}


def _params(
	labels: str = Query(DEFAULT.labels, max_length=200),
	lid_url: str = Query(DEFAULT.lid_url, max_length=300), lid_title: str = Query(DEFAULT.lid_title, max_length=30),
	lid_caption: str = Query(DEFAULT.lid_caption, max_length=60), lid_heading: str = Query(DEFAULT.lid_heading, max_length=30),
	lid_note: str = Query(DEFAULT.lid_note, max_length=40), bits: int = Query(DEFAULT.bits),
	torx_sizes: str = Query(DEFAULT.torx_sizes, max_length=200), hex_sizes: str = Query(DEFAULT.hex_sizes, max_length=200),
	pair_bits: int = Query(DEFAULT.pair_bits), pair_font_size: float = Query(DEFAULT.pair_font_size),
	pair_gap: float = Query(DEFAULT.pair_gap), icons: bool = Query(DEFAULT.icons),
	long_sizes: str = Query(DEFAULT.long_sizes, max_length=200), long_extra: float = Query(DEFAULT.long_extra),
	lid_clearance: float = Query(DEFAULT.lid_clearance),
	magnet_diameter: float = Query(DEFAULT.magnet_diameter), magnet_depth: float = Query(DEFAULT.magnet_depth),
	hole_size: float = Query(DEFAULT.hole_size), hole_depth: float = Query(DEFAULT.hole_depth),
	hole_relief: float = Query(DEFAULT.hole_relief),
	bit_length: float = Query(DEFAULT.bit_length), web: float = Query(DEFAULT.web),
	lid_thickness: float = Query(DEFAULT.lid_thickness), lid_wall: float = Query(DEFAULT.lid_wall),
	hinge_pin: float = Query(DEFAULT.hinge_pin), pin_fit: float = Query(DEFAULT.pin_fit),
	pin_play: float = Query(DEFAULT.pin_play), font_size: float = Query(DEFAULT.font_size),
	label_depth: float = Query(DEFAULT.label_depth), label_raise: float = Query(DEFAULT.label_raise),
	large_handles: int = Query(DEFAULT.large_handles), large_diameter: float = Query(DEFAULT.large_diameter),
	small_handles: int = Query(DEFAULT.small_handles), small_diameter: float = Query(DEFAULT.small_diameter),
	handle_clearance: float = Query(DEFAULT.handle_clearance), handle_depth: float = Query(DEFAULT.handle_depth),
	bought: int = Query(DEFAULT.bought), bought_socket: float = Query(DEFAULT.bought_socket),
	bought_handle: float = Query(DEFAULT.bought_handle), bought_depth: float = Query(DEFAULT.bought_depth),
	handle_columns: int = Query(DEFAULT.handle_columns), column_gap: float = Query(DEFAULT.column_gap),
) -> BitHolderParams:
	labels = ", ".join(label_list(BitHolderParams(labels=labels)))  # one cache entry however it's spaced
	torx_sizes = ", ".join(s.strip() for s in torx_sizes.split(",") if s.strip())
	hex_sizes = ", ".join(s.strip() for s in hex_sizes.split(",") if s.strip())
	long_sizes = ", ".join(s.strip() for s in long_sizes.split(",") if s.strip())
	# Settings that don't matter for this holder take their defaults: one cache entry.
	if label_depth <= 0:
		font_size, label_raise, icons, pair_font_size = DEFAULT.font_size, DEFAULT.label_raise, DEFAULT.icons, DEFAULT.pair_font_size
	if not torx_sizes and not hex_sizes:
		pair_bits, pair_font_size, pair_gap = DEFAULT.pair_bits, DEFAULT.pair_font_size, DEFAULT.pair_gap
	if not magnet_diameter:
		magnet_depth = DEFAULT.magnet_depth
	if not large_handles:
		large_diameter = DEFAULT.large_diameter
	if not small_handles:
		small_diameter = DEFAULT.small_diameter
	if not large_handles + small_handles:
		handle_depth = DEFAULT.handle_depth
	if not large_handles + small_handles + bought:
		handle_clearance, handle_columns, column_gap = DEFAULT.handle_clearance, DEFAULT.handle_columns, DEFAULT.column_gap
	if not bought:
		bought_socket, bought_handle, bought_depth = DEFAULT.bought_socket, DEFAULT.bought_handle, DEFAULT.bought_depth
	p = BitHolderParams(
		labels=labels, torx_sizes=torx_sizes, hex_sizes=hex_sizes, pair_bits=pair_bits, pair_font_size=pair_font_size, pair_gap=pair_gap, icons=icons,
		long_sizes=long_sizes, long_extra=long_extra, lid_clearance=lid_clearance, magnet_diameter=magnet_diameter, magnet_depth=magnet_depth,
		lid_url=lid_url.strip(), lid_title=lid_title.strip(), lid_caption=lid_caption.strip(), lid_heading=lid_heading.strip(), lid_note=lid_note.strip(), bits=bits, hole_size=hole_size, hole_depth=hole_depth, hole_relief=hole_relief, bit_length=bit_length, web=web,
		lid_thickness=lid_thickness, lid_wall=lid_wall, hinge_pin=hinge_pin, pin_fit=pin_fit, pin_play=pin_play, font_size=font_size, label_depth=label_depth, label_raise=label_raise, large_handles=large_handles,
		large_diameter=large_diameter, small_handles=small_handles, small_diameter=small_diameter,
		handle_clearance=handle_clearance, handle_depth=handle_depth, bought=bought, bought_socket=bought_socket,
		bought_handle=bought_handle, bought_depth=bought_depth, handle_columns=handle_columns, column_gap=column_gap)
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
	return f"bit_holder_{len(bit_positions(p))}_bits.{ext}"


def warm() -> None:
	warm_entry(cache, _key(DEFAULT), DEFAULT, FILES)
	warm_entry(assembled_cache, _key(DEFAULT), DEFAULT, GLB)


@router.get("/defaults")
def defaults_route() -> dict:
	"""The page's starting values (by input id), so they are defined only in the model."""
	return asdict(DEFAULT)


@router.get("/info")
def info_route(p: BitHolderParams = Depends(_params)) -> dict:
	# For the page's assembled view: the hinge's axis (along X; CAD y and z, mm) and how far the
	# lid opens (degrees).
	hy, hz = hinge_axis(p)
	return {"summary": describe(p), "hinge_y": hy, "hinge_z": hz, "open_angle": open_angle(p)}


@router.get("/preview.glb")
def preview_glb(p: BitHolderParams = Depends(_params)):
	return glb_response(_file(p, "glb"))


@router.get("/assembled.glb")
def assembled_glb(p: BitHolderParams = Depends(_params)):
	"""The lid closed onto the base, bits in the holes (not in the files)."""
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
