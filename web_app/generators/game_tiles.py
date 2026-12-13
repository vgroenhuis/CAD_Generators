"""API routes for the Game Tiles generator (game_tiles_app/game_tile_model.py): defaults with
the list of tile types and shapes, a summary with the colours (filaments) needed, glTF
preview, 3MF and STEP, a thumbnail, and the list of stored tiles (/stored).

All endpoints except /defaults take the tile parameters as query parameters: tile_type,
shape, size, length (rectangle only), thickness, inlay_depth, count, seed and base_colour
(and wall and clearance for connectors, mirror_rib, mirror_handle, mirror_colour and mirror_colour2 for the mirror holder; cell_rib, cell_rib_width,
cover_gap and keycap_clearance for the laser holder; a set takes its holders' settings, and tag_cubes=true puts
the laser demo set's holders on AprilTag cubes, ids LASER_SET_TAGS, as high as a cube with the tile on top in a connector). The files
hold one body per colour, named after it. Built models and their files are cached (see
web_app/model_cache.py); the default tile is made when the server starts.
"""

import io
import json
import re
import zipfile

import numpy as np
from dataclasses import asdict
from functools import lru_cache

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import Response

from cad_common.bambu import BambuPrinter, PRINTERS, printer as bambu_printer
from cad_common.mesh_export import meshes_of, meshes_to_3mf, meshes_to_glb
from cad_common.mesh_fuzz import fuzz, hills, subdivide
from cad_common.thumbnail import render_png
from game_tiles_app.game_tile_model import (
	DEFAULT_ROUGH_SIZE, HILLS, MIRROR_TYPES, MAX_COUNT, SET_TYPES, PALETTE, ROUGHNESS, SMOOTH_ABOVE_TOP, hilliness, roughness, SHAPES, TILE_TYPES, TileParams, _layout, body_colour, build_tiles, colors_used, describe, mirror_discs,
	outline_points, validate,
)
from web_app import code_versions
from web_app.exports import download_response, glb_bytes, glb_response, step_bytes, threemf_bytes
from web_app.progress import report
from web_app.model_cache import ModelCache, disk, warm as warm_entry

router = APIRouter()


def _meta(p: TileParams) -> dict:
	"""What the list of stored tiles shows about a tile."""
	return {"params": asdict(p), "title": TILE_TYPES[p.tile_type].title, "colours": _colours(p)}


_colour_memo: dict[tuple, list[str]] = {}


def _colours(p: TileParams) -> list[str]:
	"""The tile's colours (colors_used). Working them out means making the tile's whole design,
	which takes up to a minute for some types: taken from the stored tile when there is one,
	and remembered for the most recent tiles."""
	key = _key(p)
	if key in _colour_memo:
		return _colour_memo[key]
	names = None
	try:
		names = json.loads(disk.path(cache.name, key, "json").read_text())["meta"]["colours"]
	except (OSError, ValueError, KeyError, TypeError):
		pass
	if not isinstance(names, list):
		report("Working out the colours")
		names = colors_used(p)
	while len(_colour_memo) >= 64:
		try:
			_colour_memo.pop(next(iter(_colour_memo)))
		except (StopIteration, KeyError, RuntimeError):  # another request trimmed it at the same time
			break
	_colour_memo[key] = names
	return names


cache = ModelCache("game_tiles", build_tiles, size=8, meta=_meta)
disk.register("game_tiles_colours", disk.scope(cache.name) or ())  # the same code
DEFAULT = TileParams()
FILES = {
	"glb": lambda part: glb_bytes(part, linear_deflection=0.02, angular_deflection=0.2),
	"3mf": lambda part: threemf_bytes(part, "game_tile", tolerance=0.01, absolute=True),
	"step": step_bytes,
}


