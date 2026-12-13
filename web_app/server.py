"""FastAPI app serving the browser-based CAD generators.

Run directly with `ring-web` (after `pip install -e ".[web]"`), the
run_web.bat shortcut at the repo root, or manually with:
	uvicorn web_app.server:app --host 0.0.0.0 --port 8000

At startup the default model of every generator is built in the background (with its
preview, 3MF and STEP file), in one low-priority process of its own, and kept in the disk cache, so a visitor who opens a page with
its default settings gets them immediately. Set CAD_WARM_CACHE=0 to skip that. After that,
every game tile type in every shape is made whenever the server is idle (see pregenerate.py).
"""

import logging
import os
import re
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from web_app import pregenerate, progress
from web_app.model_cache import disk
from web_app.generators import (
	apriltag_cube, bin_box, bit_holder, bit_holder_handle, cable_clip, calibration_plate, game_tiles, hole_box, lego_bearing, orifice, pneumatic, powerbank_holder, ring,
	sanding_rack, screwdriver_handle, tolerance_test, transition_adapter,
)

_STATIC_DIR = Path(__file__).parent / "static"

log = logging.getLogger("cad_generators")
if not log.handlers:
	_handler = logging.StreamHandler()
	_handler.setFormatter(logging.Formatter("%(asctime)s %(name)s: %(message)s"))
	log.addHandler(_handler)
	log.setLevel(logging.INFO)


def warm_defaults() -> None:
	"""Build the default model of every generator (with its files), one after another."""
	for module in (ring, powerbank_holder, apriltag_cube, orifice, cable_clip, pneumatic, game_tiles, calibration_plate, sanding_rack,
	               transition_adapter, screwdriver_handle, bit_holder_handle, tolerance_test, hole_box, lego_bearing, bin_box, bit_holder):
		try:
			module.warm()
		except Exception:
			log.exception("warming the default %s failed", module.__name__)
	log.info("default models are ready")


@asynccontextmanager
async def lifespan(_app: FastAPI):
	warm = os.environ.get("CAD_WARM_CACHE", "1") != "0"
	if warm and disk.enabled:
		# Once, in a process of its own at the lowest CPU priority (see pregenerate.py): the
		# files land in the disk cache, which every worker reads, and the workers stay free to
		# answer requests. Then the missing game tiles, whenever the server is idle.
		pregenerate.start(warm=True)
	elif warm:  # no disk cache to share: each worker warms its own memory cache
		threading.Thread(target=warm_defaults, name="warm-defaults", daemon=True).start()
	else:
		pregenerate.start(warm=False)  # (only with CAD_PREGENERATE=1)
	yield


app = FastAPI(title="CAD Generators", lifespan=lifespan)
app.add_middleware(progress.ProgressMiddleware)
app.add_middleware(pregenerate.ActivityMiddleware)  # tells the pre-generating process when the server is idle

# Registered before the static mount below, so these specific API paths are
# matched first -- a StaticFiles mount at "/" would otherwise try (and fail)
# to resolve them as files.
app.include_router(ring.router, prefix="/api/ring")
app.include_router(powerbank_holder.router, prefix="/api/powerbank-holder")
app.include_router(apriltag_cube.router, prefix="/api/apriltag-cube")
app.include_router(calibration_plate.router, prefix="/api/calibration-plate")
app.include_router(sanding_rack.router, prefix="/api/sanding-rack")
app.include_router(orifice.router, prefix="/api/orifice")
app.include_router(cable_clip.router, prefix="/api/cable-clip")
app.include_router(pneumatic.router, prefix="/api/pneumatic")
app.include_router(game_tiles.router, prefix="/api/game-tiles")
app.include_router(transition_adapter.router, prefix="/api/transition-adapter")
app.include_router(screwdriver_handle.router, prefix="/api/screwdriver-handle")
app.include_router(bit_holder_handle.router, prefix="/api/bit-holder-handle")
app.include_router(tolerance_test.router, prefix="/api/tolerance-test")
app.include_router(hole_box.router, prefix="/api/hole-box")
app.include_router(lego_bearing.router, prefix="/api/lego-bearing")
app.include_router(bin_box.router, prefix="/api/bin-box")
app.include_router(bit_holder.router, prefix="/api/bit-holder")


_SAFE_URL = re.compile(r"(/|https?://)[^\s\"'<>]*")


@app.get("/api/site")
def site_route(request: Request) -> dict:
	"""Where this deployment's home page is, if it has one, for the "back" link on
	the index page. A reverse proxy that serves the app below a site with its own
	home page sets X-Site-Home-Url / X-Site-Home-Title; CAD_HOME_URL and
	CAD_HOME_TITLE do the same without one. Neither set (e.g. in a container): no link.
	"""
	url = request.headers.get("x-site-home-url") or os.environ.get("CAD_HOME_URL", "")
	title = request.headers.get("x-site-home-title") or os.environ.get("CAD_HOME_TITLE", "") or "Home"
	if not _SAFE_URL.fullmatch(url):
		return {"home": None}
	return {"home": {"url": url, "title": title[:80]}}


@app.get("/api/progress/{job}")
def progress_route(job: str) -> dict:
	"""What the request tagged with `job` is doing; pages poll this while they wait."""
	if not progress.valid_job(job):
		raise HTTPException(status_code=400, detail="Invalid job id.")
	return progress.read(job)

app.mount("/", StaticFiles(directory=str(_STATIC_DIR), html=True), name="static")


def main() -> None:
	import uvicorn

	print("Starting CAD Generators web server...")
	print("Once ready, open http://127.0.0.1:8000/ in your browser.")
	uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
	main()
