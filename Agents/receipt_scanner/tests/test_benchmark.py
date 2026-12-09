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
