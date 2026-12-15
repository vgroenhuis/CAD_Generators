import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { downloadWithProgress, fetchWithProgress } from "./progress.js";
import { loadDefaults } from "./defaults.js";
import { showViewerError } from "./error-banner.js";

const API = "api/bit-holder";
const FIELDS = ["handle_columns", "column_gap", "bits", "pair_bits", "pair_font_size", "pair_gap", "long_extra", "lid_clearance", "magnet_diameter", "magnet_depth", "hole_size", "hole_depth", "hole_relief", "bit_length", "large_handles", "large_diameter", "small_handles", "small_diameter",
	"handle_clearance", "handle_depth", "bought", "bought_socket", "bought_handle", "bought_depth", "lid_thickness", "lid_wall",
	"hinge_pin", "pin_fit", "pin_play", "font_size", "label_depth", "label_raise", "web"];
const INTEGER_FIELDS = ["bits", "pair_bits", "large_handles", "small_handles", "bought", "handle_columns"];
const SIGNED_FIELDS = ["pin_fit", "pin_play"];  // may be negative
const labelsInput = document.getElementById("labels");
const TEXT_FIELDS = ["long_sizes", "torx_sizes", "hex_sizes", "lid_url", "lid_heading", "lid_title", "lid_caption", "lid_note"];  // free text, may be empty
const iconsInput = document.getElementById("icons");
const assembledInput = document.getElementById("assembled_view");
const openInput = document.getElementById("lid_open");
const openValue = document.getElementById("lid_open_value");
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
	const params = { labels: labelsInput.value, icons: iconsInput.checked };
	for (const id of TEXT_FIELDS) params[id] = document.getElementById(id).value;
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

// Assembled view: the lid opens about the hinge's axis (along CAD x, at CAD y and z from the
// summary, mm). The lid node lies in the CAD frame (z up) below the glTF's root node, in metres.
let hinge = { hinge_y: 0, hinge_z: 0, open_angle: 110 };

function updateOpen() {
	openInput.max = String(Math.floor(hinge.open_angle));
	if (Number(openInput.value) > hinge.open_angle) openInput.value = openInput.max;
	const angle = Number(openInput.value);
	openValue.textContent = String(angle);
	document.getElementById("open-row").hidden = !assembledInput.checked;
	// The lid and what is inlaid in its top (the QR code with the note, the title) turn together.
	const parts = ["lid", "lid_marks", "lid_title", "lid_heading"].map((name) => currentModel?.getObjectByName(name)).filter(Boolean);
	if (!parts.length || !assembledInput.checked) return;
	const y = hinge.hinge_y / 1000, z = hinge.hinge_z / 1000;
	const m = new THREE.Matrix4().makeTranslation(0, y, z)
		.multiply(new THREE.Matrix4().makeRotationX((-angle * Math.PI) / 180))
		.multiply(new THREE.Matrix4().makeTranslation(0, -y, -z));
	for (const part of parts) m.decompose(part.position, part.quaternion, part.scale);
}
openInput.addEventListener("input", updateOpen);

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
		const infoData = await info.json();
		summaryEl.textContent = infoData.summary;
		hinge = infoData;
		const assembled = assembledInput.checked;
		const response = await fetchWithProgress(`${API}/${assembled ? "assembled" : "preview"}.glb?${query}`, setStatus);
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
				const color = child.material && child.material.color ? child.material.color : new THREE.Color(0x5a8cd2);
				child.material = new THREE.MeshStandardMaterial({ color, metalness: 0.1, roughness: 0.5 });
			}
		});
		scene.add(currentModel);
		updateOpen();
		if (!cameraFitted) {
			fitCameraToObject(currentModel);
			cameraFitted = true;
		}
		placeholderEl.style.display = "none";
		downloadBtn.disabled = false;
		downloadStepBtn.disabled = false;
		setStatus(assembled ? "Ready, shown assembled (saved in print orientation). Drag to rotate." : "Ready, in print orientation: the base as it stands, the lid upside down.");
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
for (const id of TEXT_FIELDS) {
	document.getElementById(id).addEventListener("keydown", (e) => {
		if (e.key === "Enter") onGenerate();
	});
}
labelsInput.addEventListener("keydown", (e) => {
	if (e.key === "Enter") onGenerate();
});
iconsInput.addEventListener("change", onGenerate);
assembledInput.addEventListener("change", () => {
	updateOpen();
	onGenerate();
});

let startDefaults = null;

// Every setting back to the model's default, then the holder made with them.
document.getElementById("reset-btn").addEventListener("click", () => {
	if (!startDefaults) return;
	for (const id of FIELDS) document.getElementById(id).value = String(startDefaults[id]);
	labelsInput.value = startDefaults.labels;
	iconsInput.checked = startDefaults.icons;
	for (const id of TEXT_FIELDS) document.getElementById(id).value = startDefaults[id] ?? "";
	history.replaceState(null, "", location.pathname);
	onGenerate();
});

// Start from the server's defaults (the model's); settings in the address override them.
loadDefaults(API)
	.then((defaults) => {
		startDefaults = defaults;
		const fromUrl = new URLSearchParams(location.search);
		for (const id of FIELDS) document.getElementById(id).value = String(defaults[id]);
		labelsInput.value = fromUrl.has("labels") ? fromUrl.get("labels") : defaults.labels;
		iconsInput.checked = fromUrl.has("icons") ? fromUrl.get("icons") === "true" : defaults.icons;
		for (const id of TEXT_FIELDS) document.getElementById(id).value = fromUrl.has(id) ? fromUrl.get(id) : (defaults[id] ?? "");
		updateOpen();
		for (const id of FIELDS) {
			if (fromUrl.has(id) && Number.isFinite(parseNumber(fromUrl.get(id), true))) document.getElementById(id).value = fromUrl.get(id);
		}
		onGenerate();
	})
	.catch((exc) => setStatus(exc.message, true));
