# Test cases & actual results

Run: `.\scripts\run-tests.ps1` (Windows) or `cd backend; pytest -v`.
PostGIS run: set `CIVICGEO_TEST_DATABASE_URL=postgresql+psycopg2://user:pw@host:5432/db` (the database needs `CREATE EXTENSION postgis`).

**Image model used in automated tests:** a test-only ONNX "colour-probe" network (GlobalAveragePool → Gemm, nearest colour prototype) built in `tests/conftest.py`. Test photos are coloured, textured images. This checks the real ONNX inference, fusion, routing and workflow code on real pixels, deterministically. It tells you **nothing** about real-world classification accuracy. Run tests 1–5, 7 and 8 again by hand with real photographs once the trained model is installed.

| # | Scenario (spec §21) | Automated test | Expected | Actual (18 Dec 2026) |
|---|---|---|---|---|
| 1 | Pothole photo + "Pothole causing huge traffic" | `test_01_*` | Category pothole, not traffic signal | ✅ Text model → pothole (cause clause); final pothole/auto. With no road-ownership layer → review ("ownership unknown"), by design. `test_01b`: with a road layer loaded → assigned to the owner department |
| 2 | Garbage photo | `test_02_*` | Solid-waste dept | ✅ Mysuru → *MCC – Solid Waste Management*, status assigned |
| 3 | Water leakage | `test_03_*` | Water authority | ✅ Bengaluru → *BWSSB* |
| 4 | Damaged electrical infra | `test_04_*` | Electricity company | ✅ Bengaluru → *BESCOM* |
| 5 | Traffic signal | `test_05_*` | Correct category + routing | ✅ Category traffic_signal. Maintenance authority unverified → review with reason (no guessing) |
| 6 | Same category, Bengaluru vs Mysuru | `test_06_*` | Different city departments | ✅ Electrical: BESCOM vs CESC. Garbage in Bengaluru → review until a corporation boundary is loaded, then → *Bengaluru Central City Corporation* |
| 7 | Unrelated photo | `test_07_*` | Rejected | ✅ 422 with decision reject; nothing stored |
| 8 | Pothole photo + unrelated text | `test_08_*` | Clarify / review | ✅ decision clarify, needs_review, no department |
| 9 | Officer sees assigned complaint | `test_09_10_11_*` | Visible | ✅ |
| 10 | Status update reflects for citizen | same | Citizen sees new status + notification | ✅ acknowledged → in_progress → resolved (with after-photo) → citizen sees resolved, notified, closes with feedback |
| 11 | Officer cannot access other dept | same | Denied | ✅ 404 on detail, status update and list |
| 12 | Uncertain jurisdiction → review | `test_12_*` | Review | ✅ edge of service area, outside configured cities (Hubballi), and declared-city mismatch all → review |
| 13 | Duplicate detection | `test_13_*` | Suggest existing | ✅ same spot + similar photo/text → duplicate_of set. 1.1 km away → not a duplicate |
| 14 | Interactive map | `test_14_*` + browser | Map works | ✅ API: locate, jurisdictions GeoJSON, heatmap, coordinate validation. Browser: pin via manual coordinates, marker, detected city. Tiles and geocoding were blocked in the sandbox only |
| 15 | Restart persistence | `test_15_*` | Data persists | ✅ new engine/pool sees all records |
| 16 | Docker Compose | manual | Stack starts | ⏳ `docker compose config` valid; `up` not run (no daemon). Run `scripts\docker-up.ps1` and record the result here |

Additional tests: auth required (401) and role enforcement (403), password policy, duplicate email, file-type / corrupt-file / (0,0)-coordinate rejection, citizen cannot view others' complaints, admin review → category correction → training-correction record → audit log → officer visibility, CSV export, fusion scenarios, cause-clause extraction, explainable priority.

## Manual UI walkthrough (headless Chrome, 18 Dec 2026)
Screenshots in `docs/screenshots/` (01–13). These are real captures of the running app. The image model was **not installed**, so the citizen's complaint correctly went to *under review*. The admin confirmed the category and assigned MCC-SWM, the officer acknowledged and resolved it with an after-photo, and the citizen saw it resolved. A BESCOM officer opening the same complaint got "Complaint not found". No JavaScript page errors. Test photos are synthetic placeholders.
