# Product Inspector

A local, general-purpose visual product inspection application. The React dashboard uses a browser camera for automatic product identification and optional spoken results. A Python FastAPI service runs Qwen2.5-VL, validates visible findings, grades the visible condition, stores inspection history in SQLite and generates PDF reports.

## Windows setup

Install 64-bit Python 3.11 and Node.js 22.12 or later. Open PowerShell in the project directory. The existing project-local `.venv311` can be used if it is present and working.

For a fresh environment, run

~~~powershell
py -3.11 -m venv .venv311
.\.venv311\Scripts\python.exe -m pip install --upgrade pip
.\.venv311\Scripts\python.exe -m pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cpu
.\.venv311\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
~~~

For NVIDIA acceleration, install the CUDA wheel in place of the CPU wheel. On an existing environment this command replaces the CPU build.

~~~powershell
.\.venv311\Scripts\python.exe -m pip install torch==2.6.0+cu124 torchvision==0.21.0+cu124 --index-url https://download.pytorch.org/whl/cu124
.\.venv311\Scripts\python.exe scripts/check_environment.py
~~~

## Start the dashboard

Open two PowerShell terminals in the project directory.

Terminal 1 starts the Python model service.

~~~powershell
.\.venv311\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
~~~

Terminal 2 starts the React dashboard.

~~~powershell
npm.cmd --prefix frontend run dev
~~~

Open http://127.0.0.1:5173 in your browser. For a single-server setup, run `npm.cmd --prefix frontend run build` first, then start the Python service and open http://127.0.0.1:8000. Restart the service after building if it was already running.

## Use the camera

1. Select **Live inspection** and press **Start camera**. Allow browser camera access. Camera access requires localhost or HTTPS.
2. Automatic scanning sends a captured frame to the local service for identification. It waits at least 15 seconds after a scan completes before scanning again. The product name, category, visible components and uncertainty appear in the identification panel.
3. Turn on **Spoken results** to hear new product names using browser speech synthesis. Turn off automatic scanning whenever desired.
4. Press **Inspect frame** for a full defect review, visual grade and saved report. Open **Inspection history** to revisit reports and download PDFs.

**Image upload** remains available for saved photographs. Recognition-only frames are not saved to inspection history. Full inspections store a local image and structured result under `data/`. Camera frames are sent to the local Python service for processing. Stop the camera or leave the live page to release it.

## Model and hardware

The default checkpoint is `Qwen/Qwen2.5-VL-3B-Instruct`. The first model operation downloads the checkpoint from Hugging Face. Allow several GB of disk space. Model loading is lazy and jobs run one at a time. CPU inference can be very slow and requires substantial system RAM.

The development machine has an RTX 4050 Laptop GPU with 6141 MiB total VRAM. The tested environment uses CPU-only PyTorch. CUDA inference and full pretrained inference still need local verification. The 3B model may exceed available VRAM without offload or quantization.

Set options in PowerShell before starting the service.

~~~powershell
$env:INSPECT_DEVICE = "auto"              # auto, cuda or cpu
$env:INSPECT_GPU_GIB = "5"                # weight placement budget
$env:INSPECT_MAX_PIXELS = "602112"
$env:INSPECT_CHECKPOINT = "Qwen/Qwen2.5-VL-3B-Instruct"
# $env:INSPECT_CHECKPOINT = "C:\models\Qwen2.5-VL-3B-Instruct"
# $env:INSPECT_OFFLINE = "1"               # requires a complete cached or local model
~~~

Optional 4-bit loading requires a compatible bitsandbytes build and CUDA GPU.
When the Windows CUDA PyTorch wheel and bitsandbytes are installed, 4-bit loading
is enabled by default. Set `INSPECT_4BIT=0` to disable it explicitly.

~~~powershell
.\.venv311\Scripts\python.exe -m pip install -r requirements-quantization.txt
$env:INSPECT_DEVICE = "cuda"
$env:INSPECT_4BIT = "1"
~~~

If memory is insufficient, close other GPU applications, reduce the pixel budget or use a machine with more memory. Unset `INSPECT_4BIT` if bitsandbytes cannot initialize. Automatic placement may offload weights to system RAM. Check `nvidia-smi` and `scripts/check_environment.py` when CUDA is unavailable.

The dashboard shows cached download progress when the checkpoint index is available, along with elapsed job time. The first download is about 7.5 GB. CPU-only loading of the default checkpoint is blocked when less than 15 GiB of system RAM is available. This is a conservative estimate including headroom. `INSPECT_ALLOW_LOW_RAM=1` overrides the check at your own risk of paging or failure.

If an older backend is already stuck on loading, stop it with Ctrl+C and restart it after updating the environment. Partial Hugging Face downloads can be reused. For a 6 GB GPU, CUDA and a compatible 4-bit configuration may be necessary.

## Verification

~~~powershell
.\.venv311\Scripts\python.exe -m pip check
.\.venv311\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
~~~

Tests use deterministic inspector doubles and do not download model weights. To explicitly run a real model test on a local image, use

~~~powershell
.\.venv311\Scripts\python.exe -m scripts.smoke_model "C:\photos\product.jpg" --output inspection-result.json
~~~

The output file must be new. See the validation record and testing guide for measured checks and a labeled evaluation plan.

## Project map

| Component | Purpose |
| --- | --- |
| `frontend/` | React dashboard, browser camera, speech and Vite build |
| `app.py` | FastAPI endpoints and serialized background jobs |
| `models/` | Qwen loading, recognition, analysis and review |
| `preprocessing/`, `inspection/` | Image checks, category criteria, evidence and grading |
| `database/`, `reporting/` | SQLite history, image storage and PDF generation |
| `tests/`, `scripts/`, `docs/` | Automated checks, model diagnostics and evaluation guidance |

## Limitations

The assessment covers the visible view only. It cannot establish functionality, internal condition or safety. The same model reviews its own proposals, so errors can persist. Confidence and grading rules are qualitative heuristics. Evaluate real labeled photographs before making accuracy claims.

The service is intended for local use. Keep it bound to loopback. It has no authentication, and the local data directory may contain sensitive product photos.
