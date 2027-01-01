# Product Inspector

A React dashboard and local FastAPI service for visual product inspection. The default recognizer uses quantized CLIP on CPU to rank products from a configurable catalog. Product-specific YOLO detectors check known defects and PatchCore produces anomaly maps using normal reference images.

## What works immediately

Upload a product photo or choose **Inspect frame** to generate a report. Live scanning only suggests product types. Full inspections read label text locally, check for possible damage and save the results. Open **Confirm product, scan a label or edit details** to correct the product selection or add a sharper label photo. The app saves the revised inspection as a separate record. Previous reports can be rechecked the same way.

### Product and manufacturing details

The report distinguishes brand, manufacturer, model, manufacturing country, manufacture date, batch or lot and specifications. RapidOCR looks for printed markings such as “Made in India”, “Model”, “MFG Date” and “Output”. A brand name, company address or assembly location alone cannot establish the manufacturing country. Each populated field shows its source. Check the readings before relying on them, especially small or rotated text. Supported English label formats and recognizable wordmarks are defined in `inspection/product_label.py`. The overview describes the product type, not verified specifications for a particular model.

Use a close-up of the label on the same unit. The original photo is always used for damage checks. Only extracted fields and their sources are saved from the close-up. Manual edits take precedence. Avoid uploading unrelated private information. All inspection records and product photos are stored locally.

### Damage screening

The default CLIP backend compares intact and damaged descriptions on two passes over the same photograph. It checks display damage, damaged cables, damaged adapters, torn material or general surface damage based on the selected type. For screens, it also looks for converging lines and can mark a possible impact area. These are preliminary indicators. Graphics, patterns and glare can produce false alarms. Small defects, hidden areas and unfamiliar products may be missed. The similarity thresholds are heuristic and have no calibrated accuracy guarantee.

Preliminary checks never assign a grade. Use a trained profile for specific defects, severity and a visual grade. Confirm the suggested product to run the matching profile. If a profile fails, check the inspection notes. A flagged reference comparison appears as a finding for review. A negative screening result cannot establish that an item is safe or functional.

## Start on Windows

From the project directory, stop the old Python server with Ctrl+C. The vision environment prepared for this workspace is `.venv-vision`. Install the updated dependencies and download the CLIP encoders if needed.

```powershell
.\.venv-vision\Scripts\python.exe -m pip install -r requirements-vision.txt
.\.venv-vision\Scripts\python.exe -m scripts.download_clip
```

