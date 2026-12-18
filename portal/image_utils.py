from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.db.models import ImageField
from PIL import Image, ImageOps, UnidentifiedImageError


def optimize_image_to_webp(field_file, max_width=1200, quality=82):
    """Resize and convert a newly uploaded ImageField file to WebP in memory."""
    if not field_file or getattr(field_file, "_committed", True):
        return

    name = field_file.name or ""
    if name.lower().endswith(".webp"):
        return

    try:
        field_file.seek(0)
        with Image.open(field_file) as im:
            im = ImageOps.exif_transpose(im)
            if im.width > max_width:
                new_h = int(im.height * (max_width / im.width))
                im = im.resize((max_width, new_h), Image.Resampling.LANCZOS)
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
            buf = BytesIO()
            im.save(buf, format="WEBP", quality=quality, method=6)
    except (UnidentifiedImageError, OSError, ValueError):
        return

    new_name = str(Path(name).with_suffix(".webp"))
    field_file.save(new_name, ContentFile(buf.getvalue()), save=False)


def optimize_model_images(sender, instance, **kwargs):
    """Pre-save receiver that converts newly uploaded portal ImageFields to WebP."""
    if sender._meta.app_label != "portal":
        return
    for field in sender._meta.fields:
        if isinstance(field, ImageField) and field.name != "payment_qr_code":
            optimize_image_to_webp(getattr(instance, field.name))
