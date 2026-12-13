import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { downloadWithProgress, fetchWithProgress } from "./progress.js";
import { showViewerError } from "./error-banner.js";

const API = "api/game-tiles";
// Input ids = query parameter names.
const NUMBER_FIELDS = ["size", "length", "thickness", "inlay_depth", "count", "seed", "wall", "clearance", "mirror_rib", "mirror_handle", "mask_count", "cell_rib", "cell_rib_width", "cover_gap", "keycap_clearance", "mask_thickness", "mask_columns", "mask_rows", "mask_bar", "mask_clearance", "mask_fill"];
const INTEGER_FIELDS = ["count", "seed", "mask_count", "mask_columns", "mask_rows"];
// The rough top and the hills: empty means the type's own (sent as -1), shown as the placeholder.
const SURFACE_FIELDS = ["rough_depth", "rough_size", "hill_height"];
const typeSelect = document.getElementById("tile_type");
const shapeSelect = document.getElementById("shape");
const typeDescription = document.getElementById("type-description");
const sizeLabel = document.getElementById("size-label");
const lengthBox = document.getElementById("length-box");
const seedInput = document.getElementById("seed");
const baseSelect = document.getElementById("base_colour");
const mirrorColourSelect = document.getElementById("mirror_colour");
const mirrorColour2Select = document.getElementById("mirror_colour2");
const generateBtn = document.getElementById("generate-btn");
const downloadBtn = document.getElementById("download-btn");
const downloadStepBtn = document.getElementById("download-step-btn");
const printerSelect = document.getElementById("printer");
const PRINTER_KEY = "game-tiles-bambu-printer";
const TYPE_KEY = "game-tiles-tile-type";  // the last chosen tile type, shown again next time
const SHOW_MIRROR_KEY = "game-tiles-show-mirror";
const showMirrorBox = document.getElementById("show_mirror");
const laserAssembledBox = document.getElementById("laser_assembled");
const tagCubesBox = document.getElementById("tag_cubes");  // the laser demo set on AprilTag cubes
laserAssembledBox.addEventListener("change", () => onGenerate());
try {
	showMirrorBox.checked = localStorage.getItem(SHOW_MIRROR_KEY) === "1";
} catch (e) {
	// not remembered
}

// The Bambu Lab printers the 3MF can be a Bambu Studio project for; the choice is remembered.
fetch(`${API}/printers`)
	.then((r) => (r.ok ? r.json() : []))
	.then((printers) => {
		for (const p of printers) printerSelect.append(new Option(p.name, p.id));
		try {
			const saved = localStorage.getItem(PRINTER_KEY);
			if (saved && printers.some((p) => p.id === saved)) printerSelect.value = saved;
		} catch (e) {
			// storage blocked: start with "any slicer"
		}
	})
	.catch(() => {});
printerSelect.addEventListener("change", () => {
	try {
		localStorage.setItem(PRINTER_KEY, printerSelect.value);
	} catch (e) {
		// not remembered
	}
});
const infoEl = document.getElementById("info");
const swatchesEl = document.getElementById("swatches");
const meshStatsEl = document.getElementById("mesh-stats");
const statusEl = document.getElementById("status");
const placeholderEl = document.getElementById("viewer-placeholder");
const canvas = document.getElementById("viewer-canvas");
const viewerContainer = document.querySelector(".viewer");

const SIZE_LABELS = {
	square: "Side (mm)", rectangle: "Width (mm)", hexagon: "Across flats (mm)", triangle: "Side (mm)", circle: "Diameter (mm)",
};

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x1a1d21);

const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 10000);
camera.position.set(0.05, 0.12, 0.09);

const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(window.devicePixelRatio);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

scene.add(new THREE.AmbientLight(0xffffff, 0.75));
const keyLight = new THREE.DirectionalLight(0xffffff, 0.9);
keyLight.position.set(-1, 2.5, 1.2);
scene.add(keyLight);
const fillLight = new THREE.DirectionalLight(0xffffff, 0.25);
fillLight.position.set(1.5, -1, -1);
scene.add(fillLight);

