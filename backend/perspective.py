"""Conservative perspective rectification for photographed chart panels.

This helper is intentionally not wired into the live analysis pipeline yet.
It must be validated against labeled real-device images before enabling it.
"""
from io import BytesIO


def rectify_chart_perspective(image_bytes: bytes) -> dict:
    """Return a perspective-corrected image only for a clear convex quadrilateral."""
    try:
        import cv2
        import numpy as np
        from PIL import Image, ImageOps
    except ImportError:
        return _unavailable("OpenCV vision dependencies are not installed.")

    try:
        with Image.open(BytesIO(image_bytes)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            width, height = image.size
            if width < 400 or height < 250:
                return _unavailable("Image is too small for perspective analysis.")
            scale = min(1.0, 1600 / width, 1200 / height)
            working = image.resize((round(width * scale), round(height * scale))) if scale < 1 else image
            rgb = np.asarray(working)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(gray, 45, 140)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
        closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel, iterations=2)
        contours, _ = cv2.findContours(closed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        image_area = float(gray.shape[0] * gray.shape[1])
        candidates = []
        for contour in contours:
            perimeter = cv2.arcLength(contour, True)
            if perimeter <= 0:
                continue
            polygon = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
            if len(polygon) != 4 or not cv2.isContourConvex(polygon):
                continue
            points = polygon.reshape(4, 2).astype("float32")
            area = abs(float(cv2.contourArea(polygon)))
            fraction = area / image_area
            if not 0.15 <= fraction <= 0.92:
                continue
            ordered = _order_points(points)
            top_left, top_right, bottom_right, bottom_left = ordered
            top = float(np.linalg.norm(top_right - top_left))
            bottom = float(np.linalg.norm(bottom_right - bottom_left))
            left = float(np.linalg.norm(bottom_left - top_left))
            right = float(np.linalg.norm(bottom_right - top_right))
            out_width = int(round(max(top, bottom)))
            out_height = int(round(max(left, right)))
            if out_width < 300 or out_height < 180:
                continue
            aspect = out_width / out_height
            if not 1.15 <= aspect <= 2.8:
                continue
            # Reject extreme keystone shapes; a mild trapezoid is acceptable.
            if min(top, bottom) / max(top, bottom) < 0.55:
                continue
            if min(left, right) / max(left, right) < 0.55:
                continue
            candidates.append((area, ordered, out_width, out_height, fraction))

        if not candidates:
            return _unavailable("No clear landscape quadrilateral was found.")
        candidates.sort(key=lambda item: item[0], reverse=True)
        area, points, out_width, out_height, fraction = candidates[0]
        destination = np.array([
            [0, 0], [out_width - 1, 0],
            [out_width - 1, out_height - 1], [0, out_height - 1],
        ], dtype="float32")
        matrix = cv2.getPerspectiveTransform(points, destination)
        warped = cv2.warpPerspective(rgb, matrix, (out_width, out_height),
                                     flags=cv2.INTER_CUBIC,
                                     borderMode=cv2.BORDER_REPLICATE)
        ok, encoded = cv2.imencode(".png", cv2.cvtColor(warped, cv2.COLOR_RGB2BGR))
        if not ok:
            return _unavailable("Perspective-corrected image could not be encoded.")
        sx, sy = width / gray.shape[1], height / gray.shape[0]
        original_points = [
            [round(float(point[0] * sx), 2), round(float(point[1] * sy), 2)]
            for point in points
        ]
        confidence = round(min(0.82, 0.68 + min(0.14, fraction * 0.2)), 2)
        return {
            "detected": True,
            "image_bytes": encoded.tobytes(),
            "method": "opencv_convex_quadrilateral_perspective_transform",
            "confidence": confidence,
            "corners": original_points,
            "width": out_width,
            "height": out_height,
            "reason": "A landscape convex quadrilateral was rectified; validate this candidate against the source frame before relying on its geometry.",
        }
    except Exception as exc:
        return _unavailable(f"Perspective analysis failed: {type(exc).__name__}.")


def _order_points(points):
    import numpy as np

    sums = points.sum(axis=1)
    differences = np.diff(points, axis=1).reshape(-1)
    return np.array([
        points[np.argmin(sums)],
        points[np.argmin(differences)],
        points[np.argmax(sums)],
        points[np.argmax(differences)],
    ], dtype="float32")


def _unavailable(reason: str) -> dict:
    return {
        "detected": False,
        "image_bytes": None,
        "method": "perspective_correction_unavailable",
        "confidence": 0.0,
        "corners": [],
        "width": None,
        "height": None,
        "reason": reason,
    }
