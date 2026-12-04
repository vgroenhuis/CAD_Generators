import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { downloadWithProgress, fetchWithProgress } from "./progress.js";
import { loadDefaults } from "./defaults.js";
import { showViewerError } from "./error-banner.js";

const API = "api/lego-bearing";
const FIELDS = ["bearing_id", "bearing_od", "bearing_width", "seat_fit", "hub_fit", "pin_clearance", "axle_clearance", "spacer"];
const INTEGER_FIELDS = [];
const holesInput = document.getElementById("holes");
const assembledBox = document.getElementById("assembled");
const cutBox = document.getElementById("cut");
const SIGNED_FIELDS = ["seat_fit", "hub_fit", "pin_clearance", "axle_clearance"];  // may be negative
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

// "3,0": 3 on the left, 0 on the right; "2": 2 on both sides.
function readHoles() {
	const m = holesInput.value.trim().match(/^(\d+)\s*(?:[,;\s]\s*(\d+))?$/);
	if (!m) throw new Error("Pin holes: give the number on the left and on the right, e.g. 3,0 (or one number for both sides).");
	return { holes_left: Number(m[1]), holes_right: Number(m[2] ?? m[1]) };
}

function readParams() {
	const params = readHoles();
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
	const distance = maxDim * 1.1;
	controls.target.copy(center);
	camera.position.set(center.x + distance * 0.3, center.y + distance, center.z + distance);
	camera.near = maxDim / 100;
	camera.far = maxDim * 100;
	camera.updateProjectionMatrix();
	controls.update();
}

const gltfLoader = new GLTFLoader();

canvas.title = "Drag to rotate, scroll to zoom, double-click to fit the model in view.";
canvas.addEventListener("dblclick", () => currentModel && fitCameraToObject(currentModel));

// The beam in blue, the adapter and washer (the parts on the axle) in grey, the bearing steel.
function partColour(object) {
	for (let o = object; o; o = o.parent) {
		if (/^bearing/i.test(o.name || "")) return 0xe2e5e8;
		if (/adapter|washer/i.test(o.name || "")) return 0x7d838b;
		if (/beam/i.test(o.name || "")) return 0x5a8cd2;
	}
	return 0x5a8cd2;
}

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
		const assembled = assembledBox.checked;
		const url = assembled ? `${API}/assembled.glb?${query}&cut=${cutBox.checked}` : `${API}/preview.glb?${query}`;
		const response = await fetchWithProgress(url, setStatus);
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
				const colour = partColour(child);
				const steel = colour === 0xe2e5e8;
				child.material = new THREE.MeshStandardMaterial({ color: colour, metalness: steel ? 0.5 : 0.1, roughness: steel ? 0.3 : 0.5 });
			}
		});
		// Z up in the model, Y up in three.js.
		currentModel.rotation.x = -Math.PI / 2;
		scene.add(currentModel);
		if (!cameraFitted) {
			fitCameraToObject(currentModel);
			cameraFitted = true;
		}
		placeholderEl.style.display = "none";
		downloadBtn.disabled = false;
		downloadStepBtn.disabled = false;
		setStatus(assembled ? "Ready. Assembled, with the bearing (the downloads hold the parts laid out for printing)."
			: "Ready. The parts are laid out as printed: beam lip face down, adapter on its shoulder, washer flat.");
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
}
function updateCut() {
	cutBox.closest("label").hidden = !assembledBox.checked;
}
assembledBox.addEventListener("change", () => {
	updateCut();
	onGenerate();
});
cutBox.addEventListener("change", onGenerate);
updateCut();
holesInput.addEventListener("keydown", (e) => {
	if (e.key === "Enter") onGenerate();
});

// Start from the server's defaults (the model's); settings in the address override them.
loadDefaults(API)
	.then((defaults) => {
		const fromUrl = new URLSearchParams(location.search);
		const side = (key) => (/^\d+$/.test(fromUrl.get(key) ?? "") ? fromUrl.get(key) : String(defaults[key]));
		holesInput.value = `${side("holes_left")},${side("holes_right")}`;
		for (const id of FIELDS) {
			if (fromUrl.has(id) && Number.isFinite(parseNumber(fromUrl.get(id), true))) document.getElementById(id).value = fromUrl.get(id);
		}
		onGenerate();
	})
	.catch((exc) => setStatus(exc.message, true));
