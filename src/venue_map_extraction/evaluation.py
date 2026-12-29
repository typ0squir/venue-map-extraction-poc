"""Pixel geometry evaluation with bounded memory and one-to-one matching."""
from dataclasses import dataclass
import hashlib
from pathlib import Path

import numpy as np

from .render import booth_mask, rings


@dataclass
class Footprint:
    x: int
    y: int
    pixels: np.ndarray

    @property
    def area(self):
        return int(np.count_nonzero(self.pixels))


def footprint(polygons, shape, xor=True):
    """Rasterize only the local bounding box, using pixel centers."""
    vertices = np.concatenate([np.asarray(p, dtype=float) for p in polygons])
    if not np.all(np.isfinite(vertices)):
        raise ValueError("Non-finite geometry")
    x = max(0, int(np.floor(vertices[:, 0].min())))
    y = max(0, int(np.floor(vertices[:, 1].min())))
    end_x = min(shape[1], int(np.ceil(vertices[:, 0].max())))
    end_y = min(shape[0], int(np.ceil(vertices[:, 1].max())))
    if end_x <= x or end_y <= y:
        return Footprint(x, y, np.zeros((0, 0), dtype=bool))
    # Existing renderer defines the product's pixel-edge convention. Reference
    # polygons originate from the source floorplan, never predicted geometry.
    translated = [(np.asarray(p) - [x, y]).tolist() for p in polygons]
    if xor:
        pixels = booth_mask({'x': 0, 'y': 0, 'polygons': translated},
                            (end_y-y, end_x-x), 1) > 0
    else:
        pixels = np.zeros((end_y-y, end_x-x), bool)
        for ring in translated:
            pixels |= booth_mask({'x': 0, 'y': 0, 'polygons': [ring]}, pixels.shape, 1) > 0
    return Footprint(x, y, pixels)


def intersection(a, b):
    x = max(a.x, b.x); y = max(a.y, b.y)
    end_x = min(a.x+a.pixels.shape[1], b.x+b.pixels.shape[1])
    end_y = min(a.y+a.pixels.shape[0], b.y+b.pixels.shape[0])
    if x >= end_x or y >= end_y:
        return 0
    return int(np.count_nonzero(
        a.pixels[y-a.y:end_y-a.y, x-a.x:end_x-a.x] &
        b.pixels[y-b.y:end_y-b.y, x-b.x:end_x-b.x]))


def iou_matrix(predicted, truth):
    matrix = np.zeros((len(predicted), len(truth)), float)
    areas_a = [p.area for p in predicted]; areas_b = [p.area for p in truth]
    for i, a in enumerate(predicted):
        for j, b in enumerate(truth):
            common = intersection(a, b)
            if common:
                matrix[i, j] = common / (areas_a[i]+areas_b[j]-common)
    return matrix


def matching_at(matrix, threshold):
    """Maximum-cardinality bipartite matching, not greedy highest-IoU pairing."""
    adjacency = [sorted(np.flatnonzero(row >= threshold), key=lambda j: -row[j]) for row in matrix]
    matched_truth = {}
    def augment(i, visited):
        for j in adjacency[i]:
            j = int(j)
            if j in visited:
                continue
            visited.add(j)
            if j not in matched_truth or augment(matched_truth[j], visited):
                matched_truth[j] = i
                return True
        return False
    for i in range(len(adjacency)):
        augment(i, set())
    return sorted((i, j, float(matrix[i, j])) for j, i in matched_truth.items())


def validate_annotation(annotation, root, verify_image=True):
    if annotation['split'] != 'development':
        raise ValueError("Only development annotations are accepted by this evaluator")
    if annotation['status'] != 'reviewed' or annotation['scope'] != 'full_image':
        raise ValueError("Only reviewed full-image annotations can be scored")
    if annotation.get('uncertainties'):
        raise ValueError("Unresolved annotations cannot be scored")
    w, h = annotation['image_size']
    if not isinstance(w, int) or not isinstance(h, int) or min(w, h) < 1:
        raise ValueError("Invalid image size")
    ids = [b['id'] for b in annotation['booths']]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Empty or duplicate booth IDs")
    for booth in annotation['booths']:
        if not booth['polygons']:
            raise ValueError("Empty polygon list")
        for polygon in booth['polygons']:
            points = np.asarray(polygon, float)
            if points.ndim != 2 or points.shape[0] < 3 or points.shape[1] != 2:
                raise ValueError("Invalid polygon")
            if not np.all(np.isfinite(points)) or np.any(points < 0) or np.any(points > [w, h]):
                raise ValueError("Annotation outside input image")
    path = (Path(root) / annotation['image']).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError("Image path outside repository")
    if verify_image and hashlib.sha256(path.read_bytes()).hexdigest() != annotation['image_sha256']:
        raise ValueError("Annotation input hash mismatch")
    return [footprint(b['polygons'], (h, w), xor=False) for b in annotation['booths']]


def evaluate(data, annotation):
    w, h = annotation['image_size']
    truth = [footprint(b['polygons'], (h, w), xor=False) for b in annotation['booths']]
    predicted = []
    invalid_predictions = []
    if data is not None:
        unit = data['hall']['unitSizePixels']; origin = data['hall']['originPixels']
        for booth in data['booths']:
            polygons = [((np.asarray(r)+[booth['x'], booth['y']])*unit+origin).tolist()
                        for r in rings(booth)]
            vertices = np.concatenate(polygons)
            if np.any(vertices < -1) or np.any(vertices > [w+1, h+1]):
                invalid_predictions.append(len(predicted))
            predicted.append(footprint(polygons, (h, w), xor='polygons' in booth))
    matrix = iou_matrix(predicted, truth)
    for index in invalid_predictions:
        matrix[index, :] = 0
    metrics = {'predicted': len(predicted), 'expected': len(truth),
               'count_error': len(predicted)-len(truth),
               'out_of_bounds_predictions': len(invalid_predictions), 'thresholds': {}}
    for threshold in (.5, .85):
        matches = matching_at(matrix, threshold)
        tp = len(matches); fp = len(predicted)-tp; fn = len(truth)-tp
        metrics['thresholds'][str(threshold)] = {
            'tp': tp, 'fp': fp, 'fn': fn,
            'precision': tp / len(predicted) if predicted else 0.0,
            'recall': tp / len(truth) if truth else 0.0,
            'f1': 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0,
            'matched_mean_iou': sum(v for _, _, v in matches)/tp if tp else None,
            'matches': [{'prediction': i, 'truth_id': annotation['booths'][j]['id'], 'iou': value}
                        for i, j, value in matches],
        }
    coverage = np.zeros((h, w), np.uint16)
    for p in predicted:
        if p.pixels.size:
            coverage[p.y:p.y+p.pixels.shape[0], p.x:p.x+p.pixels.shape[1]] += p.pixels
    metrics['overlap_pixels'] = int(np.count_nonzero(coverage > 1))
    metrics['exact_map_pass_at_85'] = bool(truth and len(predicted)==len(truth)
        and metrics['thresholds']['0.85']['tp']==len(truth) and not metrics['overlap_pixels'])
    return metrics
