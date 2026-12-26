# CivicGeo AI: Project Report Content

_Adapt the wording to your college template (ATME College of Engineering, Dept. of MCA). Fill the image-model results only from `ai_ml/reports/<run>/summary.json` after training._

## Abstract
Urban local bodies get large volumes of civic complaints about potholes, garbage, water leaks, broken streetlights and fallen electric poles. Many reach the wrong office or wait in a manual triage queue. CivicGeo AI is a web platform that turns a citizen's photograph, short description and map location into a routed, prioritised and trackable complaint. A convolutional neural network, exported to ONNX, classifies the photograph into eleven civic issue categories plus an *unknown* class used for rejection. A TF-IDF/logistic-regression classifier reads the description in English or Kannada and gives more weight to the cause than to its consequences. A calibrated decision engine combines both predictions and decides whether the complaint can be routed automatically, needs clarification, needs administrator review or should be rejected. A PostGIS-based routing engine then resolves the responsible authority from city service areas, city-corporation boundaries and road-ownership layers. When that evidence is missing or unverified, it sends the complaint to a review queue instead of guessing. Department officers see only their own department's complaints and close them with resolution evidence. Citizens follow the complete status timeline and confirm the fix. The system is built with React/TypeScript, FastAPI, PostgreSQL/PostGIS and Docker, and it is verified by 23 automated end-to-end, security and unit tests on both SQLite and PostGIS. _[Add: final image-model test accuracy and macro-F1 from your trained run.]_

## 1. Introduction
Indian cities are expanding quickly, and civic administration is becoming more fragmented. Since 2025, Bengaluru has been governed by the Greater Bengaluru Authority with five city corporations, while services such as water (BWSSB) and electricity (BESCOM) remain with separate statutory bodies. Mysuru's civic services are run by Mysuru City Corporation (MCC), and electricity by CESC. A citizen should not have to know which of these bodies owns a given pothole or pole. CivicGeo AI moves that knowledge into software: it identifies **what** the problem is with computer vision and NLP, and **who** is responsible with geographic analysis.

## 2. Problem statement
Existing complaint channels (phone lines, generic portals, social media) depend on the citizen choosing a category and an office. This produces (i) misrouted complaints and delays, (ii) duplicate reports of the same problem, (iii) no objective prioritisation, and (iv) little transparency after submission. Fully automatic systems create a different risk: confidently sending complaints to the wrong authority. The problem is to build a system that classifies civic issues reliably from photographs and text, routes them using location-aware jurisdiction data, and **knows when it does not know**.

## 3. Objectives
1. Classify civic issues from the actual image pixels, with unrelated-image rejection, targeting ≥ 97 % independent test accuracy.
2. Classify complaint descriptions (English/Kannada) and separate the issue from its consequences.
3. Fuse image and text evidence with calibrated thresholds and explicit review paths.
4. Route complaints automatically to the correct department using PostGIS jurisdiction and road-ownership data, with a review queue for uncertain cases.
5. Provide explainable priority scoring and duplicate detection.
6. Provide secure, role-based dashboards for citizens, department officers and administrators.
7. Deliver a reproducible, documented, containerised deployment.

## 4. Literature review (verified references)
1. **Road damage datasets.** Arya et al. released RDD2022, a multi-national road-damage image dataset with images from six countries including India, annotated for longitudinal, transverse and alligator cracks and potholes, for the CRDDC'2022 challenge [1][2]. It shows that deep detectors can monitor road surfaces cheaply, and its labels map directly onto our *pothole* and *damaged road* classes.
2. **Litter detection.** Proença and Simões introduced TACO, an open dataset of litter "in the wild" with COCO-style segmentation annotations [3]. It is a basis for the *garbage* class, though many images are close-ups of single items rather than street heaps.
3. **Efficient CNN backbones.** MobileNetV3 [4] combines architecture search with lightweight building blocks for mobile inference. EfficientNet [5] scales depth, width and resolution together. ResNet [6] introduced residual learning. ConvNeXt [7] modernised ConvNets with design ideas from transformers. CivicGeo AI compares all four under identical transfer-learning conditions.
4. **Calibration and rejection.** Guo et al. showed that modern neural networks are often overconfident and that temperature scaling is a simple, effective fix [8]. Hendrycks and Gimpel proposed maximum softmax probability as a baseline for detecting misclassified and out-of-distribution inputs [9]. CivicGeo AI uses both: temperature-scaled probabilities, a rejection threshold, and an explicit *unknown* class.
5. **Object detection.** YOLO [10] frames detection as single-pass regression. The project includes an optional YOLO training path for localising several issues in one photo.
6. **Civic reporting platforms.** Citizen-reporting platforms such as FixMyStreet (mySociety, UK) route reports by location to the responsible council. CivicGeo AI adds image/text understanding and an explicit uncertainty-aware review queue. _[Add 2–3 recent peer-reviewed papers on AI civic complaint systems from IEEE Xplore / Google Scholar that you have read yourself.]_