def _params(
	tile_type: str = Query(..., max_length=20),
	shape: str = Query(..., max_length=20),
	size: float = Query(..., gt=0, le=1000),
	length: float = Query(60.0, gt=0, le=1000),
	thickness: float = Query(..., gt=0),  # no upper limit: a tile can be a block or cube
	inlay_depth: float = Query(..., gt=0, le=100),
	count: int = Query(1, ge=1, le=MAX_COUNT),
	seed: int = Query(1, ge=0, le=1_000_000),
	wall: float = Query(TileParams.wall, gt=0, le=100),  # connectors only
	clearance: float = Query(TileParams.clearance, ge=0, le=100),  # connectors only
	base_colour: str = Query(TileParams.base_colour, max_length=20),  # "" = the tile's own base colour
	rough_depth: float = Query(TileParams.rough_depth, ge=-1, le=100),  # negative: the type's own
	rough_size: float = Query(TileParams.rough_size, ge=-1, le=1000),
	hill_height: float = Query(TileParams.hill_height, ge=-1, le=100),
	mirror_rib: float = Query(TileParams.mirror_rib, ge=0, le=100),  # mirror holder only
	mirror_handle: float = Query(TileParams.mirror_handle, ge=0, le=1000),  # mirror holder only
	mirror_colour: str = Query(TileParams.mirror_colour, max_length=20),  # mirror holder only
	mask_count: int = Query(TileParams.mask_count, ge=0, le=100),  # mask holder only
	cell_rib: float = Query(TileParams.cell_rib, ge=-1, le=10),  # laser holder only
	cell_rib_width: float = Query(TileParams.cell_rib_width, ge=0, le=100),
	cover_gap: float = Query(TileParams.cover_gap, ge=0, le=100),
	keycap_clearance: float = Query(TileParams.keycap_clearance, ge=0, le=100),
	mask_thickness: float = Query(TileParams.mask_thickness, ge=0, le=100),  # mask holder only
	mask_columns: int = Query(TileParams.mask_columns, ge=0, le=1000),
	mask_rows: int = Query(TileParams.mask_rows, ge=0, le=1000),
	mask_bar: float = Query(TileParams.mask_bar, ge=0, le=100),
	mirror_colour2: str = Query(TileParams.mirror_colour2, max_length=20),  # mirror and mask holder
	mask_clearance: float = Query(TileParams.mask_clearance, ge=0, le=100),  # mask holder only
	mask_fill: float = Query(TileParams.mask_fill, ge=0, le=100),  # mask holder only
	tag_cubes: bool = Query(TileParams.tag_cubes),  # laser demo set only: the holders on AprilTag cubes
) -> TileParams:
	if tile_type == "connector":  # the connector with a ledge is gone: old links get the one that replaced it
		tile_type = "connector_corners"
	if shape != "rectangle":
		length = DEFAULT.length  # not used; keeps the cache key unique
	if tile_type.startswith("connector"):  # thickness, colour depth and base colour don't apply
		thickness, inlay_depth, base_colour = DEFAULT.thickness, DEFAULT.inlay_depth, DEFAULT.base_colour
		rough_depth, rough_size, hill_height = DEFAULT.rough_depth, DEFAULT.rough_size, DEFAULT.hill_height
	else:  # wall and clearance only apply to connectors
		wall, clearance = DEFAULT.wall, DEFAULT.clearance
	# The type's own values given explicitly make the same tile: store them as "own" (-1), so
	# it is one cache entry.
	own_rough = ROUGHNESS.get(tile_type, (0.0, DEFAULT_ROUGH_SIZE))
	own_hills = HILLS.get(tile_type, (0.0,))
	if rough_depth < 0 or rough_depth == own_rough[0]:
		rough_depth = -1.0
	if rough_size <= 0 or rough_size == own_rough[1] or rough_depth == 0 or (rough_depth < 0 and own_rough[0] == 0):
		rough_size = -1.0  # also when there is no rough top to size
	if hill_height < 0 or hill_height == own_hills[0]:
		hill_height = -1.0
	is_set = tile_type in SET_TYPES  # a set (of holders) uses their settings, but its own handle colours
	if is_set:
		count, rough_depth, rough_size, hill_height = 1, -1.0, -1.0, -1.0
	if not is_set:
		tag_cubes = False
	elif tag_cubes:  # the cubes are all white (the thickness is the tile's on a connector, see cube_block_height)
		base_colour = DEFAULT.base_colour
	if tile_type not in MIRROR_TYPES:
		mirror_colour, mirror_colour2 = DEFAULT.mirror_colour, DEFAULT.mirror_colour2
		if not is_set:
			mirror_rib, mirror_handle = DEFAULT.mirror_rib, DEFAULT.mirror_handle
	if tile_type != "mask_holder" and not is_set:
		mask_count, mask_thickness = DEFAULT.mask_count, DEFAULT.mask_thickness
		mask_columns, mask_rows, mask_bar = DEFAULT.mask_columns, DEFAULT.mask_rows, DEFAULT.mask_bar
		mask_clearance, mask_fill = DEFAULT.mask_clearance, DEFAULT.mask_fill
	if tile_type != "laser_holder" and not is_set:
		cell_rib, cell_rib_width, cover_gap = DEFAULT.cell_rib, DEFAULT.cell_rib_width, DEFAULT.cover_gap
		keycap_clearance = DEFAULT.keycap_clearance
	p = TileParams(tile_type, shape, size, length, thickness, inlay_depth, count, seed, wall, clearance, base_colour,
				   rough_depth, rough_size, hill_height, mirror_rib, mirror_handle, mirror_colour,
				   mask_count, cell_rib, cell_rib_width, cover_gap, keycap_clearance, mask_thickness, mask_columns, mask_rows,
				   mask_bar, mask_clearance, mirror_colour2, mask_fill, tag_cubes)
	try:
		validate(p)
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))
	return p


