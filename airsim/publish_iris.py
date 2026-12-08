"""Publish the assembled Isaac Iris as a frame-locked Foxglove model."""

import rclpy
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import ColorRGBA
from visualization_msgs.msg import Marker, MarkerArray


def main():
    rclpy.init()
    node = Node("iris_model", namespace="robot_1")
    qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    publisher = node.create_publisher(Marker, "iris_model", qos)
    dashboard = node.create_publisher(MarkerArray, "/gcs/robot_markers", qos)
    marker = Marker()
    marker.header.frame_id = "base_link"
    marker.ns = "robot_meshes"
    marker.type = Marker.MESH_RESOURCE
    marker.action = Marker.ADD
    marker.pose.orientation.w = 1.0
    marker.scale.x = marker.scale.y = marker.scale.z = 1.0
    marker.color.r = marker.color.g = marker.color.b = marker.color.a = 1.0
    marker.frame_locked = True
    marker.mesh_resource = "package://raven_iris/iris.glb"
    marker.mesh_use_embedded_materials = True
    publisher.publish(marker)
    dashboard.publish(MarkerArray(markers=[marker]))

    def show_trajectory(message):
        # Clear old trajectory marker IDs, then redraw the Iris in the same array.
        trajectory = []
        for point in message.markers:
            if point.action == Marker.DELETEALL:
                continue
            point.ns = "robot_1_traj"
            if point.type == Marker.LINE_STRIP:
                point.scale.x = 0.10
                point.color = ColorRGBA(r=0.10, g=0.80, b=1.0, a=1.0)
                point.colors = []
            trajectory.append(point)
        dashboard.publish(MarkerArray(markers=[Marker(action=Marker.DELETEALL), marker, *trajectory]))

    node.create_subscription(MarkerArray, "trajectory_controller/trajectory_vis", show_trajectory, 10)
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
