"""YuNet face detection and the validated GenD five-point alignment."""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

FACE_SCALE = 1.3
FACE_THRESHOLD = 0.5
FACE_NMS = 0.3
MAX_DETECT_SIDE = 640
MAX_ALIGNED_SIDE = 2048
FACE_TEMPLATE = np.array(
    [[0.34, 0.46], [0.66, 0.46], [0.50, 0.64], [0.37, 0.82], [0.63, 0.82]],
    dtype=np.float32,
)


@dataclass(frozen=True)
class Face:
    box: tuple[float, ...]
    landmarks: tuple[float, ...]
    confidence: float


def primary_face(detections: np.ndarray | None, width: int, height: int) -> Face | None:
    faces = []
    if detections is None:
        return None
    for detection in detections:
        if not np.isfinite(detection).all():
            continue
        x, y, w, h, *rest = map(float, detection)
        if w > 0 and h > 0 and x < width and y < height and x + w > 0 and y + h > 0:
            faces.append(Face((x, y, w, h), tuple(rest[:10]), rest[10]))
    return min(
        faces,
        key=lambda face: (
            -face.box[2] * face.box[3],
            (2 * face.box[0] + face.box[2] - width) ** 2
            + (2 * face.box[1] + face.box[3] - height) ** 2,
            -face.confidence,
            face.box,
            face.landmarks,
        ),
        default=None,
    )


def align_face(image: Image.Image, face: Face) -> Image.Image | None:
    landmarks = np.asarray(face.landmarks, dtype=np.float32).reshape(5, 2)
    # YuNet's order is subject-right eye, left eye, nose, right and left mouth.
    pairs = np.triu_indices(5, k=1)
    distances = np.linalg.norm(landmarks[:, None] - landmarks[None, :], axis=-1)[pairs]
    template_distances = np.linalg.norm(
        FACE_TEMPLATE[:, None] - FACE_TEMPLATE[None, :], axis=-1
    )[pairs]
    side = int(np.rint(np.mean(distances / template_distances) * FACE_SCALE))
    if distances.min() < 1 or not 16 <= side <= MAX_ALIGNED_SIDE:
        return None
    target = (FACE_TEMPLATE + (FACE_SCALE - 1) / 2) * (side / FACE_SCALE)
    affine, _ = cv2.estimateAffinePartial2D(landmarks, target, method=cv2.LMEDS)
    if affine is None or not np.isfinite(affine).all() or np.hypot(*affine[0, :2]) <= 0:
        return None
    rgb = cv2.warpAffine(
        np.asarray(image), affine, (side, side), flags=cv2.INTER_LINEAR
    )
    return Image.fromarray(rgb)


class YuNet:
    def __init__(self, model_path: Path) -> None:
        self.detector = cv2.FaceDetectorYN.create(
            str(model_path),
            "",
            (320, 320),
            FACE_THRESHOLD,
            FACE_NMS,
            5000,
            cv2.dnn.DNN_BACKEND_OPENCV,
            cv2.dnn.DNN_TARGET_CPU,
        )

    def locate(self, image: Image.Image) -> Face | None:
        width, height = image.size
        bgr = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
        if max(width, height) > MAX_DETECT_SIDE:
            scale = MAX_DETECT_SIDE / max(width, height)
            bgr = cv2.resize(
                bgr,
                (max(1, round(width * scale)), max(1, round(height * scale))),
                interpolation=cv2.INTER_AREA,
            )
        self.detector.setInputSize((bgr.shape[1], bgr.shape[0]))
        _, detections = self.detector.detect(bgr)
        if detections is not None:
            detections[:, [0, 2, 4, 6, 8, 10, 12]] *= width / bgr.shape[1]
            detections[:, [1, 3, 5, 7, 9, 11, 13]] *= height / bgr.shape[0]
        return primary_face(detections, width, height)

    def aligned_face(self, image: Image.Image) -> tuple[Image.Image | None, str]:
        face = self.locate(image)
        if face is None:
            return None, "no_face"
        cv2.setRNGSeed(0)
        aligned = align_face(image, face)
        return aligned, "invalid_alignment" if aligned is None else ""
