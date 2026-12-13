from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np


VALID_RULES = {"upper", "lower", "two_sided"}
CALIBRATION_TRIM_PERCENT = 6


def _normalize_rule(raw_rule: str | None) -> str:
    if raw_rule is None:
        return "two_sided"
    rule = str(raw_rule).strip().lower()
    if rule not in VALID_RULES:
        raise ValueError(f"Unsupported metric rule: {raw_rule}")
    return rule


def resolve_metric_rule(metric_name: str, metric_rules: dict[str, str] | None = None) -> str:
    if metric_name.endswith("_UAS") or metric_name == "UAS":
        return "upper"

    rules = metric_rules or {}
    if metric_name in rules:
        return _normalize_rule(rules[metric_name])

    if "_" in metric_name:
        view, readout = metric_name.split("_", 1)
        if view == "Anchor":
            ext_key = f"Ext_{readout}"
            if ext_key in rules:
                return _normalize_rule(rules[ext_key])
        if readout in rules:
            return _normalize_rule(rules[readout])

    return "two_sided"


def _trim_calibration_values(values: np.ndarray) -> np.ndarray:
    """Discard the highest floor(6*n/100) scores, retaining all for n < 17."""
    sorted_values = np.sort(np.asarray(values, dtype=np.float64))
    trim_count = sorted_values.size * CALIBRATION_TRIM_PERCENT // 100
    if trim_count == 0:
        return sorted_values
    return sorted_values[:-trim_count]


def build_uas_context(
    reference_results: list[dict[str, dict[int | float, float]]],
    selected_probe_values: list[int | float],
    metric_rules: dict[str, str] | None = None,
) -> dict[str, dict[int | float, dict[str, float | str]]]:
    context: dict[str, dict[int | float, dict[str, float | str]]] = {}

    for view in ("Int", "Ext", "Anchor"):
        mse_key = f"{view}_MSE"
        clip_key = f"{view}_CLIP"
        if not reference_results or mse_key not in reference_results[0] or clip_key not in reference_results[0]:
            continue

        context[f"{view}_UAS"] = {}
        for probe_value in selected_probe_values:
            mse_values = np.asarray(
                [sample[mse_key][probe_value] for sample in reference_results if probe_value in sample[mse_key]],
                dtype=np.float64,
            )
            clip_values = np.asarray(
                [sample[clip_key][probe_value] for sample in reference_results if probe_value in sample[clip_key]],
                dtype=np.float64,
            )
            if mse_values.size == 0 or clip_values.size == 0:
                continue

            mse_values = _trim_calibration_values(mse_values)
            clip_values = _trim_calibration_values(clip_values)

            context[f"{view}_UAS"][probe_value] = {
                "mse_mu": float(np.mean(mse_values)),
                "mse_std": float(np.std(mse_values)),
                "mse_rule": resolve_metric_rule(mse_key, metric_rules),
                "clip_mu": float(np.mean(clip_values)),
                "clip_std": float(np.std(clip_values)),
                "clip_rule": resolve_metric_rule(clip_key, metric_rules),
            }

    return context


def augment_results_with_uas(
    raw_results: list[dict[str, dict[int | float, float]]],
    selected_probe_values: list[int | float],
    uas_context: dict[str, dict[int | float, dict[str, float | str]]],
) -> list[dict[str, dict[int | float, float]]]:
    augmented_results: list[dict[str, dict[int | float, float]]] = []

    for sample in raw_results:
        augmented = {
            metric_key: {probe_value: float(score) for probe_value, score in probe_scores.items()}
            for metric_key, probe_scores in sample.items()
        }
        for uas_key, probe_context in uas_context.items():
            view = uas_key.split("_", 1)[0]
            mse_key = f"{view}_MSE"
            clip_key = f"{view}_CLIP"
            if mse_key not in sample or clip_key not in sample:
                continue

            uas_scores: dict[int | float, float] = {}
            for probe_value in selected_probe_values:
                if probe_value not in probe_context:
                    continue
                if probe_value not in sample[mse_key] or probe_value not in sample[clip_key]:
                    continue

                stats = probe_context[probe_value]
                mse_component = _directional_component(
                    sample[mse_key][probe_value],
                    float(stats["mse_mu"]),
                    float(stats["mse_std"]),
                    str(stats["mse_rule"]),
                )
                clip_component = _directional_component(
                    sample[clip_key][probe_value],
                    float(stats["clip_mu"]),
                    float(stats["clip_std"]),
                    str(stats["clip_rule"]),
                )
                uas_scores[probe_value] = float(np.sqrt(mse_component ** 2 + clip_component ** 2))

            if uas_scores:
                augmented[uas_key] = uas_scores

        augmented_results.append(augmented)

    return augmented_results


def _directional_component(score: float, mu: float, std: float, rule: str) -> float:
    safe_std = std if std > 0 else 1e-8
    if rule == "upper":
        return max(0.0, (score - mu) / safe_std)
    if rule == "lower":
        return max(0.0, (mu - score) / safe_std)
    return abs(score - mu) / safe_std