let currentModel = null;
// The camera is fitted to the first model only; re-generating keeps it, so changes are easy to compare.
let cameraFitted = false;
let tileTypes = [];

function resizeRenderer() {
	const width = viewerContainer.clientWidth;
	const height = viewerContainer.clientHeight;
	renderer.setSize(width, height, false);
	camera.aspect = width / (height || 1);
	camera.updateProjectionMatrix();
}
window.addEventListener("resize", resizeRenderer);
resizeRenderer();

function animate() {
	requestAnimationFrame(animate);
	controls.update();
	renderer.render(scene, camera);
}
animate();

function setStatus(text, isError) {
	statusEl.textContent = text;
	statusEl.classList.toggle("error", Boolean(isError));
	showViewerError(isError ? text : "");
}

async function friendlyErrorMessage(response) {
	try {
		const body = await response.json();
		if (typeof body.detail === "string") return body.detail;
		if (Array.isArray(body.detail)) {
			return body.detail.map((e) => `${(e.loc || []).slice(-1)[0] || ""}: ${e.msg || JSON.stringify(e)}`).join("; ");
		}
	} catch (e) {
		// fall through
	}
	return `Request failed (${response.status})`;
}

// Plain dot-decimal numbers only, independent of the browser locale (the
// fields are type="text", so a comma is never taken as a decimal separator).
function parseNumber(text) {
	const trimmed = text.trim();
	return /^\d*\.?\d+$|^\d+\.$/.test(trimmed) ? parseFloat(trimmed) : NaN;
}

function readParams() {
	const params = { tile_type: typeSelect.value, shape: shapeSelect.value, base_colour: baseSelect.value, mirror_colour: mirrorColourSelect.value, mirror_colour2: mirrorColour2Select.value };
	if (typeSelect.value === "laser_set" && tagCubesBox.checked) params.tag_cubes = true;
	for (const id of NUMBER_FIELDS) {
		if (id === "length" && shapeSelect.value !== "rectangle") continue;
		const value = parseNumber(document.getElementById(id).value);
		const label = document.querySelector(`label[for="${id}"]`).textContent;
		if (!Number.isFinite(value)) throw new Error(`${label} must be a number (use a dot as decimal separator).`);
		if (INTEGER_FIELDS.includes(id) && !Number.isInteger(value)) throw new Error(`${label} must be a whole number.`);
		params[id] = value;
	}
	if (!typeSelect.value.startsWith("connector")) {
		for (const id of SURFACE_FIELDS) {
			const text = document.getElementById(id).value.trim();
			if (text === "") continue;  // the type's own
			const value = parseNumber(text);
			const label = document.querySelector(`label[for="${id}"]`).textContent;
			if (!Number.isFinite(value) || value < 0) throw new Error(`${label} must be a number of 0 or more, or empty for the type's own.`);
			params[id] = value;
		}
	}
	return params;
}

function buildQuery(params) {
	return new URLSearchParams(Object.fromEntries(Object.entries(params).map(([k, v]) => [k, String(v)])));
}

// Looking down at the tiles from the front, at about 50 degrees.
function fitCameraToObject(object) {
	const box = new THREE.Box3().setFromObject(object);
	const size = box.getSize(new THREE.Vector3());
	const center = box.getCenter(new THREE.Vector3());
	const maxDim = Math.max(size.x, size.y, size.z) || 1;
	const distance = maxDim * 1.5;
	controls.target.copy(center);
	camera.position.set(center.x, center.y + distance * 0.9, center.z + distance * 0.75);
	camera.near = maxDim / 100;
	camera.far = maxDim * 100;
	camera.updateProjectionMatrix();
	controls.update();
}

const gltfLoader = new GLTFLoader();

canvas.title = "Drag to rotate, scroll to zoom, double-click to fit the model in view.";
canvas.addEventListener("dblclick", () => currentModel && fitCameraToObject(currentModel));

function showColors(colors) {
	swatchesEl.replaceChildren(...colors.map((c, i) => {
		const item = document.createElement("span");
		item.className = "swatch";
		const box = document.createElement("i");
		box.style.background = c.hex;
		item.append(box, `${c.name}${i === 0 ? " (base)" : ""}`);
		return item;
	}));
}

