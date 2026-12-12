"""Receipt scanning pipeline (OCR + field and item extraction).

Quick use::

    from receipt_pipeline import scan_receipt
    result = scan_receipt("receipt.jpg")
    print(result.to_json())
"""

from .config import PROJECT_ROOT, PipelineConfig
from .pipeline import ReceiptPipeline, scan_receipt
from .schemas import PIPELINE_VERSION, ScanResult

__version__ = PIPELINE_VERSION

__all__ = ["PROJECT_ROOT", "PipelineConfig", "ReceiptPipeline", "ScanResult", "__version__", "scan_receipt"]
