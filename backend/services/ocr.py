import re
from itertools import combinations

import easyocr
import numpy as np
import torch
from PIL import Image, ImageOps
from transformers import TrOCRProcessor, VisionEncoderDecoderModel
from matplotlib.colors import CSS4_COLORS
from rapidfuzz import fuzz, process

from config import OCRConfig
from schemas import Label, Text

# Class handiling reading color labels
class HandwritingReader:
    # Initializing EasyOCR for text detection and TrOCR for text recognition
    def __init__(self, config: OCRConfig):
        self.detector = easyocr.Reader(['en'], gpu=config.gpu, recognizer=False, verbose=False)
        self.processor = TrOCRProcessor.from_pretrained(config.model)
        self.model = VisionEncoderDecoderModel.from_pretrained(config.model, use_safetensors=True)
        self.model.to(self.detector.device).eval()

    # Detecting and recognizing handwritten text
    def readtext(self, image, *, width_ths, add_margin, **kwargs):
        # Detecting text regions using EasyOCR
        horizontal, free = self.detector.detect(image, width_ths=width_ths, add_margin=0)
        polygons = [np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]])
                    for x1, x2, y1, y2 in horizontal[0]]
        polygons.extend(np.asarray(box) for box in free[0])
        height, width = image.shape[:2]
        results = []

        for polygon in polygons:
            # Cropping each detected text region with padding
            x1, y1 = np.floor(polygon.min(axis=0)).astype(int)
            x2, y2 = np.ceil(polygon.max(axis=0)).astype(int) + 1
            padding = max(2, round((y2-y1)*add_margin))
            crop = image[max(0, y1-padding):min(height, y2+padding),
                         max(0, x1-padding):min(width, x2+padding)]
            if not crop.size:
                continue

            # Preparing the cropped image for TrOCR
            crop = Image.fromarray(crop[:, :, ::-1]).convert('RGB')
            size = self.processor.image_processor.size
            crop = ImageOps.pad(crop, (size['width'], size['height']), color='white')
            pixels = self.processor(images=crop, return_tensors='pt').pixel_values.to(self.model.device)

            # Recognizing handwritten text using TrOCR
            with torch.inference_mode():
                output = self.model.generate(pixels, max_new_tokens=32, return_dict_in_generate=True,
                                             output_scores=True, num_beams=1, do_sample=False)
                scores = self.model.compute_transition_scores(output.sequences, output.scores,
                                                              normalize_logits=True)

            # Extracting recognized text and confidence score
            text = self.processor.batch_decode(output.sequences, skip_special_tokens=True)[0].strip()
            confidence = float(scores.mean().exp().item()) if scores.numel() else 0.0
            results.append((polygon, text, confidence))

        return results


# Matching recognized text with supported css4 color names
def match_color(text: str, cutoff: float, fuzzy: bool = True):
    # Normalizing text and checking for an exact match
    name = re.sub(r'[^a-z]', '', text.lower())
    if name in CSS4_COLORS:
        return name, 'exact', 100.0
    if not fuzzy or len(name) < 4:
        return None

    # Correcting recognition errors using fuzzy matching
    matches = process.extract(name, CSS4_COLORS.keys(), scorer=fuzz.ratio, limit=2, score_cutoff=cutoff)
    if not matches:
        return None
    best, score, _ = matches[0]

    # Rejecting ambiguous color matches
    if len(matches) > 1 and score-matches[1][1] < 5 and CSS4_COLORS[best] != CSS4_COLORS[matches[1][0]]:
        return None
    return best, 'corrected', round(score, 1)


# Checking whether two text fragments are close and on the same line
def same_line(a: Text, b: Text) -> bool:
    x1, y1, x2, y2 = a.bbox
    u1, v1, u2, v2 = b.bbox
    height = max(y2-y1, v2-v1)
    overlap = max(0, min(y2, v2)-max(y1, v1))
    return (height > 0 and -.35*height <= u1-x2 <= 1.5*height
            and abs((y1+y2-v1-v2)/2) <= .55*height
            and overlap >= .25*min(y2-y1, v2-v1))


# Combining nearby text fragments into valid color labels
def group_text(raw: list[Text], config: OCRConfig) -> list[Label]:
    options = []

    # Testing combinations of up to three text fragments
    for size in (3, 2, 1):
        for group in combinations(raw, size):
            ordered = sorted(group, key=lambda item: item.bbox[0])
            if not all(same_line(a, b) for a, b in zip(ordered, ordered[1:])):
                continue

            # Matching combined text with supported color names
            match = match_color(''.join(item.text for item in ordered), config.fuzzy_cutoff)
            if not match:
                continue
            if size > 1 and match[1] == 'corrected' and any(match_color(item.text, config.fuzzy_cutoff, False) for item in ordered):
                continue

            # Prioritizing exact matches over corrected matches
            priority = (4 if size > 1 else 3) if match[1] == 'exact' else (2 if size > 1 else 1)
            options.append((priority, ordered, match))

    # Selecting the best matches without reusing text fragments
    used, labels = set(), []
    for _, group, (name, kind, score) in sorted(options, key=lambda option: (-option[0], -len(option[1]), -option[2][2])):
        ids = {item.id for item in group}
        if used & ids:
            continue

        # Storing color labels and their bounding boxes
        boxes = np.array([item.bbox for item in group])
        labels.append(Label(id='', text=' '.join(item.text for item in group), color=name,
            hex=CSS4_COLORS[name].lower(), match_type='merged' if len(group) > 1 else kind,
            match_score=score, confidence=round(float(np.mean([item.confidence for item in group])), 4),
            bbox=(*boxes[:, :2].min(axis=0), *boxes[:, 2:].max(axis=0)), source_ids=sorted(ids)))
        used.update(ids)

    # Sorting labels by position and assigning unique ids
    labels.sort(key=lambda item: (item.bbox[1], item.bbox[0]))
    for i, label in enumerate(labels, 1):
        label.id = f'L{i}'
    return labels


# Step 2 - Detecting handwritten color names and their locations
def detect_colors(annotations: np.ndarray, reader, config: OCRConfig) -> tuple[list[Label], list[Text], list[str]]:
    # Detecting and recognizing text in the annotation layer
    detected = reader.readtext(annotations, detail=1, paragraph=False,
                               width_ths=config.width_ths, add_margin=config.add_margin)
    height, width = annotations.shape[:2]
    raw = []

    # Storing recognized text with valid bounding boxes
    for polygon, text, confidence in detected:
        points = np.rint(polygon).astype(int)
        bbox = (max(0, int(points[:, 0].min())), max(0, int(points[:, 1].min())),
                min(width, int(points[:, 0].max())+1), min(height, int(points[:, 1].max())+1))
        if bbox[0] < bbox[2] and bbox[1] < bbox[3]:
            raw.append(Text(id=f'T{len(raw)+1}', text=text, confidence=round(float(confidence), 4), bbox=bbox))

    # Limiting the no of text fragments to avoid excessive processing
    if len(raw) > 100:
        return [], raw, ['Too many text fragments. Use fewer, more separated color notes.']

    # Grouping text fragments and resolving color names
    labels = group_text(raw, config)

    # Generating warnings for unresolved color names
    used = {source for label in labels for source in label.source_ids}
    warnings = [f'Could not resolve a color from "{item.text}".' for item in raw if item.id not in used]

    return labels, raw, warnings
