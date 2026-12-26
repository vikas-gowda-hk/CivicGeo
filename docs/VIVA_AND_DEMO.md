# Viva questions, demo guide & seminar content

## A. Demonstration guide (10–12 minutes)
**Before the demo:** trained `image_classifier.onnx` installed (or explain the review path), `scripts\import_osm_facilities.py --city Mysuru` run, real photos ready in `demo_assets/` (pothole, garbage, leak, pole, signal, unrelated selfie), and both servers running.

1. **Landing page** (30 s): the problem and the four-step flow.
2. **Citizen** `citizen@civicgeo.local`: Report an issue → upload the pothole photo → type *"Pothole causing huge traffic"* → **Analyse with AI** → show image vs text vs final (text says pothole, not traffic signal) → pick a location with *Use my location* or a map click → Submit → tracking ID, routing reason, priority reasons.
3. **Rejection:** upload the selfie → "Photo not recognised as a civic issue", nothing stored.
4. **Conflict:** pothole photo + "I want to apply for a job" → *clarify* → review queue.
5. **Admin** `admin@civicgeo.local`: Overview charts → Review queue → open the conflict case → correct the category, assign the department → show *AI models* (corrections list) and *Audit log*.
6. **Routing rules page:** explain verified vs unverified mappings, why Bengaluru garbage needs corporation boundaries, and load a boundary GeoJSON live if prepared.
7. **Officer** `officer.mccswm@civicgeo.local`: queue sorted by priority → acknowledge → in progress → resolve with an after-photo.
8. **Isolation:** log in as `officer.bescom@…` and open the same complaint URL → "not found".
9. **Citizen again:** notification bell → resolved → rate 5★ → closed.
10. **Map & heatmap** (admin), then `/docs` (OpenAPI) and `pytest -v` passing.

## B. Viva questions with short answers
1. **Why ONNX for inference?** Framework-independent, CPU-fast and small to deploy. The backend doesn't need PyTorch, and models can be swapped without code changes.
2. **How do you prevent data leakage?** Perceptual-hash clustering keeps near-duplicates in one split, frames from the same video or scene are grouped, augmentation is applied only to train, the test split is used once, and model selection uses validation.
3. **Why select the model on validation and not test?** Picking the best of several models by test score makes the test set part of training decisions, which biases the reported number upward.
4. **What is temperature scaling?** Dividing logits by a scalar T (fitted on validation by minimising NLL) so softmax confidences match actual accuracy. Argmax is unchanged.
5. **How do you reject unrelated images?** Explicit *unknown* class + max-softmax threshold + sanity checks for blank or tiny images.
6. **"Pothole causing traffic" — why not traffic signal?** The cause clause (before *causing*) is weighted 0.65, and the training data contains consequence phrases under the cause's label.
7. **Why can't text alone auto-assign?** Text is easy to get wrong or game. Photo verification is the core requirement, so text only supports or challenges the image.
8. **What happens when the image and text disagree?** *clarify*: the citizen is asked, and the complaint goes to admin review with both predictions shown.
9. **How does PostGIS help?** Spatial predicates (ST_Contains for polygons, ST_DWithin on geography for road buffers) run inside the database with GiST indexes, giving correct and fast jurisdiction lookup.
10. **Why a "city core" and an "extent"?** The seeded city boundaries are approximate. Points well inside are safe to route; points near the edge go to review.
11. **Why doesn't every pothole go to PWD?** Road ownership varies (corporation, PWD, NHAI). Without an ownership layer the system can't know, so it asks a human.
12. **How are Bengaluru's five corporations handled?** Corporation-level categories need a verified corporation polygon. Loading the GeoJSON auto-creates per-corporation rules.
13. **How is officer access restricted?** Every officer query filters by `department_id`, and other departments' complaints return 404 so their existence isn't leaked.
14. **Password storage?** bcrypt (salted, adaptive), never plain text. JWT is signed with HS256 and a secret from the environment.
15. **SQL injection / XSS?** SQLAlchemy parameterised queries; React escapes output; Nginx sets CSP and other security headers; uploads are re-encoded as JPEG.
16. **Why is CSRF not a concern here?** The API uses bearer tokens in the Authorization header, not cookies, so a cross-site request can't attach credentials.
17. **Privacy of photos and location?** EXIF (including GPS) is stripped, images are served only to authorised users, the heatmap is aggregated, and coordinates are rounded.
18. **How is priority computed? Is it AI?** Explainable weighted rules (severity, safety, facilities, traffic, duplicates, age). Deliberately not called a trained model, because no labelled severity data exists.
19. **Duplicate detection?** Same category, within 60 m and 14 days, then boosted by pHash and TF-IDF similarity. Duplicates are suggested and counted, never auto-merged.
20. **Macro-F1 vs accuracy?** Macro-F1 averages per-class F1 equally, so it exposes weak minority classes that accuracy hides.
21. **Class imbalance handling?** Class-weighted loss, optional per-class cap, stratified splits, and per-class recall reporting.
22. **Why transfer learning?** Pretrained ImageNet features converge faster and generalise better on small datasets.
23. **What if the 97 % target isn't met?** Report the real number, analyse the confusion matrix, add targeted local data, consider merging ambiguous classes, retrain. Never tune on test.
24. **Is the complaint sent to the actual government?** No. Assignment is internal; the UI says so. An official integration would need authorisation and delivery confirmation.
25. **How would you scale?** Stateless API replicas, a managed PostGIS, object storage for images, and a queue for inference if load grows.
26. **Why SQLite in development?** Zero setup. The same models and tests run on PostGIS (verified: 23/23 tests pass on both).
27. **What do Alembic migrations give you?** Versioned, reproducible schema changes; migration 0002 adds PostGIS geometry columns and indexes.
28. **How do admin corrections improve the model?** They're stored as candidate training data. After verification they're added to the dataset for the next training run (human-in-the-loop).

## C. Seminar presentation outline (12–14 slides)
1. Title, team, guide (Prof. Poojitha S), HOD.
2. Problem: misrouted and duplicate civic complaints; fragmented authorities (GBA five corporations, BWSSB, BESCOM; MCC, CESC).
3. Objectives (7 bullets).
4. Existing vs proposed system (table).
5. Architecture diagram (`docs/diagrams/system_architecture.png`).
6. AI pipeline: image CNN + NLP + decision engine (`complaint_pipeline.png`).
7. Dataset strategy & leakage prevention (pHash clusters, 70/15/15).
8. Model comparison table and confusion matrix (from your training run).
9. Cause-vs-consequence NLP example plus the Kannada example.
10. Location-aware routing and the review queue (sequence diagram).
11. Dashboards (screenshots 02, 05, 09, 12).
12. Testing: 16 scenarios, 23 automated tests on SQLite + PostGIS.
13. Limitations & future scope.
14. Conclusion and Q&A.
