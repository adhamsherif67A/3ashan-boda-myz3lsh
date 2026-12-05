import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    ExecuteProcess,
    IncludeLaunchDescription,
    SetEnvironmentVariable,
    TimerAction,
)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    pkg_share = get_package_share_directory('orca_nav2')

    default_params_file = os.path.join(pkg_share, 'params', 'nav2_params.yaml')
    default_rviz_config = os.path.join(pkg_share, 'params', 'nav2_default_view.rviz')
    nav2_launch_path = os.path.join(pkg_share, 'launch', 'navigation_launch.py')
    default_db_path = os.path.join(pkg_share, 'maps', 'rtabmap.db')

    use_sim_time = LaunchConfiguration('use_sim_time')
    autostart = LaunchConfiguration('autostart')
    params_file = LaunchConfiguration('params_file')
    database_path = LaunchConfiguration('database_path')
    use_rviz = LaunchConfiguration('use_rviz')
    initial_pose = LaunchConfiguration('initial_pose')
    rtabmap_publish_tf = LaunchConfiguration('rtabmap_publish_tf')

    set_domain_id = SetEnvironmentVariable(
        name='ROS_DOMAIN_ID',
        value=os.environ.get('ROS_DOMAIN_ID', '42'),
    )

    declare_use_sim_time = DeclareLaunchArgument('use_sim_time', default_value='true')
    declare_autostart = DeclareLaunchArgument('autostart', default_value='true')
    declare_params_file = DeclareLaunchArgument('params_file', default_value=default_params_file)
    declare_database_path = DeclareLaunchArgument(
        'database_path',
        default_value=default_db_path,
        description='RTAB-Map database to localize against and display as a 3D cloud.',
    )
    declare_use_rviz = DeclareLaunchArgument('use_rviz', default_value='false')
    declare_initial_pose = DeclareLaunchArgument(
        'initial_pose',
        default_value='',
        description=(
            'Optional RTAB-Map start pose in map frame: '
            'x y z roll pitch yaw'
        ),
    )
    declare_rtabmap_publish_tf = DeclareLaunchArgument(
        'rtabmap_publish_tf',
        default_value='true',
        description=(
            'Publish map->odom from RTAB-Map. Set false when simulation '
            '(e.g. ground_truth mode with publish_map_tf:=true) or another '
            'localization source already publishes that transform.'
        ),
    )

    rtabmap_localization = Node(
        package='rtabmap_slam',
        executable='rtabmap',
        name='rtabmap',
        output='screen',
        parameters=[{
            'use_sim_time': use_sim_time,
            'database_path': database_path,
            'frame_id': 'rov_base_link',
            'odom_frame_id': 'odom',
            'map_frame_id': 'map',
            'publish_tf': rtabmap_publish_tf,
            'subscribe_depth': True,
            'subscribe_rgb': True,
            'approx_sync': True,
            'Mem/IncrementalMemory': 'false',
            'Mem/InitWMWithAllNodes': 'true',
            'RGBD/StartAtOrigin': 'false',
            'Reg/Strategy': '0',
            'Reg/Force3DoF': 'false',
            'Vis/MinInliers': '8',
            'initial_pose': initial_pose,
            'Grid/FromDepth': 'true',
        }],
        remappings=[
            ('rgb/image', '/zed2i/zed_node/rgb/image_rect_color'),
            ('depth/image', '/zed2i/zed_node/depth/depth_registered'),
            ('rgb/camera_info', '/zed2i/zed_node/rgb/camera_info'),
            ('odom', '/mavros/odometry/out'),
            ('grid_map', '/map'),
        ]
    )

    publish_saved_map = TimerAction(
        period=8.0,
        actions=[
            ExecuteProcess(
                cmd=[
                    'ros2', 'service', 'call',
                    '/rtabmap/publish_map',
                    'rtabmap_msgs/srv/PublishMap',
                    '{global_map: true, optimized: true, graph_only: false}'
                ],
                output='screen'
            )
        ]
    )

    nav2_servers = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(nav2_launch_path),
        launch_arguments={
            'use_sim_time': use_sim_time,
            'autostart': autostart,
            'params_file': params_file,
        }.items()
    )

    cmd_vel_bridge = Node(
        package='orca_nav2',
        executable='cmd_vel_to_mavros',
        name='cmd_vel_to_mavros',
        output='screen',
        parameters=[{'use_sim_time': use_sim_time}]
    )

    clicked_point_navigator = Node(
        package='orca_nav2',
        executable='clicked_point_to_nav_goal',
        name='clicked_point_to_nav_goal',
        output='screen',
        parameters=[{
            'use_sim_time': use_sim_time,
            'map_frame': 'map',
            'base_frame': 'rov_base_link',
        }],
    )

    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        arguments=['-d', default_rviz_config],
        parameters=[{'use_sim_time': use_sim_time}],
        condition=IfCondition(use_rviz),
        output='screen'
    )

    ld = LaunchDescription()
    ld.add_action(set_domain_id)
    ld.add_action(declare_use_sim_time)
    ld.add_action(declare_autostart)
    ld.add_action(declare_params_file)
    ld.add_action(declare_database_path)
    ld.add_action(declare_use_rviz)
    ld.add_action(declare_initial_pose)
    ld.add_action(declare_rtabmap_publish_tf)
    ld.add_action(rtabmap_localization)
    ld.add_action(publish_saved_map)
    ld.add_action(nav2_servers)
    ld.add_action(cmd_vel_bridge)
    ld.add_action(clicked_point_navigator)
    ld.add_action(rviz_node)

    return ld
