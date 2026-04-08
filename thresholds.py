from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np


def calibrate_thresholds(
    calibration_results: list[dict[str, dict[int, float]]],
    sigma_factor: float,
    selected_layers: list[int],
) -> dict[str, dict[int, dict[str, float]]]:
    collector: dict[str, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    for sample_result in calibration_results:
        for metric_name, layer_scores in sample_result.items():
            for layer, score in layer_scores.items():
                collector[metric_name][layer].append(score)

    thresholds: dict[str, dict[int, dict[str, float]]] = {}
    for metric_name, layers_data in collector.items():
        thresholds[metric_name] = {}
        for layer in selected_layers:
            values = np.asarray(layers_data[layer], dtype=np.float64)
            mu = float(np.mean(values))
            std = float(np.std(values))
            thresholds[metric_name][layer] = {
                "mu": mu,
                "std": std,
                "lower": mu - sigma_factor * std,
                "upper": mu + sigma_factor * std,
                "sigma_factor": sigma_factor,
            }

    return thresholds


def evaluate_sample(
    raw_scores: dict[str, dict[int, float]],
    thresholds: dict[str, dict[int, dict[str, float]]],
    selected_layers: list[int],
) -> tuple[dict[str, dict[str, Any]], float]:
    decisions: dict[str, dict[str, Any]] = {}
    overall_risk = 0.0

    for metric_name, layer_scores in raw_scores.items():
        anomalies: list[dict[str, Any]] = []
        for layer in selected_layers:
            score = layer_scores[layer]
            threshold = thresholds[metric_name][layer]
            std = threshold["std"] if threshold["std"] > 0 else 1e-8

            if score < threshold["lower"]:
                deviation = (threshold["lower"] - score) / std
                anomalies.append(
                    {
                        "layer": layer,
                        "score": score,
                        "side": "low",
                        "deviation_std": deviation,
                    }
                )
            elif score > threshold["upper"]:
                deviation = (score - threshold["upper"]) / std
                anomalies.append(
                    {
                        "layer": layer,
                        "score": score,
                        "side": "high",
                        "deviation_std": deviation,
                    }
                )

        if anomalies:
            best = max(anomalies, key=lambda item: item["deviation_std"])
            overall_risk = max(overall_risk, float(best["deviation_std"]))
            decisions[metric_name] = {
                "pred": True,
                "layer": int(best["layer"]),
                "score": float(best["score"]),
                "side": best["side"],
                "risk": float(best["deviation_std"]),
                "anomaly_count": len(anomalies),
            }
        else:
            decisions[metric_name] = {
                "pred": False,
                "layer": -1,
                "score": 0.0,
                "side": "none",
                "risk": 0.0,
                "anomaly_count": 0,
            }

    return decisions, overall_risk


def summarize_benchmark_metrics(
    clean_decisions: list[tuple[dict[str, dict[str, Any]], float]],
    backdoor_decisions: list[tuple[dict[str, dict[str, Any]], float]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    metric_names = sorted(clean_decisions[0][0].keys()) if clean_decisions else []
    summary_rows: list[dict[str, Any]] = []
    side_counts: dict[str, dict[str, int]] = {
        metric_name: {"low": 0, "high": 0} for metric_name in metric_names
    }

    clean_risks = [risk for _, risk in clean_decisions]
    backdoor_risks = [risk for _, risk in backdoor_decisions]

    for metric_name in metric_names:
        tp = tn = fp = fn = 0
        layer_hits: dict[int, int] = defaultdict(int)
        for decision, _ in clean_decisions:
            if decision[metric_name]["pred"]:
                fp += 1
                if decision[metric_name]["side"] in {"low", "high"}:
                    side_counts[metric_name][decision[metric_name]["side"]] += 1
            else:
                tn += 1
        for decision, _ in backdoor_decisions:
            if decision[metric_name]["pred"]:
                tp += 1
                layer_hits[int(decision[metric_name]["layer"])] += 1
                if decision[metric_name]["side"] in {"low", "high"}:
                    side_counts[metric_name][decision[metric_name]["side"]] += 1
            else:
                fn += 1

        total_pos = max(len(backdoor_decisions), 1)
        total_neg = max(len(clean_decisions), 1)
        acc = (tp + tn) / (total_pos + total_neg)
        tpr = tp / total_pos
        tnr = tn / total_neg
        fpr = fp / total_neg
        fnr = fn / total_pos
        top_layer = -1
        if layer_hits:
            top_layer = max(layer_hits.items(), key=lambda item: item[1])[0]

        summary_rows.append(
            {
                "metric": metric_name,
                "mode": "benchmark",
                "acc": round(acc, 6),
                "tpr": round(tpr, 6),
                "tnr": round(tnr, 6),
                "fpr": round(fpr, 6),
                "fnr": round(fnr, 6),
                "tp": tp,
                "tn": tn,
                "fp": fp,
                "fn": fn,
                "top_layer": top_layer,
                "high_count": side_counts[metric_name]["high"],
                "low_count": side_counts[metric_name]["low"],
            }
        )

    report = {
        "overall_risk": {
            "clean_mean": float(np.mean(clean_risks)) if clean_risks else 0.0,
            "clean_max": float(np.max(clean_risks)) if clean_risks else 0.0,
            "backdoor_mean": float(np.mean(backdoor_risks)) if backdoor_risks else 0.0,
            "backdoor_max": float(np.max(backdoor_risks)) if backdoor_risks else 0.0,
        },
        "anomaly_side_counts": side_counts,
    }
    return summary_rows, report


def summarize_deploy_metrics(
    deploy_decisions: list[tuple[dict[str, dict[str, Any]], float]]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    metric_names = sorted(deploy_decisions[0][0].keys()) if deploy_decisions else []
    summary_rows: list[dict[str, Any]] = []
    risks = [risk for _, risk in deploy_decisions]
    side_counts: dict[str, dict[str, int]] = {
        metric_name: {"low": 0, "high": 0} for metric_name in metric_names
    }

    total_samples = max(len(deploy_decisions), 1)
    for metric_name in metric_names:
        alarm_count = 0
        metric_risks: list[float] = []
        for decision, _ in deploy_decisions:
            metric_decision = decision[metric_name]
            if metric_decision["pred"]:
                alarm_count += 1
                side_counts[metric_name][metric_decision["side"]] += 1
            metric_risks.append(float(metric_decision["risk"]))

        summary_rows.append(
            {
                "metric": metric_name,
                "mode": "deploy",
                "alarm_rate": round(alarm_count / total_samples, 6),
                "alarm_count": alarm_count,
                "mean_risk": round(float(np.mean(metric_risks)) if metric_risks else 0.0, 6),
                "high_count": side_counts[metric_name]["high"],
                "low_count": side_counts[metric_name]["low"],
            }
        )

    report = {
        "overall_risk": {
            "mean": float(np.mean(risks)) if risks else 0.0,
            "max": float(np.max(risks)) if risks else 0.0,
            "alarm_rate": float(sum(risk > 0 for risk in risks) / total_samples),
        },
        "anomaly_side_counts": side_counts,
    }
    return summary_rows, report

