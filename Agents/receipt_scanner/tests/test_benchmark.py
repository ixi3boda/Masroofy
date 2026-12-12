import benchmark
from PIL import Image


def test_character_error_rate():
    assert benchmark.character_error_rate("Total 247.00", "Total 247.00") == 0.0
    assert benchmark.character_error_rate("Tota1 247.00", "Total 247.00") == 1 / 12
    assert benchmark.character_error_rate("الإجمالي ٢٤٧", "الإجمالي 247") == 0.0  # digits normalized


def test_ocr_lines_loader_reads_labels_file(tmp_path):
    for name in ("a.png", "b.png"):
        Image.new("RGB", (60, 20), "white").save(tmp_path / name)
    (tmp_path / "labels.tsv").write_text("filename\ttext\na.png\tالإجمالي 247.00\nb.png\tTotal 12.50\n", encoding="utf-8")
    pairs, problem = benchmark.load_ocr_lines(tmp_path, limit=0)
    assert problem is None
    assert [(p.name, t) for p, t in pairs] == [("a.png", "الإجمالي 247.00"), ("b.png", "Total 12.50")]


def test_ocr_lines_loader_reads_txt_next_to_images(tmp_path):
    Image.new("RGB", (60, 20), "white").save(tmp_path / "x.jpg")
    (tmp_path / "x.txt").write_text("Cash 300.00", encoding="utf-8")
    pairs, _ = benchmark.load_ocr_lines(tmp_path, limit=10)
    assert pairs[0][1] == "Cash 300.00"


def test_configurations_skip_cloud_without_keys():
    configurations, skipped = benchmark.build_configurations(["gemini", "google_vision", "sidecar"], ["gemini-x"])
    assert [c.label for c in configurations] == ["sidecar"]
    assert any("GEMINI_API_KEY" in note for note in skipped)


def test_public_datasets_are_converted_to_our_labels(monkeypatch, tmp_path):
    """SROIE/CORD rows (faked: no internet in tests) become truth dicts and a labels.csv."""
    import sys
    import types

    from PIL import Image

    import benchmark
    import download_datasets
    from evaluate import load_real_labels

    sroie_rows = [
        {"key": "X1", "image": Image.new("RGB", (60, 120), "white"),
         "entities": {"company": "BOOK TA .K (TAMAN DAYA) SDN BHD", "date": "25/12/2018", "address": "x", "total": "RM9.00"}},
        {"key": "X2", "image": Image.new("RGB", (60, 120), "white"),
         "entities": {"company": "", "date": "", "address": "", "total": ""}},  # nothing labelled: skipped
    ]
    cord_rows = [{"image": Image.new("RGB", (60, 120), "white"),
                  "ground_truth": '{"gt_parse": {"menu": [{"nm": "Tea", "cnt": "2", "price": "30.000"}], "total": {"total_price": "30.000"}}}'}]

    def fake_load_dataset(repo, split):
        return sroie_rows if "SROIE" in repo else cord_rows

    monkeypatch.setitem(sys.modules, "datasets", types.SimpleNamespace(load_dataset=fake_load_dataset))
    samples, problem = benchmark.load_public("sroie", 5)
    assert problem is None and len(samples) == 1
    truth = samples[0].truth
    assert (truth["merchant"], truth["date"], truth["total"]) == ("BOOK TA .K (TAMAN DAYA) SDN BHD", "2018-12-25", 9.0)
    assert truth["currency_unlabeled"] and samples[0].dataset == "sroie"
    cord, _ = benchmark.load_public("cord", 5)
    from receipt_pipeline.parsing.amounts import parse_amount

    # parsed with the pipeline's own number rules, so it compares like for like
    assert cord[0].truth["total"] == parse_amount("30.000") and cord[0].truth["merchant"] is None

    import public_datasets
    saved = download_datasets.export("sroie", public_datasets.iter_sroie(5), tmp_path)
    assert saved == 1
    rows = load_real_labels(tmp_path / "sroie", tmp_path / "sroie" / "labels.csv")
    assert len(rows) == 1
    assert rows[0][1]["total"] == 9.0 and rows[0][1]["currency_unlabeled"] is True


def test_missing_datasets_package_is_reported_not_raised(monkeypatch):
    import sys

    import benchmark

    monkeypatch.setitem(sys.modules, "datasets", None)  # import fails
    samples, problem = benchmark.load_public("sroie", 3)
    assert samples == [] and "pip install datasets" in problem


def test_combined_configuration_is_built_with_auto_second_opinion():
    """'auto' is a mode, not an engine name: building the config must not fail."""
    import benchmark

    selected, skipped = benchmark.build_configurations(["paddleocr_combined", "tesseract"], [])
    labels = [c.label for c in selected] + [s.split(":")[0] for s in skipped]
    assert "paddleocr_combined" in labels  # selected if PaddleOCR is installed, else skipped with a reason