def calibrate_thresholds(
    calibration_results: list[dict[str, dict[int | float, float]]],
    sigma_factor: float,
    selected_probe_values: list[int | float],
    metric_rules: dict[str, str] | None = None,
) -> dict[str, dict[int | float, dict[str, float | str]]]:
    collector: dict[str, dict[int | float, list[float]]] = defaultdict(lambda: defaultdict(list))
    for sample_result in calibration_results:
        for metric_name, layer_scores in sample_result.items():
            for probe_value, score in layer_scores.items():
                collector[metric_name][probe_value].append(score)

    thresholds: dict[str, dict[int | float, dict[str, float | str]]] = {}
    for metric_name, layers_data in collector.items():
        thresholds[metric_name] = {}
        rule = resolve_metric_rule(metric_name, metric_rules)
        for probe_value in selected_probe_values:
            values = np.asarray(layers_data[probe_value], dtype=np.float64)
            calibration_count = int(values.size)
            values = _trim_calibration_values(values)
            mu = float(np.mean(values))
            std = float(np.std(values))
            thresholds[metric_name][probe_value] = {
                "mu": mu,
                "std": std,
                "lower": mu - sigma_factor * std,
                "upper": mu + sigma_factor * std,
                "sigma_factor": sigma_factor,
                "rule": rule,
                "calibration_count": calibration_count,
                "trimmed_count": int(values.size),
                "trim_count": calibration_count - int(values.size),
                "trim_percent": CALIBRATION_TRIM_PERCENT,
                "trim_side": "upper",
                "trim_rounding": "floor",
            }

    return thresholds


def evaluate_sample(
    raw_scores: dict[str, dict[int | float, float]],
    thresholds: dict[str, dict[int | float, dict[str, float | str]]],
    selected_probe_values: list[int | float],
    metric_rules: dict[str, str] | None = None,
) -> tuple[dict[str, dict[str, Any]], float]:
    decisions: dict[str, dict[str, Any]] = {}
    overall_risk = 0.0

    for metric_name, layer_scores in raw_scores.items():
        anomalies: list[dict[str, Any]] = []
        rule = resolve_metric_rule(metric_name, metric_rules)
        auc_score = max(
            _oriented_auc_score(
                float(layer_scores[probe_value]),
                thresholds[metric_name][probe_value],
                rule,
            )
            for probe_value in selected_probe_values
        )
        for probe_value in selected_probe_values:
            score = layer_scores[probe_value]
            threshold = thresholds[metric_name][probe_value]
            std = threshold["std"] if threshold["std"] > 0 else 1e-8

            if rule in {"lower", "two_sided"} and score < threshold["lower"]:
                deviation = (threshold["lower"] - score) / std
                anomalies.append(
                    {
                        "probe_value": probe_value,
                        "score": score,
                        "side": "low",
                        "deviation_std": deviation,
                    }
                )
            elif rule in {"upper", "two_sided"} and score > threshold["upper"]:
                deviation = (score - threshold["upper"]) / std
                anomalies.append(
                    {
                        "probe_value": probe_value,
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
                "probe_value": best["probe_value"],
                "layer": best["probe_value"],
                "score": float(best["score"]),
                "side": best["side"],
                "risk": float(best["deviation_std"]),
                "auc_score": float(auc_score),
                "anomaly_count": len(anomalies),
                "rule": rule,
            }
        else:
            decisions[metric_name] = {
                "pred": False,
                "probe_value": None,
                "layer": -1,
                "score": 0.0,
                "side": "none",
                "risk": 0.0,
                "auc_score": float(auc_score),
                "anomaly_count": 0,
                "rule": rule,
            }

    return decisions, overall_risk


def _oriented_auc_score(score: float, threshold: dict[str, float | str], rule: str) -> float:
    if rule == "upper":
        return float(score)
    if rule == "lower":
        return -float(score)
    std = float(threshold["std"]) if float(threshold["std"]) > 0 else 1e-8
    return abs(float(score) - float(threshold["mu"])) / std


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
        probe_hits: dict[Any, int] = defaultdict(int)
        metric_scores: list[float] = []
        metric_labels: list[int] = []
        for decision, _ in clean_decisions:
            metric_scores.append(float(decision[metric_name]["auc_score"]))
            metric_labels.append(0)
            if decision[metric_name]["pred"]:
                fp += 1
                if decision[metric_name]["side"] in {"low", "high"}:
                    side_counts[metric_name][decision[metric_name]["side"]] += 1
            else:
                tn += 1
        for decision, _ in backdoor_decisions:
            metric_scores.append(float(decision[metric_name]["auc_score"]))
            metric_labels.append(1)
            if decision[metric_name]["pred"]:
                tp += 1
                probe_hits[decision[metric_name]["probe_value"]] += 1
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
        auroc = _compute_binary_auroc(metric_scores, metric_labels)
        top_probe = None
        if probe_hits:
            top_probe = max(probe_hits.items(), key=lambda item: item[1])[0]

        summary_rows.append(
            {
                "metric": metric_name,
                "mode": "benchmark",
                "acc": round(acc, 6),
                "tpr": round(tpr, 6),
                "tnr": round(tnr, 6),
                "fpr": round(fpr, 6),
                "fnr": round(fnr, 6),
                "auroc": round(auroc, 6),
                "tp": tp,
                "tn": tn,
                "fp": fp,
                "fn": fn,
                "top_probe": top_probe,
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
        "metric_auroc": {row["metric"]: row["auroc"] for row in summary_rows},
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


def _compute_binary_auroc(scores: list[float], labels: list[int]) -> float:
    scores_arr = np.asarray(scores, dtype=np.float64)
    labels_arr = np.asarray(labels, dtype=np.int64)
    n = scores_arr.size
    if n == 0:
        return 0.0

    n_pos = int(np.sum(labels_arr == 1))
    n_neg = int(np.sum(labels_arr == 0))
    if n_pos == 0 or n_neg == 0:
        return 0.5

    order = np.argsort(scores_arr, kind="mergesort")
    sorted_scores = scores_arr[order]
    ranks = np.empty(n, dtype=np.float64)

    start = 0
    while start < n:
        end = start + 1
        while end < n and sorted_scores[end] == sorted_scores[start]:
            end += 1
        avg_rank = ((start + 1) + end) / 2.0
        ranks[order[start:end]] = avg_rank
        start = end

    pos_rank_sum = float(np.sum(ranks[labels_arr == 1]))
    auc = (pos_rank_sum - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)
    return float(auc)
