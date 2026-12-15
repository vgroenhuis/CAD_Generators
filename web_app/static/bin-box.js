import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { downloadWithProgress, fetchWithProgress } from "./progress.js";
import { loadDefaults } from "./defaults.js";
import { showViewerError } from "./error-banner.js";

const API = "api/bin-box";
const FIELDS = ["width", "depth", "height", "corner_radius", "wall", "floor", "columns", "rows", "inner_wall", "thumb_width", "thumb_depth", "lid_height", "lid_clearance", "inner_wall_drop", "side_ribs"];
const INTEGER_FIELDS = ["columns", "rows"];
const SIGNED_FIELDS = [];
const thumbSelect = document.getElementById("thumb_cut");
const lidSelect = document.getElementById("lid");
const lidArtSelect = document.getElementById("lid_art");
const presetSelect = document.getElementById("preset");
const summaryEl = document.getElementById("summary");
const generateBtn = document.getElementById("generate-btn");
const downloadBtn = document.getElementById("download-btn");
const downloadStepBtn = document.getElementById("download-step-btn");
const statusEl = document.getElementById("status");
const placeholderEl = document.getElementById("viewer-placeholder");
const canvas = document.getElementById("viewer-canvas");
const viewerContainer = document.querySelector(".viewer");

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x1a1d21);

const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 10000);
camera.position.set(60, 60, 60);

const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(window.devicePixelRatio);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

scene.add(new THREE.AmbientLight(0xffffff, 0.6));
const keyLight = new THREE.DirectionalLight(0xffffff, 0.8);
keyLight.position.set(1, 2, 1.5);
scene.add(keyLight);
const fillLight = new THREE.DirectionalLight(0xffffff, 0.3);
fillLight.position.set(-1.5, -1, -1);
scene.add(fillLight);

let currentModel = null;
// The camera is fitted to the first model only; re-generating keeps it, so changes are easy to compare.
let cameraFitted = false;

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
			return body.detail.map((e) => e.msg || JSON.stringify(e)).join("; ");
		}
	} catch (e) {
		// fall through
	}
	return `Request failed (${response.status})`;
}

// Plain dot-decimal numbers only, independent of the browser locale.
function parseNumber(text, signed) {
	const t = text.trim();
	const re = signed ? /^-?(\d*\.?\d+|\d+\.)$/ : /^(\d*\.?\d+|\d+\.)$/;
	return re.test(t) ? parseFloat(t) : NaN;
}

function readParams() {
	const params = { thumb_cut: thumbSelect.checked, lid: lidSelect.checked, lid_art: lidArtSelect.value };
	for (const id of FIELDS) {
		const value = parseNumber(document.getElementById(id).value, SIGNED_FIELDS.includes(id));
		const label = document.querySelector(`label[for="${id}"]`).textContent;
		if (!Number.isFinite(value)) throw new Error(`${label} must be a number (use a dot as decimal separator).`);
		if (INTEGER_FIELDS.includes(id) && !Number.isInteger(value)) throw new Error(`${label} must be a whole number.`);
		params[id] = value;
	}
	return params;
}

function buildQuery(params) {
	return new URLSearchParams(Object.fromEntries(Object.entries(params).map(([k, v]) => [k, String(v)])));
}

function fitCameraToObject(object) {
	const box = new THREE.Box3().setFromObject(object);
	const size = box.getSize(new THREE.Vector3());
	const center = box.getCenter(new THREE.Vector3());
	const maxDim = Math.max(size.x, size.y, size.z) || 1;
	// Far enough for the whole model (its bounding sphere) to fit the view, also a box with its lid beside it.
	const radius = size.length() / 2 || 1;
	const fov = THREE.MathUtils.degToRad(camera.fov) / 2;
	const distance = 1.05 * radius / Math.sin(Math.min(fov, Math.atan(Math.tan(fov) * camera.aspect)));
	controls.target.copy(center);
	camera.position.copy(center).add(new THREE.Vector3(0.3, 1, 1).normalize().multiplyScalar(distance));
	camera.near = maxDim / 100;
	camera.far = maxDim * 100;
	camera.updateProjectionMatrix();
	controls.update();
}

const gltfLoader = new GLTFLoader();

canvas.title = "Drag to rotate, scroll to zoom, double-click to fit the model in view.";
canvas.addEventListener("dblclick", () => currentModel && fitCameraToObject(currentModel));

let latest = 0;

