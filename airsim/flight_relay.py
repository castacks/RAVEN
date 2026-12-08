"""Route the Foxglove Robot Tasks flight buttons to the pinned AirStack stack."""

import json
import math
import time

from airstack_msgs.msg import FixedTrajectory
from airstack_msgs.srv import TakeoffLandingCommand, TrajectoryMode
from behavior_tree_msgs.msg import BehaviorTreeCommand, BehaviorTreeCommands, Status
from diagnostic_msgs.msg import KeyValue
from geometry_msgs.msg import PoseStamped
from mavros_msgs.msg import State
from nav_msgs.msg import Odometry, Path
import rclpy
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import Float32, String
from visualization_msgs.msg import Marker


CONDITIONS = {
    "takeoff": "Auto Takeoff Commanded",
    "land": "Land Commanded",
    "pause": "Pause Commanded",
    "global_plan": "Global Plan Commanded",
    "fixed_trajectory": "Fixed Trajectory Commanded",
}
TASKS = ("takeoff", "land", "semantic_search", "navigate", "fixed_trajectory")
TRAJECTORY_FIELDS = {
    "Circle": ("radius",),
    "Figure8": ("length", "width", "height", "max_acceleration"),
    "Racetrack": ("length", "width", "height", "turn_velocity", "max_acceleration"),
    "Line": ("length", "height", "max_acceleration"),
    "Point": ("x", "y", "height", "max_acceleration"),
    "Lawnmower": ("length", "width", "height", "vertical"),
}


def parse_waypoints(goal):
    points = [tuple(map(float, point)) for point in goal["waypoints"]]
    tolerance = float(goal.get("goal_tolerance_m", 1))
    if (not points or any(len(point) != 3 or not all(map(math.isfinite, point)) for point in points)
            or not math.isfinite(tolerance) or tolerance <= 0):
        raise ValueError("Enter map waypoints as [x, y, z] and a positive tolerance.")
    return points, tolerance


def parse_fixed_trajectory(goal):
    kind = goal["type"]
    values = goal["attributes"]
    if kind not in TRAJECTORY_FIELDS or not isinstance(values, dict):
        raise ValueError("Select a supported trajectory type.")
    frame = values.get("frame_id", "base_link")
    if frame not in ("map", "base_link"):
        raise ValueError("Choose the map or base_link frame.")
    attributes = [KeyValue(key="frame_id", value=frame)]
    for field in ("velocity", *TRAJECTORY_FIELDS[kind]):
        value = float(values[field])
        if (not math.isfinite(value)
                or field in ("velocity", "radius", "length", "width", "max_acceleration", "turn_velocity") and value <= 0
                or field == "vertical" and value not in (0, 1)):
            raise ValueError(f"Invalid value for {field}.")
        attributes.append(KeyValue(key=field, value=str(int(value) if field == "vertical" else value)))
    return FixedTrajectory(type=kind, attributes=attributes)


