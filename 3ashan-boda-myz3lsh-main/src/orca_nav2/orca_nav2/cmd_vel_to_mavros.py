import math
import time

import rclpy
from geometry_msgs.msg import Twist, TwistStamped
from mavros_msgs.msg import State
from mavros_msgs.srv import SetMode
from rclpy.node import Node
from rclpy.time import Time
from tf2_ros import Buffer, TransformException, TransformListener


class CmdVelToMavros(Node):
    """Forward Nav2 velocity setpoints and request GUIDED mode from MAVROS."""

    def __init__(self):
        super().__init__('cmd_vel_to_mavros')

        self.declare_parameter('request_guided', True)
        self.declare_parameter('command_timeout', 0.5)
        self.declare_parameter('guided_prestream_duration', 1.0)

        self.request_guided = self.get_parameter('request_guided').value
        self.command_timeout = self.get_parameter('command_timeout').value
        self.prestream_duration = self.get_parameter(
            'guided_prestream_duration'
        ).value

        self.latest_cmd = Twist()
        self.last_cmd_time = 0.0
        self.state = State()
        self.guided_confirmed = False
        self.connected_since = None
        self.last_mode_request = 0.0
        self.mode_future = None
        self.local_yaw = None
        self.last_orientation_time = 0.0
        self.odom_frame = 'odom'
        self.robot_base_frame = 'rov_base_link'
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)

        self.cmd_sub = self.create_subscription(
            Twist, '/cmd_vel', self.cmd_vel_callback, 10
        )
        self.state_sub = self.create_subscription(
            State, '/mavros/state', self.state_callback, 10
        )
        self.setpoint_pub = self.create_publisher(
            TwistStamped, '/mavros/setpoint_velocity/cmd_vel', 10
        )
        self.mode_client = self.create_client(SetMode, '/mavros/set_mode')
        self.timer = self.create_timer(0.05, self.control_loop)
        self.get_logger().info(
            'Nav2 velocity bridge ready; GUIDED mode request is enabled.'
        )

    def cmd_vel_callback(self, msg: Twist):
        self.latest_cmd = msg
        self.last_cmd_time = time.monotonic()

    def state_callback(self, msg: State):
        self.state = msg
        if msg.mode == 'GUIDED' and not self.guided_confirmed:
            self.guided_confirmed = True
            self.get_logger().info('Autopilot confirmed GUIDED mode.')

    def publish_setpoint(self, command: Twist):
        msg = TwistStamped()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = 'odom'
        msg.twist = command
        self.setpoint_pub.publish(msg)

    def update_local_yaw(self):
        try:
            transform = self.tf_buffer.lookup_transform(
                self.odom_frame, self.robot_base_frame, Time()
            )
        except TransformException:
            self.local_yaw = None
            return

        orientation = transform.transform.rotation
        sin_yaw = 2.0 * (
            orientation.w * orientation.z + orientation.x * orientation.y
        )
        cos_yaw = 1.0 - 2.0 * (
            orientation.y * orientation.y + orientation.z * orientation.z
        )
        self.local_yaw = math.atan2(sin_yaw, cos_yaw)
        self.last_orientation_time = time.monotonic()

    def request_guided_mode(self, now: float):
        if self.mode_future is not None:
            if not self.mode_future.done():
                return
            try:
                response = self.mode_future.result()
            except Exception as exc:  # Keep the bridge alive if MAVROS fails.
                self.get_logger().warning(f'GUIDED mode request failed: {exc}')
            else:
                if response.mode_sent:
                    self.get_logger().info(
                        'GUIDED request sent; waiting for autopilot confirmation.'
                    )
                else:
                    self.get_logger().warning(
                        'MAVROS rejected the GUIDED mode request; will retry.'
                    )
            self.mode_future = None

        if now - self.last_mode_request < 3.0:
            return
        if not self.mode_client.service_is_ready():
            self.mode_client.wait_for_service(timeout_sec=0.0)
            return

        request = SetMode.Request()
        request.custom_mode = 'GUIDED'
        self.mode_future = self.mode_client.call_async(request)
        self.last_mode_request = now
        self.get_logger().info('Requesting GUIDED mode from MAVROS.')

    @staticmethod
    def finite_command(command: Twist) -> Twist:
        safe = Twist()
        safe.linear.x = command.linear.x if math.isfinite(command.linear.x) else 0.0
        safe.linear.y = command.linear.y if math.isfinite(command.linear.y) else 0.0
        safe.linear.z = command.linear.z if math.isfinite(command.linear.z) else 0.0
        safe.angular.x = command.angular.x if math.isfinite(command.angular.x) else 0.0
        safe.angular.y = command.angular.y if math.isfinite(command.angular.y) else 0.0
        safe.angular.z = command.angular.z if math.isfinite(command.angular.z) else 0.0
        return safe

    def body_to_local_enu(self, command: Twist) -> Twist:
        """Rotate Nav2's body-frame planar velocity into MAVROS ENU axes."""
        safe = self.finite_command(command)
        yaw = self.local_yaw
        cos_yaw = math.cos(yaw)
        sin_yaw = math.sin(yaw)

        local = Twist()
        local.linear.x = cos_yaw * safe.linear.x - sin_yaw * safe.linear.y
        local.linear.y = sin_yaw * safe.linear.x + cos_yaw * safe.linear.y
        local.linear.z = safe.linear.z
        local.angular.z = safe.angular.z
        return local

    def control_loop(self):
        now = time.monotonic()
        if not self.state.connected:
            self.connected_since = None
            return

        if self.connected_since is None:
            self.connected_since = now

        if self.request_guided and not self.guided_confirmed:
            # Stream neutral setpoints before requesting GUIDED, as expected by
            # ArduPilot's offboard setpoint interface.
            self.publish_setpoint(Twist())
            if now - self.connected_since >= self.prestream_duration:
                self.request_guided_mode(now)
            return

        # Stop issuing navigation motion if the pilot changes mode or disarms.
        if self.state.mode != 'GUIDED' or not self.state.armed:
            self.publish_setpoint(Twist())
            return

        self.update_local_yaw()
        orientation_is_fresh = (
            self.local_yaw is not None
            and now - self.last_orientation_time <= self.command_timeout
        )
        if (
            now - self.last_cmd_time <= self.command_timeout
            and orientation_is_fresh
        ):
            self.publish_setpoint(self.body_to_local_enu(self.latest_cmd))
        else:
            # Missing pose/yaw or a stale Nav2 command must stop the vehicle.
            self.publish_setpoint(Twist())


def main(args=None):
    rclpy.init(args=args)
    node = CmdVelToMavros()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
