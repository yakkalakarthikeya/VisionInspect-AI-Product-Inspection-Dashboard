# Validation record

## Dashboard and service

The React dashboard built successfully with Node.js 24.18.0, React 19.3.1 and Vite 8.4.6. The npm audit reported zero vulnerabilities at installation time.

The Python 3.11 environment passed `pip check` and **33 automated tests**. The suite covers image validation, JSON parsing, category routing, evidence review, grading, SQLite, PDF generation, offline checkpoint resolution and API recognition, inspection, busy and failure paths. API tests use deterministic inspector doubles.

The production dashboard was opened in Edge. Live inspection, image upload and history navigation were visually verified, and the service health endpoint responded. The Vite development server and API proxy also passed a smoke test. The camera permission and physical camera capture were not exercised.

## Model checks

The Qwen model and processor classes imported with PyTorch 2.6.0+cpu, torchvision 0.21.0+cpu and Transformers 4.51.3. The real Qwen processor and tokenizer prepared a test image. A reduced, randomly initialized Qwen architecture completed a generation step through the application interface. This checks tensor wiring only.

## Remaining validation

The RTX 4050 Laptop GPU reported 6141 MiB total VRAM and 5345 MiB free at the time of the check. System RAM was approximately 15.6 GiB, with about 2.5 GiB available. The tested PyTorch wheel was CPU-only and reported CUDA unavailable.

Full pretrained Qwen inference, CUDA placement, optional 4-bit loading and a physical camera scan remain unverified. Use the Windows setup and model smoke test in the README on a machine with sufficient free memory. Evaluate real labeled photographs using the testing guide before making accuracy claims.

## CUDA environment update

The project environment was subsequently updated to PyTorch 2.6.0+cu124,
torchvision 0.21.0+cu124 and bitsandbytes 0.45.5. CUDA detected the RTX 4050
Laptop GPU and a small NF4 CUDA layer completed a forward pass. All 36
automated tests and `pip check` passed. Full pretrained Qwen inference
remains unverified until the checkpoint finishes downloading.

The dashboard enables 4-bit loading by default when the Windows CUDA wheel
and bitsandbytes are installed. Restart the backend after updating packages.
