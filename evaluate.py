"""Evaluate a JSONL query manifest against a fixed catalogue."""

from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np

from fingerprint import SAMPLE_RATE
from Parser import load_audio
from recognize import recognize


def excerpt(audio, offset, duration):
    if not math.isfinite(offset) or offset < 0:
        raise ValueError("offset_seconds must be finite and nonnegative")
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("duration_seconds must be finite and positive")
    start = round(offset * SAMPLE_RATE)
    length = round(duration * SAMPLE_RATE)
    if not length or start + length > audio.size:
        raise ValueError("Requested excerpt does not fit in the recording")
    return audio[start:start + length]


def mix_at_snr(signal, noise, snr_db):
    signal_power = np.mean(np.square(signal, dtype=np.float64))
    noise_power = np.mean(np.square(noise, dtype=np.float64))
    if not math.isfinite(snr_db) or not signal_power or not noise_power:
        raise ValueError("SNR mixing requires finite SNR and nonzero signal and noise")
    scale = math.sqrt(signal_power / noise_power) * 10 ** (-snr_db / 20)
    return signal + noise * scale


def evaluate(database, manifest, **thresholds):
    manifest = Path(manifest)
    groups = defaultdict(Counter)
    results = []
    for line_number, line in enumerate(manifest.read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            case = json.loads(line)
            expected = case["expected_track"]
            if expected is not None and not isinstance(expected, str):
                raise ValueError("expected_track must be a catalogue path or null")
            duration = float(case["duration_seconds"])
            offset = float(case.get("offset_seconds", 0))
            source, _ = load_audio(manifest.parent / case["source"])
            query = excerpt(source, offset, duration)
            snr = case.get("snr_db")
            if case.get("noise") is not None:
                if snr is None:
                    raise ValueError("A noise file requires snr_db")
                noise, _ = load_audio(manifest.parent / case["noise"])
                if "noise_offset_seconds" in case:
                    noise_offset = float(case["noise_offset_seconds"])
                else:
                    valid_starts = noise.size - query.size + 1
                    if valid_starts <= 0:
                        raise ValueError("Noise recording is shorter than the query")
                    generator = np.random.default_rng(int(case["seed"]))
                    noise_offset = int(generator.integers(valid_starts)) / SAMPLE_RATE
                query = mix_at_snr(query, excerpt(noise, noise_offset, duration), float(snr))
                case["noise_offset_seconds"] = noise_offset
            elif snr is not None:
                raise ValueError("snr_db requires a noise file")
            started = perf_counter()
            prediction = recognize(database, query, **thresholds)
            latency_ms = (perf_counter() - started) * 1000
        except (KeyError, TypeError, ValueError, RuntimeError, OSError) as error:
            raise ValueError(f"{manifest}:{line_number}: {error}") from error

        actual = prediction["track"]
        if expected is None:
            outcome = "correct_rejection" if actual is None else "false_acceptance"
        elif actual == expected:
            outcome = "correct_identification"
        else:
            outcome = "known_rejection" if actual is None else "incorrect_identification"

        groups[duration, snr, case.get("condition", "mixed" if snr is not None else "clean")][outcome] += 1
        results.append({
            "case": case, "prediction": prediction, "outcome": outcome,
            "latency_ms": latency_ms,
        })

    if not results:
        raise ValueError("The manifest contains no queries")

    summary = []
    for (duration, snr, condition), counts in groups.items():
        known = sum(counts[key] for key in (
            "correct_identification", "incorrect_identification", "known_rejection"
        ))
        unknown = counts["correct_rejection"] + counts["false_acceptance"]
        summary.append({
            "duration_seconds": duration, "snr_db": snr, "condition": condition,
            "counts": dict(counts), "known_queries": known, "unknown_queries": unknown,
            "true_identification_rate": counts["correct_identification"] / known if known else None,
            "false_acceptance_rate": counts["false_acceptance"] / unknown if unknown else None,
        })
    return {
        "database": str(database), "index_bytes": Path(database).stat().st_size,
        "manifest": str(manifest), "thresholds": thresholds, "summary": summary, "queries": results,
    }
