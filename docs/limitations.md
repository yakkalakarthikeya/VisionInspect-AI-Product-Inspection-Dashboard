# Limitations

- A single photograph cannot establish functionality, electrical safety, hidden damage or the condition of unseen surfaces.
- Qwen can hallucinate products and defects. Reinspection by the same model is correlated with its first answer. Crops and text checks provide supporting signals, with human review still needed.
- Qualitative confidence describes the review outcome. It has no calibrated probability interpretation.
- Bounding boxes are optional model proposals in normalized coordinates. Only supported boxes are displayed. Text locations remain approximate.
- Blur and exposure thresholds can flag legitimate smooth or dark products and can miss poor framing. Additional views may be needed.
- The category checklists and grading weights are configurable heuristics. Their accuracy has not been established.
- Local inference requires substantial RAM and disk space. GPU memory constraints can make automatic offload slow.
- Uploads and reports remain on the local machine. Protect the data directory if images are sensitive.
