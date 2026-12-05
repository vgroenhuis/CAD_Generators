import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { downloadWithProgress, fetchWithProgress } from "./progress.js";
import { loadDefaults } from "./defaults.js";
import { showViewerError } from "./error-banner.js";

const API = "api/bit-holder";
const FIELDS = ["bits", "hole_size", "hole_depth", "bit_length", "large_handles", "large_diameter", "small_handles", "small_diameter",
	"handle_clearance", "handle_depth", "bought", "bought_shaft", "bought_handle", "bought_depth", "lid_thickness", "lid_wall",
	"pin_diameter", "post_diameter", "font_size", "label_depth", "web"];
const INTEGER_FIELDS = ["bits", "large_handles", "small_handles", "bought"];
const SIGNED_FIELDS = [];
const labelsInput = document.getElementById("labels");
const closedInput = document.getElementById("closed_sector");
const assembledInput = document.getElementById("assembled_view");
const turnInput = document.getElementById("lid_turn");
const turnName = document.getElementById("lid_turn_name");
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
	const params = { labels: labelsInput.value, closed_sector: closedInput.checked };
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

// Assembled view: the lid turns about the carousel's axis (CAD z, through the origin), its window
// over the size the slider names; the last position of a holder with an empty sector closes it.
let sectorInfo = { sector_angle: 36, sizes: [], closed_sector: true };

function updateTurn() {
	const n = sectorInfo.sizes.length + (sectorInfo.closed_sector ? 1 : 0);
	turnInput.max = String(Math.max(0, n - 1));
	if (Number(turnInput.value) > n - 1) turnInput.value = "0";
	const i = Number(turnInput.value);
	turnName.textContent = i < sectorInfo.sizes.length ? sectorInfo.sizes[i] : "closed";
	document.getElementById("turn-row").hidden = !assembledInput.checked;
	const lid = currentModel?.getObjectByName("lid");
	if (lid && assembledInput.checked) lid.rotation.z = (i * sectorInfo.sector_angle * Math.PI) / 180;  // the lid is in the CAD frame (z up) below the root node
}
turnInput.addEventListener("input", updateTurn);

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
		sectorInfo = infoData;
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
		updateTurn();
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
labelsInput.addEventListener("keydown", (e) => {
	if (e.key === "Enter") onGenerate();
});
closedInput.addEventListener("change", onGenerate);
assembledInput.addEventListener("change", () => {
	updateTurn();
	onGenerate();
});

// Start from the server's defaults (the model's); settings in the address override them.
loadDefaults(API)
	.then((defaults) => {
		const fromUrl = new URLSearchParams(location.search);
		for (const id of FIELDS) document.getElementById(id).value = String(defaults[id]);
		labelsInput.value = fromUrl.has("labels") ? fromUrl.get("labels") : defaults.labels;
		closedInput.checked = fromUrl.has("closed_sector") ? fromUrl.get("closed_sector") === "true" : defaults.closed_sector;
		updateTurn();
		for (const id of FIELDS) {
			if (fromUrl.has(id) && Number.isFinite(parseNumber(fromUrl.get(id), true))) document.getElementById(id).value = fromUrl.get(id);
		}
		onGenerate();
	})
	.catch((exc) => setStatus(exc.message, true));