**References**
[1] D. Arya, H. Maeda, S. K. Ghosh, D. Toshniwal, Y. Sekimoto, "RDD2022: A multi-national image dataset for automatic Road Damage Detection," arXiv:2209.08538, 2022; *Geoscience Data Journal*, 2024.
[2] D. Arya et al., "Crowdsensing-based Road Damage Detection Challenge (CRDDC'2022)," arXiv:2211.11362, 2022.
[3] P. F. Proença, P. Simões, "TACO: Trash Annotations in Context for Litter Detection," arXiv:2003.06975, 2020.
[4] A. Howard et al., "Searching for MobileNetV3," ICCV 2019, arXiv:1905.02244.
[5] M. Tan, Q. V. Le, "EfficientNet: Rethinking Model Scaling for Convolutional Neural Networks," ICML 2019, arXiv:1905.11946.
[6] K. He, X. Zhang, S. Ren, J. Sun, "Deep Residual Learning for Image Recognition," CVPR 2016, arXiv:1512.03385.
[7] Z. Liu et al., "A ConvNet for the 2020s," CVPR 2022, arXiv:2201.03545.
[8] C. Guo, G. Pleiss, Y. Sun, K. Q. Weinberger, "On Calibration of Modern Neural Networks," ICML 2017, arXiv:1706.04599.
[9] D. Hendrycks, K. Gimpel, "A Baseline for Detecting Misclassified and Out-of-Distribution Examples in Neural Networks," ICLR 2017, arXiv:1610.02136.
[10] J. Redmon, S. Divvala, R. Girshick, A. Farhadi, "You Only Look Once: Unified, Real-Time Object Detection," CVPR 2016, arXiv:1506.02640.

## 5. Existing system
Manual or category-picker portals: the citizen selects a department, the complaint lands in a general inbox, staff forward it, and status updates are rare. Limitations: misrouting, duplicates, no photo verification, no objective priority, no geographic analytics, and no audit trail of reassignment.

## 6. Proposed system
Photo + description + map pin → image CNN and NLP → calibrated fusion → PostGIS jurisdiction resolution → rule-based routing with a verified/unverified distinction → explainable priority and duplicate detection → officer workflow with evidence → citizen tracking and feedback → admin analytics, corrections (fed back as candidate training data) and an audit log.

## 7. Requirements
**Software:** Windows 10/11 or Linux; Python 3.11; Node.js 22; PostgreSQL 16 + PostGIS 3.4 (or SQLite for development); Docker Desktop (optional); modern browser; Google Colab (GPU) for training.
**Libraries:** FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, ONNX Runtime, scikit-learn, Shapely, Pillow, ImageHash; PyTorch/torchvision (training); React 18, TypeScript, Vite, Tailwind CSS, Leaflet, Recharts.
**Hardware (deployment):** 2 vCPU, 4 GB RAM, 20 GB disk. **Training:** NVIDIA GPU ≥ 12 GB (Colab T4 is enough).

## 8. Modules
1. **Authentication & RBAC:** registration, bcrypt hashing, JWT, roles, account deactivation, rate limiting.
2. **Complaint intake:** type/size/decode validation, EXIF stripping, re-encoding, tracking IDs.
3. **Image classification:** ONNX inference, temperature scaling, three-way rejection (unknown class, low confidence, blank/tiny image).
4. **NLP classification:** TF-IDF word + character n-grams, calibrated logistic regression, cause-clause weighting, Kannada support.
5. **Multimodal decision engine:** auto / review / clarify / reject, product-of-experts fusion, related-class tolerance.
6. **GIS & routing:** city core vs extent, corporation polygons, road-ownership buffers, verified rules, review queue.
7. **Priority:** severity, safety, nearby schools/hospitals (OSM), traffic disruption, duplicates, age; with reasons.
8. **Duplicate detection:** distance + category + time window, then pHash and TF-IDF cosine similarity.
9. **Officer dashboard:** department-scoped queue, statistics, state machine, resolution evidence.
10. **Admin portal:** review queue, category correction, reassignment, departments, rules, GeoJSON loading, users, AI model info, audit log, CSV export, heatmap.
11. **Notifications & citizen tracking:** in-app notifications, timeline, feedback, reopen.

## 9. Algorithms
**9.1 Image training** (per architecture): ImageNet-pretrained backbone → replace head → train head only (3 epochs, lr×10) → unfreeze → AdamW + one-cycle LR, label smoothing 0.1, class-weighted cross-entropy, augmentation (RandomResizedCrop, flip, TrivialAugment, ColorJitter, RandomErasing) on the training split only → early stopping on validation macro-F1 (patience 6) → fit temperature *T* on validation logits by minimising NLL → evaluate once on test → export ONNX.

