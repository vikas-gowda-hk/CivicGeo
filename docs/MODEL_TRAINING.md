# Training the AI models

> **Status (18 Dec 2026):** the NLP model has been trained on a small, hand-written seed corpus (results below). The **image model has not been trained yet.** The build environment had no GPU, and it could not reach Kaggle, Roboflow, Hugging Face or the PyTorch weight servers. The whole pipeline (dataset preparation, training, calibration, evaluation and ONNX export) was smoke-tested end to end on synthetic noise images. That run only proves the code works; its numbers mean nothing. Follow the steps below to produce the real model.

## A. Image classifier

### 1. Collect data (your laptop)
1. Create `ai_ml/datasets/raw/<source_name>/<original_class>/` folders.
2. Recommended sources (check each licence on its own page before use):
   - **RDD2022** (road damage, includes **India**), github.com/sekilab/RoadDamageDetector. Pothole class `D40`; cracks `D00/D10/D20` → `damaged_road`. Convert boxes to crops:
     `python ai_ml/preprocessing/detection_to_classification.py voc --images <imgs> --ann <xmls> --source rdd2022_crops`
   - **TACO** (litter, COCO format), github.com/pedropro/TACO → `garbage`.
   - Roboflow Universe / Kaggle sets for water leakage, sewage overflow, streetlights, electric poles, traffic lights, fallen trees and flooding. Licences vary, so record each one.
   - **Your own photos from Mysuru / Bengaluru.** These matter most for accuracy on Indian streets. Aim for 150+ per class.
   - `unknown` class: selfies, food, pets, indoor scenes and documents from a permissively licensed set.
3. Fill `ai_ml/datasets/class_mapping.yaml` (url, licence, verified, and class map for every source).

### 2. Clean and split (leakage-safe)
```powershell
.\.venv\Scripts\python.exe ai_ml\preprocessing\prepare_dataset.py --phash-threshold 6
# for video-frame datasets add e.g.:  --group-regex "^(\w+?)_frame"
```
Outputs `ai_ml/datasets/processed/{train,val,test}` (70/15/15). Near-duplicates are clustered by perceptual hash and kept within a single split. `ai_ml/reports/dataset_inventory.json` records the **actual** counts and `train_test_near_duplicate_leaks`, which must be 0.

### 3. Train on Google Colab (GPU)
1. Zip the project (without `node_modules`) and `ai_ml/datasets/raw` and upload both to `MyDrive/CivicGeo/`.
2. Open `ai_ml/notebooks/CivicGeo_Dataset_and_Training_Colab.ipynb` in Colab and pick a T4 GPU runtime. Run all cells.
3. The notebook trains MobileNetV3-Large, EfficientNet-B0, ResNet50 and ConvNeXt-Tiny with transfer learning. Training has two stages: head warm-up, then full fine-tune with AdamW, one-cycle LR, label smoothing, class-weighted loss, augmentation on the train split only, and early stopping on validation macro-F1. Each model is then calibrated with temperature scaling on validation.
4. **Selection** uses validation macro-F1. The **test** split is evaluated once per model. These test numbers are the ones you report.

### 4. Install the trained model locally
Copy from `MyDrive/CivicGeo/out/model_store/` into `backend/model_store/`:
`image_classifier.onnx` and `image_classifier.json`. Restart the backend. `GET /api/meta/health` should then show `image_model.loaded: true`.

### 5. Verify independently and tune thresholds
```powershell
.\.venv\Scripts\python.exe ai_ml\evaluation\evaluate_onnx.py --data ai_ml\datasets\processed\test
.\.venv\Scripts\python.exe ai_ml\evaluation\tune_thresholds.py --data ai_ml\datasets\processed\val
```
Put the suggested values into `.env` (`CIVICGEO_IMAGE_ACCEPT_THRESHOLD`, `CIVICGEO_IMAGE_REJECT_THRESHOLD`).

### Accuracy target (97 %)
97 % is a **target**, not a promise. Report whatever `summary.json` shows. If it falls short, check the per-class recall and confusion matrix. Usually the weak classes need more (and more varied) local photos, fewer confusing examples (e.g. `pothole` vs `damaged_road`), or merged classes. Retrain after fixing the data. **Never** move test images into training or edit test labels.

### Optional: YOLO detection (mAP50 / mAP50-95)
If you have box annotations in YOLO format, the last notebook section trains `ultralytics` YOLOv8n and prints `mAP50` and `mAP50-95`. Detection can localise multiple issues in one photo. Integrating detector output into the API is listed as future work.

## B. NLP classifier

```powershell
.\.venv\Scripts\python.exe ai_ml\training\train_nlp.py
```
- Model: TF-IDF (word 1–2-grams + char 2–5-grams, which covers Kannada script) with sigmoid-calibrated logistic regression, class-balanced.
- Cause-vs-consequence: the text is split on connectives such as *causing / leading to / because of / due to / -ಇಂದ*, and the cause clause gets weight 0.65. So "Pothole causing huge traffic" → **pothole**, not traffic signal.

**Actual results (run 2026-12-18, `ai_ml/reports/nlp_evaluation.json`)**

| Metric | Value |
|---|---|
| Training rows / held-out test rows | 119 / 27 (no overlap; checked by the script) |
| Test accuracy | **92.6 %** (25 / 27) |
| Test macro-F1 | **0.931** |
| 3-fold CV macro-F1 on train | 0.489 (folds are tiny: 6–15 rows per class) |
| Errors | "dustbins overflowing near hospital" → sewage_overflow; "manhole spilling waste water" → garbage |

⚠️ Both corpora were **hand-written for bootstrapping** (English + some Kannada). They are not real citizen complaints, and 27 test rows is far too few to claim real-world accuracy. Before the viva, collect at least 50 real complaints per class (for example from a college survey), add them to `seed_train.csv` / a new test file, and re-run.
