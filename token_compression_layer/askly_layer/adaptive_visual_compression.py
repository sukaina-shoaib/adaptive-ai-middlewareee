
import math
import cv2
import numpy as np

from io import BytesIO
from PIL import Image
from skimage.metrics import structural_similarity
from skimage.metrics import peak_signal_noise_ratio


AVC_VERSION = "5.2"


class AdaptiveVisualCompressor:

    def __init__(self):
        self.min_ssim = 0.92
        self.min_psnr = 30.0
        self.min_local_ssim = 0.82

    def patches(self, w, h):
        return math.ceil(w / 32) * math.ceil(h / 32)

    def validate(self, original, candidate):

        a = np.asarray(original.convert("RGB"))

        b = np.asarray(
            candidate.convert("RGB").resize(
                original.size,
                Image.Resampling.LANCZOS
            )
        )

        if np.array_equal(a, b):
            return 1.0, 100.0, 1.0

        if min(original.size) < 7:
            return 0.0, 0.0, 0.0

        ssim, score_map = structural_similarity(
            a, b,
            channel_axis=2,
            data_range=255,
            full=True
        )

        psnr = peak_signal_noise_ratio(
            a, b, data_range=255
        )

        score_map = score_map.mean(axis=2)

        gray = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
        edges = cv2.Canny(gray, 80, 160)

        local = []

        for y in range(0, a.shape[0], 64):
            for x in range(0, a.shape[1], 64):

                e = edges[y:y+64, x:x+64]
                s = score_map[y:y+64, x:x+64]

                if e.size and np.count_nonzero(e)/e.size > 0.04:
                    local.append(float(s.mean()))

        return (
            float(ssim),
            float(psnr),
            min(local, default=float(ssim))
        )


    def analyze_content(self, image):

        gray = cv2.cvtColor(
            np.asarray(image.convert("RGB")),
            cv2.COLOR_RGB2GRAY
        )

        edges = cv2.Canny(gray, 80, 160)

        edge_density = float(
            np.count_nonzero(edges) / edges.size
        )

        detail = float(
            cv2.Laplacian(
                gray, cv2.CV_64F
            ).var()
        )

        unique_levels = len(np.unique(gray))

        detail_sensitive = (
            edge_density > 0.12
            or detail > 1500
            or unique_levels < 64
        )

        return {
            "edge_density": edge_density,
            "detail_score": detail,
            "detail_sensitive": detail_sensitive
        }

    def adaptive_scales(self, w, h):

        scales = {
            0.40, 0.45, 0.50,
            0.55, 0.60, 0.625,
            0.65, 0.70, 0.75,
            0.80, 0.85, 0.90,
            0.95, 1.0
        }

        # Explore common resolution boundaries.
        # These are candidate dimensions,
        # not guaranteed provider token boundaries.

        for boundary in [
            256, 384, 512, 768, 1024
        ]:

            scale = boundary / max(w, h)

            if 0.25 <= scale < 1:
                scales.add(scale)

        return sorted(scales)

    def compress(self, raw, mime):

        with Image.open(BytesIO(raw)) as image:

            w, h = image.size

            audit = {
                "version": AVC_VERSION,
                "original_bytes": len(raw),
                "compressed_bytes": len(raw),
                "original_dimensions": [w, h],
                "compressed_dimensions": [w, h],
                "estimated_patches_before": self.patches(w,h),
                "estimated_patches_after": self.patches(w,h),
                "byte_reduction": 0.0,
                "estimated_patch_reduction": 0.0,
                "ssim": 1.0,
                "psnr": 100.0,
                "local_ssim": 1.0,
                "method": "original",
                "accepted": False,
                "candidates": []
            }

            if (
                w*h > 12000000
                or getattr(image, "n_frames", 1) != 1
                or (
                    image.getexif()
                    and (
                        image.format != "JPEG"
                        or image.getexif().get(274, 1) != 1
                        or any(
                            tag not in {274, 282, 283, 296, 305, 531}
                            for tag in image.getexif()
                        )
                    )
                )
                or image.info.get("icc_profile")
            ):

                audit["reason"] = "Protected image or metadata"

                return raw, mime, audit

            image.load()


            original = image.copy()

            features = self.analyze_content(original)

            audit["content_features"] = features

            sensitive = features["detail_sensitive"]

            required_ssim = (
                0.97 if sensitive else self.min_ssim
            )

            required_psnr = (
                35.0 if sensitive else self.min_psnr
            )

            required_local = (
                0.92 if sensitive
                else self.min_local_ssim
            )

            audit["quality_thresholds"] = {
                "ssim": required_ssim,
                "psnr": required_psnr,
                "local_ssim": required_local
            }


            protected = (
                mime == "image/png"
                or "A" in image.getbands()
                or "transparency" in image.info
            )

            if protected:

                scales = [1.0]

                options = [
                    ("WEBP", 100, True),
                    ("PNG", None, True)
                ]

            else:

                scales = self.adaptive_scales(w, h)

                options = [
                    ("WEBP", 80, False),
                    ("WEBP", 90, False),
                    ("WEBP", 95, False),
                    ("JPEG", 85, False),
                    ("JPEG", 92, False),
                    ("JPEG", 96, False)
                ]

            best_raw = raw
            best_mime = mime

            best_score = (
                self.patches(w,h),
                len(raw)
            )

            for scale in scales:

                cw = max(1, round(w*scale))
                ch = max(1, round(h*scale))

                minimum_dimension = (
                    192 if sensitive else 128
                )

                if (
                    scale < 1
                    and min(cw,ch) < minimum_dimension
                ):
                    continue

                if self.patches(cw, ch) > best_score[0]:
                    continue

                candidate = original.resize(
                    (cw,ch),
                    Image.Resampling.LANCZOS
                )

                accepted_at_scale = False

                for fmt, quality, lossless in options:

                    buffer = BytesIO()

                    record = {
                        "scale": scale,
                        "format": fmt,
                        "quality": quality
                    }

                    try:

                        if fmt == "WEBP":

                            candidate.convert(
                                "RGBA" if protected else "RGB"
                            ).save(
                                buffer,
                                format="WEBP",
                                quality=quality,
                                lossless=lossless,
                                method=2
                            )

                            candidate_mime = "image/webp"

                        elif fmt == "JPEG":

                            candidate.convert("RGB").save(
                                buffer,
                                format="JPEG",
                                quality=quality,
                                optimize=True
                            )

                            candidate_mime = "image/jpeg"

                        else:

                            candidate.save(
                                buffer,
                                format="PNG",
                                optimize=True
                            )

                            candidate_mime = "image/png"

                    except (OSError, ValueError):

                        record["status"] = "encoding_failed"
                        audit["candidates"].append(record)
                        continue

                    proposed = buffer.getvalue()

                    record["bytes"] = len(proposed)

                    if len(proposed) >= len(raw)*0.97:

                        record["status"] = "insufficient_reduction"
                        audit["candidates"].append(record)
                        continue

                    with Image.open(BytesIO(proposed)) as check:

                        check.load()

                        if protected:

                            exact = (
                                original.convert("RGBA").tobytes()
                                ==
                                check.convert("RGBA").tobytes()
                            )

                            if not exact:

                                record["status"] = "pixel_mismatch"
                                audit["candidates"].append(record)
                                continue

                            ssim, psnr, local = 1.0, 100.0, 1.0

                        else:

                            ssim, psnr, local = self.validate(
                                original, check
                            )

                        record.update({
                            "ssim": ssim,
                            "psnr": psnr,
                            "local_ssim": local
                        })

                        if (
                            ssim < required_ssim
                            or psnr < required_psnr
                            or local < required_local
                        ):

                            record["status"] = "quality_rejected"
                            audit["candidates"].append(record)
                            continue

                        score = (
                            self.patches(cw,ch),
                            len(proposed)
                        )

                        if score >= best_score:

                            record["status"] = "not_better"
                            audit["candidates"].append(record)
                            continue

                        best_score = score
                        best_raw = proposed
                        best_mime = candidate_mime

                        audit.update({
                            "compressed_bytes": len(proposed),
                            "compressed_dimensions": [cw,ch],
                            "estimated_patches_after":
                                self.patches(cw,ch),
                            "ssim": ssim,
                            "psnr": psnr,
                            "local_ssim": local,
                            "method": fmt.lower() + "_adaptive",
                            "accepted": True
                        })

                        record["status"] = "accepted"
                        audit["candidates"].append(record)

                        accepted_at_scale = True

                if accepted_at_scale and scale < 1:
                    break


            audit["byte_reduction"] = round(
                (1-len(best_raw)/len(raw))*100, 2
            )

            audit["estimated_patch_reduction"] = round(
                (
                    1-audit["estimated_patches_after"]
                    /audit["estimated_patches_before"]
                )*100, 2
            )

            audit["reason"] = (
                "Accepted"
                if audit["accepted"]
                else "All candidates rejected"
            )

            return best_raw, best_mime, audit
