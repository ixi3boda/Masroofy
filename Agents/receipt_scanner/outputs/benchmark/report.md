# OCR engine / model comparison

- Date: 2026-12-12T23:35:16
- Pipeline version: 1.4.0
- Machine: Windows-11-10.0.26200-SP0, 20 CPU cores, Python 3.13.5

## Configurations

- `paddleocr_combined`: FINAL DEFAULT: PaddleOCR Arabic model; Tesseract, then PaddleOCR general model fill what is still missing (the general model goes first on English-only receipts)
- `paddleocr+tesseract`: PaddleOCR first; Tesseract as a second opinion (fills missing fields, PaddleOCR wins disagreements)

Dataset notes:

- synthetic: 18 generated receipts (seed 42)
- real: 4 labelled photos from D:\coding\A graduation project\Masroofy\Agents\receipt_scanner\samples\real

## Dataset: real

| Configuration | n | Failed scans | Merchant | Date | Total | Field-correction rate | Items F1 | Item prices F1 | Review recall | Mean time | p90 time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| paddleocr_combined | 4 | 0 | 75.0% | 100.0% | 100.0% | 5.0% | 88.2% | 100.0% | 100.0% | 1.15 s | 2.41 s |
| paddleocr+tesseract | 4 | 0 | 75.0% | 100.0% | 100.0% | 5.0% | 88.2% | 100.0% | 100.0% | 1.02 s | 1.73 s |

## Dataset: synthetic

| Configuration | n | Failed scans | Merchant | Date | Total | Field-correction rate | Items F1 | Item prices F1 | Review recall | Mean time | p90 time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| paddleocr_combined | 18 | 0 | 100.0% | 77.8% | 88.9% | 7.8% | 74.4% | 79.1% | 100.0% | 1.63 s | 3.27 s |
| paddleocr+tesseract | 18 | 0 | 100.0% | 66.7% | 88.9% | 10.0% | 70.3% | 75.0% | 100.0% | 1.40 s | 2.99 s |

Per language (total accuracy):

| Configuration | ar | en | mixed |
|---|---|---|---|
| paddleocr_combined | 83.3% | 83.3% | 100.0% |
| paddleocr+tesseract | 83.3% | 83.3% | 100.0% |

## Dataset: all

| Configuration | n | Failed scans | Merchant | Date | Total | Field-correction rate | Items F1 | Item prices F1 | Review recall | Mean time | p90 time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| paddleocr_combined | 22 | 0 | 95.5% | 81.8% | 90.9% | 7.3% | 77.3% | 83.4% | 100.0% | 1.55 s | 3.27 s |
| paddleocr+tesseract | 22 | 0 | 95.5% | 72.7% | 90.9% | 9.1% | 74.1% | 80.2% | 100.0% | 1.33 s | 2.99 s |

\* sidecar = true text instead of OCR: shows the parsing upper bound, not OCR accuracy.
Items F1 needs the item name AND price to match; Item prices F1 checks prices only (OCR often garbles names).
Models are loaded before timing starts, so times are per receipt with a warm engine.

## Recommendation

- Most accurate: **paddleocr_combined** (89.4% mean merchant/date/total accuracy on all 22 receipts, 1.5 s per receipt).
- Best offline option (no internet, nothing sent to Google): **paddleocr_combined** (89.4%, 1.5 s).
- Fastest: **paddleocr+tesseract** (1.3 s per receipt, 86.4%).
- Fewer than 10 labelled real receipts, so this ranking leans on synthetic receipts. Label 30+ real receipts (samples/real/labels.csv) before making a final choice.

Small samples give noisy numbers: treat differences of a few points as a tie.
