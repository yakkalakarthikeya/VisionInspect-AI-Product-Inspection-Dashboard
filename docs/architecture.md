# Architecture

The React dashboard owns camera access, frame capture, upload, navigation and report download. The local FastAPI service exposes inspection, recognition, history and report endpoints. A single background worker shares a lazily loaded Qwen inspector. Model weights are never loaded by importing modules or running unit tests.

## Data flow

1. `decode_image` checks byte size, format and dimensions, verifies the image and returns an orientation-correct RGB image.
2. `assess_quality` checks minimum size, Laplacian variance and extreme exposure. The thresholds are inexpensive screening heuristics.
3. `recognize_product` requests a validated recognition object. The category checklist is selected using configurable aliases, with a general fallback.
4. `analyze_defects` requests visible findings with text locations, severity, evidence and optional normalized boxes.
5. The inspector reviews findings against the full image. Supported boxed findings receive a second review using the crop and full image. Python checks response indices, evidence specificity and prohibited functional claims.
6. `assess_condition` grades the reviewed findings or returns Insufficient Evidence. The pipeline records elapsed time and model settings.
7. The database stores structured JSON and indexed finding rows, alongside a UUID-named PNG. The PDF generator reads the same result object.

## Camera and API

The browser requests camera permission after Start camera. Automatic scanning captures a frame for product recognition, then waits at least 15 seconds after the scan completes before submitting another. The optional speech setting uses the browser's speech synthesis. Inspect frame runs the full pipeline and saves the result. Recognition-only frames are not written to inspection history.

The API accepts raw JPEG, PNG or WEBP image bodies at `POST /api/jobs`, with `mode=recognize` or `mode=inspect`. A job ID is returned immediately. Poll `GET /api/jobs/{id}` for progress and the result. One job runs at a time. Completed job status is held in memory temporarily. The React development server proxies API calls to the local Python service.

## Failure behavior

Invalid recognition or analysis JSON yields an incomplete result. A failed review leaves findings uncertain. Initialization and inference failures are shown in the interface and are not replaced with synthetic results. Image storage failures are surfaced and an unsuccessful database write removes its new image.