```powershell
.\.venv-vision\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

In a second PowerShell window run

```powershell
npm.cmd --prefix frontend run dev
```

Open http://127.0.0.1:5173 . For a single-server setup, run `npm.cmd --prefix frontend run build` and open http://127.0.0.1:8000 .

### Share on the same Wi-Fi

For live camera preview on a phone, use the HTTPS option. The dashboard stays on the Wi-Fi address and does not use a public tunnel.

```powershell
.\.venv-vision\Scripts\python.exe -m scripts.share_wifi --https
```

Transfer only the printed `Product-Inspector-Root.cer` file to your phone using a trusted transfer method, such as USB or an account you control. Never transfer `server-key.pem`. Install the certificate as a CA certificate. On iPhone, install the downloaded profile under Settings > General > VPN & Device Management, then enable full trust under Settings > General > About > Certificate Trust Settings. On Android, search Settings for **Install a certificate** and choose **CA certificate**. Managed phones may restrict installation. Open the printed HTTPS address in your browser, allow camera access, and use **Live inspection → Start camera → Capture angle**. Select **Inspect all angles** for one report. A new Wi-Fi address or an expired certificate requires trusting the replacement printed by the launcher.

For ordinary photo capture and upload without certificate setup, use HTTP as described below.

Build the React dashboard and run the Wi-Fi server in the project terminal.

```powershell
.\.venv-vision\Scripts\python.exe -m scripts.share_wifi
```

Open the printed address from a device on the same Wi-Fi. Use **Take photo** or choose an image from your device. Each browser session has its own inspections, and the local dashboard keeps its own history. Keep the laptop awake while using the Wi-Fi address. If the network separates connected devices, use a network that allows devices to connect to each other.

If the address works on the laptop but another device cannot connect, check Windows Firewall. An administrator can add a rule for this app and the current Wi-Fi subnet. Run the following in an **Administrator PowerShell** terminal opened in the project folder.

```powershell
$wifi = Get-NetIPAddress -InterfaceAlias 'Wi-Fi' -AddressFamily IPv4 -AddressState Preferred | Select-Object -First 1
$profile = (Get-NetConnectionProfile -InterfaceAlias 'Wi-Fi').NetworkCategory
if ($profile -eq 'DomainAuthenticated') { $profile = 'Domain' }
$pythonPath = & .\.venv-vision\Scripts\python.exe -c "import sys; print(sys._base_executable)"
New-NetFirewallRule -Name 'ProductInspectorWiFi8000' -DisplayName 'Product Inspector Wi-Fi' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8000 -LocalAddress $wifi.IPAddress -RemoteAddress LocalSubnet4 -InterfaceAlias 'Wi-Fi' -Profile $profile -Program $pythonPath
```

The CLIP downloader verifies the encoder checksums and reuses completed download ranges. The server warms the model in the background and caches product text embeddings. The first startup may take longer. CLIP scores rank the fixed catalog and are not calibrated probabilities. Edit `models/product_catalog.py` to extend the catalog.

Florence-2 remains available as an optional backend

```powershell
.\.venv-vision\Scripts\python.exe -m scripts.download_florence
```

Set `$env:VISION_BACKEND = "florence"` to use Florence-2 after downloading it. Florence and the defect models support `$env:VISION_DEVICE = "cuda"` if compatible CUDA is available. CLIP uses the CPU execution provider. Camera access requires localhost or HTTPS.

## Fresh Python setup

Use Python 3.11. Create a new environment if the provided one is unavailable.

```powershell
py -3.11 -m venv .venv-vision
.\.venv-vision\Scripts\python.exe -m pip install --upgrade pip
.\.venv-vision\Scripts\python.exe -m pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124
.\.venv-vision\Scripts\python.exe -m pip install -r requirements-vision.txt
npm.cmd --prefix frontend install
```

The existing `.venv-vision` in this workspace reuses packages from `.venv311` through a .pth file. Keep both environments in place. A fresh standalone environment does not need that file. For CPU-only systems, install the appropriate PyTorch build before installing the requirements.

## Configure defect inspection

Choose a product category or model with reasonably consistent views. Obtain a YOLO checkpoint trained on the defects you care about and collect normal reference images for PatchCore. General-purpose YOLO weights do not include crack or scratch classes by default.

Create `data/weights` and copy trusted local model files there. Copy `data/inspection_profiles.example.json` to `data/inspection_profiles.json`, then edit the profile. Paths below are relative to the `data` directory.

```json
[
  {
    "id": "laptop",
    "label": "Laptop",
    "match_terms": ["laptop", "notebook"],
    "yolo_weights": "weights/laptop-defects.pt",
    "yolo_confidence": 0.5,
    "severity_by_label": {"screen_crack": "severe", "scratch": "minor"},
    "patchcore_checkpoint": "weights/laptop-patchcore.ckpt",
    "anomaly_threshold": 0.7
  }
]
```

The threshold above is an example only. Use held-out normal and defective images to choose your own threshold. Class names must match the YOLO checkpoint. Unmapped defect classes have unknown severity and cannot produce a reliable grade. The dashboard matches profiles to the recognized product name or category. You can select a profile explicitly. A mismatch stops that profile from running.

### Train PatchCore

Place normal images for one product and camera setup in a folder. Use varied, representative views. The script accepts at least five images, and more are recommended.

```powershell
.\.venv-vision\Scripts\python.exe -m scripts.train_patchcore data\reference_images\laptop\good data\weights\laptop-patchcore.ckpt
```

The first training run may download the pretrained ResNet backbone. To score separate validation sets, run the command once for normal images and again for defective images with different output files.

```powershell
.\.venv-vision\Scripts\python.exe -m scripts.calibrate_patchcore data\weights\laptop-patchcore.ckpt data\reference_images\laptop\validation-good --output normal-scores.csv
.\.venv-vision\Scripts\python.exe -m scripts.calibrate_patchcore data\weights\laptop-patchcore.ckpt data\reference_images\laptop\validation-defective --output defect-scores.csv
```

Compare the scores and choose an operating threshold using your validation results. Keep training and validation images separate.

### Train YOLO

Prepare a labeled detection dataset with defect bounding boxes and a data YAML file. Use a trusted checkpoint and review Ultralytics licensing for your intended use.

```powershell
.\.venv-vision\Scripts\yolo.exe detect train model=yolo11n.pt data=path\to\defects.yaml epochs=50 imgsz=640 device=0
```

Use `device=cpu` if CUDA is unavailable. Copy the resulting `best.pt` into `data/weights` and update the profile. Validate on separate images before relying on the predictions.

## Reading results

YOLO boxes show predictions for the configured defect classes. PatchCore red overlays show regions with higher anomaly scores. A flagged anomaly needs review and prevents a confident grade. Models can miss defects or flag harmless differences. The score and grade are not calibrated safety measurements.

Results and images are saved locally in `data`. The dashboard and PDF reports support previous inspections. The system cannot verify internal condition, function, or unseen surfaces from one image.

## Verification

```powershell
.\.venv-vision\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
.\.venv-vision\Scripts\python.exe -m scripts.smoke_defects
.\.venv-vision\Scripts\python.exe -m scripts.smoke_vision path\to\photo.jpg
```

The smoke command performs real recognition and any configured matching defect checks. Add `--profile laptop` to select a profile. Model downloads and runtime depend on your connection and hardware.

The previous Qwen setup is documented in `docs/legacy-qwen.md`. Set `VISION_BACKEND=qwen` to use the legacy pipeline.
# VisionInspect-AI-Product-Inspection-Dashboard
