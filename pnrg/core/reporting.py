from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def ensure_output_dir(out_dir: str | Path) -> Path:
    path = Path(out_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_thresholds_json(out_dir: str | Path, thresholds: dict[str, Any]) -> Path:
    path = ensure_output_dir(out_dir) / "thresholds.json"
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(thresholds, handle, indent=2, ensure_ascii=False)
    return path


def write_summary_metrics_csv(out_dir: str | Path, rows: list[dict[str, Any]]) -> Path:
    path = ensure_output_dir(out_dir) / "summary_metrics.csv"
    if not rows:
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write("")
        return path

    transformed_rows = [_to_paper_row(row) for row in rows]
    fieldnames = _ordered_fieldnames(transformed_rows)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in transformed_rows:
            writer.writerow(row)
    return path


def write_summary_report_json(out_dir: str | Path, report: dict[str, Any]) -> Path:
    path = ensure_output_dir(out_dir) / "summary_report.json"
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
    return path


def _split_metric(metric_key: str) -> tuple[str, str]:
    if "_" not in metric_key:
        return "Unknown", metric_key
    view, readout = metric_key.split("_", 1)
    return view, readout


def _format_percent(value: Any) -> str:
    return f"{float(value) * 100.0:.2f}"


def _layers_text(value: Any) -> str:
    if isinstance(value, list):
        return ",".join(str(item) for item in value)
    return str(value)


def _probe_text(value: Any) -> str:
    if isinstance(value, list):
        return ",".join(_probe_text(item) for item in value)
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.4f}".rstrip("0").rstrip(".")
    if value is None:
        return ""
    return str(value)


def _to_paper_row(row: dict[str, Any]) -> dict[str, Any]:
    metric_key = str(row.get("metric", ""))
    base = {
        "Model": row.get("model", ""),
        "Attack": row.get("attack", ""),
        "ProbeMode": row.get("probe_mode", ""),
        "BaselineProbe": _probe_text(row.get("baseline_probe", "")),
        "ProbeValues": _probe_text(row.get("selected_probes", "")),
        "Sigma": row.get("sigma_factor", ""),
        "MetricKey": metric_key,
    }

    if row.get("mode") == "benchmark":
        base.update(
            {
                "Acc(%)": _format_percent(row.get("acc", 0.0)),
                "AUROC(%)": _format_percent(row.get("auroc", 0.0)),
                "TPR(%)": _format_percent(row.get("tpr", 0.0)),
                "TNR(%)": _format_percent(row.get("tnr", 0.0)),
                "FPR(%)": _format_percent(row.get("fpr", 0.0)),
                "FNR(%)": _format_percent(row.get("fnr", 0.0)),
                "TopLayer": row.get("top_layer", -1),
                "TopProbe": _probe_text(row.get("top_probe", "")),
                "HighSideCount": row.get("high_count", 0),
                "LowSideCount": row.get("low_count", 0),
            }
        )
        return base

    base.update(
        {
            "AlarmRate(%)": _format_percent(row.get("alarm_rate", 0.0)),
            "AlarmCount": row.get("alarm_count", 0),
            "MeanRisk": f"{float(row.get('mean_risk', 0.0)):.4f}",
            "HighSideCount": row.get("high_count", 0),
            "LowSideCount": row.get("low_count", 0),
        }
    )
    return base


def _ordered_fieldnames(rows: list[dict[str, Any]]) -> list[str]:
    if not rows:
        return []

    common_prefix = [
        "Model",
        "Attack",
        "ProbeMode",
        "BaselineProbe",
        "ProbeValues",
        "Sigma",
        "MetricKey",
    ]
    benchmark_fields = [
        "Acc(%)",
        "AUROC(%)",
        "TPR(%)",
        "TNR(%)",
        "FPR(%)",
        "FNR(%)",
        "TopLayer",
        "TopProbe",
        "HighSideCount",
        "LowSideCount",
    ]
    deploy_fields = [
        "AlarmRate(%)",
        "AlarmCount",
        "MeanRisk",
        "HighSideCount",
        "LowSideCount",
    ]

    row_keys = {field for row in rows for field in row.keys()}
    ordered: list[str] = []
    for field in common_prefix + benchmark_fields + deploy_fields:
        if field in row_keys and field not in ordered:
            ordered.append(field)

    for field in row_keys:
        if field not in ordered:
            ordered.append(field)

    return ordered