**9.2 Leakage-safe split:** compute pHash for every image → union-find clusters for pairs with Hamming distance ≤ 6 (and optional scene/video groups) → assign whole clusters to train/val/test (70/15/15, stratified) → assert zero near-duplicates between train and test.

**9.3 Cause-aware text classification:** if the text matches `X (causing | leading to | resulting in | …) Y`, then cause = X; if it matches `Y (because of | due to | caused by) X`, then cause = X. P = 0.35·P(full text) + 0.65·P(cause), otherwise P = P(full text).

**9.4 Decision engine:** image rejected → *reject*. No image model → *review*. Image confidence ≥ τ_accept: no text, or text agrees or is a related class → *auto*; text confidently says *unknown* or another class → *clarify*; text weak → *auto* on image. Image below τ_accept but text agrees and the fused probability (p_img^0.7 · p_txt^0.3, normalised) ≥ τ_accept → *auto*; otherwise → *review*. Text alone never auto-routes.

**9.5 Routing:** reject / not auto / outside the cities / declared-city mismatch / outside the conservative city core → review. Look up the (city, category) rule. If road ownership is required: nearest road segment within 30 m (ST_DWithin on geography) → its owner, else review. If a corporation is required: ST_Contains on a verified corporation polygon → its rule, else review. Unverified mapping → review. Otherwise assign and notify the department.

**9.6 Priority:** score = 8·severity + 7·safety + (15 if school/hospital ≤ 150 m, 8 if ≤ 300 m) + 8·traffic + min(15, 5·duplicates) + min(10, age in days ≥ 3), clipped to 0–100. Critical ≥ 60, High ≥ 45, Medium ≥ 25. This is rule-based and labelled as such, not presented as a trained model.

## 10. Database design
21 tables, normalised to 3NF (see `docs/ARCHITECTURE.md` §7 and `docs/diagrams/er_diagram.png`). Key decisions: geometry stored as GeoJSON with PostGIS generated `geom` columns + GiST indexes; assignment history separate from the current pointer; every AI output persisted with its model version; append-only status history and audit logs.

## 11. Implementation methodology
Iterative, phase-wise (12 phases in `PROJECT_STATUS.md`). Test-first for routing and security rules. Every external fact (authority names, jurisdictions) carries a source URL or an *unverified* flag. Models are trained off-box (Colab) and deployed as ONNX artefacts with metadata.

## 12. Results
**12.1 NLP (actual):** 92.6 % accuracy, 0.931 macro-F1 on 27 held-out, hand-written descriptions (119 training rows). Errors confused garbage and sewage overflow. Limitation: the corpus is synthetic and small.
**12.2 Image model:** _[Insert from `ai_ml/reports/<run>/summary.json`: comparison table of the four architectures (val macro-F1, test accuracy, test macro-F1, latency, params), selected model, per-class precision/recall/F1, confusion matrix (`confusion_matrix.png`), loss/accuracy curves (`curves.png`), unknown-rejection recall and civic false-rejection rate.]_
**12.3 System tests (actual):** 23/23 automated tests pass on SQLite and on PostgreSQL 16 + PostGIS 3.4 (`docs/test_results/`). See `docs/TEST_CASES.md` for spec scenarios 1–16.
**12.4 Screenshots:** `docs/screenshots/01–13` (real captures).

## 13. Advantages
Photo-verified complaints. Routing that cannot silently guess (review queue). Explainable AI, routing and priority decisions. Department isolation. Duplicate suppression. Bilingual text. Open-source stack, so no paid APIs are needed. Portable ONNX models. Full audit trail.

## 14. Limitations
The image accuracy target has not yet been demonstrated. The NLP corpus is small and synthetic. City extents are approximate until official boundaries are loaded. Bengaluru corporation boundaries and road ownership need official data. Some mappings (traffic signals; several MCC sub-departments) are unverified. One category per complaint (no multi-issue detection in the live API). No official government integration. In-app notifications only.

## 15. Future scope
YOLO-based multi-issue localisation. Active learning from verified admin corrections. Official API integration (e.g., with city complaint systems), with delivery confirmation. SMS/WhatsApp notifications. A progressive web app with offline capture. Ward-level performance dashboards for public transparency. Extension to other Karnataka cities by loading their jurisdiction data. Severity estimation from pothole area/depth. Adaptation for campus complaints (e.g., ATME College departments).

## 16. Conclusion
CivicGeo AI shows that civic complaint handling can be automated responsibly. AI decides **what** the issue is, and geography decides **who** handles it. Uncertainty at any stage is surfaced to a human instead of being hidden. The software, tests and deployment are complete. The remaining step, training the image model on verified datasets and local photographs, is fully scripted and documented.
