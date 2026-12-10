# src/seismogram_pipeline/core/htr_processor.py
import os
import cv2
from cv2.typing import MatLike
from PIL import Image
from pathlib import Path
import torch

from typing import Optional

os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

def preprocess_backside(
    input_file_path: str, 
    output_file_path: Optional[str],
    pct: float = 0.5
) -> MatLike:
    """
    Opens a backside record, splices the ROI where the handwritten text is typically located
    Rotates image 90 degrees to orient easier for text extraction. 

    Parameters
    ----------
    input_file_path : str
        Input TIFF file path
    output_file_path : str, optional
        Output file path for extracted text
    pct : float, default 0.5
        Percentage of record that is subset (from the left edge)
    
    Returns
    -------
    rotated_img : MatLike (Mat | ndarray[Any, dtype[integer[Any] | floating[Any]]])
    """

    file_path = Path(input_file_path)
    if not file_path.is_file():
        raise FileNotFoundError(f"File path is not valid: {input_file_path}")

    img = cv2.imread(file_path, cv2.IMREAD_COLOR)
    if img is None:
        raise TypeError(f"File could not be read as an image: {input_file_path}")
        

    _, w, _ = img.shape

    # Vast majority of handwritten text is located in the left section of the page
    left_width = int(w * pct)
    left_half = img[:, :left_width]

    # Rotate the image so that text runs horizontally
    rotated_img = cv2.rotate(left_half, cv2.ROTATE_90_CLOCKWISE)

    if output_file_path:
        print(rotated_img.shape)
        cv2.imwrite(output_file_path, rotated_img)

    return rotated_img

def get_vlm_pipeline(
    force_cpu: bool = False, 
    model_id: str = "Qwen/Qwen2-VL-2B-Instruct",
    min_pixels: int = (256 * 28 * 28),
    max_pixels: int = (768 * 28 * 28),
) -> tuple:
    """
    Initializes a vision model. Falls back ot cpu if requested.
    """
    from transformers import AutoProcessor, AutoModelForImageTextToText

    use_cuda = torch.cuda.is_available() and not force_cpu
    device = "CUDA" if use_cuda else "CPU"

    print(f"Initializing:\n\tModel: {model_id}\n\tUsing: {device}")

    processor = AutoProcessor.from_pretrained(
        model_id,
        size={"shortest_edge": min_pixels, "longest_edge": max_pixels}
    )

    if device == 'CUDA':
        # Using 4-bit precision to fit within 8GB VRAM limits
        from transformers import BitsAndBytesConfig
        quantization_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_compute_dtype=torch.float16
        )
        model = AutoModelForImageTextToText.from_pretrained(
            model_id,
            quantization_config=quantization_config,
            device_map="auto"
        )
    else:
        # CPU fallback
        model = AutoModelForImageTextToText.from_pretrained(
            model_id,
            torch_dtype=torch.float32
        ).to("cpu")

    print(f"Model: {type(model)} | Processor: {type(processor)}")
    return model, processor

def extract_text_from_region(
    image_np: MatLike, 
    model, 
    processor
) -> str:
    """
    Queries VLM with preprocessed image
    """
    image_rgb = cv2.cvtColor(image_np, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(image_rgb)

    prompt = (
        "This is a cropped handwritten section from the backside of an archival 1950s/1960s seismogram scan. "
        "Transcribe all handwritten notes, station codes, component names, and metadata accurately. "
        "Maintain the structural layout where possible."
    )

    # Format message for Qwen2-VL style chat template
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image", "image": pil_img},
                {"type": "text", "text": prompt},
            ]
        }
    ]

    text_prompt = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)

    inputs = processor(
        text=[text_prompt],
        images=[pil_img],
        padding=True,
        return_tensors="pt"
    )

    # move inputs to same device as model
    device = next(model.parameters()).device
    inputs = {k: v.to(device) for k,v in inputs.items()}

    # generate the transcription
    with torch.no_grad():
        generated_ids = model.generate(**inputs, max_new_tokens=512)

    generated_ids_trimmed = [
        out_ids[len(in_ids):] for in_ids, out_ids in zip(inputs["input_ids"], generated_ids)
    ]
    output_text = processor.batch_decode(
        generated_ids_trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False
    )

    return output_text[0]

if __name__=='__main__':
    tif = "data/inputs/CI_PAS_LEG.II_S_L_E_19530424_XXXX_2.tif"
    cropped_preview = "data/outputs/cropped_preview.png"

    print(f"Reading: {tif}")

    if not os.path.exists(cropped_preview):
        # Pre-process
        pct = 0.3
        print(f"Cropping left {pct * 100}% of tif")
        cropped_img = preprocess_backside(tif, cropped_preview, pct=pct)
        print(f"Cropped image saved to: {cropped_preview}")
    else:
        print("Using saved cropped image...")
        cropped_img = cv2.imread(cropped_preview, cv2.IMREAD_COLOR)

    # Setup model
    FORCE_CPU = False
    model, processor = get_vlm_pipeline(force_cpu=FORCE_CPU)

    # Extract Text
    print("Running VLM inference...")
    transcription = extract_text_from_region(cropped_img, model, processor)

    print("Extracted metadata:")
    print(transcription)
