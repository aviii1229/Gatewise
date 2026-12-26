"""Reproducible smoke measurements, no site footage. Run on Linux."""

import json
import platform
import resource
import time

from simulation import run
from vision import BASE, Detector, cv, np


def iou(a, b):
    overlap = np.prod(
        np.maximum(0, np.minimum(a[2:], b[2:]) - np.maximum(a[:2], b[:2]))
    )
    return overlap / (np.prod(a[2:] - a[:2]) + np.prod(b[2:] - b[:2]) - overlap)


def benchmark():
    m = Detector()
    # Four foreground pedestrians. The background receptionist is outside the evaluation region.
    truth = [
        [[484, 250, 725, 895], [1116, 200, 1230, 530]],
        [[765, 125, 1090, 941], [205, 60, 325, 386]],
    ]
    frames = [cv.imread(str(BASE / "static" / f"{n}.png")) for n in ["entry", "exit"]]
    hits = predicted = 0
    for idx, img in enumerate(frames):
        boxes = m.persons(img)
        predicted += len(boxes)
        for t in truth[idx]:
            best = max([iou(b, np.asarray(t)) for b in boxes] + [0])
            if best >= 0.5:
                hits += 1
    sheet = cv.imread(str(BASE / "static/people.png"))

    def features(im):
        h, w = im.shape[:2]
        return {
            int(4 * y / h) * 4 + int(4 * x / w): vec
            for (x, y), (_, vec, _) in m.faces(im)
            if vec is not None
        }

    gallery = features(sheet)
    probe = cv.imdecode(
        cv.imencode(
            ".jpg", cv.resize(sheet, (816, 816)), [cv.IMWRITE_JPEG_QUALITY, 60]
        )[1],
        1,
    )
    candidates = features(probe)
    genuine = accepted = wrong = other = 0
    for i, q in candidates.items():
        scores = sorted([(float(v @ q), j) for j, v in gallery.items()], reverse=True)
        for score, j in scores:
            if i != j:
                wrong += score >= 0.60
                other += 1
            else:
                genuine += 1
        if (
            scores[0][1] == i
            and scores[0][0] >= 0.60
            and scores[0][0] - scores[1][0] >= 0.08
        ):
            accepted += 1
    trajectories = run()
    expected = [("Entry", 0), ("Entry", 1), ("Exit", 0), ("Entry", 2), ("Entry", 0)]
    observed = [
        (p.direction, int(np.argmax(p.vec)))
        for p in trajectories
        if not p.problem and p.vec is not None
    ]
    frames = [cv.resize(img, (1280, 720)) for img in frames]
    for img in frames:
        m.detect(img)
    cpu = time.process_time()
    durations = []
    for k in range(40):
        start = time.perf_counter()
        m.detect(frames[k % 2])
        durations.append((time.perf_counter() - start) * 1000)
    cpu = time.process_time() - cpu
    return dict(
        python=platform.python_version(),
        opencv=cv.__version__,
        machine=platform.machine(),
        cpu_threads=cv.getNumThreads(),
        threshold=0.60,
        foreground_iou50=dict(hits=hits, expected=4, predicted=predicted),
        same_image_reencoding=dict(
            accepted_correct=int(accepted),
            probes=16,
            genuine_pairs=genuine,
            above_threshold_impostors=int(wrong),
            impostor_pairs=other,
        ),
        scripted_tracks=dict(
            expected=expected, observed=observed, exact_order=expected == observed
        ),
        warm_inference_720p=dict(
            frames=len(durations),
            p50_ms=round(float(np.percentile(durations, 50)), 2),
            p95_ms=round(float(np.percentile(durations, 95)), 2),
            fps=round(40000 / sum(durations), 2),
            cpu_seconds=round(cpu, 2),
            peak_process_MiB=round(
                resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1
            ),
        ),
    )


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
