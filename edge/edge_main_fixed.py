"""
Smart Greenhouse IoT - Edge AI Controller (Fixed)
Виконується на edge-пристрої, управляє актуаторами через rule-based логіку
"""

import json
import logging
import math
import os
import random
import socket
import struct
import threading
import time
from collections import deque
from datetime import datetime, timezone

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)
logger = logging.getLogger(__name__)

MQTT_BROKER = os.environ.get("MQTT_BROKER", "mosquitto")
MQTT_PORT = int(os.environ.get("MQTT_PORT", 1883))

ACTIONS = ["OPTIMAL", "HEAT", "COOL", "IRRIGATE", "ILLUMINATE", "VENTILATE", "MULTI_ACTION"]


class RuleBasedController:
    """Детерміністична система прийняття рішень"""

    THRESHOLDS = {
        "temp_min": 18.0,
        "temp_max": 28.0,
        "soil_moisture_min": 40.0,
        "co2_max": 1200,
        "light_min_daytime": 5000,
    }

    def decide(self, features: dict) -> tuple:
        actions = []

        if features.get("temperature", 22) < self.THRESHOLDS["temp_min"]:
            actions.append("HEAT")
        elif features.get("temperature", 22) > self.THRESHOLDS["temp_max"]:
            actions.append("COOL")

        if features.get("soil_moisture", 60) < self.THRESHOLDS["soil_moisture_min"]:
            actions.append("IRRIGATE")

        if features.get("co2", 800) > self.THRESHOLDS["co2_max"]:
            actions.append("VENTILATE")

        if self._is_daytime() and features.get("light", 10000) < self.THRESHOLDS["light_min_daytime"]:
            actions.append("ILLUMINATE")

        if not actions:
            return "OPTIMAL", 1.0
        if len(actions) == 1:
            return actions[0], 1.0
        return "MULTI_ACTION", 1.0

    def _is_daytime(self) -> bool:
        return 6 <= datetime.now().hour <= 20


class EdgeAnomalyDetector:
    """Z-score аномалії на основі sliding window"""

    def __init__(self, window_size=60, z_threshold=3.0):
        self.windows: dict = {}
        self.window_size = window_size
        self.z_threshold = z_threshold

    def check(self, parameter: str, value: float) -> dict:
        if parameter not in self.windows:
            self.windows[parameter] = deque(maxlen=self.window_size)
        window = self.windows[parameter]
        window.append(value)

        if len(window) < 10:
            return {"is_anomaly": False}

        mean = sum(window) / len(window)
        variance = sum((x - mean) ** 2 for x in window) / len(window)
        std = math.sqrt(variance) if variance > 0 else 0

        if std < 1e-6:
            return {"is_anomaly": False}

        z_score = abs((value - mean) / std)
        return {
            "is_anomaly": z_score > self.z_threshold,
            "z_score": round(z_score, 2),
            "mean": round(mean, 2),
            "severity": "critical" if z_score > 5 else "warning",
        }