let generation = 0;

// Size of the print mesh (the 3MF file): asked for after the preview, as making the 3MF file
// can take a few seconds (it is then ready for the download).
async function showMeshStats(query, mine) {
	meshStatsEl.textContent = "Print mesh (3MF): counting...";
	try {
		const response = await fetch(`${API}/mesh-stats?${query}`);
		if (mine !== generation) return;
		if (!response.ok) {
			meshStatsEl.textContent = "";
			return;
		}
		const stats = await response.json();
		const n = (x) => x.toLocaleString("en-US");
		meshStatsEl.textContent = `Print mesh (3MF): ${n(stats.triangles)} faces (triangles), ${n(stats.vertices)} vertices`;
		meshStatsEl.title = stats.colours.map((c) => `${c.name}: ${n(c.triangles)} faces, ${n(c.vertices)} vertices`).join("\n");
	} catch (exc) {
		if (mine === generation) meshStatsEl.textContent = "";
	}
}

// Puts a model (a glTF file) in the viewer, in place of the one shown.
async function showModel(buffer) {
	const gltf = await new Promise((resolve, reject) => gltfLoader.parse(buffer, "", resolve, reject));
	if (currentModel) scene.remove(currentModel);
	currentModel = gltf.scene;
	currentModel.traverse((child) => {
		if (child.isMesh) {
			const color = child.material && child.material.color ? child.material.color : new THREE.Color(0xdddddd);
			// Rough (fuzzy) tiles come without normals: shade their triangles flat.
			const flatShading = !child.geometry.attributes.normal;
			child.material = new THREE.MeshStandardMaterial({ color, metalness: 0.0, roughness: 0.7, flatShading });
		}
	});
	scene.add(currentModel);
	if (!cameraFitted) {
		fitCameraToObject(currentModel);
		cameraFitted = true;
	}
	placeholderEl.style.display = "none";
}

// The mirror holder's acrylic disc, shown in its slot when "Show the mirror" is ticked (preview
// only); it hangs under the model, so it goes when the model is replaced.
let mirrorQuery = null;  // the shown mirror holder's parameters
let mirrorModel = null;
let mirrorFor = null;  // the model and query the disc belongs to

async function updateMirror() {
	const want = showMirrorBox.checked && mirrorQuery !== null && currentModel !== null;
	if (!want) {
		if (mirrorModel) mirrorModel.removeFromParent();
		return;
	}
	if (mirrorModel && mirrorFor && mirrorFor.model === currentModel && mirrorFor.query === mirrorQuery) {
		currentModel.add(mirrorModel);
		return;
	}
	const model = currentModel, query = mirrorQuery;
	try {
		const response = await fetch(`${API}/mirror.glb?${query}`);
		if (!response.ok) return;
		const buffer = await response.arrayBuffer();
		const gltf = await new Promise((resolve, reject) => gltfLoader.parse(buffer, "", resolve, reject));
		if (model !== currentModel || query !== mirrorQuery) return;  // replaced meanwhile
		gltf.scene.traverse((child) => {
			if (!child.isMesh) return;
			// A mask or a wafer (printed parts) keeps its own colour; a mirror looks silvery.
			let mask = false;
			for (let node = child; node && node !== gltf.scene; node = node.parent) mask ||= /mask|wafer|dies/i.test(node.name || "");
			child.material = mask
				? new THREE.MeshStandardMaterial({ color: child.material.color, metalness: 0.0, roughness: 0.6 })
				: new THREE.MeshStandardMaterial({ color: 0xe6f0f6, metalness: 0.15, roughness: 0.1 });
		});
		if (mirrorModel) mirrorModel.removeFromParent();
		mirrorModel = gltf.scene;
		mirrorFor = { model, query };
		if (showMirrorBox.checked) currentModel.add(mirrorModel);
	} catch (exc) {
		// no disc shown
	}
}

showMirrorBox.addEventListener("change", () => {
	try {
		localStorage.setItem(SHOW_MIRROR_KEY, showMirrorBox.checked ? "1" : "0");
	} catch (e) {
		// not remembered
	}
	updateMirror();
});

