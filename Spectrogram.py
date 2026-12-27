import numpy as np

def stft(audio, frame_length = 1024, hop_length = 256):
    if audio.ndim != 1:
        raise ValueError("Expected mono, one-dimensional audio")

    if frame_length <= 0 or hop_length <= 0:
        raise ValueError("Frame and hop lengths must be positive")

    if len(audio) < frame_length:
        audio = np.pad(audio, (0, frame_length - len(audio)))


    num_of_frames = 1 + (len(audio) - frame_length) // hop_length

    window = np.hanning(frame_length).astype(np.float32)

    result = np.empty(
        (frame_length // 2 + 1, num_of_frames),
        dtype=np.complex64,
    )

    for frame_index in range(num_of_frames):
       current_frame = frame_index * hop_length
       result[:, frame_index] = np.fft.rfft(audio[current_frame:current_frame+frame_length] * window)

    return result



def magnitude_db(
    complex_stft,
    minimum_db = -80.0,
):
    magnitude = np.abs(complex_stft)

    # Convert relative to the strongest magnitude.
    reference = float(magnitude.max())
    if reference == 0:
        return np.full_like(magnitude, minimum_db)

    decibels = 20.0 * np.log10(
        np.maximum(magnitude / reference, 1e-10)
    )

    return np.maximum(decibels, minimum_db)