class SimpleMQTTClient:
    """Простий MQTT клієнт без зовнішніх залежностей"""

    def __init__(self, broker: str, port: int, client_id: str):
        self.broker = broker
        self.port = port
        self.client_id = client_id
        self.sock = None
        self.subscriptions = {}
        self._running = False

    def connect(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect((self.broker, self.port))
        self.sock.settimeout(1.0)

        cid = self.client_id.encode()
        remaining = 10 + 2 + len(cid)
        packet = bytearray([0x10, remaining])
        packet += b'\x00\x04MQTT\x04\x02\x00\x3C'
        packet += struct.pack('!H', len(cid)) + cid
        self.sock.sendall(bytes(packet))
        self.sock.recv(4)
        logger.info(f"Connected to MQTT at {self.broker}:{self.port}")

    def publish(self, topic: str, payload: str):
        if not self.sock:
            return
        tb = topic.encode()
        pb = payload.encode()
        remaining = 2 + len(tb) + len(pb)
        packet = bytearray([0x30])
        while True:
            byte = remaining % 128
            remaining //= 128
            if remaining > 0:
                byte |= 0x80
            packet.append(byte)
            if remaining == 0:
                break
        packet += struct.pack('!H', len(tb)) + tb + pb
        self.sock.sendall(bytes(packet))

    def subscribe(self, topic: str, callback):
        self.subscriptions[topic] = callback
        tb = topic.encode()
        mid = random.randint(1, 65535)
        packet = bytearray([0x82])
        remaining = 2 + 2 + len(tb) + 1
        packet.append(remaining)
        packet += struct.pack('!H', mid)
        packet += struct.pack('!H', len(tb)) + tb
        packet.append(1)  # QoS 1
        self.sock.sendall(bytes(packet))

    def loop_forever(self):
        self._running = True
        buffer = b""
        while self._running:
            try:
                chunk = self.sock.recv(4096)
                if not chunk:
                    break
                buffer += chunk
                while len(buffer) >= 2:
                    ptype = (buffer[0] & 0xF0) >> 4
                    if ptype != 3:  # not PUBLISH
                        buffer = buffer[2:]
                        continue
                    # Parse remaining length
                    multiplier = 1
                    remaining = 0
                    idx = 1
                    while idx < len(buffer):
                        byte = buffer[idx]
                        remaining += (byte & 127) * multiplier
                        multiplier *= 128
                        idx += 1
                        if not (byte & 128):
                            break
                    if len(buffer) < idx + remaining:
                        break
                    topic_len = struct.unpack('!H', buffer[idx:idx+2])[0]
                    topic = buffer[idx+2:idx+2+topic_len].decode()
                    payload = buffer[idx+2+topic_len:idx+remaining].decode()
                    buffer = buffer[idx+remaining:]
                    for pattern, cb in self.subscriptions.items():
                        if self._matches(pattern, topic):
                            cb(topic, payload)
            except socket.timeout:
                continue
            except Exception as e:
                logger.error(f"Loop error: {e}")
                time.sleep(1)

    def _matches(self, pattern: str, topic: str) -> bool:
        if '+' not in pattern and '#' not in pattern:
            return pattern == topic
        pp = pattern.split('/')
        tp = topic.split('/')
        for i, p in enumerate(pp):
            if p == '#':
                return True
            if i >= len(tp):
                return False
            if p != '+' and p != tp[i]:
                return False
        return len(pp) == len(tp)


class EdgeAIController:
    def __init__(self):
        self.rule_engine = RuleBasedController()
        self.anomaly_detector = EdgeAnomalyDetector()

    def process_reading(self, topic: str, payload: str, mqtt_client):
        try:
            reading = json.loads(payload)
        except json.JSONDecodeError:
            return

        measurements = reading.get("measurements", {})
        features = {
            "temperature": measurements.get("temperature", {}).get("value", 22.0),
            "soil_moisture": measurements.get("soil_moisture", {}).get("value", 60.0),
            "co2": measurements.get("co2", {}).get("value", 800.0),
            "light": measurements.get("light", {}).get("value", 10000.0),
        }

        anomalies = {}
        for param, val in features.items():
            result = self.anomaly_detector.check(param, val)
            if result["is_anomaly"]:
                anomalies[param] = result
                logger.warning(f"🚨 Anomaly: {param}={val}, z={result['z_score']}")

        action, confidence = self.rule_engine.decide(features)

        decision = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "device_id": reading.get("device_id"),
            "zone": reading.get("zone"),
            "model_version": "2.1.0",
            "decision_method": "rule_based",
            "action": action,
            "confidence": confidence,
            "input_features": features,
            "anomalies_detected": anomalies,
            "executed": True,
            "operator_override": False,
        }

        zone = reading.get("zone", "A")
        logger.info(f"✅ Decision: {action} (zone={zone}, temp={features['temperature']}°C)")

        mqtt_client.publish(
            f"greenhouse/{zone}/actuators/command",
            json.dumps(decision)
        )
        mqtt_client.publish(
            f"greenhouse/{zone}/audit/decisions",
            json.dumps(decision)
        )


def main():
    controller = EdgeAIController()

    logger.info(f"Connecting to {MQTT_BROKER}:{MQTT_PORT}...")
    client = SimpleMQTTClient(MQTT_BROKER, MQTT_PORT, "edge-ai-controller")

    for attempt in range(10):
        try:
            client.connect()
            break
        except Exception as e:
            logger.warning(f"Attempt {attempt+1}/10: {e}. Retry in 5s...")
            time.sleep(5)
    else:
        logger.error("Cannot connect to MQTT. Exiting.")
        return

    client.subscribe(
        "greenhouse/+/+/telemetry",
        lambda topic, payload: controller.process_reading(topic, payload, client)
    )

    logger.info("Edge AI Controller started. Listening for sensor data...")
    client.loop_forever()


if __name__ == "__main__":
    main()