class FlightRelay(Node):
    def __init__(self):
        super().__init__("raven_flight_relay", namespace="robot_1")
        self.state = None
        self.altitude = None
        self.odom = None
        self.active = None
        self.started = 0.0
        self.saw_motion = False
        self.query = ""
        self.query_seen = False
        self.plan_started = False
        self.waypoints = []
        self.goal_tolerance = 1.0
        self.commands = self.create_publisher(BehaviorTreeCommands, "behavior/behavior_tree_commands", 10)
        self.prompt = self.create_publisher(String, "/input_prompt", 10)
        self.plan_pub = self.create_publisher(Path, "global_plan", 10)
        self.fixed_pub = self.create_publisher(FixedTrajectory, "fixed_trajectory_generator/fixed_trajectory_command", 10)
        self.planner = self.create_client(TakeoffLandingCommand, "takeoff_landing_planner/set_takeoff_landing_command")
        self.controller = self.create_client(TrajectoryMode, "trajectory_controller/set_trajectory_mode")
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.replies = {}
        for task in TASKS:
            self.replies[task] = {
                suffix: self.create_publisher(String, f"tasks/{task}/relay_{suffix}", qos)
                for suffix, qos in (("status", latched), ("result", latched), ("feedback", 10))
            }
            self.create_subscription(String, f"tasks/{task}/goal", lambda msg, name=task: self.goal(name, msg), 10)
            self.create_subscription(String, f"tasks/{task}/cancel", lambda _msg, name=task: self.cancel(name), 10)
            if task in ("land", "takeoff"):
                self.create_subscription(
                    String, f"takeoff_landing_planner/{'landing' if task == 'land' else 'takeoff'}_state",
                    lambda msg, name=task: self.planner_state(name, msg.data), 10,
                )
        self.create_subscription(State, "interface/mavros/state", self.update_state, 10)
        self.create_subscription(Odometry, "odom_ground_truth", self.update_altitude, 10)
        self.create_subscription(Odometry, "odometry_conversion/odometry", self.update_odom, 10)
        self.create_subscription(Marker, "/mode_text", self.update_query_status, 10)
        self.create_subscription(Path, "raven/global_plan", self.update_raven_plan, 10)
        self.create_subscription(Float32, "trajectory_controller/trajectory_completion_percentage",
                                 self.update_fixed_progress, 10)
        self.create_timer(0.5, self.feedback)

    def update_state(self, message):
        self.state = message

    def update_altitude(self, message):
        self.altitude = message.pose.pose.position.z

    def update_odom(self, message):
        self.odom = message

    def emit(self, task, suffix, **body):
        self.replies[task][suffix].publish(String(data=json.dumps(body)))

    def command(self, task=None, clear_conditions=()):
        commands = [
            BehaviorTreeCommand(condition_name=condition, status=Status.SUCCESS if key == task else Status.FAILURE)
            for key, condition in CONDITIONS.items()
        ]
        commands.extend(BehaviorTreeCommand(condition_name=condition, status=Status.FAILURE)
                        for condition in clear_conditions)
        self.commands.publish(BehaviorTreeCommands(commands=commands))

    def goal(self, task, message):
        try:
            goal = json.loads(message.data)
            if not isinstance(goal, dict):
                raise ValueError("expected a goal object")
        except ValueError:
            self.complete(task, "failed", "The flight goal could not be read.")
            return
        if self.active:
            self.emit(task, "feedback", status=f"{self.active.capitalize()} is already running.")
            return
        if self.state is None or not self.state.connected or self.altitude is None:
            self.complete(task, "failed", "PX4 pose and connection are required.")
            return
        if task == "takeoff" and self.state.armed and self.altitude > 0.5:
            self.complete(task, "failed", "The Iris is already airborne.")
            return
        if task == "land" and not self.state.armed:
            self.complete(task, "succeeded", "The Iris is already disarmed.")
            return
        if task not in ("takeoff", "land") and (not self.state.armed or self.altitude < 0.5 or self.odom is None):
            self.complete(task, "failed", "Complete takeoff before starting this task.")
            return
        try:
            if task == "semantic_search":
                targets = [label.strip().lower() for label in goal["query"].split(",") if label.strip()]
                if not targets or any("\n" in label or "\r" in label for label in targets):
                    raise ValueError("Enter a target object or comma-separated targets.")
                self.query = ", ".join(targets)
            elif task == "navigate":
                self.waypoints, self.goal_tolerance = parse_waypoints(goal)
            elif task == "fixed_trajectory":
                trajectory = parse_fixed_trajectory(goal)
                if not self.controller.service_is_ready():
                    raise ValueError("The AirStack trajectory controller is unavailable.")
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            self.complete(task, "failed", str(error))
            return
        self.active = task
        self.started = time.monotonic()
        self.saw_motion = False
        self.plan_started = False
        if task == "semantic_search":
            self.query_seen = False
            self.emit(task, "status", state="running", message=f"Waiting for RAVEN waypoints for {self.query}.")
            self.prompt.publish(String(data=self.query))
            return
        if task == "navigate":
            self.emit(task, "status", state="running", message="Following map waypoints.")
            self.navigate()
            if self.active == task:
                self.command("global_plan")
            return
        if task == "fixed_trajectory":
            self.emit(task, "status", state="running", message=f"Preparing {trajectory.type}.")
            self.command()
            future = self.controller.call_async(TrajectoryMode.Request(mode=TrajectoryMode.Request.TRACK))
            started = self.started
            future.add_done_callback(lambda reply: self.start_fixed(reply, trajectory, started))
            return
        status = "AirStack takeoff profile: 8 m at 1 m/s" if task == "takeoff" else "AirStack landing profile"
        self.emit(task, "status", state="running", message=status)
        clear_conditions = ("In Air", "Takeoff Complete") if task == "takeoff" and not self.state.armed else ()
        if task == "land":
            clear_conditions = ("Landing Complete",)
        self.command(task, clear_conditions)

    def cancel(self, task):
        if self.active == task:
            self.command("pause")
            if task == "semantic_search":
                self.prompt.publish(String(data=""))
            self.complete(task, "canceled", "Canceled. AirStack was asked to hold position.")

    def update_query_status(self, marker):
        if self.active == "semantic_search":
            self.query_seen = f"Target Object: {self.query}" in marker.text.splitlines()

    def update_raven_plan(self, plan):
        task = self.active
        if task is None or (task == "semantic_search" and self.query_seen):
            if not plan.poses:
                return
            self.plan_pub.publish(plan)
            if task == "semantic_search" and not self.plan_started:
                self.plan_started = True
                self.command("global_plan")
                self.emit(task, "status", state="running", message=f"Following RAVEN's plan for {self.query}.")

    def start_fixed(self, future, trajectory, started):
        if self.active != "fixed_trajectory" or self.started != started:
            return
        try:
            accepted = future.result().success
        except (AttributeError, RuntimeError):
            accepted = False
        if not accepted:
            self.complete("fixed_trajectory", "failed", "AirStack rejected trajectory tracking.")
            return
        self.fixed_pub.publish(trajectory)
        self.plan_started = True

    def update_fixed_progress(self, message):
        if self.active != "fixed_trajectory" or not self.plan_started or not math.isfinite(message.data):
            return
        if 0 <= message.data < 98:
            self.saw_motion = True
        elif self.saw_motion and message.data >= 99:
            self.complete("fixed_trajectory", "succeeded", "Fixed trajectory complete.")

    def navigate(self):
        position = self.odom.pose.pose.position
        origin = (position.x, position.y, position.z)
        while self.waypoints and math.dist(origin, self.waypoints[0]) <= self.goal_tolerance:
            self.waypoints.pop(0)
        if not self.waypoints:
            self.command("pause")
            self.complete("navigate", "succeeded", "Reached the final waypoint.")
            return
        path = Path(header=self.odom.header)
        for x, y, z in (origin, *self.waypoints):
            waypoint = PoseStamped(header=path.header)
            waypoint.pose.position.x, waypoint.pose.position.y, waypoint.pose.position.z = x, y, z
            waypoint.pose.orientation.w = 1.0
            path.poses.append(waypoint)
        self.plan_pub.publish(path)

    def planner_state(self, task, state):
        if self.active != task:
            return
        if state in ("TAKING_OFF", "LANDING"):
            self.saw_motion = True
        elif task == "takeoff" and state == "COMPLETE" and self.saw_motion:
            self.complete(task, "succeeded", f"{task.capitalize()} complete.")

    def feedback(self):
        task = self.active
        if task is None:
            return
        if task not in ("takeoff", "land") and self.state and not self.state.armed:
            self.command("pause")
            if task == "semantic_search":
                self.prompt.publish(String(data=""))
            self.complete(task, "failed", "PX4 disarmed during the task.")
            return
        if task == "semantic_search":
            if not self.plan_started and time.monotonic() - self.started > 25:
                self.prompt.publish(String(data=""))
                self.complete(task, "failed", "RAVEN did not publish a plan for this query yet.")
                return
            self.emit(task, "feedback", status="Following RAVEN waypoints" if self.plan_started else "Waiting for RAVEN waypoints")
            return
        if task in ("navigate", "fixed_trajectory"):
            if time.monotonic() - self.started > 180:
                self.command("pause")
                self.complete(task, "failed", "Flight task timed out. AirStack was asked to hold position.")
            elif task == "navigate":
                self.navigate()
            else:
                self.emit(task, "feedback", status="Tracking fixed trajectory" if self.plan_started else "Waiting for AirStack")
            return
        if task == "land" and self.saw_motion and self.state and not self.state.armed:
            # PX4 disarms autonomously in AirSim. The legacy executive keeps
            # its takeoff conditions and trajectory until they are reset.
            self.command(clear_conditions=("In Air", "Takeoff Complete", "Landing Complete"))
            self.planner.call_async(TakeoffLandingCommand.Request(command=TakeoffLandingCommand.Request.NONE))
            self.controller.call_async(TrajectoryMode.Request(mode=TrajectoryMode.Request.ROBOT_POSE))
            self.complete(task, "succeeded", "Landing complete. The Iris is disarmed.")
            return
        if time.monotonic() - self.started > (45 if task == "takeoff" else 120):
            self.complete(task, "failed", f"{task.capitalize()} did not complete in time.")
            return
        self.emit(task, "feedback", status="Executing" if self.saw_motion else "Waiting for AirStack",
                  current_altitude_m=self.altitude, target_altitude_m=8.0 if task == "takeoff" else 0.0)

    def complete(self, task, state, message):
        self.emit(task, "status", state=state, message=message)
        self.emit(task, "result", success=state == "succeeded", message=message)
        if self.active == task:
            self.active = None


def main():
    rclpy.init()
    node = FlightRelay()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