# Settings added later: left out of the key at their default, so tiles stored before keep theirs.
LATER_FIELDS = ("mirror_rib", "mirror_handle", "mirror_colour", "mask_count", "cell_rib", "cell_rib_width", "cover_gap", "keycap_clearance",
				"mask_thickness", "mask_columns", "mask_rows", "mask_bar", "mirror_colour2", "mask_clearance", "mask_fill", "tag_cubes", "tag_id")


def _key(p: TileParams) -> tuple:
	return tuple(v for k, v in vars(p).items() if k not in LATER_FIELDS or v != getattr(DEFAULT, k))


def _makers(p: TileParams, bambu: BambuPrinter | None = None) -> dict:
	"""How to make each file: types with a rough surface get their meshes roughened (3MF and
	preview); the STEP file always has the exact, smooth geometry. With `bambu` (a printer) the
	3MF is a Bambu Studio project for it, with the filament colours."""
	rough = roughness(p)
	hilly = hilliness(p)

	def meshes(model, tolerance):
		out = meshes_of(model, tolerance, 0.2, absolute=True)  # in mm: round parts (a wafer, a mirror's slot) come out smooth
		if hilly is not None:  # gentle hills first, then the rough surface on top of them
			pts = outline_points(p)
			fade = min(8.0, 0.25 * min(float(np.ptp(pts[:, 0])), float(np.ptp(pts[:, 1]))))
			for m in out:
				m.vertices, m.triangles = hills(m.vertices, m.triangles, *hilly, top=p.thickness, outline=pts,
												centres=_layout(p), fade=fade, seed=p.seed)
		if rough is not None:
			amplitude, wavelength, mode = rough
			smooth = SMOOTH_ABOVE_TOP.get(p.tile_type, ())
			for m in out:  # the same seed for every body, so touching bodies stay together
				m.vertices, m.triangles = fuzz(m.vertices, m.triangles, amplitude, wavelength, mode, top=p.thickness, seed=p.seed,
											   smooth_above=p.thickness if body_colour(m.name) in smooth else None)
		return out

	def png(model):
		# The thumbnail sorts whole triangles by depth: split the large flat ones (e.g. the top of
		# the bottom body, inside the tile) so none is drawn over what stands in front of it.
		out = meshes(model, 0.05)
		for m in out:
			m.vertices, m.triangles = subdivide(np.asarray(m.vertices, dtype=np.float64), np.asarray(m.triangles, dtype=np.int64),
												2.0, lambda v: np.ones(len(v), dtype=bool))
		return render_png(out)

	if rough is None and hilly is None:
		return {**FILES, "png": png, "3mf": lambda part: threemf_bytes(part, "game_tile", tolerance=0.01, bambu=bambu, absolute=True)}
	return {
		"png": png,
		"glb": lambda model: meshes_to_glb(meshes(model, 0.02)),
		"3mf": lambda model: meshes_to_3mf("game_tile", meshes(model, 0.01), bambu),
		"step": step_bytes,
	}