// A tile opened from the list of stored tiles that an older version made: its stored preview is
// shown at once, while the current version makes it again.
let storedId = new URLSearchParams(window.location.search).get("stored");
if (storedId && !/^[0-9a-f]{32}$/.test(storedId)) storedId = null;

async function showStored(id, mine) {
	try {
		const response = await fetch(`${API}/stored/${id}/glb`);
		if (!response.ok || mine !== generation) return false;
		const buffer = await response.arrayBuffer();
		if (mine !== generation) return false;
		await showModel(buffer);
		return true;
	} catch (exc) {
		return false;  // then just wait for the new one
	}
}

async function onGenerate() {
	let params;
	try {
		params = readParams();
	} catch (exc) {
		setStatus(exc.message, true);
		return;
	}
	const mine = ++generation;  // a newer request (e.g. quick changes of type) wins
	generateBtn.disabled = true;
	downloadBtn.disabled = true;
	downloadStepBtn.disabled = true;
	setStatus("Starting...");  // at once, so it is clear something happens
	const query = buildQuery(params);
	const stored = storedId;
	storedId = null;  // only for the tile as opened
	let note = "";
	try {
		if (stored && await showStored(stored, mine)) {
			note = "Showing the stored tile, made by an older version. ";
			setStatus(`${note}Making it with the current version...`);
		}
		const status = (text) => { if (mine === generation) setStatus(note + text); };
		// The summary validates the parameters before the build.
		meshStatsEl.textContent = "";
		const infoResponse = await fetchWithProgress(`${API}/info?${query}`, status);
		if (mine !== generation) return;
		if (!infoResponse.ok) {
			infoEl.textContent = "";
			swatchesEl.replaceChildren();
			setStatus(await friendlyErrorMessage(infoResponse), true);
			return;
		}
		const info = await infoResponse.json();
		if (mine !== generation) return;
		infoEl.textContent = info.summary;
		showColors(info.colors);

		const assembled = params.tile_type === "laser_holder" && laserAssembledBox.checked;
		const response = await fetchWithProgress(`${API}/${assembled ? "laser-assembled" : "preview"}.glb?${query}`, status);
		if (mine !== generation) return;
		if (!response.ok) {
			setStatus(await friendlyErrorMessage(response), true);
			return;
		}
		const buffer = await response.arrayBuffer();
		if (mine !== generation) return;
		setStatus("Showing the model...");
		await showModel(buffer);
		if (mine !== generation) return;
		downloadBtn.disabled = false;
		downloadStepBtn.disabled = false;
		setStatus(`Generated, ${info.colors.length} colours. Drag to rotate.`);
		mirrorQuery = ["mirror_holder", "mask_holder", "wafer_holder"].includes(params.tile_type) ? query.toString() : null;
		updateMirror();
		showMeshStats(query, mine);
	} catch (exc) {
		if (mine === generation) setStatus(`Failed to load preview: ${exc.message || exc}`, true);
	} finally {
		if (mine === generation) generateBtn.disabled = false;
	}
}

// format: "3mf" or "step"
async function onDownload(format) {
	let params;
	try {
		params = readParams();
	} catch (exc) {
		setStatus(exc.message, true);
		return;
	}
	try {
		const query = buildQuery(params);
		if (format === "3mf" && printerSelect.value) query.set("printer", printerSelect.value);
		const response = await downloadWithProgress(`${API}/export.${format}?${query}`, setStatus);
		setStatus(response.ok ? `Downloaded ${response.filename}.` : await friendlyErrorMessage(response), !response.ok);
	} catch (exc) {
		setStatus(`Download failed: ${exc.message || exc}`, true);
	}
}

function updateShape() {
	const shape = shapeSelect.value;
	sizeLabel.textContent = SIZE_LABELS[shape] || "Size (mm)";
	lengthBox.style.visibility = shape === "rectangle" ? "visible" : "hidden";
}

