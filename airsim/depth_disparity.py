"""Feed AirSim ground-truth depth to AirStack's stereo disparity planner."""

import array

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, Image, RegionOfInterest
from stereo_msgs.msg import DisparityImage


class DepthDisparity(Node):
    def __init__(self):
        super().__init__("depth_disparity", namespace="robot_1")
        stereo = "sensors/front_stereo"
        self.camera_info = None
        self.publisher = self.create_publisher(DisparityImage, f"{stereo}/disparity", 2)
        self.create_subscription(
            CameraInfo, f"{stereo}/right/camera_info", self.on_camera_info, qos_profile_sensor_data
        )
        self.create_subscription(
            Image, f"{stereo}/right/depth_ground_truth", self.on_depth, qos_profile_sensor_data
        )

    def on_camera_info(self, info):
        self.camera_info = info

    def on_depth(self, depth):
        info = self.camera_info
        if (
            info is None
            or depth.encoding != "32FC1"
            or (depth.width, depth.height, depth.header.frame_id)
            != (info.width, info.height, info.header.frame_id)
            or info.p[0] <= 0
            or info.p[3] >= 0
        ):
            return

        depth_meters = np.ndarray(
            (depth.height, depth.width),
            dtype=">f4" if depth.is_bigendian else "<f4",
            buffer=depth.data,
            strides=(depth.step, 4),
        )
        disparity = np.zeros(depth_meters.shape, dtype="<f4")
        valid = np.isfinite(depth_meters) & (depth_meters > 0)
        np.divide(-info.p[3], depth_meters, out=disparity, where=valid)
        message = DisparityImage(
            header=depth.header,
            image=Image(
                header=depth.header,
                height=depth.height,
                width=depth.width,
                encoding="32FC1",
                step=depth.width * 4,
                data=array.array("B", disparity.tobytes()),
            ),
            f=info.p[0],
            t=-info.p[3] / info.p[0],
            valid_window=RegionOfInterest(width=depth.width, height=depth.height),
            max_disparity=float(disparity.max(initial=0)),
        )
        self.publisher.publish(message)


def main():
    rclpy.init()
    node = DepthDisparity()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
