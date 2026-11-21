"""Resolve trustworthy backgrounds for graphic documents opened on the iPad."""

from __future__ import annotations

import base64
import hashlib
from typing import Any

from PySide6.QtGui import QImage


class GraphicDocumentBackgroundResolver:
    """Choose a reliable raster background without mutating stored sidecar data."""

    _MIN_EXISTING_INFORMATION = 0.008
    _NEAR_WHITE_INFORMATION = 0.002
    _RELATIVE_INFORMATION_LIMIT = 0.12

    def resolve_for_open(
        self,
        document: dict[str, Any],
        paired_image_base64: str,
    ) -> tuple[dict[str, Any], bool]:
        """Return an iPad-safe document and whether the paired image was recovered."""
        resolved = dict(document)
        stored_background_base64 = str(
            document.get("background_image_base64", "") or ""
        )
        stored_background = self.decode_base64_image(stored_background_base64)

        paired_image = self.decode_base64_image(paired_image_base64)
        if paired_image is None:
            return resolved, False

        try:
            paired_image_bytes = base64.b64decode(
                paired_image_base64,
                validate=True,
            )
        except (ValueError, TypeError):
            return resolved, False
        resolved.setdefault(
            "paired_image_sha256",
            hashlib.sha256(paired_image_bytes).hexdigest(),
        )

        if self._paired_image_was_replaced(
            document,
            paired_image_base64,
            paired_image,
        ):
            resolved["background_image_base64"] = paired_image_base64
            resolved["background_is_authoritative"] = True
            resolved["paired_image_sha256"] = hashlib.sha256(
                paired_image_bytes
            ).hexdigest()
            resolved["canvas_width"] = paired_image.width()
            resolved["canvas_height"] = paired_image.height()
            return resolved, True

        # Version-2 companions explicitly record that their stored background is
        # intentional. A white/transparent page is a valid editable background
        # and must never be mistaken for a broken legacy snapshot merely because
        # the flattened paired image now contains dark PencilKit strokes.
        if bool(document.get("background_is_authoritative")) and stored_background is not None:
            return resolved, False

        if not self._should_recover_from_paired_image(
            stored_background,
            paired_image,
        ):
            return resolved, False

        resolved["background_image_base64"] = paired_image_base64

        # The paired image is already the authoritative flattened visual result.
        # Legacy editable layers must not be drawn again over those same pixels.
        drawing = str(document.get("drawing_data_base64", "") or "")
        image_objects = document.get("image_objects")
        has_image_objects = isinstance(image_objects, list) and bool(image_objects)
        if drawing or has_image_objects:
            resolved["drawing_data_base64"] = ""
            resolved["image_objects"] = []

        return resolved, True

    @staticmethod
    def _paired_image_was_replaced(
        document: dict[str, Any],
        paired_image_base64: str,
        paired_image: QImage,
    ) -> bool:
        """Detect an out-of-band raster replacement without discarding Pencil data."""
        expected_hash = str(
            document.get("paired_image_sha256", "") or ""
        ).strip()
        if expected_hash:
            try:
                raw = base64.b64decode(paired_image_base64, validate=True)
            except (ValueError, TypeError):
                return False
            return hashlib.sha256(raw).hexdigest() != expected_hash

        try:
            paired_bytes = base64.b64decode(
                paired_image_base64,
                validate=True,
            )
            previous_background = str(
                document.get("background_image_base64", "") or ""
            )
            previous_bytes = base64.b64decode(
                previous_background,
                validate=True,
            ) if previous_background else b""
        except (ValueError, TypeError):
            paired_bytes = b""
            previous_bytes = b""

        if paired_bytes and previous_bytes:
            if hashlib.sha256(paired_bytes).digest() != hashlib.sha256(
                previous_bytes
            ).digest():
                return True

        try:
            expected_width = int(document.get("canvas_width", 0) or 0)
            expected_height = int(document.get("canvas_height", 0) or 0)
        except (TypeError, ValueError):
            return False
        return (
            expected_width > 0
            and expected_height > 0
            and (
                expected_width != paired_image.width()
                or expected_height != paired_image.height()
            )
        )

    def decode_base64_image(self, encoded: str) -> QImage | None:
        """Decode a base64 raster image, returning None for invalid data."""
        if not encoded:
            return None
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError):
            return None
        image = QImage.fromData(raw)
        if image.isNull():
            return None
        return image

    def informative_pixel_fraction(self, image: QImage) -> float:
        """Estimate the visible non-white information contained in an image."""
        if image.isNull():
            return 0.0
        sample = image.scaled(96, 96)
        if sample.isNull() or sample.width() <= 0 or sample.height() <= 0:
            return 0.0

        informative = 0
        total = sample.width() * sample.height()
        for y in range(sample.height()):
            for x in range(sample.width()):
                color = sample.pixelColor(x, y)
                if (
                    color.alpha() >= 16
                    and min(color.red(), color.green(), color.blue()) < 242
                ):
                    informative += 1
        return informative / max(total, 1)

    def is_suspicious_blank_replacement(
        self,
        candidate: QImage,
        existing: QImage,
    ) -> bool:
        """Return True when a new render is nearly white but the existing image is not."""
        candidate_fraction = self.informative_pixel_fraction(candidate)
        existing_fraction = self.informative_pixel_fraction(existing)
        return (
            existing_fraction >= self._MIN_EXISTING_INFORMATION
            and candidate_fraction < self._NEAR_WHITE_INFORMATION
            and candidate_fraction
            < existing_fraction * self._RELATIVE_INFORMATION_LIMIT
        )

    def _should_recover_from_paired_image(
        self,
        stored_background: QImage | None,
        paired_image: QImage,
    ) -> bool:
        paired_fraction = self.informative_pixel_fraction(paired_image)
        if paired_fraction < self._MIN_EXISTING_INFORMATION:
            return False
        if stored_background is None:
            return True

        stored_fraction = self.informative_pixel_fraction(stored_background)
        return (
            stored_fraction < self._NEAR_WHITE_INFORMATION
            and stored_fraction < paired_fraction * self._RELATIVE_INFORMATION_LIMIT
        )