// The type's own rough top and hills, as placeholders of the empty fields.
function updateSurfacePlaceholders() {
	const t = tileTypes.find((x) => x.id === typeSelect.value);
	if (!t) return;
	for (const id of SURFACE_FIELDS) document.getElementById(id).placeholder = String(t[id]);
}

function updateDescription() {
	const t = tileTypes.find((x) => x.id === typeSelect.value);
	typeDescription.textContent = t ? `${t.description[0].toUpperCase()}${t.description.slice(1)}.` : "";
}

// The type and shape lists come from the server, with the starting values.
async function setup() {
	const response = await fetch(`${API}/defaults`, { cache: "no-store" });
	if (!response.ok) throw new Error(`Could not load the default settings (${response.status}).`);
	const defaults = await response.json();
	startDefaults = defaults;
	tileTypes = defaults.types;
	const groups = new Map();
	for (const t of tileTypes) {
		if (!groups.has(t.group)) {
			const og = document.createElement("optgroup");
			og.label = t.group;
			groups.set(t.group, og);
			typeSelect.append(og);
		}
		groups.get(t.group).append(new Option(t.title, t.id));
	}
	for (const shape of defaults.shapes) shapeSelect.add(new Option(shape[0].toUpperCase() + shape.slice(1), shape));
	baseSelect.add(new Option("Same as the tile", ""));
	for (const name of defaults.colours) baseSelect.add(new Option(name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()), name));
	baseSelect.value = defaults.base_colour;
	for (const name of defaults.colours) mirrorColourSelect.add(new Option(name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()), name));
	mirrorColourSelect.value = defaults.mirror_colour;
	for (const name of defaults.colours) mirrorColour2Select.add(new Option(name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()), name));
	mirrorColour2Select.value = defaults.mirror_colour2;
	typeSelect.value = defaults.tile_type;
	try {
		const saved = localStorage.getItem(TYPE_KEY);
		if (saved && tileTypes.some((t) => t.id === saved)) typeSelect.value = saved;
	} catch (e) {
		// storage blocked: the default type
	}
	shapeSelect.value = defaults.shape;
	for (const id of NUMBER_FIELDS) document.getElementById(id).value = String(defaults[id]);
	// Settings in the address (e.g. from the list of stored tiles) override the defaults.
	const fromUrl = new URLSearchParams(window.location.search);
	const urlType = fromUrl.get("tile_type") === "connector" ? "connector_corners" : fromUrl.get("tile_type");  // the ledge connector is gone
	if (urlType && tileTypes.some((t) => t.id === urlType)) typeSelect.value = urlType;
	if (fromUrl.has("shape") && defaults.shapes.includes(fromUrl.get("shape"))) shapeSelect.value = fromUrl.get("shape");
	if (fromUrl.has("base_colour") && (fromUrl.get("base_colour") === "" || defaults.colours.includes(fromUrl.get("base_colour")))) {
		baseSelect.value = fromUrl.get("base_colour");
	}
	tagCubesBox.checked = fromUrl.get("tag_cubes") === "true";
	if (defaults.colours.includes(fromUrl.get("mirror_colour"))) mirrorColourSelect.value = fromUrl.get("mirror_colour");
	if (defaults.colours.includes(fromUrl.get("mirror_colour2"))) mirrorColour2Select.value = fromUrl.get("mirror_colour2");
	for (const id of NUMBER_FIELDS) {
		if (fromUrl.has(id) && Number.isFinite(parseNumber(fromUrl.get(id)))) document.getElementById(id).value = fromUrl.get(id);
	}
	for (const id of SURFACE_FIELDS) {
		const v = parseNumber(fromUrl.get(id) ?? "");
		if (Number.isFinite(v) && v >= 0) document.getElementById(id).value = fromUrl.get(id);
	}
	updateSurfacePlaceholders();
	updateShape();
	updateTypeFields();
	updateDescription();
	onGenerate();
}

let startDefaults = null;

