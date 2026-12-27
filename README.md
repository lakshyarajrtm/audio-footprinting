# Noise-Robust Audio Recognition

A Python baseline for identifying short audio excerpts against a local catalogue and rejecting queries with insufficient matching evidence. It implements landmark fingerprinting inspired by Avery Wang’s [An Industrial-Strength Audio Search Algorithm](https://labrosa.ee.columbia.edu/~dpwe/papers/Wang03-shazam.pdf).

## Setup

Python 3.10 or newer is required.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Usage

Place WAV or MP3 recordings you’re authorized to use in `songs/`. The index scans the directory recursively and uses each relative filename as the track ID. Rebuilding replaces the database after the new catalogue has been built successfully.

```sh
python Main.py index songs catalogue.sqlite
python Main.py recognize catalogue.sqlite data/query.wav
python Main.py evaluate catalogue.sqlite data/queries.jsonl --output report.json
python Main.py plot data/query.wav spectrogram.png
python -m pytest -q
```

Recognition prints JSON. The `track` field is the accepted catalogue path or `null` for a rejected query. The result includes the strongest candidate, estimated alignment in seconds, winning and runner-up votes, and query fingerprint count. Coverage measures the share of query fingerprints voting for the candidate at its strongest alignment bin.

## Baseline

1. Decode to mono 16 kHz `float32` without waveform peak normalization.
2. Compute a Hann-windowed STFT using 1,024-sample frames and 256-sample hops. Convert magnitudes to relative dB with a −80 dB floor.
3. Select local spectral peaks from approximately 94 Hz to 5 kHz and pair each anchor with up to eight later peaks in its target zone.
4. Index each landmark key, `(anchor_frequency_bin, target_frequency_bin, delta_frames)`, with the catalogue track and anchor frame in SQLite.
5. Match landmark keys and vote for catalogue offsets. Combine votes within one frame of each offset and rank tracks by their strongest alignment.
6. Reject weak or ambiguous results using minimum votes, coverage, and winner-to-runner-up ratio. Defaults are 12 votes, 0.02 coverage, and a 1.5 ratio. Use the matching flags on both `recognize` and `evaluate` to try other thresholds.

## Evaluation

Use a JSONL manifest with paths relative to the manifest directory. Set `expected_track` to a catalogue-relative path for known audio or `null` for unknown audio. Specify a noise file and target SNR for mixed queries. Supply either a noise offset or a seed for reproducible noise selection.

```jsonl
{"source":"../songs/track.wav","expected_track":"track.wav","offset_seconds":12,"duration_seconds":5}
{"source":"../songs/track.wav","expected_track":"track.wav","offset_seconds":12,"duration_seconds":5,"noise":"crowd.wav","snr_db":-5,"seed":42,"condition":"crowd"}
{"source":"held-out.wav","expected_track":null,"offset_seconds":7,"duration_seconds":5,"condition":"unknown music"}
{"source":"crowd.wav","expected_track":null,"duration_seconds":5,"condition":"noise only"}
```

The report records the selected noise offsets, thresholds, per-query outcomes and latency, index size, and true identification and false acceptance rates grouped by duration, SNR, and condition. A rate is `null` when its group has no applicable queries.

For a music benchmark, build a fixed catalogue and generate 3-, 5-, and 10-second excerpts at clean, +10, +5, 0, −5, and −10 dB conditions. Include held-out songs, speech, environmental audio, and noise-only cases. Select thresholds on a validation manifest and evaluate the chosen settings on a separate test manifest with disjoint unknown tracks and noise recordings. Keep the manifests and threshold settings with your results.

The automated tests use a 100-recording synthetic catalogue to exercise decoding, STFT, offset recovery, rejection, and reproducible noise mixing. The project does not include a music catalogue or claim measured performance on one.
