from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from calibration.transform_utils import matrix_from_rvec_tvec


@dataclass
class CameraIntrinsics:
    camera_matrix: np.ndarray
    dist_coeffs: np.ndarray


class ChArUcoTargetDetector:
    def __init__(
        self,
        squares_x: int,
        squares_y: int,
        square_length: float,
        marker_length: float,
        dictionary_name: str,
    ):
        if not hasattr(cv2, "aruco"):
            raise RuntimeError("OpenCV aruco module is unavailable. Install opencv-contrib-python if needed.")

        dictionary_id = getattr(cv2.aruco, dictionary_name, None)
        if dictionary_id is None:
            raise ValueError(f"Unsupported ArUco dictionary: {dictionary_name}")

        self.squares_x = squares_x
        self.squares_y = squares_y
        self.square_length = square_length
        self.marker_length = marker_length
        self.dictionary_name = dictionary_name
        self.dictionary = self._create_dictionary(dictionary_id)
        self.board = self._create_board(
            squares_x,
            squares_y,
            square_length,
            marker_length,
            self.dictionary,
        )
        self.detector_params = self._create_detector_params()

    def detect(self, color_image: np.ndarray, camera_intrinsics: dict[str, Any] | CameraIntrinsics) -> dict[str, Any]:
        intrinsics = self._normalize_intrinsics(camera_intrinsics)
        debug_image = color_image.copy()
        grayscale = cv2.cvtColor(color_image, cv2.COLOR_BGR2GRAY)

        marker_corners, marker_ids, _ = self._detect_markers(grayscale)

        if marker_ids is None or len(marker_ids) == 0:
            return {
                "success": False,
                "T_camera_target": None,
                "num_corners": 0,
                "num_markers": 0,
                "debug_image": debug_image,
                "marker_ids": [],
                "charuco_corners": None,
                "charuco_ids": None,
                "rvec": None,
                "tvec": None,
            }

        cv2.aruco.drawDetectedMarkers(debug_image, marker_corners, marker_ids)
        if hasattr(cv2.aruco, "interpolateCornersCharuco"):
            num_corners, charuco_corners, charuco_ids = cv2.aruco.interpolateCornersCharuco(
                marker_corners, marker_ids, grayscale, self.board,
                cameraMatrix=intrinsics.camera_matrix, distCoeffs=intrinsics.dist_coeffs,
            )
        else:
            config = cv2.aruco.CharucoParameters()
            config.cameraMatrix = intrinsics.camera_matrix
            config.distCoeffs = intrinsics.dist_coeffs
            detector = cv2.aruco.CharucoDetector(self.board, config, self.detector_params)
            charuco_corners, charuco_ids, _, _ = detector.detectBoard(
                grayscale, markerCorners=marker_corners, markerIds=marker_ids)
            num_corners = len(charuco_ids) if charuco_ids is not None else 0

        if charuco_ids is not None and len(charuco_ids) > 0:
            cv2.aruco.drawDetectedCornersCharuco(debug_image, charuco_corners, charuco_ids, (0, 255, 0))

        if num_corners is None or num_corners < 4:
            return {
                "success": False,
                "T_camera_target": None,
                "num_corners": int(num_corners or 0),
                "num_markers": int(len(marker_ids)),
                "debug_image": debug_image,
                "marker_ids": marker_ids.reshape(-1).astype(int).tolist(),
                "charuco_corners": charuco_corners,
                "charuco_ids": charuco_ids,
                "rvec": None,
                "tvec": None,
            }

        if hasattr(cv2.aruco, "estimatePoseCharucoBoard"):
            pose_ok, rvec, tvec = cv2.aruco.estimatePoseCharucoBoard(
                charuco_corners, charuco_ids, self.board,
                intrinsics.camera_matrix, intrinsics.dist_coeffs, None, None,
            )
        else:
            points, pixels = self.board.matchImagePoints(charuco_corners, charuco_ids)
            pose_ok, rvec, tvec = cv2.solvePnP(
                points, pixels, intrinsics.camera_matrix, intrinsics.dist_coeffs,
            )

        if not pose_ok:
            return {
                "success": False,
                "T_camera_target": None,
                "num_corners": int(num_corners),
                "num_markers": int(len(marker_ids)),
                "debug_image": debug_image,
                "marker_ids": marker_ids.reshape(-1).astype(int).tolist(),
                "charuco_corners": charuco_corners,
                "charuco_ids": charuco_ids,
                "rvec": None,
                "tvec": None,
            }

        cv2.drawFrameAxes(
            debug_image,
            intrinsics.camera_matrix,
            intrinsics.dist_coeffs,
            rvec,
            tvec,
            self.square_length * 2.0,
        )
        return {
            "success": True,
            "T_camera_target": matrix_from_rvec_tvec(rvec, tvec),
            "num_corners": int(num_corners),
            "num_markers": int(len(marker_ids)),
            "debug_image": debug_image,
            "marker_ids": marker_ids.reshape(-1).astype(int).tolist(),
            "charuco_corners": charuco_corners,
            "charuco_ids": charuco_ids,
            "rvec": rvec,
            "tvec": tvec,
        }

    @staticmethod
    def _normalize_intrinsics(payload: dict[str, Any] | CameraIntrinsics) -> CameraIntrinsics:
        if isinstance(payload, CameraIntrinsics):
            return payload
        return CameraIntrinsics(
            camera_matrix=np.asarray(payload["camera_matrix"], dtype=np.float64).reshape(3, 3),
            dist_coeffs=np.asarray(payload.get("dist_coeffs", [0, 0, 0, 0, 0]), dtype=np.float64).reshape(-1, 1),
        )

    @staticmethod
    def _create_dictionary(dictionary_id):
        if hasattr(cv2.aruco, "getPredefinedDictionary"):
            return cv2.aruco.getPredefinedDictionary(dictionary_id)
        return cv2.aruco.Dictionary_get(dictionary_id)

    @staticmethod
    def _create_board(
        squares_x: int,
        squares_y: int,
        square_length: float,
        marker_length: float,
        dictionary,
    ):
        if hasattr(cv2.aruco, "CharucoBoard_create"):
            return cv2.aruco.CharucoBoard_create(
                squares_x,
                squares_y,
                square_length,
                marker_length,
                dictionary,
            )
        if hasattr(cv2.aruco, "CharucoBoard"):
            return cv2.aruco.CharucoBoard(
                (squares_x, squares_y),
                square_length,
                marker_length,
                dictionary,
            )
        raise RuntimeError("OpenCV aruco CharucoBoard API is unavailable.")

    @staticmethod
    def _create_detector_params():
        if hasattr(cv2.aruco, "DetectorParameters_create"):
            return cv2.aruco.DetectorParameters_create()
        if hasattr(cv2.aruco, "DetectorParameters"):
            return cv2.aruco.DetectorParameters()
        raise RuntimeError("OpenCV aruco DetectorParameters API is unavailable.")

    def _detect_markers(self, grayscale: np.ndarray):
        if hasattr(cv2.aruco, "detectMarkers"):
            return cv2.aruco.detectMarkers(
                grayscale,
                self.dictionary,
                parameters=self.detector_params,
            )
        if hasattr(cv2.aruco, "ArucoDetector"):
            detector = cv2.aruco.ArucoDetector(self.dictionary, self.detector_params)
            marker_corners, marker_ids, rejected = detector.detectMarkers(grayscale)
            return marker_corners, marker_ids, rejected
        raise RuntimeError("OpenCV aruco marker detection API is unavailable.")
