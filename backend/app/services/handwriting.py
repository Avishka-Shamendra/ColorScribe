import base64
from functools import lru_cache
from io import BytesIO
from threading import Lock

from PIL import Image, ImageOps

from ..config import config_path, settings
from ..models.schemas import RecognizedLabel
from .text_crops import crop_strokes, group_strokes

config = settings['ocr']
_lock = Lock()


@lru_cache(maxsize=1)
def load_model():
    from transformers import TrOCRProcessor, VisionEncoderDecoderModel

    options = {'cache_dir': str(config_path(config['cache_directory']) / 'hub')}
    try:
        processor = TrOCRProcessor.from_pretrained(config['recognition_model'], use_fast=False, local_files_only=True, **options)
        model = VisionEncoderDecoderModel.from_pretrained(config['recognition_model'], local_files_only=True, **options)
    except OSError:
        processor = TrOCRProcessor.from_pretrained(config['recognition_model'], use_fast=False, **options)
        model = VisionEncoderDecoderModel.from_pretrained(config['recognition_model'], **options)
    return processor, model.to(config['device']).eval()


def prepare_image(image, size):
    # Letterbox instead of stretching the handwriting to the encoder's square input.
    return ImageOps.pad(image.convert('RGB'), size, method=Image.Resampling.LANCZOS, color='white')


def recognize_image(image):
    import torch

    with _lock, torch.inference_mode():
        processor, model = load_model()
        size = processor.image_processor.size
        prepared = prepare_image(image, (size['width'], size['height']))
        pixels = processor(images=prepared, do_resize=False, return_tensors='pt').pixel_values.to(model.device)
        output = model.generate(pixels, max_new_tokens=32, num_beams=1, return_dict_in_generate=True, output_scores=True)
        text = processor.batch_decode(output.sequences, skip_special_tokens=True)[0].strip()
        scores = model.compute_transition_scores(output.sequences, output.scores, normalize_logits=True)[0]
        tokens = output.sequences[0, -len(scores):]
        mask = torch.ones_like(tokens, dtype=torch.bool)
        for token in processor.tokenizer.all_special_ids:
            mask &= tokens != token
        confidence = scores[mask].mean().exp().item() if mask.any() else 0.0
    return text, confidence


def recognize(strokes, width, height, excluded=()):
    labels = []
    try:
        for indices in group_strokes(strokes, width, height, excluded)[:settings['limits']['max_annotations']]:
            image, bbox = crop_strokes([strokes[i] for i in indices], width, height)
            text, confidence = recognize_image(image)
            stream = BytesIO()
            image.save(stream, format='PNG')
            labels.append(RecognizedLabel(text=text, confidence=confidence, bbox=bbox, stroke_indices=indices,
                crop_image='data:image/png;base64,' + base64.b64encode(stream.getvalue()).decode()))
    except Exception as exc:
        raise RuntimeError('Handwriting recognition is currently unavailable. Please try again.') from exc
    return labels
