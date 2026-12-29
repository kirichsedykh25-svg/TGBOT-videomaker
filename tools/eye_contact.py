"""Optional local eye-contact preview for a single speaker in a CFR clip.

Use with MediaPipe installed and --model pointing to face_landmarker.task.
The reference is selected from this clip. Do not use on multi-speaker footage.
"""

import argparse
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np


# Eye corners, upper/lower lids, iris in the Face Landmarker mesh.
EYES = ((33, 133, 159, 145, 468), (362, 263, 386, 374, 473))


def track(source, model, fps):
    import mediapipe as mp

    vision = mp.tasks.vision
    options = vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
        running_mode=vision.RunningMode.VIDEO,
    )
    points = []
    video = cv2.VideoCapture(str(source))
    try:
        with vision.FaceLandmarker.create_from_options(options) as tracker:
            while True:
                ok, image = video.read()
                if not ok:
                    break
                height, width = image.shape[:2]
                scale = min(1, 640 / max(height, width))
                probe = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                rgb = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(probe, cv2.COLOR_BGR2RGB))
                faces = tracker.detect_for_video(rgb, round(len(points) * 1000 / fps)).face_landmarks
                if faces:
                    points.append([(pt.x * width, pt.y * height) for pt in faces[0]])
                else:
                    points.append(np.zeros((478, 2)))
    finally:
        video.release()
    return np.asarray(points, dtype=np.float32)


def geometry(points, indices):
    left, right, upper, lower, iris = points[list(indices)]
    center = (left + right) / 2
    width = np.linalg.norm(right - left)
    axis = (right - left) / max(width, 1)
    normal = np.array([-axis[1], axis[0]])
    aperture = (lower - upper) @ normal / max(1, width)
    offset = (iris - center) @ axis / max(1, width)
    return width, center, axis, normal, aperture, offset


def calibrate(landmarks):
    metrics, scores = [], []
    for points in landmarks:
        left, right = [geometry(points, ids) for ids in EYES]
        width = left[0]
        metrics.append([(left[4] + right[4]) / 2, (left[5] + right[5]) / 2, width, *left[1]])
        line = points[263] - points[33]
        if min(width, right[0]) < 48 or min(left[4], right[4]) < .2 or line[0] < 1:
            scores.append(-np.inf)
            continue
        yaw = abs((points[1] - (points[33] + points[263]) / 2) @ line / (line @ line))
        scores.append(min(left[4], right[4]) - .35 * abs(left[4] - right[4])
                      - .4 * yaw - .1 * abs(line[1] / line[0]) + .0005 * width)
    if not np.isfinite(scores).any():
        raise ValueError("Не найден опорный кадр с открытыми глазами")
    metrics = np.asarray(metrics, dtype=np.float32)
    jumps = np.abs(np.diff(metrics[:, 2])) > .12 * metrics[:-1, 2]
    jumps |= np.linalg.norm(np.diff(metrics[:, 3:5], axis=0), axis=1) > .45 * metrics[:-1, 2]
    smooth = metrics[:, :2].copy()
    # Never smooth across edits or a lost track.
    for block in np.split(smooth, np.flatnonzero(jumps) + 1):
        if len(block) >= 4:
            block[:] = cv2.GaussianBlur(block, (1, 0), sigmaX=0, sigmaY=1.2)
    return int(np.argmax(scores)), metrics, smooth


def correct(frame, points, reference, ref_points, openness, offset, blink):
    if blink <= 0 or openness > .33:
        return
    for indices in EYES:
        width, center, axis, normal, opening, _ = geometry(points, indices)
        size, origin, ref_axis, ref_normal, _, ref_offset = geometry(ref_points, indices)
        x, y = np.rint(center).astype(int)
        radius = round(.81 * width)
        if width < 48 or min(x, y, frame.shape[1] - x, frame.shape[0] - y) <= radius:
            continue
        grid_y, grid_x = np.mgrid[-radius:radius, -radius:radius].astype(np.float32)
        grid_x += x - center[0]
        grid_y += y - center[1]
        u = (grid_x * axis[0] + grid_y * axis[1]) / width
        v = (grid_x * normal[0] + grid_y * normal[1]) / width
        patch = frame[y-radius:y+radius, x-radius:x+radius]
        # Express the reference in the local eye axes, retaining lid and pupil motion.
        height = np.clip(.98 + (openness-.15)*1.45 + (opening-openness)*.48, .79, 1.19)
        height *= .25 + .75 * blink
        mask = np.clip((1 - (u/.71)**2 - ((v+.026)/.35)**2)*2, 0, 1)
        middle = np.exp(-(u/.32)**4 - (v/.16)**4)
        sx = u + (ref_offset*.66 - np.clip(offset, -.105, .105)*.43)*middle
        sy = (v + .05*blink)/(1 + (height-1)*np.exp(-(v/.26)**4)) + .026*middle
        lifted = cv2.remap(
            reference, origin[0] + size*(ref_axis[0]*sx + ref_normal[0]*sy),
            origin[1] + size*(ref_axis[1]*sx + ref_normal[1]*sy), cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )
        # Match skin above and below the eyelids, excluding the whites of the eyes.
        band = (abs(u) < .54) & (abs(v) > .19) & (abs(v) < .32)
        delta = patch[band].mean(axis=0) - lifted[band].mean(axis=0)
        lifted = np.clip(lifted.astype(np.float32) + delta, 0, 255)
        weight = (mask * min(1, blink*1.35))[..., None]
        patch[:] = np.clip((1-weight)*patch + weight*lifted + .5, 0, 255)


def render(source, output, landmarks, fps):
    ref, metrics, smooth = calibrate(landmarks)
    print(f"Опорный кадр: {ref/fps:.2f} с", flush=True)
    cap = cv2.VideoCapture(str(source))
    cap.set(cv2.CAP_PROP_POS_FRAMES, ref)
    ok, anchor = cap.read()
    if not ok:
        cap.release()
        raise ValueError("Не удалось прочитать опорный кадр")
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    height, width = anchor.shape[:2]
    command = [
        "ffmpeg", "-y", "-nostdin", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{width}x{height}", "-r", str(fps), "-i", "pipe:0", "-i", str(source),
        "-map", "0:v", "-map", "1:a?", "-c:a", "copy", "-c:v", "libx264", "-threads", "4",
        "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)
    ]
    try:
        with subprocess.Popen(command, stdin=subprocess.PIPE) as writer:
            for i, points in enumerate(landmarks):
                ok, frame = cap.read()
                if not ok:
                    raise ValueError("Не совпало число кадров")
                openness, offset = smooth[i]
                aperture = .50 * metrics[i, 0] + .50 * openness
                blink = np.clip((aperture - .014)/.075, 0, 1)
                correct(frame, points, anchor, landmarks[ref], openness, offset, blink)
                writer.stdin.write(frame.tobytes())
            writer.stdin.close()
            if writer.wait():
                raise RuntimeError("Ошибка кодирования видео")
    finally:
        cap.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Выберите новое имя для результата")
    reader = cv2.VideoCapture(str(args.source))
    fps = reader.get(cv2.CAP_PROP_FPS)
    reader.release()
    if not fps:
        parser.error("Не удалось открыть исходник")
    landmarks = track(args.source, args.model, fps)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        result = Path(tmp)/"result.mp4"
        render(args.source, result, landmarks, fps)
        result.rename(args.output)


if __name__ == "__main__":
    main()
