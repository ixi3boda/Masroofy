# Google Colab quick start

Copy each cell into a new Colab code cell and run them in order.

**Cell 1: get the code**

```python
# Option A: upload the zip made by make_zip.py (a file picker opens)
from google.colab import files
uploaded = files.upload()
zip_name = next(iter(uploaded))
!unzip -q -o "$zip_name" -d /content
%cd /content/receipt_scanner

# Option B (instead of A): clone your team repository
# !git clone https://github.com/<your-team>/<your-repo>.git /content/receipt_scanner
# %cd /content/receipt_scanner
```

**Cell 2: install Tesseract with Arabic, and Arabic fonts**

```python
!apt-get -qq install -y tesseract-ocr tesseract-ocr-ara fonts-noto-core > /dev/null
!tesseract --list-langs
```

**Cell 3: install the Python packages**

```python
!pip install -q -r requirements-core.txt -r requirements-dev.txt -r requirements-ocr.txt
# Installs the final setup: PaddleOCR (paddlepaddle < 3.3, fast CPU path) + Tesseract.
# PaddleOCR downloads its models on the first scan. EasyOCR is optional: !pip install -q easyocr
```

**Cell 4: check the setup**

```python
!python check_setup.py
```

**Cell 5: run the demo**

```python
!python demo.py
```

**Cell 6: look at the annotated images**

```python
from pathlib import Path
from IPython.display import Image, display

for path in sorted(Path("outputs/annotated").glob("*.png"))[:6]:
    print(path.name)
    display(Image(filename=str(path), width=700))
```

**Cell 7: scan your own receipt**

```python
from google.colab import files
uploaded = files.upload()          # choose a receipt photo
photo = next(iter(uploaded))
!python demo.py --image "$photo"

from IPython.display import Image, display
from pathlib import Path
display(Image(filename=f"outputs/annotated/{Path(photo).stem}_annotated.png", width=700))
```

**Cell 8: evaluate and show the report**

```python
!python evaluate.py --n 30
from IPython.display import Markdown, display
display(Markdown(open("outputs/eval/report.md", encoding="utf-8").read()))
```

**Cell 8b: measure the final setup on the real receipts**

```python
!python benchmark.py --engines paddleocr+tesseract paddleocr tesseract --synthetic 30
from IPython.display import Markdown, display
display(Markdown(open("outputs/benchmark/report.md", encoding="utf-8").read()))
```

**Cell 9 (optional): add your Google keys and compare every engine**

Colab is the easiest place to compare engines: it has internet for EasyOCR's models and for Google's APIs.
Store your keys in Colab's "Secrets" panel (key icon on the left) as `GEMINI_API_KEY` and
`GOOGLE_VISION_API_KEY`, then:

```python
import os
from google.colab import userdata
for name in ("GEMINI_API_KEY", "GOOGLE_VISION_API_KEY"):
    try:
        os.environ[name] = userdata.get(name)
    except Exception:
        print(f"{name} not set in Colab secrets: that engine will be skipped")

!pip install -q datasets            # only needed for the CORD public dataset
!python benchmark.py --synthetic 30 --cord 30
from IPython.display import Markdown, display
display(Markdown(open("outputs/benchmark/report.md", encoding="utf-8").read()))
```

**Cell 10: package everything and download it**

```python
!python make_zip.py --include-outputs --out /content/receipt_scanner_results.zip
from google.colab import files
files.download("/content/receipt_scanner_results.zip")
```

Colab deletes files when the session resets, so download your results (cell 10) before you leave.
