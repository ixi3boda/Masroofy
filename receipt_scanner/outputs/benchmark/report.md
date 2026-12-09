# OCR engine / model comparison

- Date: 2026-12-09T11:11:42
- Pipeline version: 1.0.0
- Machine: Windows-11-10.0.26200-SP0, 20 CPU cores, Python 3.13.5

## Configurations

- `tesseract`: Tesseract 5 LSTM, up to 3 preprocessing variants
- `paddleocr`: PaddleOCR, Arabic model, 1 gray image

Dataset notes:

- synthetic: 30 generated receipts (seed 42)
- real: 1 labelled photos from D:\coding\A graduation project\Masroofy\receipt_scanner\samples\real

## Dataset: real

| Configuration | n | Failed scans | Merchant | Date | Total | Field-correction rate | Items F1 | Item prices F1 | Review recall | Mean time | p90 time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| tesseract | 1 | 0 | 100.0% | 100.0% | 100.0% | 0.0% | 20.0% | 80.0% | n/a | 4.07 s | 4.07 s |
| paddleocr | 1 | 0 | 100.0% | 100.0% | 100.0% | 0.0% | 60.0% | 100.0% | n/a | 61.04 s | 61.04 s |

## Dataset: synthetic

| Configuration | n | Failed scans | Merchant | Date | Total | Field-correction rate | Items F1 | Item prices F1 | Review recall | Mean time | p90 time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| tesseract | 30 | 0 | 70.0% | 56.7% | 53.3% | 28.0% | 37.0% | 52.9% | 92.9% | 3.23 s | 8.92 s |
| paddleocr | 30 | 0 | 100.0% | 60.0% | 90.0% | 11.3% | 73.1% | 81.3% | 76.5% | 50.66 s | 52.50 s |

Per language (total accuracy):

| Configuration | ar | en | mixed |
|---|---|---|---|
| tesseract | 20.0% | 70.0% | 70.0% |
| paddleocr | 80.0% | 90.0% | 100.0% |

## Dataset: all

| Configuration | n | Failed scans | Merchant | Date | Total | Field-correction rate | Items F1 | Item prices F1 | Review recall | Mean time | p90 time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| tesseract | 31 | 0 | 71.0% | 58.1% | 54.8% | 27.1% | 36.3% | 54.0% | 92.9% | 3.25 s | 8.92 s |
| paddleocr | 31 | 0 | 100.0% | 61.3% | 90.3% | 11.0% | 72.5% | 82.1% | 76.5% | 51.00 s | 61.04 s |

\* sidecar = true text instead of OCR: shows the parsing upper bound, not OCR accuracy.
Items F1 needs the item name AND price to match; Item prices F1 checks prices only (OCR often garbles names).
Models are loaded before timing starts, so times are per receipt with a warm engine.

## Recommendation

- Most accurate: **paddleocr** (83.9% mean merchant/date/total accuracy on all 31 receipts, 51.0 s per receipt).
- Best offline option (no internet, nothing sent to Google): **paddleocr** (83.9%, 51.0 s).
- Fastest: **tesseract** (3.3 s per receipt, 61.3%).
- Fewer than 10 labelled real receipts, so this ranking leans on synthetic receipts. Label 30+ real receipts (samples/real/labels.csv) before making a final choice.

Small samples give noisy numbers: treat differences of a few points as a tie.