def _file(p: TileParams, kind: str) -> bytes:
	return cache.file(_key(p), p, kind, _makers(p)[kind])


def _filename(p: TileParams, ext: str) -> str:
	count = f"_x{p.count}" if p.count > 1 else ""
	return f"game_tile_{p.tile_type}_{p.shape}_{p.size:g}mm{count}.{ext}"


def _hex(rgb) -> str:
	return "#" + "".join(f"{round(255 * c):02x}" for c in rgb)


@router.get("/defaults")
def defaults_route() -> dict:
	"""Starting values (by input id), plus the tile types (grouped) and shapes for the drop-downs."""
	return {
		**asdict(DEFAULT),
		"types": [{"id": k, "title": t.title, "group": t.group, "description": t.description,
				   # the type's own rough top and hills (mm), shown when those fields are left empty
				   "rough_depth": ROUGHNESS[k][0] if k in ROUGHNESS else 0, "rough_size": ROUGHNESS[k][1] if k in ROUGHNESS else DEFAULT_ROUGH_SIZE,
				   "hill_height": HILLS[k][0] if k in HILLS else 0} for k, t in TILE_TYPES.items()],
		"shapes": list(SHAPES),
		"colours": list(PALETTE),
	}


@router.get("/info")
def info(p: TileParams = Depends(_params)) -> dict:
	colours = _colours(p)
	return {
		"summary": describe(p, colours),
		"colors": [{"name": name.replace("_", " "), "hex": _hex(PALETTE[name])} for name in colours],
	}


@router.get("/mesh-stats")
def mesh_stats(p: TileParams = Depends(_params)) -> dict:
	"""Size of the print mesh (the 3MF file, rough surfaces included): triangles and vertices,
	in total and per colour. Makes the 3MF file if needed (it is cached for the download)."""
	model = zipfile.ZipFile(io.BytesIO(_file(p, "3mf"))).read("3D/3dmodel.model").decode()
	per_colour = []
	for name, mesh in re.findall(r'<object id="\d+" type="model" pid="1" pindex="\d+" name="([^"]*)"><mesh>(.*?)</mesh>', model, re.S):
		per_colour.append({"name": name.replace("_", " "), "triangles": mesh.count("<triangle "), "vertices": mesh.count("<vertex ")})
	return {
		"triangles": sum(c["triangles"] for c in per_colour),
		"vertices": sum(c["vertices"] for c in per_colour),
		"colours": per_colour,
	}


@router.get("/preview.glb")
def preview(background: BackgroundTasks, p: TileParams = Depends(_params)):
	data = _file(p, "glb")
	background.add_task(_file, p, "png")  # the thumbnail for the list of stored tiles, after answering
	return glb_response(data)


_mirror_cache: dict[tuple, bytes] = {}  # a few recent discs (they take a moment to make)


def _mirror_glb(p: TileParams) -> bytes:
	key = _key(p)
	if key not in _mirror_cache:
		while len(_mirror_cache) >= 16:
			_mirror_cache.pop(next(iter(_mirror_cache)))
		_mirror_cache[key] = glb_bytes(mirror_discs(p), linear_deflection=0.02, angular_deflection=0.1)
	return _mirror_cache[key]


