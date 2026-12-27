"""Landmark fingerprints for mono audio sampled at 16 kHz."""

import numpy as np
from scipy.ndimage import maximum_filter

from Spectrogram import magnitude_db, stft

SAMPLE_RATE = 16_000
HOP_LENGTH = 256
FRAME_LENGTH = 1024
VERSION = "landmarks-v1"


def spectrogram(audio):
    return magnitude_db(stft(audio, FRAME_LENGTH, HOP_LENGTH))


def peaks(levels):
    """Return frame and frequency-bin arrays in chronological order."""
    local_maxima = levels == maximum_filter(levels, size=(9, 7), mode="nearest")
    # Suppress weak peaks and exclude bins outside approximately 94 Hz–5 kHz.
    eligible = (
        local_maxima & (levels >= -40)
        & (levels > np.median(levels, axis=0) + 12)
    )
    eligible[:6] = False
    eligible[321:] = False
    return np.where(eligible.T)


def fingerprint(audio):
    """Yield distinct ((anchor bin, target bin, frame delta), anchor frame)."""
    frames, bins = peaks(spectrogram(audio))
    for frame, frequency in zip(frames, bins):
        start = frames.searchsorted(frame + 2)
        stop = frames.searchsorted(frame + 48, side="right")
        targets = [
            (int(target_bin), int(target_frame - frame))
            for target_frame, target_bin in zip(frames[start:stop], bins[start:stop])
            if abs(int(target_bin) - int(frequency)) <= 96
        ]
        for target_bin, delta in targets[:8]:
            yield (int(frequency), target_bin, delta), int(frame)
