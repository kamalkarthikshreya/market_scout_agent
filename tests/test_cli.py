import json

import pytest

from talent_market_scout.cli import generate_sample_outputs, main, run_live_samples


def test_offline_samples_record_provenance_and_question_answers(tmp_path):
    outputs = generate_sample_outputs(tmp_path)

    assert len(outputs) == 2
    clear_dir = tmp_path / "clear_request"
    ambiguous_dir = tmp_path / "ambiguous_request"
    for folder in (clear_dir, ambiguous_dir):
        assert (folder / "market_brief.json").is_file()
        assert (folder / "market_brief.md").is_file()
        assert (folder / "questions.md").is_file()
        assert "Synthetic fixture" in (folder / "provenance.md").read_text(encoding="utf-8")
        report = json.loads((folder / "market_brief.json").read_text(encoding="utf-8"))
        assert any(
            "Illustrative synthetic data" in item
            for item in report["run_notes"]["limitations"]
        )

    assert "No clarification questions" in (clear_dir / "questions.md").read_text(encoding="utf-8")
    ambiguous_questions = (ambiguous_dir / "questions.md").read_text(encoding="utf-8")
    assert "What kind of Engineer" in ambiguous_questions
    assert "Backend Engineer" in ambiguous_questions
    assert "Austin, TX" in ambiguous_questions


def test_live_samples_refuse_to_write_without_adzuna_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv("ADZUNA_APP_ID", raising=False)
    monkeypatch.delenv("ADZUNA_APP_KEY", raising=False)
    monkeypatch.chdir(tmp_path)

    with pytest.raises(RuntimeError, match="require ADZUNA_APP_ID"):
        run_live_samples(tmp_path / "samples")

    assert not (tmp_path / "samples").exists()


def test_live_samples_cli_fails_clearly_without_keys(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ADZUNA_APP_ID", raising=False)
    monkeypatch.delenv("ADZUNA_APP_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["talent-market-scout", "--live-samples"])

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 2
    assert "Live samples require ADZUNA_APP_ID and ADZUNA_APP_KEY" in capsys.readouterr().err
    assert not (tmp_path / "samples").exists()
