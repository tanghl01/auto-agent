"""Table generator — produce LaTeX and HTML tables for academic papers."""

import logging
from typing import Any

logger = logging.getLogger(__name__)


class TableGenerator:
    """Generate professional academic tables.
    
    Supports:
    - LaTeX tables (booktabs style)
    - HTML tables
    - CSV export
    - Statistical summary tables
    - Comparison tables with significance markers
    """

    def __init__(self, cfg: dict[str, Any] | None = None):
        self.cfg = cfg or {}

    def is_available(self) -> bool:
        return True

    def generate_latex_table(
        self,
        headers: list[str],
        rows: list[list[Any]],
        caption: str = "",
        label: str = "",
        booktabs: bool = True,
        centered: bool = True,
        position: str = "htbp",
    ) -> str:
        """Generate a LaTeX table with optional booktabs styling."""
        lines = []
        
        if caption:
            lines.append(f"\\begin{{table}}[{position}]")
        else:
            lines.append("\\begin{table}[htbp]")
            
        if centered:
            lines.append("\\centering")
            
        if caption:
            lines.append(f"\\caption{{{caption}}}")
            if label:
                lines.append(f"\\label{{{label}}}")
                
        lines.append("\\begin{tabular}" + "{" + "l" * len(headers) + "}")
        
        if booktabs:
            lines.append("\\toprule")
            
        lines.append(" & ".join(headers) + " \\\\")
        
        if booktabs:
            lines.append("\\midrule")
            
        for row in rows:
            formatted = [self._format_cell(cell) for cell in row]
            lines.append(" & ".join(formatted) + " \\\\")
            
        if booktabs:
            lines.append("\\bottomrule")
            
        lines.append("\\end{tabular}")
        lines.append("\\end{table}")
        
        return "\n".join(lines)

    def generate_comparison_table(
        self,
        methods: list[str],
        metrics: list[str],
        values: dict[str, dict[str, float]],
        caption: str = "",
        label: str = "",
        best_values: dict[str, str] | None = None,
        significance: dict[tuple[str, str], str] | None = None,
    ) -> str:
        """Generate a comparison table with best values highlighted and significance markers."""
        headers = ["Method"] + metrics
        rows = []
        
        for method in methods:
            row = [method]
            for metric in metrics:
                val = values.get(method, {}).get(metric)
                if val is not None:
                    cell = f"{val:.4f}"
                    key = (method, metric)
                    if best_values and best_values.get(metric) == method:
                        cell = f"\\textbf{{{cell}}}"
                    if significance and significance.get(key):
                        cell = f"{cell}{significance[key]}"
                    row.append(cell)
                else:
                    row.append("-")
            rows.append(row)
            
        return self.generate_latex_table(headers, rows, caption, label)

    def generate_summary_table(
        self,
        data: dict[str, Any],
        caption: str = "",
        label: str = "",
    ) -> str:
        """Generate a summary statistics table."""
        headers = ["Metric", "Value"]
        rows = []
        
        for key, value in data.items():
            if isinstance(value, float):
                rows.append([key, f"{value:.4f}"])
            else:
                rows.append([key, str(value)])
                
        return self.generate_latex_table(headers, rows, caption, label)

    def generate_ablation_table(
        self,
        variants: list[dict[str, Any]],
        base_name: str = "Baseline",
        caption: str = "",
        label: str = "",
    ) -> str:
        """Generate an ablation study table showing relative changes."""
        if not variants:
            return ""
            
        headers = ["Variant"] + list(variants[0].keys())[1:]
        rows = []
        
        base_metrics = variants[0] if variants else {}
        
        for variant in variants:
            row = [variant.get("name", "Variant")]
            for key in headers[1:]:
                val = variant.get(key)
                if val is not None and key in base_metrics:
                    base_val = base_metrics.get(key)
                    if base_val and base_val != 0:
                        change = ((val - base_val) / base_val) * 100
                        sign = "+" if change > 0 else ""
                        row.append(f"{val:.4f} ({sign}{change:.1f}\\%)")
                    else:
                        row.append(f"{val:.4f}")
                else:
                    row.append(str(val) if val is not None else "-")
            rows.append(row)
            
        return self.generate_latex_table(headers, rows, caption, label)

    def generate_html_table(
        self,
        headers: list[str],
        rows: list[list[Any]],
        caption: str = "",
        class_name: str = "table",
    ) -> str:
        """Generate an HTML table."""
        lines = ['<table class="' + class_name + '">']
        
        if caption:
            lines.append(f"<caption>{caption}</caption>")
            
        lines.append("<thead><tr>")
        for h in headers:
            lines.append(f"<th>{h}</th>")
        lines.append("</tr></thead>")
        
        lines.append("<tbody>")
        for row in rows:
            lines.append("<tr>")
            for cell in row:
                lines.append(f"<td>{self._format_cell(cell)}</td>")
            lines.append("</tr>")
        lines.append("</tbody>")
        
        lines.append("</table>")
        return "\n".join(lines)

    def generate_csv(
        self,
        headers: list[str],
        rows: list[list[Any]],
    ) -> str:
        """Generate CSV output."""
        lines = [",".join(headers)]
        for row in rows:
            lines.append(",".join(str(self._format_cell(cell)) for cell in row))
        return "\n".join(lines)

    def _format_cell(self, value: Any) -> str:
        """Format a cell value for display."""
        if value is None:
            return "-"
        if isinstance(value, bool):
            return "Yes" if value else "No"
        if isinstance(value, float):
            return f"{value:.4f}"
        if isinstance(value, int):
            return str(value)
        return str(value)


class LatexTableFormatter:
    """Utility class for LaTeX table formatting."""

    @staticmethod
    def wrap_multicolumn(n: int, content: str, align: str = "c") -> str:
        return f"\\multicolumn{{{n}}}{{{align}}}{{{content}}}"

    @staticmethod
    def wrap_begin_table(caption: str = "", label: str = "", position: str = "htbp") -> str:
        lines = [f"\\begin{{table}}[{position}]", "\\centering"]
        if caption:
            lines.append(f"\\caption{{{caption}}}")
        if label:
            lines.append(f"\\label{{{label}}}")
        return "\n".join(lines)

    @staticmethod
    def wrap_end_table() -> str:
        return "\\end{table}"

    @staticmethod
    def make_column_spec(columns: list[str]) -> str:
        """Create column specification: l, c, r, or p{width}."""
        return "".join(columns)

    @staticmethod
    def add_table_notes(notes: list[str]) -> str:
        """Add table notes using threeparttable or similar."""
        if not notes:
            return ""
        lines = ["\\begin{tablenotes}", "\\item"]
        lines.append("\\begin{itemize}")
        for note in notes:
            lines.append(f"\\item {note}")
        lines.append("\\end{itemize}")
        lines.append("\\end{tablenotes}")
        return "\n".join(lines)
