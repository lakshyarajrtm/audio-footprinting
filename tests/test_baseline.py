import json

import numpy as np
import pytest
import soundfile as sf
from scipy.signal import stft as scipy_stft

from evaluate import evaluate, mix_at_snr
from fingerprint import SAMPLE_RATE, fingerprint
from index import build_index
from Parser import load_audio
from recognize import recognize
from Spectrogram import magnitude_db, stft


def test_stft_matches_scipy():
    time = np.arange(4096) / SAMPLE_RATE
    signal = np.sin(2 * np.pi * 440 * time)
    window = np.hanning(1024).astype(np.float32)
    frequencies, _, expected = scipy_stft(
        signal, fs=SAMPLE_RATE, window=window, nperseg=1024,
        noverlap=768, boundary=None, padded=False,
    )
    actual = stft(signal)
    np.testing.assert_allclose(actual / window.sum(), expected, atol=1e-7)
    assert frequencies[np.argmax(np.abs(actual[:, 0]))] == 437.5
    np.testing.assert_array_equal(magnitude_db(stft(np.zeros(12))), -80)


def test_load_stereo_at_target_rate(tmp_path):
    path = tmp_path / "stereo.wav"
    sf.write(path, np.full((800, 2), 0.3), 8000)
    audio, rate = load_audio(path)
    assert rate == SAMPLE_RATE
    assert audio.shape == (1600,)
    assert audio.dtype == np.float32
    np.testing.assert_allclose(audio[160:-160], 0.3, atol=1e-3)


def signal_fixture(seed):
    """Independent random test tones with short tapered envelopes."""
    rng = np.random.default_rng(seed)
    signal = np.zeros(8 * SAMPLE_RATE, dtype=np.float32)
    length = 2048
    t = np.arange(length) / SAMPLE_RATE
    envelope = np.hanning(length)
    for start in range(0, len(signal) - length, 600):
        frequency = rng.uniform(180, 4600)
        signal[start:start + length] += 0.2 * envelope * np.sin(2 * np.pi * frequency * t)
    return signal


@pytest.fixture(scope="module")
def catalogue(tmp_path_factory):
    root = tmp_path_factory.mktemp("baseline")
    sources = root / "catalogue"
    sources.mkdir()
    for seed in range(100):
        sf.write(sources / f"{seed}.wav", signal_fixture(seed), SAMPLE_RATE, subtype="FLOAT")
    database = root / "catalogue.sqlite"
    assert build_index(sources, database) == 100
    return root, database


def test_catalogue_and_rejection(catalogue):
    _, database = catalogue
    for seed in (0, 3, 7, 13, 17, 25, 42, 59, 81, 99):
        start = SAMPLE_RATE + 73
        audio = signal_fixture(seed)[start:start + 5 * SAMPLE_RATE]
        assert list(fingerprint(audio)) == list(fingerprint(audio))
        result = recognize(database, audio)
        assert result["track"] == f"{seed}.wav"
        assert result["offset_seconds"] == pytest.approx(start / SAMPLE_RATE, abs=0.032)
    assert recognize(database, signal_fixture(1234))["track"] is None
    assert recognize(database, np.zeros(SAMPLE_RATE))["track"] is None


def test_manifest_with_noise(catalogue):
    root, database = catalogue
    noise = np.random.default_rng(11).normal(0, 0.1, 8 * SAMPLE_RATE).astype(np.float32)
    sf.write(root / "noise.wav", noise, SAMPLE_RATE, subtype="FLOAT")
    manifest = root / "queries.jsonl"
    cases = [
        {
            "source": "catalogue/17.wav", "expected_track": "17.wav",
            "duration_seconds": 5, "offset_seconds": 1.03125,
            "noise": "noise.wav", "snr_db": 0, "seed": 13,
        },
        {"source": "noise.wav", "expected_track": None, "duration_seconds": 5},
    ]
    manifest.write_text("".join(json.dumps(case) + "\n" for case in cases))
    report = evaluate(database, manifest)
    assert [query["outcome"] for query in report["queries"]] == [
        "correct_identification", "correct_rejection",
    ]
    assert report["summary"][0]["true_identification_rate"] == 1
    assert report["summary"][1]["false_acceptance_rate"] == 0
    assert report["queries"][0]["case"]["noise_offset_seconds"] == evaluate(
        database, manifest
    )["queries"][0]["case"]["noise_offset_seconds"]
    signal = signal_fixture(5)
    residual = mix_at_snr(signal, noise, -5) - signal
    assert 10 * np.log10(np.mean(signal ** 2) / np.mean(residual ** 2)) == pytest.approx(-5)