@router.get("/mirror.glb")
def mirror_glb(p: TileParams = Depends(_params)):
	"""The mirror holder's acrylic discs (or the mask holder's first masks) where they stand, to
	show with the tile (preview only)."""
	if p.tile_type not in MIRROR_TYPES:
		raise HTTPException(status_code=400, detail="Only the mirror, mask and wafer holders hold a mirror, mask or wafer.")
	return glb_response(_mirror_glb(p))


_laser_cache: dict[tuple, bytes] = {}  # a few recent assembled laser holders


@router.get("/laser-assembled.glb")
def laser_assembled_glb(p: TileParams = Depends(_params)):
	"""The laser holder with its cover, plug and keycap in place and the bought parts (module,
	cell, switch): preview only, the files hold the parts laid out for printing."""
	if p.tile_type != "laser_holder":
		raise HTTPException(status_code=400, detail="Only the laser holder has an assembled view.")
	key = _key(p)
	if key not in _laser_cache:
		while len(_laser_cache) >= 8:
			_laser_cache.pop(next(iter(_laser_cache)))
		_laser_cache[key] = glb_bytes(build_tiles(p, assembled=True), linear_deflection=0.02, angular_deflection=0.1)
	return glb_response(_laser_cache[key])


@router.get("/thumbnail.png")
def thumbnail(p: TileParams = Depends(_params)):
	return Response(content=_file(p, "png"), media_type="image/png", headers={"Cache-Control": "max-age=3600"})


@router.get("/palette")
def palette() -> dict:
	"""Colour name -> preview colour (#rrggbb), for the swatches in the list of stored tiles."""
	return {name: _hex(rgb) for name, rgb in PALETTE.items()}


@lru_cache(maxsize=1)
def _colour_use() -> tuple:
	"""Every colour any tile type uses (in any shape), with the types using it, as the base or
	not. Building every pattern takes about a minute, so this is done once per code version
	(when the server starts, see warm) and kept in the disk cache."""
	stored = disk.get("game_tiles_colours", "all", "list")
	if stored is not None:
		return tuple(json.loads(stored))
	use: dict[str, dict] = {}
	for type_id, t in TILE_TYPES.items():
		for shape in SHAPES:
			for i, name in enumerate(colors_used(TileParams(tile_type=type_id, shape=shape, base_colour=""))):
				entry = use.setdefault(name, {"types": {}, "base": set()})
				entry["types"][type_id] = t.title
				if i == 0:
					entry["base"].add(t.title)
	order = list(PALETTE)
	result = tuple(
		{"name": name.replace("_", " "), "id": name, "hex": _hex(PALETTE[name]), "types": list(e["types"].values()),
		 "base_of": sorted(e["base"])}
		for name, e in sorted(use.items(), key=lambda kv: order.index(kv[0]))
	)
	disk.put("game_tiles_colours", "all", "list", json.dumps(result).encode())
	return result


@router.get("/colours")
def colours() -> dict:
	"""All filament colours the tile types use, with the types using each (see _colour_use)."""
	return {"colours": list(_colour_use())}


def _identity(params: dict) -> str:
	"""What makes two stored tiles the same tile, whatever code made them: all their settings
	(settings added since an older tile was made take their defaults)."""
	try:
		params = asdict(TileParams(**params))
	except TypeError:  # a setting that no longer exists: compare as stored
		pass
	return json.dumps(params, sort_keys=True)


def discard_superseded() -> int:
	"""Delete stored tiles made by older code when a newer version of the same tile (same
	settings) is stored; returns the number deleted."""
	newest: dict[str, dict] = {}
	gone = 0
	for e in disk.entries(cache.name, all_versions=True):
		if "params" not in e["meta"]:
			continue
		e["rank"] = (e["version"] == disk.version_of(cache.name), e["created"] or 0)
		key = _identity(e["meta"]["params"])
		other = newest.get(key)
		if other is None:
			newest[key] = e
			continue
		older = min(other, e, key=lambda x: x["rank"])
		newest[key] = e if older is other else other
		disk.delete_entry(cache.name, older["id"])
		gone += 1
	return gone


