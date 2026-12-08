"""Keep the AirStack tilt command aligned with the Iris during AirSim turns."""

import math

from geometry_msgs.msg import Quaternion
from mav_msgs.msg import AttitudeThrust, RollPitchYawrateThrust
from nav_msgs.msg import Odometry
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data


def tilt_and_heading(roll, pitch, measured_yaw, target_yaw):
    # Apply tilt in the measured heading frame, then rotate about the commanded
    # thrust axis. Changing the target heading leaves the thrust direction intact.
    sr, cr = math.sin(roll / 2), math.cos(roll / 2)
    sp, cp = math.sin(pitch / 2), math.cos(pitch / 2)
    tilt_x, tilt_y, tilt_z, tilt_w = sr * cp, cr * sp, -sr * sp, cr * cp
    heading = target_yaw / 2
    tilt_angle = measured_yaw - heading
    return Quaternion(
        x=tilt_x * math.cos(tilt_angle) - tilt_y * math.sin(tilt_angle),
        y=tilt_x * math.sin(tilt_angle) + tilt_y * math.cos(tilt_angle),
        z=tilt_w * math.sin(heading) + tilt_z * math.cos(heading),
        w=tilt_w * math.cos(heading) - tilt_z * math.sin(heading),
    )


class AttitudeControl(Node):
    def __init__(self):
        super().__init__("airsim_attitude_control", namespace="robot_1")
        self.yaw = None
        self.heading = None
        self.command_stamp = None
        self.max_yaw_rate = math.radians(45)
        self.publisher = self.create_publisher(AttitudeThrust, "interface/cmd_attitude_thrust", 1)
        self.create_subscription(
            Odometry, "odometry_conversion/odometry", self.on_odometry, qos_profile_sensor_data
        )
        self.create_subscription(
            RollPitchYawrateThrust, "control/attitude_unlimited", self.on_command, 1
        )

    def on_odometry(self, odometry):
        q = odometry.pose.pose.orientation
        self.yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y**2 + q.z**2))

    def on_command(self, command):
        if self.yaw is None:
            return
        timestamp = command.header.stamp.sec + command.header.stamp.nanosec * 1e-9
        elapsed = 0.0 if self.command_stamp is None else timestamp - self.command_stamp
        if self.heading is None or elapsed < 0 or elapsed > 0.5:
            self.heading = self.yaw
        self.command_stamp = timestamp
        # This AirStack message carries the desired yaw angle in yaw_rate.
        error = math.remainder(command.yaw_rate - self.heading, math.tau)
        step = self.max_yaw_rate * min(0.1, max(elapsed, 0.0))
        self.heading = math.remainder(self.heading + max(-step, min(step, error)), math.tau)
        attitude = tilt_and_heading(command.roll, command.pitch, self.yaw, self.heading)
        self.publisher.publish(AttitudeThrust(header=command.header, attitude=attitude, thrust=command.thrust))


def main():
    rclpy.init()
    node = AttitudeControl()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
