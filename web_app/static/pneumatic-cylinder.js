import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { downloadWithProgress, fetchWithProgress } from "./progress.js";
import { loadDefaults } from "./defaults.js";
import { showViewerError } from "./error-banner.js";

const API = "api/pneumatic/cylinder";
// Input ids = query parameter names.
const NUMBER_FIELDS = [
	"bottom_x_ring_id", "bottom_x_ring_thickness", "top_x_ring_id", "top_x_ring_thickness",
	"cylinder_height", "radius_of_curvature", "wall_thickness", "cylinder_bottom_thickness",
	"pneumatic_tube_diameter", "air_inlet_diameter", "top_flange_height",
	"mounting_hole_diameter", "mounting_hole_wall_thickness", "piston_flange_thickness", "piston_pin_height",
];
const PART_FIELDS = ["body", "cap", "piston"];
const viewPrintInput = document.getElementById("view_print");
const viewAssembledInput = document.getElementById("view_assembled");
const assemblyControls = document.getElementById("assembly-controls");
const cutInput = document.getElementById("cut");
const positionInput = document.getElementById("position");
const positionText = document.getElementById("position-text");
const animateBtn = document.getElementById("animate-btn");
const generateBtn = document.getElementById("generate-btn");
const downloadBtn = document.getElementById("download-btn");
const downloadStepBtn = document.getElementById("download-step-btn");
const infoEl = document.getElementById("info");
const statusEl = document.getElementById("status");
const placeholderEl = document.getElementById("viewer-placeholder");
const canvas = document.getElementById("viewer-canvas");
const viewerContainer = document.querySelector(".viewer");

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x1a1d21);

const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 10000);
camera.position.set(300, 300, 300);

const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(window.devicePixelRatio);
renderer.localClippingEnabled = true;

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

scene.add(new THREE.AmbientLight(0xffffff, 0.6));
const keyLight = new THREE.DirectionalLight(0xffffff, 0.8);
keyLight.position.set(1, 2, 1.5);
scene.add(keyLight);
const fillLight = new THREE.DirectionalLight(0xffffff, 0.3);
fillLight.position.set(-1.5, -1, -1);
scene.add(fillLight);

// Cut in half: the half towards the viewer's default position (CAD -y = three.js +z) is clipped
// away. The back faces seen through the cut are drawn in a flat, darker colour, so the cut
// faces look solid.
const cutPlane = new THREE.Plane(new THREE.Vector3(0, 0, -1), 0);
const clipping = [];
function applyCut() {
	const planes = assembled() && cutInput.checked ? [cutPlane] : [];
	for (const material of clipping) material.clippingPlanes = planes;
}

let currentModel = null;
let cameraFittedTo = null;
// Assembled view: the piston's nodes and how they move (see setupAssembly).
const ANIMATION_PERIOD = 4000;
let moving = []; // [{ node, start matrix }]
let motion = null;
let animating = false;
let animationStart = 0;

function resizeRenderer() {
	const width = viewerContainer.clientWidth;
	const height = viewerContainer.clientHeight;
	renderer.setSize(width, height, false);
	camera.aspect = width / (height || 1);
	camera.updateProjectionMatrix();
}
window.addEventListener("resize", resizeRenderer);
resizeRenderer();