@router.get("/stored")
def stored(older: bool = Query(True)) -> dict:
	"""The tiles stored on disk, most recently made first: their id, parameters, title, colours,
	which files are ready (kind -> bytes), when they were made (Unix time), and the code that
	made them (version, the git commit and its date when known, and whether it is the current
	code); with older=false only those made by the current code. Older versions of a tile that
	is stored in a newer version too are deleted first (see discard_superseded). Also the space
	used on disk (bytes): by the listed tiles of the current code, by all game tile files, by
	the whole store, and its limit. Files of older code are fetched with /stored/{id}/{kind}."""
	discard_superseded()
	commits = code_versions.commits() if older else {}
	current = disk.version_of(cache.name)
	tiles = []
	for e in disk.entries(cache.name, all_versions=older):
		meta = e["meta"]
		if "params" not in meta:
			continue
		c = commits.get(e["version"], {})
		tiles.append({**meta, "id": e["id"], "files": e["files"], "created": e["created"], "used": e["used"],
					  "version": e["version"], "current": e["version"] == current,
					  "commit": c.get("commit"), "commit_date": c.get("date")})
	tiles.sort(key=lambda t: t["created"] or 0, reverse=True)
	listed = sum(sum(t["files"].values()) for t in tiles if t["current"])
	return {
		"enabled": disk.enabled, "tiles": tiles, "version": current,
		"bytes": {"listed": listed, "game_tiles": disk.usage(cache.name), "store": disk.usage(), "limit": disk.limit},
	}


_STORED_TYPES = {"png": "image/png", "glb": "model/gltf-binary"}


@router.get("/stored/{entry_id}/{kind}")
def stored_file(entry_id: str, kind: str):
	"""A stored file as it was made, also by older code (ids from /stored): png, glb, 3mf, step."""
	if kind not in ("png", "glb", "3mf", "step"):
		raise HTTPException(status_code=404, detail="No such file.")
	data = disk.stored_file(cache.name, entry_id, kind)
	if data is None:
		raise HTTPException(status_code=404, detail="That file is not stored (any more).")
	if kind in _STORED_TYPES:
		return Response(content=data, media_type=_STORED_TYPES[kind], headers={"Cache-Control": "max-age=86400"})
	name = f"game_tile_{entry_id[:8]}.{kind}"
	try:
		meta = json.loads((disk.root / cache.name / f"{entry_id}.json").read_text())
		name = _filename(TileParams(**meta["meta"]["params"]), kind)
	except (OSError, ValueError, KeyError, TypeError):
		pass
	return download_response(data, name)


@router.get("/printers")
def printers_route() -> list[dict]:
	"""The Bambu Lab printers a 3MF can be a Bambu Studio project for (see export.3mf)."""
	return [{"id": pid, "name": f"Bambu Lab {b.name}"} for pid, b in PRINTERS.items()]


@router.get("/export.3mf")
def export_3mf(p: TileParams = Depends(_params), printer: str = Query("", max_length=20)):
	"""printer: a Bambu Lab printer id (see /printers) makes the file a Bambu Studio project for
	that printer, which opens with the filament colours; empty for a plain 3MF."""
	try:
		bambu = bambu_printer(printer)
	except ValueError as exc:
		raise HTTPException(status_code=400, detail=str(exc))
	if bambu is None:
		return download_response(_file(p, "3mf"), _filename(p, "3mf"))
	try:
		data = cache.file(_key(p), p, f"3mf-{printer}", _makers(p, bambu)["3mf"])
	except ValueError as exc:  # e.g. too large for the printer's plate
		raise HTTPException(status_code=400, detail=str(exc))
	return download_response(data, _filename(p, "3mf"))


@router.get("/export.step")
def export_step_route(p: TileParams = Depends(_params)):
	return download_response(_file(p, "step"), _filename(p, "step"))


def warm() -> None:
	warm_entry(cache, _key(DEFAULT), DEFAULT, _makers(DEFAULT))
	_colour_use()
