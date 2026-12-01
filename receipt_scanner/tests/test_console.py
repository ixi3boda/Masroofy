"""Terminal display of Arabic (printing only; JSON is never changed)."""

from receipt_pipeline import console


def test_off_leaves_text_unchanged(monkeypatch):
    monkeypatch.setenv("RECEIPT_CONSOLE_RTL", "off")
    assert console.display("الإجمالي 250.00") == "الإجمالي 250.00"


def test_latin_text_never_changed(monkeypatch):
    monkeypatch.setenv("RECEIPT_CONSOLE_RTL", "on")
    assert console.display("Total 250.00") == "Total 250.00"


def test_on_converts_arabic(monkeypatch):
    monkeypatch.setenv("RECEIPT_CONSOLE_RTL", "on")
    monkeypatch.setattr(console, "_converter", lambda: (lambda text: text[::-1]))
    assert console.display("ابت") == "تبا"


def test_auto_mode_follows_terminal(monkeypatch):
    monkeypatch.setenv("RECEIPT_CONSOLE_RTL", "auto")
    monkeypatch.setenv("TERM_PROGRAM", "vscode")
    assert console.rtl_enabled()


def test_wrap_splits_before_converting(monkeypatch):
    monkeypatch.setenv("RECEIPT_CONSOLE_RTL", "on")
    monkeypatch.setattr(console, "_converter", lambda: (lambda text: f"<{text}>"))
    lines = console.wrap_display("كلمة " * 30, width=20)
    assert len(lines) > 1
    assert all(line.startswith("<") and line.endswith(">") and len(line) <= 22 for line in lines)
