
import math


class VisualTokenEstimator:

    @staticmethod
    def estimate(width, height):

        if width <= 0 or height <= 0:
            raise ValueError("Invalid image dimensions")

        # Local patch-based proxy.
        # Not actual provider token consumption.

        patch_size = 32

        horizontal = math.ceil(width / patch_size)
        vertical = math.ceil(height / patch_size)

        return horizontal * vertical

    @staticmethod
    def reduction(before, after):

        if before <= 0:
            return 0.0

        return round(
            100 * (before - after) / before,
            2
        )