// Every setting back to its default, except the tile type; the roughness fields go back to the
// type's own. Then the tile is made with them.
function restoreDefaults() {
	if (!startDefaults) return;
	shapeSelect.value = startDefaults.shape;
	baseSelect.value = startDefaults.base_colour;
	mirrorColourSelect.value = startDefaults.mirror_colour;
	mirrorColour2Select.value = startDefaults.mirror_colour2;
	tagCubesBox.checked = false;
	for (const id of NUMBER_FIELDS) document.getElementById(id).value = String(startDefaults[id]);
	for (const id of SURFACE_FIELDS) document.getElementById(id).value = "";
	// The address no longer describes the tile shown (it may have come from the stored tiles).
	history.replaceState(null, "", `${location.pathname}?tile_type=${encodeURIComponent(typeSelect.value)}`);
	updateShape();
	onGenerate();
}

document.getElementById("defaults-btn").addEventListener("click", restoreDefaults);
generateBtn.addEventListener("click", onGenerate);
downloadBtn.addEventListener("click", () => onDownload("3mf"));
downloadStepBtn.addEventListener("click", () => onDownload("step"));
// A connector (a sleeve) has a fixed height and no colours: instead of thickness and colour
// depth it has a wall thickness and a clearance.
function updateTypeFields() {
	const connector = typeSelect.value.startsWith("connector");
	document.getElementById("tile-row").hidden = connector;
	document.getElementById("connector-row").hidden = !connector;
	// A set (the laser demo set) has the settings of all its holders, but its own handle
	// colours, one set at a time, smooth, and no assembled views.
	const set = typeSelect.value === "laser_set";
	const holder = ["mirror_holder", "mask_holder", "wafer_holder"].includes(typeSelect.value);
	const mask = typeSelect.value === "mask_holder" || set;
	document.getElementById("mirror-row").hidden = !holder && !set;
	document.getElementById("mirror-show-row").hidden = !holder;
	document.getElementById("mirror-colour-row").hidden = !holder;
	for (const id of ["mask-row", "mask-grid-row", "mask-bar-row", "mask-fill-row"]) document.getElementById(id).hidden = !mask;
	document.getElementById("show-mirror-text").textContent = {mask_holder: "Show the mirror and mask", wafer_holder: "Show the wafer"}[typeSelect.value] || "Show the mirror";
	for (const id of ["laser-row", "laser-row2"]) document.getElementById(id).hidden = typeSelect.value !== "laser_holder" && !set;
	document.getElementById("laser-show-row").hidden = typeSelect.value !== "laser_holder";
	document.getElementById("base-box").hidden = connector;
	document.getElementById("rough-box").hidden = connector || set;
	document.getElementById("count").disabled = set;
	// On AprilTag cubes the set's holders stand on white cubes as high as the tile is wide.
	document.getElementById("tag-cubes-row").hidden = !set;
	const cubes = set && tagCubesBox.checked;
	document.getElementById("thickness").disabled = cubes;
	baseSelect.disabled = cubes;
}

typeSelect.addEventListener("change", () => {
	try {
		localStorage.setItem(TYPE_KEY, typeSelect.value);
	} catch (e) {
		// not remembered
	}
	for (const id of SURFACE_FIELDS) document.getElementById(id).value = "";  // the new type's own
	updateSurfacePlaceholders();
	updateTypeFields();
	updateDescription();
	onGenerate();
});
baseSelect.addEventListener("change", onGenerate);
tagCubesBox.addEventListener("change", () => {
	updateTypeFields();
	onGenerate();
});
mirrorColourSelect.addEventListener("change", onGenerate);
mirrorColour2Select.addEventListener("change", onGenerate);
shapeSelect.addEventListener("change", () => {
	updateShape();
	onGenerate();
});
document.getElementById("next-seed").addEventListener("click", () => {
	const seed = parseNumber(seedInput.value);
	seedInput.value = String(Number.isInteger(seed) ? seed + 1 : 1);
	onGenerate();
});
[...NUMBER_FIELDS, ...SURFACE_FIELDS].forEach((id) => {
	const el = document.getElementById(id);
	el.addEventListener("input", () => {
		downloadBtn.disabled = true;
		downloadStepBtn.disabled = true;
	});
	el.addEventListener("keydown", (e) => {
		if (e.key === "Enter") onGenerate();
	});
});

setup().catch((exc) => setStatus(exc.message, true));
