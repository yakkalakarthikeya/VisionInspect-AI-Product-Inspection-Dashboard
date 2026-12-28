# Testing and evaluation

## Automated checks

Run `python -m pytest -q` from the project directory. The suite covers image validation, malformed model output, category routing, review rules, condition grading, SQLite round trips, PDF generation and API jobs. Generated images and deterministic test doubles exercise software behavior only. They do not demonstrate model accuracy. Run `npm.cmd --prefix frontend run build` to verify the dashboard build.

## Manual inspection scenarios

Collect consented photos of a scratched laptop, cracked phone, worn shoe, damaged appliance and a product with no obvious visible defects. Include blurry and very small images, an unfamiliar product and a partially obscured view. Start the camera and check automatic identification, the spoken result setting and frame capture. Inspect each photo, examine the evidence and grade, download the PDF and reopen the record in Inspection history. Check denied camera permission and an offline API. Record failures, checkpoint, settings and hardware.

## Labeled evaluation

1. Create a held-out set spanning categories, lighting, viewpoints and defect severities. Split by physical product so photos of the same item do not cross splits.
2. Have annotators independently label the product category, visible defects, locations, severity, evidence validity, visual grade and whether evidence is sufficient. Resolve disagreements and retain the original labels.
3. Run the application on each image. Save inspection IDs, timestamps, model settings, elapsed seconds and structured results from `inspections.result_json`. Keep ground truth separate from predictions.
4. Match predicted and labeled defects by agreed type and location. For boxes, predefine an intersection-over-union threshold and use one-to-one matching. For textual locations, use blinded human matching. Count only supported findings as positive predictions and separately report uncertain and unsupported proposals.
5. Compute category accuracy as correct categories divided by labeled images. Defect precision is matched predictions divided by predictions, and recall is matched ground-truth defects divided by ground-truth defects. Report undefined denominators explicitly.
6. Measure severity agreement on matched findings, grade accuracy on assessable cases and evidence validity using human review. Report the rate and correctness of Insufficient Evidence separately so abstentions remain visible.
7. Summarize inference time with median and upper percentiles, separating cold model loading from warm inference. Report results by category, quality and hardware with sample counts and uncertainty intervals where feasible.
8. Compare against a human baseline and inspect false positives and negatives. Tune thresholds on a development set only, then evaluate once on the held-out set.

No accuracy metrics are claimed without labeled evaluation.
