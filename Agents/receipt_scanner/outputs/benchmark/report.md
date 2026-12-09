# OCR engine / model comparison

- Date: 2026-12-09T15:01:44
- Pipeline version: 1.1.0
- Machine: Windows-11-10.0.26200-SP0, 20 CPU cores, Python 3.13.5

## Configurations

- `tesseract`: Tesseract 5 LSTM, up to 3 preprocessing variants
- `paddleocr`: PaddleOCR, Arabic model, mobile detection model, 1 gray image
- `paddleocr+tesseract`: PaddleOCR first; Tesseract as a second opinion (fills missing fields, PaddleOCR wins disagreements)

Dataset notes:

- synthetic: 18 generated receipts (seed 42)
- real: 4 labelled photos from D:\coding\A graduation project\Masroofy\Agents\receipt_scanner\samples\real

## Dataset: real

| Configuration | n | Failed scans | Merchant | Date | Total | Field-correction rate | Items F1 | Item prices F1 | Review recall | Mean time | p90 time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| tesseract | 4 | 0 | 75.0% | 100.0% | 100.0% | 5.0% | 47.1% | 94.1% | 100.0% | 1.98 s | 2.69 s |
| paddleocr | 4 | 0 | 100.0% | 75.0% | 100.0% | 5.0% | 12.5% | 93.8% | 100.0% | 0.61 s | 0.81 s |
| paddleocr+tesseract | 4 | 0 | 100.0% | 100.0% | 100.0% | 0.0% | 17.6% | 100.0% | n/a | 2.53 s | 3.63 s |

## Dataset: synthetic

| Configuration | n | Failed scans | Merchant | Date | Total | Field-correction rate | Items F1 | Item prices F1 | Review recall | Mean time | p90 time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| tesseract | 18 | 0 | 77.8% | 55.6% | 50.0% | 27.8% | 31.8% | 48.5% | 92.0% | 2.29 s | 4.37 s |
| paddleocr | 18 | 0 | 66.7% | 72.2% | 50.0% | 26.7% | 53.1% | 57.1% | 83.3% | 0.48 s | 0.55 s |
| paddleocr+tesseract | 18 | 0 | 88.9% | 77.8% | 50.0% | 18.9% | 48.0% | 59.2% | 52.9% | 1.60 s | 3.40 s |

Per language (total accuracy):

| Configuration | ar | en | mixed |
|---|---|---|---|
| tesseract | 16.7% | 66.7% | 66.7% |
| paddleocr | 16.7% | 83.3% | 50.0% |
| paddleocr+tesseract | 16.7% | 83.3% | 50.0% |

## Dataset: all

| Configuration | n | Failed scans | Merchant | Date | Total | Field-correction rate | Items F1 | Item prices F1 | Review recall | Mean time | p90 time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| tesseract | 22 | 0 | 77.3% | 63.6% | 59.1% | 23.6% | 34.9% | 57.8% | 92.3% | 2.23 s | 4.37 s |
| paddleocr | 22 | 0 | 72.7% | 72.7% | 59.1% | 22.7% | 43.1% | 66.1% | 84.0% | 0.50 s | 0.65 s |
| paddleocr+tesseract | 22 | 0 | 90.9% | 81.8% | 59.1% | 15.4% | 41.5% | 67.9% | 52.9% | 1.77 s | 3.63 s |

\* sidecar = true text instead of OCR: shows the parsing upper bound, not OCR accuracy.
Items F1 needs the item name AND price to match; Item prices F1 checks prices only (OCR often garbles names).
Models are loaded before timing starts, so times are per receipt with a warm engine.

## Recommendation

- Most accurate: **paddleocr+tesseract** (77.3% mean merchant/date/total accuracy on all 22 receipts, 1.8 s per receipt).
- Best offline option (no internet, nothing sent to Google): **paddleocr+tesseract** (77.3%, 1.8 s).
- Fastest: **paddleocr** (0.5 s per receipt, 68.2%).
- Fewer than 10 labelled real receipts, so this ranking leans on synthetic receipts. Label 30+ real receipts (samples/real/labels.csv) before making a final choice.

Small samples give noisy numbers: treat differences of a few points as a tie.
