import io
import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from PIL import Image

from backend.stdlib_server import create_server, _analyze_image


def make_jpeg(width=64, height=48):
    output = io.BytesIO()
    Image.new("RGB", (width, height), (40, 80, 120)).save(output, format="JPEG")
    return output.getvalue()


def multipart_body(image: bytes, image_type: str = "image/jpeg", field: str = "frame"):
    boundary = "camera-test-boundary"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="camera.jpg"\r\n'
        f"Content-Type: {image_type}\r\n\r\n"
    ).encode("ascii") + image + f"\r\n--{boundary}--\r\n".encode("ascii")
    return boundary, body


class StandardLibraryServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server("127.0.0.1", 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        host, port = cls.server.server_address
        cls.base_url = f"http://{host}:{port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def request(self, path, method="GET", body=None, content_type=None):
        headers = {}
        if content_type:
            headers["Content-Type"] = content_type
        request = Request(
            self.base_url + path,
            data=body,
            headers=headers,
            method=method,
        )
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            payload = response.read()
            parsed = json.loads(payload) if response.headers.get_content_type() == "application/json" else payload
            return response.status, parsed, response.headers

    def post_image(self, image, image_type="image/jpeg", field="frame"):
        boundary, body = multipart_body(image, image_type, field)
        return self.request(
            "/api/analyze",
            method="POST",
            body=body,
            content_type=f"multipart/form-data; boundary={boundary}",
        )

    def test_home_page_is_served(self):
        status, body, headers = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"AI Trading Camera", body)
        self.assertEqual(headers.get_content_type(), "text/html")

    def test_static_javascript_is_served(self):
        status, body, headers = self.request("/static/app.js")
        self.assertEqual(status, 200)
        self.assertIn(b"sendFrame", body)
        self.assertEqual(headers.get_content_type(), "text/javascript")

    def test_manifest_is_served(self):
        status, body, headers = self.request("/static/manifest.webmanifest")
        self.assertEqual(status, 200)
        self.assertIn(b"AI Trading Camera", body)
        self.assertEqual(headers.get_content_type(), "application/manifest+json")

    def test_health_endpoint_reports_wait(self):
        status, body, _ = self.request("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["decision"], "WAIT")

    def test_market_endpoint_rejects_otc_like_symbol(self):
        status, body, _ = self.request("/api/market/candles?symbol=OTC%2FEUR&interval=1min&outputsize=40")
        self.assertEqual(status, 400)
        self.assertIn("BASE/QUOTE", body["detail"])

    def test_market_endpoint_requires_provider_api_key(self):
        with patch.dict("os.environ", {}, clear=True):
            status, body, _ = self.request("/api/market/candles?symbol=EUR%2FUSD&interval=1min&outputsize=40")
        self.assertEqual(status, 503)
        self.assertIn("TWELVE_DATA_API_KEY", body["detail"])

    def test_otc_endpoint_requires_server_api_key(self):
        with patch.dict("os.environ", {}, clear=True):
            status, body, _ = self.request("/api/otc/candles?symbol=EURUSD_otc&tf=60&limit=40")
        self.assertEqual(status, 503)
        self.assertIn("OTCHARTS_API_KEY", body["detail"])

    def test_otc_endpoint_rejects_standard_fx_symbol(self):
        status, body, _ = self.request("/api/otc/candles?symbol=EUR%2FUSD&tf=60&limit=40")
        self.assertEqual(status, 400)
        self.assertIn("_otc", body["detail"])

    def test_valid_jpeg_upload_returns_wait_for_unsupported_small_layout(self):
        status, body, _ = self.post_image(make_jpeg())
        self.assertEqual(status, 200)
        self.assertEqual(body["decision"], "WAIT")
        self.assertEqual(body["indicators"], {})
        self.assertEqual(body["image"]["format"], "jpeg")
        self.assertEqual(body["image"]["width"], 64)
        self.assertEqual(body["image"]["height"], 48)
        self.assertFalse(body["chart"]["ohlc_available"])
        self.assertEqual(body["chart"]["visual_candles"], [])
        self.assertEqual(body["chart"]["coordinate_system"], "normalized_exif_oriented_image")
        self.assertFalse(body["chart"]["region"]["detected"])
        self.assertFalse(body["chart"]["roi_applied"])

    def test_supported_pocket_option_layout_passes_roi_to_detector(self):
        with patch("backend.stdlib_server.detect_chart") as mocked_detector:
            mocked_detector.return_value = {
                "detected": False,
                "visual_candles": [],
                "count": 0,
                "coordinate_system": "normalized_original_image",
                "price_levels_available": False,
                "ohlc_available": False,
                "roi_applied": True,
                "reason": "No candle candidates.",
            }
            result = _analyze_image(make_jpeg(1920, 1080), "image/jpeg")

        expected_roi = {
            "x": 64,
            "y": 184,
            "width": 1212,
            "height": 683,
            "x_left": 0.03333,
            "y_top": 0.17037,
            "x_right": 0.66458,
            "y_bottom": 0.80278,
        }
        args, kwargs = mocked_detector.call_args
        self.assertEqual(args[0], make_jpeg(1920, 1080))
        self.assertEqual(kwargs["roi"], expected_roi)
        self.assertTrue(kwargs["require_roi"])
        self.assertTrue(result["chart"]["region"]["detected"])
        self.assertTrue(result["chart"]["roi_applied"])
        self.assertEqual(result["decision"], "WAIT")
        self.assertFalse(result["chart"]["ohlc_available"])


    def test_opencv_content_roi_is_preferred_when_confident(self):
        detected_roi = {
            "detected": True,
            "region": {
                "x": 90, "y": 100, "width": 700, "height": 400,
                "x_left": 0.1, "y_top": 0.16667,
                "x_right": 0.87778, "y_bottom": 0.83333,
            },
            "method": "opencv_hough_grid_and_boundary_detection",
            "confidence": 0.80,
            "reason": "Synthetic grid and boundaries.",
            "ohlc_available": False,
        }
        with patch("backend.stdlib_server.detect_chart_region_from_image",
                   return_value=detected_roi), patch(
                       "backend.stdlib_server.detect_chart"
                   ) as mocked_detector:
            mocked_detector.return_value = {
                "detected": False, "visual_candles": [], "count": 0,
                "coordinate_system": "normalized_exif_oriented_image",
                "price_levels_available": False, "ohlc_available": False,
                "roi_applied": True, "reason": "No candle candidates.",
            }
            result = _analyze_image(make_jpeg(900, 600), "image/jpeg")

        self.assertEqual(mocked_detector.call_args.kwargs["roi"], detected_roi["region"])
        self.assertTrue(mocked_detector.call_args.kwargs["require_roi"])
        self.assertEqual(result["chart"]["region"]["method"],
                         "opencv_hough_grid_and_boundary_detection")
        self.assertEqual(result["decision"], "WAIT")
        self.assertFalse(result["chart"]["ohlc_available"])

    def test_low_confidence_photographed_layout_skips_pixel_inspection(self):
        with patch("backend.stdlib_server.detect_chart") as mocked_detector:
            result = _analyze_image(make_jpeg(1280, 720), "image/jpeg")

        mocked_detector.assert_not_called()
        self.assertEqual(
            result["chart"]["region"]["method"],
            "pocket_option_photographed_1280x720_sample",
        )
        self.assertEqual(result["chart"]["region"]["confidence"], 0.30)
        self.assertFalse(result["chart"]["detected"])
        self.assertFalse(result["chart"]["roi_applied"])
        self.assertEqual(result["chart"]["count"], 0)
        self.assertEqual(result["chart"]["visual_candles"], [])
        self.assertIn("below the minimum", result["chart"]["reason"])
        self.assertEqual(result["decision"], "WAIT")
        self.assertFalse(result["chart"]["ohlc_available"])

    def test_medium_confidence_chart_layout_skips_pixel_inspection(self):
        with patch("backend.stdlib_server.detect_chart") as mocked_detector:
            result = _analyze_image(make_jpeg(1500, 952), "image/jpeg")

        mocked_detector.assert_not_called()
        self.assertEqual(
            result["chart"]["region"]["method"],
            "pocket_option_chart_focused_layout_heuristic",
        )
        self.assertEqual(result["chart"]["region"]["confidence"], 0.45)
        self.assertFalse(result["chart"]["roi_applied"])
        self.assertEqual(result["decision"], "WAIT")

    def test_corrupt_jpeg_signature_is_rejected(self):
        status, body, _ = self.post_image(b"\xff\xd8\xff" + b"not-a-real-jpeg")
        self.assertEqual(status, 400)
        self.assertIn("could not be fully decoded", body["detail"])

    def test_unsupported_image_mime_type_is_rejected(self):
        status, body, _ = self.post_image(b"GIF89a", "image/gif")
        self.assertEqual(status, 415)
        self.assertIn("JPEG, PNG, or WebP", body["detail"])

    def test_invalid_image_signature_is_rejected(self):
        status, body, _ = self.post_image(b"not-an-image")
        self.assertEqual(status, 400)
        self.assertIn("Unsupported image", body["detail"])

    def test_missing_frame_field_is_rejected(self):
        status, body, _ = self.post_image(make_jpeg(), field="other")
        self.assertEqual(status, 400)
        self.assertIn("frame", body["detail"])

    def test_oversized_image_is_rejected(self):
        with patch("backend.stdlib_server.MAX_IMAGE_BYTES", 32):
            status, body, _ = self.post_image(b"\xff\xd8\xff" + b"x" * 30)
        self.assertEqual(status, 413)
        self.assertIn("size limit", body["detail"])


if __name__ == "__main__":
    unittest.main()