function animate(time) {
	requestAnimationFrame(animate);
	if (animating) setPosition(animationPosition((time - animationStart) % ANIMATION_PERIOD));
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

// Plain dot-decimal numbers only, independent of the browser locale.
function parseNumber(text) {
	const trimmed = text.trim();
	return /^\d*\.?\d+$|^\d+\.$/.test(trimmed) ? parseFloat(trimmed) : NaN;
}

function readParams() {
	const params = {};
	for (const id of NUMBER_FIELDS) {
		const value = parseNumber(document.getElementById(id).value);
		if (!Number.isFinite(value)) {
			const label = document.querySelector(`label[for="${id}"]`).textContent;
			throw new Error(`${label} must be a number (use a dot as decimal separator).`);
		}
		params[id] = value;
	}
	for (const id of PART_FIELDS) params[id] = document.getElementById(id).checked;
	if (!PART_FIELDS.some((id) => params[id])) throw new Error("Select at least one part to print: body, cap or piston.");
	return params;
}

function buildQuery(params) {
	return new URLSearchParams(Object.fromEntries(Object.entries(params).map(([k, v]) => [k, String(v)])));
}

// view: "print" (from above at an angle) or "assembled" (from the front, on the cut).
function fitCameraToObject(object, view = "print") {
	const box = new THREE.Box3().setFromObject(object);
	const size = box.getSize(new THREE.Vector3());
	const center = box.getCenter(new THREE.Vector3());
	const maxDim = Math.max(size.x, size.y, size.z) || 1;
	const distance = maxDim * 1.7;
	controls.target.copy(center);
	if (view === "assembled") camera.position.set(center.x + distance * 0.35, center.y + distance * 0.3, center.z + distance);
	else camera.position.set(center.x + distance * 0.5, center.y + distance * 0.9, center.z + distance * 0.8);
	camera.near = maxDim / 100;
	camera.far = maxDim * 100;
	camera.updateProjectionMatrix();
	controls.update();
}

const gltfLoader = new GLTFLoader();

canvas.title = "Drag to rotate, scroll to zoom, double-click to fit the model in view.";
canvas.addEventListener("dblclick", () => currentModel && fitCameraToObject(currentModel, assembled() ? "assembled" : "print"));

function assembled() {
	return viewAssembledInput.checked;
}

// The glTF's root node turns the CAD frame (Z up, mm -> m) into three.js's Y-up frame; the piston
// nodes are its children, so the motion is applied in the root's (CAD) frame, in metres.
function setupAssembly(model, info) {
	motion = info;
	moving = info.parts.map((name) => {
		const node = model.getObjectByName(name);
		node.updateMatrix();
		node.matrixAutoUpdate = false;
		return { node, start: node.matrix.clone() };
	});
	setPosition(Number(positionInput.value));
}

// value: 0 (piston at its lowest) to 100 (highest).
function setPosition(value) {
	positionInput.value = String(value);
	if (!motion) return;
	const f = value / 100;
	const transform = new THREE.Matrix4();
	let travelled;
	if (motion.kind === "translate") {
		const d = motion.travel * f;
		travelled = `${d.toFixed(1)} of ${motion.travel.toFixed(1)} mm`;
		transform.makeTranslation(...motion.direction.map((c) => (c * d) / 1000));
	} else {
		const angle = motion.angle * f;
		travelled = `${angle.toFixed(1)} of ${motion.angle.toFixed(1)}°`;
		const pivot = new THREE.Vector3(...motion.pivot).multiplyScalar(0.001);
		transform
			.makeTranslation(pivot.x, pivot.y, pivot.z)
			.multiply(new THREE.Matrix4().makeRotationAxis(new THREE.Vector3(...motion.axis).normalize(), THREE.MathUtils.degToRad(angle)))
			.multiply(new THREE.Matrix4().makeTranslation(-pivot.x, -pivot.y, -pivot.z));
	}
	positionText.textContent = travelled;
	for (const m of moving) {
		m.node.matrix.multiplyMatrices(transform, m.start);
		m.node.matrixWorldNeedsUpdate = true;
	}
}

// One cycle: out (45%), hold, in (45%), hold; eased.
function animationPosition(t) {
	const phase = t / ANIMATION_PERIOD;
	const ease = (x) => x * x * (3 - 2 * x);
	if (phase < 0.45) return 100 * ease(phase / 0.45);
	if (phase < 0.5) return 100;
	if (phase < 0.95) return 100 * (1 - ease((phase - 0.5) / 0.45));
	return 0;
}

function setAnimating(on) {
	animating = on;
	animateBtn.textContent = on ? "Stop" : "Animate";
	if (on) animationStart = performance.now() - (Number(positionInput.value) >= 100 ? 0.5 : 0) * ANIMATION_PERIOD;
}

function prepareMaterials(model) {
	clipping.length = 0;
	const backs = [];
	model.traverse((child) => {
		if (!child.isMesh) return;
		const color = child.material && child.material.color ? child.material.color.clone() : new THREE.Color(0xdddddd);
		child.material = new THREE.MeshStandardMaterial({ color, metalness: 0.0, roughness: 0.6, side: THREE.FrontSide });
		const back = new THREE.MeshBasicMaterial({ color: color.clone().multiplyScalar(0.55), side: THREE.BackSide });
		clipping.push(child.material, back);
		backs.push([child, back]);
	});
	for (const [mesh, material] of backs) {
		const inside = new THREE.Mesh(mesh.geometry, material);
		mesh.add(inside);
	}
	applyCut();
}

async function onGenerate() {
	let params;
	try {
		params = readParams();
	} catch (exc) {
		setStatus(exc.message, true);
		return;
	}
	generateBtn.disabled = true;
	downloadBtn.disabled = true;
	downloadStepBtn.disabled = true;
	const query = buildQuery(params);
	try {
		// The summary is cheap and validates the parameters before the build.
		const infoResponse = await fetch(`${API}/info?${query}`);
		if (!infoResponse.ok) {
			infoEl.textContent = "";
			setStatus(await friendlyErrorMessage(infoResponse), true);
			return;
		}
		infoEl.textContent = (await infoResponse.json()).summary;

		const asm = assembled();
		const response = await fetchWithProgress(`${API}/${asm ? "assembly.glb" : "preview.glb"}?${query}`, setStatus);
		if (!response.ok) {
			setStatus(await friendlyErrorMessage(response), true);
			return;
		}
		const buffer = await response.arrayBuffer();
		const gltf = await new Promise((resolve, reject) => gltfLoader.parse(buffer, "", resolve, reject));
		let info = null;
		if (asm) {
			const motionResp = await fetch(`${API}/assembly?${query}`);
			if (!motionResp.ok) {
				setStatus(await friendlyErrorMessage(motionResp), true);
				return;
			}
			info = await motionResp.json();
		}
		if (currentModel) scene.remove(currentModel);
		moving = [];
		motion = null;
		currentModel = gltf.scene;
		prepareMaterials(currentModel);
		scene.add(currentModel);
		const cameraKind = asm ? "assembled" : "print";
		if (cameraFittedTo !== cameraKind) {
			fitCameraToObject(currentModel, cameraKind);
			cameraFittedTo = cameraKind;
		}
		if (info) setupAssembly(currentModel, info);
		placeholderEl.style.display = "none";
		downloadBtn.disabled = false;
		downloadStepBtn.disabled = false;
		setStatus(asm ? "Assembled. Drag to rotate; move the slider to stroke the piston." : "Generated, in print orientation. Drag to rotate.");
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
function updateView() {
	assemblyControls.hidden = !assembled();
	if (!assembled()) setAnimating(false);
	onGenerate();
}
viewPrintInput.addEventListener("change", updateView);
viewAssembledInput.addEventListener("change", updateView);
// The assembled view shows all parts; the ticks only change the print layout and the downloads.
PART_FIELDS.forEach((id) => document.getElementById(id).addEventListener("change", () => (assembled() ? null : onGenerate())));
cutInput.addEventListener("change", applyCut);
positionInput.addEventListener("input", () => {
	setAnimating(false);
	setPosition(Number(positionInput.value));
});
animateBtn.addEventListener("click", () => setAnimating(!animating));
NUMBER_FIELDS.forEach((id) => {
	const el = document.getElementById(id);
	el.addEventListener("input", () => {
		downloadBtn.disabled = true;
		downloadStepBtn.disabled = true;
	});
	el.addEventListener("keydown", (e) => {
		if (e.key === "Enter") onGenerate();
	});
});

// Start from the server's defaults (the model's), then show the default cylinder.
loadDefaults(API)
	.then(() => {
		assemblyControls.hidden = !assembled();
		onGenerate();
	})
	.catch((exc) => setStatus(exc.message, true));
