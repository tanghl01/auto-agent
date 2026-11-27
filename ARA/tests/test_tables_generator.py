"""Tests for TableGenerator."""

import pytest

from ara.tools import tables_generator


def load_module():
    return tables_generator


class TestTableGenerator:
    def test_generate_latex_table_basic(self):
        module = load_module()
        tg = module.TableGenerator()

        headers = ["Method", "AURC", "Coverage"]
        rows = [["Method1", 0.0823, 0.845], ["Method2", 0.0756, 0.867]]

        result = tg.generate_latex_table(headers, rows)

        assert "\\begin{table}" in result
        assert "\\begin{tabular}" in result
        assert "Method & AURC & Coverage" in result
        assert "\\end{tabular}" in result
        assert "\\end{table}" in result

    def test_generate_latex_table_with_caption(self):
        module = load_module()
        tg = module.TableGenerator()

        headers = ["A", "B"]
        rows = [[1, 2]]

        result = tg.generate_latex_table(
            headers, rows, caption="Test caption", label="tab:test"
        )

        assert "caption{Test caption}" in result
        assert "label{tab:test}" in result

    def test_generate_latex_table_booktabs(self):
        module = load_module()
        tg = module.TableGenerator()

        headers = ["A", "B"]
        rows = [[1, 2]]

        result = tg.generate_latex_table(headers, rows, booktabs=True)

        assert "\\toprule" in result
        assert "\\midrule" in result
        assert "\\bottomrule" in result

    def test_generate_comparison_table(self):
        module = load_module()
        tg = module.TableGenerator()

        methods = ["Method1", "Method2"]
        metrics = ["aurc", "coverage"]
        values = {
            "Method1": {"aurc": 0.1, "coverage": 0.8},
            "Method2": {"aurc": 0.15, "coverage": 0.85},
        }
        best_values = {"aurc": "Method2", "coverage": "Method2"}

        result = tg.generate_comparison_table(methods, metrics, values, best_values=best_values)

        assert "\\textbf" in result

    def test_generate_latex_table_no_booktabs(self):
        module = load_module()
        tg = module.TableGenerator()

        headers = ["A", "B"]
        rows = [[1, 2]]

        result = tg.generate_latex_table(headers, rows, booktabs=False)

        assert "\\toprule" not in result

    def test_format_cell_float(self):
        module = load_module()
        tg = module.TableGenerator()

        assert tg._format_cell(0.123456) == "0.1235"
        assert tg._format_cell(1.0) == "1.0000"
        assert tg._format_cell(None) == "-"
        assert tg._format_cell(True) == "Yes"
        assert tg._format_cell(False) == "No"
        assert tg._format_cell(42) == "42"

    def test_generate_summary_table(self):
        module = load_module()
        tg = module.TableGenerator()

        data = {"Accuracy": 0.92, "F1": 0.88}

        result = tg.generate_summary_table(data)

        assert "Accuracy" in result
        assert "0.9200" in result

    def test_generate_csv(self):
        module = load_module()
        tg = module.TableGenerator()

        headers = ["A", "B"]
        rows = [[1, 2], [3, 4]]

        result = tg.generate_csv(headers, rows)

        assert result == "A,B\n1,2\n3,4"

    def test_generate_html_table(self):
        module = load_module()
        tg = module.TableGenerator()

        headers = ["A", "B"]
        rows = [[1, 2]]

        result = tg.generate_html_table(headers, rows)

        assert "<table" in result
        assert "<thead>" in result
        assert "<th>A</th>" in result

    def test_ablation_table(self):
        module = load_module()
        tg = module.TableGenerator()

        variants = [
            {"name": "Baseline", "aurc": 0.1, "coverage": 0.8},
            {"name": "+Feature1", "aurc": 0.12, "coverage": 0.85},
        ]

        result = tg.generate_ablation_table(variants)

        assert "Baseline" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
