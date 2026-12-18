from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import ImageField
from PIL import Image, ImageOps


class Command(BaseCommand):
    help = "Convert non-QR media ImageField files to WebP and update database paths."

    def add_arguments(self, parser):
        parser.add_argument(
            "--max-width",
            type=int,
            default=1200,
            help="Maximum image width in pixels (default: 1200).",
        )
        parser.add_argument(
            "--quality",
            type=int,
            default=82,
            help="WebP compression quality 1-100 (default: 82).",
        )

    def handle(self, *args, **options):
        max_width = options["max_width"]
        quality = options["quality"]
        media_root = Path(settings.MEDIA_ROOT)
        converted = 0
        relinked = 0
        skipped = 0

        for model in apps.get_app_config("portal").get_models():
            image_fields = [
                f for f in model._meta.fields
                if isinstance(f, ImageField) and f.name != "payment_qr_code"
            ]
            if not image_fields:
                continue

            for obj in model.objects.all():
                for field in image_fields:
                    field_file = getattr(obj, field.name)
                    rel_name = field_file.name if field_file else ""
                    if not rel_name:
                        continue
                    if rel_name.lower().endswith(".webp"):
                        skipped += 1
                        continue

                    src_path = media_root / rel_name
                    dst_rel = str(Path(rel_name).with_suffix(".webp"))
                    dst_path = media_root / dst_rel

                    if src_path.exists():
                        with Image.open(src_path) as im:
                            im = ImageOps.exif_transpose(im)
                            if im.width > max_width:
                                new_h = int(im.height * (max_width / im.width))
                                im = im.resize((max_width, new_h), Image.Resampling.LANCZOS)
                            if im.mode not in ("RGB", "RGBA"):
                                im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
                            dst_path.parent.mkdir(parents=True, exist_ok=True)
                            im.save(dst_path, "WEBP", quality=quality, method=6)

                        old_kb = src_path.stat().st_size // 1024
                        new_kb = dst_path.stat().st_size // 1024
                        model.objects.filter(pk=obj.pk).update(**{field.name: dst_rel})
                        src_path.unlink()
                        converted += 1
                        self.stdout.write(f"Converted {rel_name} ({old_kb}K) -> {dst_rel} ({new_kb}K)")
                    elif dst_path.exists():
                        model.objects.filter(pk=obj.pk).update(**{field.name: dst_rel})
                        relinked += 1
                        self.stdout.write(f"Relinked {rel_name} -> {dst_rel}")
                    else:
                        self.stdout.write(self.style.WARNING(f"Missing file: {src_path}"))

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. Converted: {converted}, Relinked: {relinked}, Already WebP: {skipped}"
            )
        )