async function onGenerate() {
	let params;
	try {
		params = readParams();
	} catch (exc) {
		setStatus(exc.message, true);
		return;
	}
	const query = buildQuery(params);
	history.replaceState(null, "", `${location.pathname}?${query}`);
	const request = ++latest;
	generateBtn.disabled = true;
	try {
		const info = await fetch(`${API}/info?${query}`);
		if (!info.ok) {
			setStatus(await friendlyErrorMessage(info), true);
			summaryEl.textContent = "";
			return;
		}
		summaryEl.textContent = (await info.json()).summary;
		const response = await fetchWithProgress(`${API}/preview.glb?${query}`, setStatus);
		if (!response.ok) {
			setStatus(await friendlyErrorMessage(response), true);
			return;
		}
		const buffer = await response.arrayBuffer();
		const gltf = await new Promise((resolve, reject) => gltfLoader.parse(buffer, "", resolve, reject));
		if (request !== latest) return;
		if (currentModel) scene.remove(currentModel);
		currentModel = gltf.scene;
		currentModel.traverse((child) => {
			if (child.isMesh) {
				// The lid and its artwork keep the file's colours when it has artwork; the rest is blue.
				let named = false;
				for (let o = child; o; o = o.parent) if (/^lid/.test(o.name || "")) named = true;
				const own = named && params.lid && params.lid_art && child.material && child.material.color;
				child.material = new THREE.MeshStandardMaterial({ color: own ? child.material.color : 0x5a8cd2, metalness: 0.1, roughness: 0.5 });
			}
		});
		scene.add(currentModel);
		if (!cameraFitted) {
			fitCameraToObject(currentModel);
			cameraFitted = true;
		}
		placeholderEl.style.display = "none";
		downloadBtn.disabled = false;
		downloadStepBtn.disabled = false;
		setStatus("Ready. Print it as it stands, open side up.");
	} catch (exc) {
		setStatus(`Failed to load preview: ${exc.message || exc}`, true);
	} finally {
		generateBtn.disabled = false;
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
		const response = await downloadWithProgress(`${API}/export.${format}?${buildQuery(params)}`, setStatus);
		setStatus(response.ok ? `Downloaded ${response.filename}.` : await friendlyErrorMessage(response), !response.ok);
	} catch (exc) {
		setStatus(`Download failed: ${exc.message || exc}`, true);
	}
}

generateBtn.addEventListener("click", onGenerate);
downloadBtn.addEventListener("click", () => onDownload("3mf"));
downloadStepBtn.addEventListener("click", () => onDownload("step"));
for (const id of FIELDS) {
	document.getElementById(id).addEventListener("keydown", (e) => {
		if (e.key === "Enter") onGenerate();
	});
	document.getElementById(id).addEventListener("input", () => { presetSelect.value = matchingPreset(); });
}

// Presets: picking one fills the fields; editing a field selects the matching preset, or "Custom".
const CUSTOM = "custom";
let presets = {};

function sameValue(id, value) {
	const el = document.getElementById(id);
	if (typeof value === "boolean") return el.checked === value;
	if (typeof value === "string") return el.value === value;
	return parseNumber(el.value, true) === value;
}

function matchingPreset() {
	for (const [name, values] of Object.entries(presets)) {
		if (Object.entries(values).every(([id, value]) => !document.getElementById(id) || sameValue(id, value))) return name;
	}
	return CUSTOM;
}

presetSelect.addEventListener("change", () => {
	if (presetSelect.value === CUSTOM) return;
	for (const [id, value] of Object.entries(presets[presetSelect.value])) {
		const el = document.getElementById(id);
		if (el && el.type === "checkbox") el.checked = Boolean(value);
		else if (el) el.value = String(value);
	}
	updateThumbFields();
	cameraFitted = false;  // the presets differ a lot in size: fit the view again
	onGenerate();
});
function updateThumbFields() {
	document.getElementById("thumb-row").hidden = !thumbSelect.checked;
	document.getElementById("lid-row").hidden = !lidSelect.checked;
}
lidArtSelect.addEventListener("change", () => {
	presetSelect.value = matchingPreset();
	onGenerate();
});
lidSelect.addEventListener("change", () => {
	updateThumbFields();
	presetSelect.value = matchingPreset();
	onGenerate();
});
thumbSelect.addEventListener("change", () => {
	updateThumbFields();
	presetSelect.value = matchingPreset();
	onGenerate();
});

// Start from the server's defaults (the model's); settings in the address override them.
loadDefaults(API)
	.then((defaults) => {
		const fromUrl = new URLSearchParams(location.search);
		presets = defaults.presets || {};
		presetSelect.replaceChildren(...Object.keys(presets).map((name) => new Option(name, name)), new Option("Custom", CUSTOM));
		for (const id of FIELDS) document.getElementById(id).value = String(defaults[id]);
		thumbSelect.checked = fromUrl.has("thumb_cut") ? fromUrl.get("thumb_cut") === "true" : defaults.thumb_cut;
		lidSelect.checked = fromUrl.has("lid") ? fromUrl.get("lid") === "true" : defaults.lid;
		lidArtSelect.replaceChildren(...Object.entries(defaults.lid_arts || { "": "None" }).map(([value, name]) => new Option(name, value)));
		lidArtSelect.value = fromUrl.has("lid_art") ? fromUrl.get("lid_art") : defaults.lid_art;
		updateThumbFields();
		for (const id of FIELDS) {
			if (fromUrl.has(id) && Number.isFinite(parseNumber(fromUrl.get(id), true))) document.getElementById(id).value = fromUrl.get(id);
		}
		presetSelect.value = matchingPreset();
		onGenerate();
	})
	.catch((exc) => setStatus(exc.message, true));
