from pathlib import Path

import librosa
import numpy as np


SUPPORTED_EXTENSIONS = {".wav", ".wave", ".mp3"}


def load_audio(
    file_path: str | Path,
    target_sample_rate: int = 16_000,
) -> tuple[np.ndarray, int|float]:
    """
    Decode a WAV or MP3 file.

    Returns:
        audio:
            One-dimensional mono float32 array, normally in [-1, 1].

        sample_rate:
            The output sample rate. This equals target_sample_rate.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Audio file not found: {path}")

    if not path.is_file():
        raise ValueError(f"Path is not a file: {path}")

    extension = path.suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported format {extension!r}. "
            f"Supported formats: {sorted(SUPPORTED_EXTENSIONS)}"
        )

    try:
        audio, sample_rate = librosa.load(
            path,
            sr=target_sample_rate,
            mono=True,
            dtype=np.float32,
        )
    except Exception as error:
        raise RuntimeError(f"Could not decode {path}: {error}") from error

    if audio.size == 0:
        raise ValueError(f"Audio file contains no samples: {path}")

    if not np.all(np.isfinite(audio)):
        raise ValueError(f"Audio contains NaN or infinite values: {path}")

    return audio, sample_rate




