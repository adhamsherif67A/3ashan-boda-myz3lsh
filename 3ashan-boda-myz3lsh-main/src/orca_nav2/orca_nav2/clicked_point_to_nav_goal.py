"""Turn RViz 3D point selections into Nav2 pose goals."""

import rclpy
from geometry_msgs.msg import PointStamped, PoseStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.time import Time
from tf2_geometry_msgs import do_transform_point
from tf2_ros import Buffer, TransformException, TransformListener


class ClickedPointNavigator(Node):
    """Send each selected RViz 3D point to Nav2, retaining the ROV heading."""

    def __init__(self):
        super().__init__('clicked_point_to_nav_goal')
        self.declare_parameter('map_frame', 'map')
        self.declare_parameter('base_frame', 'rov_base_link')
        self.map_frame = self.get_parameter('map_frame').value
        self.base_frame = self.get_parameter('base_frame').value
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.nav_client = ActionClient(self, NavigateToPose, 'navigate_to_pose')
        self.point_sub = self.create_subscription(
            PointStamped, 'clicked_point', self.on_point, 10)
        self.get_logger().info(
            'Ready: select a 3D point in RViz with Publish Point to send an XYZ goal.')

    def on_point(self, point_msg):
        if not self.nav_client.wait_for_server(timeout_sec=0.0):
            self.get_logger().error('Nav2 action /navigate_to_pose is not available yet.')
            return

        try:
            point_tf = self.tf_buffer.lookup_transform(
                self.map_frame, point_msg.header.frame_id, Time())
            base_tf = self.tf_buffer.lookup_transform(
                self.map_frame, self.base_frame, Time())
            map_point = do_transform_point(point_msg, point_tf)
        except TransformException as exc:
            self.get_logger().error(f'Cannot transform selected 3D point to map: {exc}')
            return

        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = self.map_frame
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.pose.pose.position.x = map_point.point.x
        goal.pose.pose.position.y = map_point.point.y
        goal.pose.pose.position.z = map_point.point.z
        goal.pose.pose.orientation = base_tf.transform.rotation

        self.get_logger().info(
            'Sending 3D goal map XYZ = '
            f'({map_point.point.x:.2f}, {map_point.point.y:.2f}, '
            f'{map_point.point.z:.2f})')
        self.nav_client.send_goal_async(goal).add_done_callback(self.on_goal_response)

    def on_goal_response(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error('Nav2 rejected the selected 3D goal.')
            return
        self.get_logger().info('Nav2 accepted the selected 3D goal.')
        goal_handle.get_result_async().add_done_callback(self.on_result)

    def on_result(self, future):
        result = future.result()
        self.get_logger().info(f'3D navigation finished with status {result.status}.')


def main(args=None):
    rclpy.init(args=args)
    node = ClickedPointNavigator()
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
