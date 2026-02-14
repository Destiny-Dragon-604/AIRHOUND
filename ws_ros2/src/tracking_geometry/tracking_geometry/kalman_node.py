"""
Kalman Filter ROS2 Node for AIRHOUND.

Subscribes to the raw 3D target position from the perception node and runs
a constant-velocity Kalman filter to produce smoothed state estimates.

Inputs:
    /perception/target_3d (PointStamped) - Raw 3D position from depth fusion

Outputs:
    /tracking/kalman_state (Float64MultiArray) - Filtered [x, y, z, vx, vy, vz]
    /tracking/filtered_position (PointStamped) - Filtered 3D position
"""

import time

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, QoSReliabilityPolicy, QoSHistoryPolicy

import numpy as np
from geometry_msgs.msg import PointStamped
from std_msgs.msg import Float64MultiArray

from tracking_geometry.kalman_filter import create_filter_from_params


class KalmanFilterNode(Node):
    def __init__(self):
        super().__init__('kalman_filter_node')

        # Declare parameters
        self.declare_parameter('process_noise_pos', 0.1)
        self.declare_parameter('process_noise_vel', 1.0)
        self.declare_parameter('measurement_noise', 0.05)
        self.declare_parameter('use_gating', True)
        self.declare_parameter('gate_threshold', 3.0)
        self.declare_parameter('predict_rate_hz', 30.0)

        process_noise_pos = self.get_parameter('process_noise_pos').value
        process_noise_vel = self.get_parameter('process_noise_vel').value
        measurement_noise = self.get_parameter('measurement_noise').value
        use_gating = self.get_parameter('use_gating').value
        gate_threshold = self.get_parameter('gate_threshold').value
        predict_rate = self.get_parameter('predict_rate_hz').value

        # Create filter
        self.kf = create_filter_from_params(
            process_noise_pos=process_noise_pos,
            process_noise_vel=process_noise_vel,
            measurement_noise=measurement_noise,
            use_gating=use_gating,
            gate_threshold=gate_threshold,
        )

        self.last_predict_time = None

        # QoS — match perception node's BEST_EFFORT
        qos_sensor = QoSProfile(
            reliability=QoSReliabilityPolicy.BEST_EFFORT,
            history=QoSHistoryPolicy.KEEP_LAST,
            depth=5,
        )
        qos_default = QoSProfile(depth=10)

        # Subscriber
        self.create_subscription(
            PointStamped, '/perception/target_3d',
            self.on_measurement, qos_sensor,
        )

        # Publishers
        self.state_pub = self.create_publisher(
            Float64MultiArray, '/tracking/kalman_state', qos_default,
        )
        self.pos_pub = self.create_publisher(
            PointStamped, '/tracking/filtered_position', qos_default,
        )

        # Predict-only timer keeps the state propagating between measurements
        self.create_timer(1.0 / predict_rate, self.predict_tick)

        self.get_logger().info(
            f"KalmanFilterNode initialized  "
            f"q_pos={process_noise_pos}, q_vel={process_noise_vel}, "
            f"r={measurement_noise}, gating={'on' if use_gating else 'off'}"
        )

    # ------------------------------------------------------------------
    def on_measurement(self, msg: PointStamped):
        """Receive a raw 3D position and run predict + update."""
        now = time.monotonic()
        measurement = np.array([msg.point.x, msg.point.y, msg.point.z])

        # Predict forward to this instant
        if self.last_predict_time is not None and self.kf.is_initialized:
            dt = now - self.last_predict_time
            if dt > 0:
                self.kf.predict(dt)

        # Update with measurement
        result = self.kf.update(measurement)

        # Handle gating variant (returns tuple)
        if isinstance(result, tuple):
            pos, accepted = result
            if not accepted:
                self.get_logger().debug('Measurement rejected by gate')
        else:
            pos = result

        self.last_predict_time = now
        self._publish(msg.header)

    # ------------------------------------------------------------------
    def predict_tick(self):
        """Free-running predict step so the state is always current."""
        if not self.kf.is_initialized:
            return

        now = time.monotonic()
        if self.last_predict_time is None:
            self.last_predict_time = now
            return

        dt = now - self.last_predict_time
        if dt <= 0:
            return

        self.kf.predict(dt)
        self.last_predict_time = now
        self._publish(None)

    # ------------------------------------------------------------------
    def _publish(self, header):
        stamp = self.get_clock().now().to_msg()

        # Full state [x, y, z, vx, vy, vz]
        state_msg = Float64MultiArray()
        state_msg.data = [
            float(self.kf.position[0]),
            float(self.kf.position[1]),
            float(self.kf.position[2]),
            float(self.kf.velocity[0]),
            float(self.kf.velocity[1]),
            float(self.kf.velocity[2]),
        ]
        self.state_pub.publish(state_msg)

        # Filtered position
        pos_msg = PointStamped()
        pos_msg.header.stamp = stamp
        pos_msg.header.frame_id = header.frame_id if header else 'camera_color_optical_frame'
        pos_msg.point.x = float(self.kf.position[0])
        pos_msg.point.y = float(self.kf.position[1])
        pos_msg.point.z = float(self.kf.position[2])
        self.pos_pub.publish(pos_msg)


def main(args=None):
    rclpy.init(args=args)
    node = KalmanFilterNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
