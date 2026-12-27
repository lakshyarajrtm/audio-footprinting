"""Command-line interface for catalogue indexing, recognition, and evaluation."""

import argparse
import json
from pathlib import Path
import sqlite3

from evaluate import evaluate
from fingerprint import FRAME_LENGTH, HOP_LENGTH, SAMPLE_RATE, peaks, spectrogram
from index import build_index
from Parser import load_audio
from recognize import recognize


def plot_spectrogram(path, output):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    audio, _ = load_audio(path)
    levels = spectrogram(audio)
    frames, bins = peaks(levels)
    frame_seconds = HOP_LENGTH / SAMPLE_RATE
    bin_hz = SAMPLE_RATE / FRAME_LENGTH
    figure, axes = plt.subplots(figsize=(11, 5), layout="constrained")
    image = axes.imshow(
        levels, aspect="auto", origin="lower", vmin=-80, vmax=0,
        extent=(
            -0.5 * frame_seconds, (levels.shape[1] - 0.5) * frame_seconds,
            -0.5 * bin_hz, (levels.shape[0] - 0.5) * bin_hz,
        ),
    )
    axes.scatter(frames * frame_seconds, bins * bin_hz, s=3, c="white", alpha=0.65)
    axes.set(xlabel="Frame start (seconds)", ylabel="Frequency (Hz)", ylim=(0, 5000))
    figure.colorbar(image, ax=axes, label="Relative magnitude (dB)")
    with output.open("xb") as file:
        figure.savefig(file, format=output.suffix.lstrip(".").lower() or "png")
    plt.close(figure)
    return {"plot": str(output), "peaks": int(frames.size)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("index", help="Build a SQLite fingerprint catalogue")
    build.add_argument("catalogue", type=Path)
    build.add_argument("database", type=Path)
    query = commands.add_parser("recognize", help="Identify an audio excerpt")
    query.add_argument("database", type=Path)
    query.add_argument("audio", type=Path)
    experiment = commands.add_parser("evaluate", help="Run queries from a JSONL manifest")
    experiment.add_argument("database", type=Path)
    experiment.add_argument("manifest", type=Path)
    experiment.add_argument("--output", type=Path)

    plot = commands.add_parser("plot", help="Save a spectrogram with detected peaks")
    plot.add_argument("audio", type=Path)
    plot.add_argument("output", type=Path)

    for command in (query, experiment):
        command.add_argument("--min-votes", type=int, default=12)
        command.add_argument("--min-coverage", type=float, default=0.02)
        command.add_argument("--min-ratio", type=float, default=1.5)

    args = parser.parse_args()
    try:
        if args.command == "index":
            result = {"tracks": build_index(args.catalogue, args.database)}
        elif args.command == "plot":
            result = plot_spectrogram(args.audio, args.output)
        else:
            if args.min_votes < 1 or not 0 <= args.min_coverage <= 1:
                parser.error("min-votes must be positive and min-coverage must be in [0, 1]")
            if not 1 <= args.min_ratio < float("inf"):
                parser.error("min-ratio must be finite and at least 1")
            thresholds = {
                "min_votes": args.min_votes, "min_coverage": args.min_coverage,
                "min_ratio": args.min_ratio,
            }
            if args.command == "recognize":
                audio, _ = load_audio(args.audio)
                result = recognize(args.database, audio, **thresholds)
            else:
                result = evaluate(args.database, args.manifest, **thresholds)
                if args.output:
                    if args.output.resolve() in (args.manifest.resolve(), args.database.resolve()):
                        parser.error("output must differ from the manifest and database")
                    with args.output.open("x") as output:
                        json.dump(result, output, indent=2)
                        output.write("\n")
                    result = {"report": str(args.output), "queries": len(result["queries"])}
        print(json.dumps(result, indent=2))
    except (ValueError, RuntimeError, OSError, sqlite3.Error) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()
