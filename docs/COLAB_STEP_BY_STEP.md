# Colab walkthrough (for beginners)

Notebook: `ai_ml/notebooks/CivicGeo_Dataset_and_Training_Colab.ipynb`. It has 17 numbered steps. Run **one cell at a time** and wait for the ▶ button to stop spinning before you run the next one.

## One-time preparation (about 10 minutes)
1. **Google Drive:** create the folder `MyDrive/CivicGeo/` and upload `CivicGeo_AI_v2.zip` into it.
2. **Roboflow key:** sign up free at https://app.roboflow.com → profile icon → *Settings* → *API Keys* → copy the **Private API Key**. Never paste it into chat or into a file.
3. **Open the notebook:** go to https://colab.research.google.com → *Upload* → choose `CivicGeo_Dataset_and_Training_Colab.ipynb` (it is inside the zip, under `ai_ml/notebooks/`). On a phone, use a laptop instead; Colab training needs a desktop browser.
4. **GPU:** menu *Runtime → Change runtime type → T4 GPU → Save*.

## How long it takes
Downloads take 30–60 minutes and training 2–4 hours (four models). Colab free sessions can disconnect after about 90 minutes without interaction, so keep the tab open and visible. If it disconnects: run STEP 1, then the *Restore* cell, then continue. Models that already finished are not retrained.

## What to send Claude after each stage
| After | Send |
|---|---|
| STEP 1 | the GPU line and the `torch … CUDA True` line |
| STEPS 3–6 | the lines that say `FAILED` (if any) |
| STEP 8 | the category table and a screenshot of the picture grid |
| STEP 9 | the printed JSON (split counts, `train_test_near_duplicate_leaks`, `excluded_classes`) |
| each training step | the final `test acc … macro-F1 …` line |
| STEPS 14–16 | the printed comparison table, the threshold values, and the genuine-photo results |

## Common problems
| Message | Fix |
|---|---|
| `NO GPU` | Runtime → Change runtime type → T4 GPU, then run STEP 1 again |
| `Upload CivicGeo_AI_v2.zip …` | The zip is not in `MyDrive/CivicGeo/`, or the name is different |
| Roboflow `FAILED: … not found` / `private` | That project was removed; others still work. Fine if the category still has ≥ 150 images |
| `export not ready after 4 minutes` | Re-run STEP 4; finished sources are kept |
| `CUDA out of memory` | In the training cell, change `--bs 64` to `--bs 32` |
| GPU usage limit reached | Colab free quota is used up for today. Continue tomorrow (your Drive results are kept) |
