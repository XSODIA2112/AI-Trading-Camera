"""OpenCV chart-plot boundary detection.

The detector requires repeated horizontal grid lines plus vertical structure.
It returns no ROI when evidence is weak; it never estimates OHLC or prices.
Coordinates refer to the EXIF-oriented source image.
"""
from io import BytesIO


def detect_chart_region_from_image(image_bytes: bytes) -> dict:
    """Find a chart plot using line structure, or fail closed."""
    try:
        import cv2
        import numpy as np
        from PIL import Image, ImageOps
    except ImportError:
        return _unavailable("OpenCV vision dependencies are not installed.")

    try:
        with Image.open(BytesIO(image_bytes)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            original_width, original_height = image.size
            if original_width < 400 or original_height < 250:
                return _unavailable("Image is too small for chart boundary detection.")
            scale = min(1.0, 1600 / original_width, 1200 / original_height)
            if scale < 1:
                image = image.resize((round(original_width * scale),
                                      round(original_height * scale)))
            rgb = np.asarray(image)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        gray = cv2.GaussianBlur(gray, (3, 3), 0)
        edges = cv2.Canny(gray, 45, 135)
        height, width = gray.shape
        min_length = max(80, round(width * 0.28))
        lines = cv2.HoughLinesP(
            edges, 1, np.pi / 180, threshold=max(45, round(width * 0.08)),
            minLineLength=min_length, maxLineGap=max(12, round(width * 0.015)),
        )
        if lines is None:
            return _unavailable("No repeated plot/grid lines were found.")

        horizontal, vertical = [], []
        for raw in lines[:, 0]:
            x1, y1, x2, y2 = map(int, raw)
            dx, dy = abs(x2 - x1), abs(y2 - y1)
            if dx >= min_length and dy <= max(5, round(height * 0.008)):
                horizontal.append((min(x1, x2), max(x1, x2), (y1 + y2) // 2))
            elif dy >= max(55, round(height * 0.12)) and dx <= max(5, round(width * 0.008)):
                vertical.append(((x1 + x2) // 2, min(y1, y2), max(y1, y2)))

        if len(horizontal) < 5:
            return _unavailable("Fewer than five strong horizontal plot lines were found.")

        # Cluster duplicate Hough detections of the same grid line.
        horizontal.sort(key=lambda item: item[2])
        clusters = []
        for line in horizontal:
            if not clusters or line[2] - clusters[-1][-1][2] > max(5, round(height * 0.012)):
                clusters.append([line])
            else:
                clusters[-1].append(line)
        gridlines = []
        for cluster in clusters:
            x_left = min(item[0] for item in cluster)
            x_right = max(item[1] for item in cluster)
            if x_right - x_left >= min_length:
                gridlines.append((x_left, x_right,
                                  round(sum(item[2] for item in cluster) / len(cluster))))
        if len(gridlines) < 5:
            return _unavailable("Repeated horizontal grid structure is ambiguous.")

        left = round(float(np.median([line[0] for line in gridlines])))
        right = round(float(np.median([line[1] for line in gridlines])))
        top, bottom = gridlines[0][2], gridlines[-1][2]
        if (right - left < width * 0.35 or bottom - top < height * 0.25
                or left < width * 0.01 or right > width * 0.99):
            return _unavailable("Grid-line geometry does not define a plausible plot.")

        vertical_support = [
            line for line in vertical
            if line[2] - line[1] >= (bottom - top) * 0.35
        ]
        left_boundary = [
            line for line in vertical_support
            if abs(line[0] - left) <= width * 0.03
        ]
        right_boundary = [
            line for line in vertical_support
            if abs(line[0] - right) <= width * 0.03
        ]
        if not left_boundary or not right_boundary:
            return _unavailable(
                "Horizontal grid lines need independent vertical evidence at both plot boundaries."
            )

        # Require repeated, reasonably distributed gridlines, not one large box.
        gaps = [gridlines[i + 1][2] - gridlines[i][2]
                for i in range(len(gridlines) - 1)]
        positive_gaps = [gap for gap in gaps if gap > 0]
        if len(positive_gaps) < 4:
            return _unavailable("Grid spacing is insufficient for a reliable plot boundary.")
        median_gap = float(np.median(positive_gaps))
        if median_gap <= 0 or max(positive_gaps) > median_gap * 3.5:
            return _unavailable("Grid-line spacing is irregular or ambiguous.")

        # Scale detected coordinates back to the upright original image.
        sx, sy = original_width / width, original_height / height
        x, y = max(0, round(left * sx)), max(0, round(top * sy))
        r, b = min(original_width, round(right * sx)), min(original_height, round(bottom * sy))
        confidence = min(0.90, 0.68 + min(0.12, (len(gridlines) - 5) * 0.02)
                         + min(0.08, (len(left_boundary) + len(right_boundary) - 2) * 0.02))
        return {
            "detected": True,
            "region": {
                "x": x, "y": y, "width": r - x, "height": b - y,
                "x_left": round(x / original_width, 5),
                "y_top": round(y / original_height, 5),
                "x_right": round(r / original_width, 5),
                "y_bottom": round(b / original_height, 5),
            },
            "method": "opencv_hough_grid_and_boundary_detection",
            "confidence": round(confidence, 2),
            "reason": "Repeated horizontal grid lines and independent vertical structure identify a candidate plot area; visual verification is still required.",
            "gridline_count": len(gridlines),
            "vertical_support_count": len(vertical_support),
            "ohlc_available": False,
        }
    except Exception as exc:
        return _unavailable(f"OpenCV chart boundary analysis failed: {type(exc).__name__}.")


def _unavailable(reason: str) -> dict:
    return {
        "detected": False, "region": None,
        "method": "opencv_content_detection_unavailable",
        "confidence": 0.0, "reason": reason, "ohlc_available": False,
    }
